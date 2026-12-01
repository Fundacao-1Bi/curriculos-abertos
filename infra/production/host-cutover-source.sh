#!/usr/bin/env bash
# The source stays readable while the final backup is taken and restored.
set -euo pipefail
if (( EUID != 0 || $# != 1 )) || [[ "$1" != freeze && "$1" != thaw ]]; then
  echo 'Usage: host-cutover-source.sh freeze|thaw' >&2
  exit 2
fi
umask 077
shared=/opt/curriculos/shared
mapfile -t active < "$shared/active"
code=${active[0]}
settings=${active[1]}
caddyfile="$code/infra/production/Caddyfile"
saved="$shared/Caddyfile.before-lightsail"
compose=(docker compose --project-name curriculos-production --env-file "$shared/.env"
  --env-file "$settings" -f "$code/compose.yaml" -f "$code/infra/production/compose.host.yaml")
cd "$code"
reset_proxy() {
  install -m 0644 "$saved" "$caddyfile"
  "${compose[@]}" up --no-build -d --force-recreate gateway
}
if [[ "$1" == thaw ]]; then
  reset_proxy
  exit
fi
if [[ ! -f "$saved" ]]; then
  install -m 0600 "$caddyfile" "$saved"
fi
trap 'status=$?; reset_proxy; exit "$status"' ERR
cat > "$caddyfile" <<'CADDY'
{
	admin off
}
{$PUBLIC_DOMAIN} {
	encode zstd gzip
	@write not method GET HEAD OPTIONS
	respond @write "Atualização em andamento. Tente novamente em instantes." 503
	reverse_proxy 127.0.0.1:3000 {
		header_up X-Forwarded-For {remote_host}
	}
}
CADDY
"${compose[@]}" run --rm --no-deps -T gateway caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
"${compose[@]}" up --no-build -d --force-recreate gateway
for attempt in {1..30}; do
  jobs=$("${compose[@]}" exec -T db sh -eu -c \
    'psql -XAtq -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"' sh \
    "SELECT count(*) FROM jobs WHERE status IN ('queued','running')")
  if [[ "$jobs" == 0 ]]; then break; fi
  if (( attempt == 30 )); then
    reset_proxy
    echo 'Jobs are still active on the source' >&2
    exit 1
  fi
  sleep 3
done
systemctl start curriculos-backup.service
journalctl -u curriculos-backup.service --since '5 minutes ago' -o cat | sed -n '/^Verified backup s3:\/\//p' | tail -n 1
