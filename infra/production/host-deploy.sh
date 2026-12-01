#!/usr/bin/env bash
# Run as root on the persistent application host. Code and catalogue directories
# must be permanent, separate release inputs, previously verified by the caller.
set -euo pipefail
umask 077
if (( EUID != 0 || $# != 5 )); then
  echo "Usage: sudo bash host-deploy.sh CODE_DIR CATALOG_DIR FULL_GIT_SHA PUBLIC_DOMAIN BACKUP_BUCKET" >&2
  exit 2
fi
code=$(realpath -e "$1")
catalog=$(realpath -e "$2")
revision=$3
domain=$4
bucket=$5
[[ $revision =~ ^[0-9a-f]{40}$ && $domain =~ ^[a-z0-9.-]+$ && $bucket =~ ^[a-z0-9.-]+$ ]]
[[ "$code" != "$catalog" && -f "$code/compose.yaml" && -f "$catalog/data/bundles/latest.json" ]]
base=/opt/curriculos
shared=$base/shared
install -d -m 700 "$shared" "$shared/jobs"
exec 9>"$shared/operations.lock"
flock -w 600 9
cd "$code"
read -r publication manifest_hash < <(python3 - "$catalog" <<'PY'
import hashlib, json, pathlib, re, sys
root = pathlib.Path(sys.argv[1])
pointer = json.loads((root/'data/bundles/latest.json').read_bytes())
publication = pointer['id']
assert re.fullmatch(r'ca-[a-f0-9]{20}', publication)
assert pointer['path'] == 'data/bundles/' + publication + '.manifest.json'
manifest = root / pointer['path']
digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
assert digest == pointer['sha256'] and json.loads(manifest.read_bytes())['id'] == publication
print(publication, digest)
PY
)
job=$(mktemp -d "$shared/jobs/deploy-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
image=curriculos-abertos:$revision
printf 'owner=production\nrevision=%s\npublication=%s\nmanifest_sha256=%s\nimage=%s\ncode=%s\ncatalog=%s\nreserve_gib=15\nminimum_starting_free_gib=25\n' \
  "$revision" "$publication" "$manifest_hash" "$image" "$code" "$catalog" > "$job/inputs"
trap 's=$?; echo "exit_status=$s" >> "$job/inputs"; exit "$s"' EXIT
python3 scripts/ops-resource-inventory.py --details --minimum-free-gib 25 --output "$job/inventory.json"
python3 - "$job/inventory.json" <<'PY'
import json, sys
inventory = json.load(open(sys.argv[1]))
assert all(inventory[key]['ok'] for key in ('processes','mounts','docker_disk','docker_inventory'))
PY

# The repository guard is TypeScript with no runtime dependencies in disk-only mode.
# Node 22 executes this file directly inside the same filesystem as the build inputs.
node_image=${NODE_IMAGE:-node:22.23.4-bookworm-slim}
if docker image inspect "$image" >/dev/null 2>&1; then
  guard_image=$image
else
  guard_image=$node_image
fi
docker run --rm --network none --user 0:0 --cap-drop ALL --read-only -v "$code:/source:ro" -w /source \
  "$guard_image" node --experimental-strip-types scripts/ops-preflight.ts --disk-only > "$job/preflight.json"
if ! docker image inspect "$image" >/dev/null 2>&1; then
  docker build --target production --label "org.opencontainers.image.revision=$revision" \
    --build-arg "NODE_IMAGE=$node_image" --tag "$image" "$code"
fi
# The source-tree function from release-check compares the release artefact to the
# Git archive. Only public build inputs enter this isolated, read-only container.
docker run --rm --pull=never --network none --cap-drop ALL --read-only --tmpfs /tmp \
  --user 0:0 -v "$code:/reference:ro" "$image" node --import tsx --input-type=module -e '
    import fs from "node:fs";
    import {sourceTreeHash} from "./scripts/release-check.ts";
    const expected=sourceTreeHash("/reference"), built=sourceTreeHash("/app");
    if (expected !== built) throw Error("Image fingerprint mismatch");
    for(const file of ["package.json","package-lock.json"])JSON.parse(fs.readFileSync(file));
    const build=fs.readFileSync(".next/BUILD_ID","utf8").trim();
    if (!build) throw Error("Missing production build ID");
    console.log(JSON.stringify({source_sha256:built,build_id:build,default_user_verified_separately:true}));
  ' > "$job/image.json"
docker run --rm --pull=never --network none --read-only --cap-drop ALL "$image" \
  node -e 'if(process.getuid()!==1000 || !require("fs").readFileSync(".next/BUILD_ID","utf8").trim())process.exit(1)'

if [[ ! -s "$shared/.env" ]]; then
  # A missing secrets file must never rotate credentials on an existing database.
  if docker volume inspect curriculos-production_database >/dev/null 2>&1; then
    echo "Existing database volume requires its original shared/.env" >&2; exit 1
  fi
  config=$(mktemp "$shared/.env-XXXXXX")
  {
    echo "POSTGRES_USER=curriculos"
    echo "POSTGRES_DB=curriculos"
    echo "POSTGRES_PASSWORD=$(openssl rand -hex 32)"
    echo "BETTER_AUTH_SECRET=$(openssl rand -hex 48)"
  } > "$config"
  mv "$config" "$shared/.env"
fi
# Preserve the package untouched. Production data uses this release's verified
# bundle and schema while shared/raw and shared/extracted survive release changes.
runtime="$base/runtime/$revision-$publication"
install -d -m 755 "$runtime" "$runtime/data"
for entry in schema manifests coverage-manifest.json catalogo; do
  if [[ -e "$code/data/$entry" && ! -e "$runtime/data/$entry" ]]; then
    cp -a "$code/data/$entry" "$runtime/data/"
    chmod -R go+rX "$runtime/data/$entry"
  fi
done
if [[ ! -e "$runtime/data/bundles" ]]; then
  stage=$(mktemp -d "$runtime/.bundles-XXXXXX")
  cp -a "$catalog/data/bundles/." "$stage/"
  chmod -R u+rwX,go+rX "$stage"
  chown -R 1000:1000 "$stage"
  mv "$stage" "$runtime/data/bundles"
fi
cmp "$catalog/data/bundles/latest.json" "$runtime/data/bundles/latest.json"
install -d -m 755 -o 1000 -g 1000 "$shared/raw" "$shared/extracted"
install -d -m 700 "$shared/caddy-data" "$shared/caddy-config"

settings="$runtime/compose.env"
{
  echo "PUBLIC_DOMAIN=$domain"
  echo "PUBLIC_URL=https://$domain"
  echo "MCP_ALLOWED_HOSTS=$domain"
  echo "DEPLOY_DATA=$runtime/data"
  echo "RELEASE_TAG=$revision"
  echo "COMPOSE_PROJECT_NAME=curriculos-production"
  echo "DATABASE_VOLUME=curriculos-production_database"
  echo "DATABASE_VOLUME_EXTERNAL=false"
} > "$settings.tmp"
mv "$settings.tmp" "$settings"
compose=(docker compose --project-name curriculos-production
  --env-file "$shared/.env" --env-file "$settings"
  -f "$code/compose.yaml" -f "$code/infra/production/compose.host.yaml")
"${compose[@]}" config -q
"${compose[@]}" up -d --wait db
"${compose[@]}" run --no-deps --rm -T app npm run db:migrate
"${compose[@]}" run --no-deps --rm -T -e "DATA_BUNDLE=data/bundles/$publication.manifest.json" app npm run data:import
"${compose[@]}" up --no-build -d --wait --wait-timeout 240 app worker
for attempt in {1..30}; do
  if curl -fsS --max-time 5 http://127.0.0.1:3000/api/ready > "$job/ready.json" &&
     python3 -c 'import json,sys; r=json.load(open(sys.argv[1]));sys.exit(0 if (r["status"],r["database"],r["worker"],r["publication"])==("ready","ok","ok",sys.argv[2]) else 1)' "$job/ready.json" "$publication"; then
    break
  fi
  if (( attempt == 30 )); then echo 'App/worker or publication failed readiness' >&2; exit 1; fi
  sleep 2
done
"${compose[@]}" up --no-build -d gateway
# Publish the active release descriptor atomically for the daily backup.
printf '%s\n' "$code" "$settings" "$bucket" > "$job/active"
install -m 600 "$job/active" "$shared/active.next"
mv "$shared/active.next" "$shared/active"
install -m 755 "$code/infra/production/host-backup.sh" "$shared/host-backup.sh"
install -m 644 "$code/infra/production/curriculos-backup.service" /etc/systemd/system/
install -m 644 "$code/infra/production/curriculos-backup.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now curriculos-backup.timer
printf 'App and worker ready: %s (%s), https://%s\n' "$publication" "$revision" "$domain"
