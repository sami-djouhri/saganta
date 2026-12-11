#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

IMAGE="${IMAGE:-saganta-tagebuch-api}"

if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "Image '$IMAGE' fehlt. Erst bauen:"
  echo "  cd ../../infra && python3 interne Notiz compose tagebuch-api" -f docker-compose.yml -f docker-compose.override.lan.yml
  exit 1
fi

# --user 0:0 nur fuer den Testlauf: die Testdateien tragen im Quellbaum 660,
# der Dienst-Nutzer 10001 koennte sie sonst nicht lesen. Der Container ist ein
# Wegwerfstueck, die Rechte im Baum bleiben unangetastet.
exec docker run --rm --user 0:0 \
  -v "$(pwd)/tests":/app/tests:ro \
  -e ALLOW_INSECURE_SECRETS=1 \
  --entrypoint sh "$IMAGE" \
  -c 'pip install -q pytest httpx >/dev/null 2>&1; cd /app && python -m pytest tests -q '"$*"
