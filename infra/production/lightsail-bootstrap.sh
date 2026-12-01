#!/bin/bash
set -euo pipefail
dnf install -y docker
install -d -m 0755 /etc/docker /usr/local/lib/docker/cli-plugins
cat >/etc/docker/daemon.json <<'DOCKER'
{"log-driver":"json-file","log-opts":{"max-size":"10m","max-file":"3"}}
DOCKER
install_plugin() {
  name=$1
  url=$2
  digest=$3
  file=$(mktemp)
  curl -fsSL --retry 5 --retry-all-errors "$url" -o "$file"
  printf '%s  %s\n' "$digest" "$file" | sha256sum -c -
  install -m 0755 "$file" "/usr/local/lib/docker/cli-plugins/$name"
  rm "$file"
}
install_plugin docker-compose https://github.com/docker/compose/releases/download/v2.39.4/docker-compose-linux-x86_64 7af95166a730b87e172d4fc9aefea8725d3c6c7327d59149267b452114ddb7d4
install_plugin docker-buildx https://github.com/docker/buildx/releases/download/v0.25.0/buildx-v0.25.0.linux-amd64 4104d79a791a8744c0b43fd5bd0a6172dff29040c5229946a1cdb2d27b0b5bfa
systemctl enable --now docker
docker --version
docker compose version
docker buildx version
df -h /
if [[ ! -e /swapfile ]]; then
  if test "$(df -Pk / | awk 'NR==2 {print $4}')" -lt $((27*1024*1024)); then
    echo 'Insufficient disk for swap and build reserve' >&2
    exit 1
  fi
  install -m 0600 /dev/null /swapfile
  dd if=/dev/zero of=/swapfile bs=1M count=2048 status=none
  mkswap /swapfile >/dev/null
fi
if ! swapon --show=NAME --noheadings | grep -Fxq /swapfile; then swapon /swapfile; fi
grep -q '^/swapfile ' /etc/fstab || printf '/swapfile none swap sw 0 0\n' >> /etc/fstab
free -m
