#!/usr/bin/env bash
set -uo pipefail

WURZEL="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE=(-f "$WURZEL/infra/docker-compose.yml" -f "$WURZEL/infra/docker-compose.override.lan.yml")

BAUEN=0
ZIELE=()
for arg in "$@"; do
  case "$arg" in
    --bauen) BAUEN=1 ;;
    -h|--help) sed -n '2,40p' "$0" | sed 's/^# \?//'; exit 0 ;;
    *) ZIELE+=("$arg") ;;
  esac
done

# Ohne Angabe: jeder Dienst, der ein tests/ hat.
if [ ${#ZIELE[@]} -eq 0 ]; then
  for d in "$WURZEL"/services/*/; do
    name="$(basename "$d")"
    [ "$name" = "_geteilt" ] && continue
    [ -d "$d/tests" ] && ZIELE+=("$name")
  done
fi

# Der Image-Name haengt am Compose-Projektnamen und am Service-Key, und die
# weichen voneinander ab (shell-api heisst als Service `saganta-shell-api` und
# als Image `saganta-saganta-shell-api`). Statt das zu raten, wird der
# laufende Container gefragt; nur wenn es keinen gibt, wird geraten.
image_fuer() {
  local dienst="$1" ermittelt
  ermittelt="$(docker inspect "saganta-$dienst" --format '{{.Config.Image}}' 2>/dev/null)"
  if [ -n "$ermittelt" ]; then echo "$ermittelt"; return; fi
  echo "saganta-$dienst"
}

GESAMT_FEHLER=0
BERICHT=()
for dienst in "${ZIELE[@]}"; do
  pfad="$WURZEL/services/$dienst"
  if [ ! -d "$pfad/tests" ]; then
    echo "== $dienst: kein tests/, uebersprungen"
    BERICHT+=("$dienst  --  kein tests/")
    continue
  fi

  if [ "$BAUEN" = 1 ]; then
    echo "== $dienst: baue"
    # Der Compose-Service-Key ist nicht immer der Verzeichnisname.
    schluessel="$(docker inspect "saganta-$dienst" \
      --format '{{index .Config.Labels "com.docker.compose.service"}}' 2>/dev/null)"
    # Bau auf app-offload (113 C1b); `compose` baut und laedt nur, startet nichts.
    python3 interne Notiz compose "${schluessel:-$dienst}" --dir "$WURZEL/infra" \
        -f docker-compose.yml -f docker-compose.override.lan.yml >/dev/null 2>&1 \
      || { echo "   Bau fehlgeschlagen"; BERICHT+=("$dienst  --  Bau fehlgeschlagen"); GESAMT_FEHLER=1; continue; }
  fi

  image="$(image_fuer "$dienst")"
  echo "== $dienst  (Image $image)"
  ausgabe="$(docker run --rm --user root \
    -v "$pfad/tests:/app/tests:ro" -w /app \
    -e ALLOW_INSECURE_SECRETS=1 \
    -e JWT_SECRET=test-geheimnis-nur-fuer-den-testlauf \
    --entrypoint sh "$image" -c \
    'pip install -q pytest httpx >/dev/null 2>&1; python -m pytest tests/ -q 2>&1' 2>&1)"
  rc=$?
  letzte="$(printf '%s\n' "$ausgabe" | grep -E '^[0-9]+ (passed|failed)|passed|failed|error' | tail -1)"
  # ZEIGE=<Muster>: passende Zeilen auch bei gruenem Lauf zeigen (etwa die
  # Messwerte, die test_ladezeit.py als Warnung ausgibt).
  if [ -n "${ZEIGE:-}" ]; then
    printf '%s\n' "$ausgabe" | grep -E -- "$ZEIGE" | sed 's/^ */   /'
  fi
  if [ "$rc" -ne 0 ]; then
    GESAMT_FEHLER=1
    printf '%s\n' "$ausgabe" | tail -25 | sed 's/^/   /'
    BERICHT+=("$dienst  ROT  ${letzte:-kein Ergebnis}")
  else
    echo "   ${letzte:-ok}"
    BERICHT+=("$dienst  gruen  ${letzte:-ok}")
  fi
done

echo
echo "Zusammenfassung:"
for z in "${BERICHT[@]}"; do echo "  $z"; done
if [ "$GESAMT_FEHLER" -ne 0 ]; then
  echo
  echo "Mindestens ein Dienst ist rot. Die Antwort darauf ist nie 'Test anpassen',"
  echo "sondern ein Schritt im Code oder eine ausdrueckliche Begruendung."
fi
exit "$GESAMT_FEHLER"
