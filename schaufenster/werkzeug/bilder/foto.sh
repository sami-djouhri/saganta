#!/usr/bin/env bash
set -euo pipefail

NAME=${1:?name fehlt, z.B. einkaufsliste}
C=${2:?container fehlt}
ADRESSE=${3:?adresse fehlt, z.B. http://127.0.0.1:8000/}
BREITE=${4:-1280}
HOEHE=${5:-860}
WARTEN=${6:-6000}

case "$C" in sf-*) ;; *) echo "FEHLER: $C ist keine Einwegkopie (Name ohne sf-)" >&2; exit 1 ;; esac

HIER=$(cd "$(dirname "$0")" && pwd)
ZIEL="$HIER/../../oeffentlich/bilder"
ROH=/tmp/saganta-bilder
mkdir -p "$ZIEL" "$ROH"
chmod 777 "$ROH"

docker run --rm --network "container:$C" -v "$ROH:/aus" zenika/alpine-chrome:latest \
  --no-sandbox --hide-scrollbars --force-device-scale-factor=1 \
  --lang=de-DE --window-size="$BREITE,$HOEHE" \
  --virtual-time-budget="$WARTEN" --run-all-compositor-stages-before-draw \
  --screenshot="/aus/$NAME.png" "$ADRESSE" 2>/dev/null

# Pillow mit WebP liegt im Bibliotheks-Image; auf dem Wirt gibt es keinen Encoder.
docker run --rm --network none -v "$ROH:/ein:ro" -v "$ZIEL:/aus" --user "$(id -u):$(id -g)" \
  --entrypoint python homelab/bibliothek:1.0.0 -c "
from PIL import Image
Image.open('/ein/$NAME.png').convert('RGB').save('/aus/$NAME.webp', 'WEBP', quality=82, method=6)
"
echo "Bild: $ROH/$NAME.png -> $ZIEL/$NAME.webp ($(stat -c %s "$ZIEL/$NAME.webp") Bytes)"
