#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

IMAGE="${IMAGE:-saganta-kalender-bff}"

if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "Image '$IMAGE' fehlt. Erst bauen:"
  echo "  cd ../../infra && python3 interne Notiz compose kalender-bff" -f docker-compose.yml -f docker-compose.override.lan.yml
  exit 1
fi

# Die Testdateien müssen für uid 10001 lesbar sein. Neue Dateien bekommen in
# diesem Baum 660, dann findet unittest das Paket nicht und meldet lediglich
# „Start directory is not importable", was nach einem Pfadfehler aussieht.
find tests -type f -exec chmod a+r {} + 2>/dev/null || true
chmod a+rx tests 2>/dev/null || true

exec docker run --rm \
  -v "$(pwd)/tests":/app/tests:ro \
  -e JWT_SECRET=test-secret-nur-fuer-den-testlauf \
  -e ALLOWED_SUBS=owner-sub \
  -e KALENDER_OWNER_SUB=owner-sub \
  -e KALENDER_FEED_TOKEN=test-feed-token \
  --entrypoint sh "$IMAGE" \
  -c 'cd /app && python -m unittest discover -s tests -t /app '"$*"
