#!/bin/sh
# SPDX-License-Identifier: MIT. Assisted-by: Briar.
set -eu
cd "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
command -v docker >/dev/null || { echo 'Install Docker Engine/Desktop and Compose v2 first.' >&2; exit 2; }
docker compose version >/dev/null
action=${1:-help}
if [ "$#" -gt 0 ]; then shift; fi
case "$action" in
  build) docker compose build --pull ;;
  init)
    # Init is a one-off non-root container. The ONLY writable mount is its
    # private named state volume, never the source/image build context.
    docker compose run --rm --no-deps bootstrap init \
      "${1:-localhost}" "${2:-https://stanford-clark.com}" ;;
  up) docker compose up -d --wait --wait-timeout 60 ;;
  down) docker compose down ;; # Deliberately preserves the CA/keys/passwords.
  status) docker compose ps ;;
  logs) docker compose logs --tail 100 ;;
  ca) docker compose exec -T lab python3 manage.py ca ;;
  fingerprint) docker compose exec -T lab openssl x509 -in /state/ca.pem -noout -fingerprint -sha256 ;;
  test|boms)
    container=$(docker compose ps -q lab)
    [ -n "$container" ] || { echo 'Start the lab first.' >&2; exit 2; }
    image=$(docker inspect --format '{{.Image}}' "$container")
    if [ "$action" = test ]; then
      docker compose exec -T -e PQC_IMAGE_ID="$image" lab python3 manage.py test
    else
      directory=${1:-../boms}
      mkdir -p "$directory"
      docker compose exec -T -e PQC_IMAGE_ID="$image" lab python3 inventory.py
      # Stream these explicit generated files: Docker cp cannot reliably see
      # tmpfs-backed paths on every Engine/Desktop storage backend.
      docker compose exec -T lab tar -C /tmp/boms -cf - \
        sbom.spdx.json cbom.cdx.json acceptance.json build-provenance.json \
        | tar -C "$directory" -xf -
      echo "Review artifacts exported to $directory" >&2
    fi ;;
  versions) docker compose exec -T lab python3 manage.py versions ;;
  *) echo 'Usage: sh docker.sh build|init [DNS-name] [allowed-HTTPS-origin,...]|up|test|boms [output-dir]|ca|fingerprint|versions|status|logs|down' ;;
esac
