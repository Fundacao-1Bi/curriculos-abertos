#!/usr/bin/env bash
# Restore a verified host-backup on a privately staged replacement host.
set -euo pipefail
umask 077
if (( EUID != 0 || $# != 2 )); then
  echo "Usage: sudo bash host-restore.sh BACKUP_DIR DESTINATION_PRIVATE_IPV4" >&2
  exit 2
fi
backup=$(realpath -e "$1")
target_ip=$2
if ! ip -4 -o address show scope global | awk '{sub(/\/.*/, "", $4); print $4}' | grep -Fx "$target_ip" >/dev/null; then
  echo "Destination IPv4 does not belong to this host" >&2
  exit 2
fi

shared=/opt/curriculos/shared
exec 9>"$shared/operations.lock"
flock -w 600 9
mapfile -t active < "$shared/active"
code=${active[0]}
settings=${active[1]}
env_file="$shared/.env"
[[ -s "$env_file" && $(stat -c '%a' "$env_file") == 600 ]]
compose=(docker compose --project-name curriculos-production --env-file "$env_file"
  --env-file "$settings" -f "$code/compose.yaml" -f "$code/infra/production/compose.host.yaml")
cd "$code"

job=$(mktemp -d "$shared/jobs/restore-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
database="restore_${job##*/restore-}"
database=${database//-/_}
data_dir=$(sed -n 's/^DEPLOY_DATA=//p' "$settings")
[[ "$data_dir" == /opt/curriculos/runtime/*/data && -d "$data_dir" ]]
storage_dir=$(docker volume inspect -f '{{if eq .Driver "local"}}{{.Mountpoint}}{{end}}' curriculos-production_storage)
[[ "$storage_dir" == /*/volumes/curriculos-production_storage/_data && -d "$storage_dir" ]]
data_rollback="$data_dir.before-${job##*/}"
storage_rollback="$storage_dir.before-${job##*/}"
printf 'backup_dir=%s\ndestination_ip=%s\ndatabase=%s\ndata_rollback=%s\nstorage_rollback=%s\nreserve_gib=15\n' \
  "$backup" "$target_ip" "$database" "$data_rollback" "$storage_rollback" > "$job/inputs"

services_stopped=false
env_switched=false
finish() {
  local status=$?
  trap - EXIT
  set +e
  if (( status != 0 )) && $services_stopped; then
    if "${compose[@]}" stop app worker &&
        [[ -z $(docker ps -q --filter volume=curriculos-production_storage) ]]; then
      for pair in data storage; do
        local before_name="${pair}_rollback" current_name="${pair}_dir"
        local before=${!before_name} current=${!current_name}
        if [[ -d "$before" ]]; then
          if [[ -d "$current" ]]; then mv -T -- "$current" "$current.failed-${job##*/}" || exit "$status"; fi
          mv -T -- "$before" "$current" || exit "$status"
        fi
      done
      if $env_switched; then
        install -m 600 "$job/.env.before" "$env_file.rollback" && mv -T "$env_file.rollback" "$env_file" || exit "$status"
      fi
      "${compose[@]}" up --no-build -d --wait --wait-timeout 240 app worker > "$job/rollback.log" 2>&1
      printf 'rollback_exit_status=%s\n' "$?" >> "$job/inputs"
    else
      printf 'rollback_blocked=services_still_using_storage\n' >> "$job/inputs"
    fi
  fi
  printf 'exit_status=%s\n' "$status" >> "$job/inputs"
  exit "$status"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

python3 scripts/ops-resource-inventory.py --details --minimum-free-gib 15 --output "$job/inventory.json"
publication=$(python3 - "$backup" "$data_dir" "$storage_dir" "$job" <<'PY'
import hashlib
import json
import re
import shutil
import sys
import tarfile
from pathlib import Path, PurePosixPath

backup, data, storage, job = map(Path, sys.argv[1:])
names = {"database.dump", "data.tgz", "storage.tgz", "ready.json", "release.env"}
checksums = {}
for line in (backup / "SHA256SUMS").read_text().splitlines():
    digest, name = line.split("  ", 1)
    assert re.fullmatch(r"[a-f0-9]{64}", digest) and name in names and name not in checksums
    checksums[name] = digest
assert checksums.keys() == names
for name, expected in checksums.items():
    path = backup / name
    assert path.is_file() and not path.is_symlink()
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1048576), b""):
            digest.update(block)
    assert digest.hexdigest() == expected, f"Checksum mismatch: {name}"
ready = json.loads((backup / "ready.json").read_bytes())
assert ready["status"] == "ready" and re.fullmatch(r"ca-[a-f0-9]{20}", ready["publication"])

def unpacked_size(file, is_data):
    total = 0
    allowed_roots = {"manifests", "bundles", "schema", "coverage-manifest.json"}
    with tarfile.open(backup / file, "r|gz") as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            assert not path.is_absolute() and ".." not in path.parts
            assert member.isfile() or member.isdir(), f"Unexpected entry type in {file}"
            if is_data:
                assert len(path.parts) >= 2 and path.parts[0] == "data" and path.parts[1] in allowed_roots
            total += member.size
    return total

inventory = json.loads((job / "inventory.json").read_bytes())
assert all(inventory[key]["ok"] for key in ("processes", "mounts", "docker_disk", "docker_inventory"))
data_bytes = unpacked_size("data.tgz", True)
storage_bytes = unpacked_size("storage.tgz", False)
reserve = 15 * 1024**3
peak = data_bytes + storage_bytes + max(1024**3, (backup / "database.dump").stat().st_size * 32)
assert min(shutil.disk_usage(p).free for p in (data, storage)) >= reserve + peak
(job / "verified-input.json").write_text(json.dumps({
    "sha256": checksums, "publication": ready["publication"], "additional_peak_bytes": peak
}) + "\n")
print(ready["publication"])
PY
)

backup_revision=$(sed -n 's/^RELEASE_TAG=//p' "$backup/release.env")
[[ "$backup_revision" =~ ^[a-f0-9]{40}$ && "$backup_revision" == "$(sed -n 's/^RELEASE_TAG=//p' "$settings")" ]]
stage_data=$(mktemp -d "${data_dir%/*}/.restore-data-XXXXXX")
stage_storage=$(mktemp -d "${storage_dir%/*}/.restore-storage-XXXXXX")
printf 'staged_data=%s\nstaged_storage=%s\n' "$stage_data" "$stage_storage" >> "$job/inputs"
tar -xzf "$backup/data.tgz" --numeric-owner --same-owner -C "$stage_data"
tar -xzf "$backup/storage.tgz" --numeric-owner --same-owner -C "$stage_storage"
[[ -s "$stage_data/data/bundles/latest.json" && -d "$stage_data/data/schema" ]]
chmod 755 "$stage_data/data"
# Preserve deploy inputs absent from the archive (for example, the bundled national vocabulary).
for entry in "$data_dir"/*; do
  name=${entry##*/}
  if [[ ! -e "$stage_data/data/$name" ]]; then cp -a "$entry" "$stage_data/data/"; fi
done

"${compose[@]}" exec -T db sh -eu -c 'createdb -U "$POSTGRES_USER" "$1"' sh "$database"
"${compose[@]}" exec -T db sh -eu -c \
  'pg_restore -U "$POSTGRES_USER" -d "$1" --single-transaction --no-owner --no-privileges --exit-on-error' \
  sh "$database" < "$backup/database.dump" > "$job/pg-restore.log" 2>&1
restored=$("${compose[@]}" exec -T db sh -eu -c \
  'psql -XAtq -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1"' sh "$database" <<'SQL'
SELECT p.id FROM publications p JOIN current_publication c ON c.publication_id = p.id
WHERE p.item_count > 0 AND p.item_count = (SELECT count(*) FROM items i WHERE i.publication_id = p.id);
SQL
)
[[ "$restored" == "$publication" ]]
"${compose[@]}" exec -T db sh -eu -c \
  'psql -Xq -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1" -c ANALYZE' sh "$database" > "$job/analyze.log" 2>&1

cp -p "$env_file" "$job/.env.before"
awk '!/^POSTGRES_DB=/' "$env_file" > "$env_file.new"
printf 'POSTGRES_DB=%s\n' "$database" >> "$env_file.new"
services_stopped=true
"${compose[@]}" stop app worker
[[ -z $(docker ps -q --filter volume=curriculos-production_storage) ]]
mv -T -- "$data_dir" "$data_rollback"
mv -T -- "$stage_data/data" "$data_dir"
mv -T -- "$storage_dir" "$storage_rollback"
mv -T -- "$stage_storage" "$storage_dir"
env_switched=true
mv -T -- "$env_file.new" "$env_file"
"${compose[@]}" up --no-build -d --wait --wait-timeout 240 app worker
for attempt in {1..30}; do
  if curl -fsS --max-time 5 http://127.0.0.1:3000/api/ready > "$job/ready.json" &&
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1]));sys.exit(0 if (r["status"],r["database"],r["worker"],r["publication"])==("ready","ok","ok",sys.argv[2]) else 1)' "$job/ready.json" "$publication"; then
    printf 'Restored publication %s; receipt: %s\n' "$publication" "$job"
    exit 0
  fi
  sleep 2
done
exit 1
