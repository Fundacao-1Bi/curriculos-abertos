#!/usr/bin/env bash
# Recoverable application state. Code, base catalogue and their identifiers are
# separately versioned. The S3 lifecycle rule on backups/production/ sets retention.
set -euo pipefail
umask 077
shared=/opt/curriculos/shared
exec 9>"$shared/operations.lock"
flock -w 600 9
mapfile -t active < "$shared/active"
code=${active[0]}
settings=${active[1]}
bucket=${active[2]}
compose=(docker compose --project-name curriculos-production --env-file "$shared/.env"
  --env-file "$settings" -f "$code/compose.yaml" -f "$code/infra/production/compose.host.yaml")
cd "$code"
out=$(mktemp -d "$shared/jobs/backup-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
prefix="s3://$bucket/backups/production/${out##*/}"
printf '%s\n' "$prefix" > "$out/destination"
python3 scripts/ops-resource-inventory.py --minimum-free-gib 15 --output "$out/inventory.json"
"${compose[@]}" exec -T db sh -ec 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > "$out/database.dump"
"${compose[@]}" exec -T db pg_restore -l < "$out/database.dump" > "$out/database.toc"
"${compose[@]}" exec -T worker tar -czf - -C /app/var --exclude='./backups' . > "$out/storage.tgz"
"${compose[@]}" exec -T worker tar -czf - -C /app data/manifests data/bundles data/schema data/coverage-manifest.json > "$out/data.tgz"
tar -tzf "$out/storage.tgz" >/dev/null
tar -tzf "$out/data.tgz" >/dev/null
curl -fsS --max-time 5 http://127.0.0.1:3000/api/ready > "$out/ready.json"
cp "$settings" "$out/release.env"  # public release identifiers, with no application secrets
cd "$out"
files=(database.dump data.tgz storage.tgz ready.json release.env)
sha256sum "${files[@]}" > SHA256SUMS
# The checksum file is the completion marker, uploaded after every object reads back.
for file in "${files[@]}"; do
  aws s3 cp "$file" "$prefix/$file" --only-show-errors --sse AES256
  remote_sha=$(aws s3 cp "$prefix/$file" - --only-show-errors | sha256sum)
  [[ "${remote_sha%% *}" == "$(sha256sum "$file" | cut -d' ' -f1)" ]]
done
aws s3 cp SHA256SUMS "$prefix/SHA256SUMS" --only-show-errors --sse AES256
aws s3 cp "$prefix/SHA256SUMS" - --only-show-errors | cmp SHA256SUMS -
date -u +%FT%TZ > verified
# Only this run's three verified spool files are released; the job receipt stays.
rm -- database.dump data.tgz storage.tgz
printf 'Verified backup %s\n' "$prefix"
