#!/usr/bin/env bash
# tresor-env-anlegen.sh legt services/tresor-api/.env an.
#
# Aufrufer: die Befehls-Freigabe `saganta-tresor-umzug` (als Konto host).
#
# Die Geheimnisse sind keine neuen. Den tresor-api fragen kontakte-api und
# notizen-api, und beide stempeln ihr Token mit ihrem eigenen JWT_SECRET. Der
# tresor-api muss also genau diesen Wert pruefen; neu gewuerfelt antwortete er
# jedem Leser mit 401, und die Oberflaeche meldete "Tresor nicht erreichbar".
#
# Das Skript kopiert die Werte deshalb und gibt sie NIE aus. Auf dem Bildschirm
# landen nur Schluesselnamen. Es bricht ab, wenn kontakte-api und notizen-api
# nicht denselben Schluessel tragen: dann gaebe es keinen Wert, der fuer beide
# stimmt, und das waere vorher zu klaeren.
#
# Kein Geheimnis dieser Datei oeffnet einen Tresor. Wer JWT_SECRET hat, kann
# die verpackten Schluessel abholen, mehr nicht: geoeffnet werden sie nur mit
# Passphrase oder Wiederherstellungsschluessel.

set -euo pipefail

# SAGANTA_WURZEL: die Freigabe fuehrt dieses Skript aus einer festgenagelten,
# root-eigenen Kopie aus (stand.py), die keine .env-Dateien kennt; gelesen und
# geschrieben wird dann im echten Baum.
WURZEL="${SAGANTA_WURZEL:-$(cd "$(dirname "$0")/.." && pwd)}"

ZIEL="$WURZEL/services/tresor-api/.env"
QUELLE="$WURZEL/services/notizen-api/.env"
ZWEITE="$WURZEL/services/kontakte-api/.env"

fehler() { echo "FEHLER: $*" >&2; exit 1; }

[ -r "$QUELLE" ] || fehler "Quelldatei nicht lesbar: services/notizen-api/.env"
[ -r "$ZWEITE" ] || fehler "Quelldatei nicht lesbar: services/kontakte-api/.env"

# Nichts ueberschreiben: eine bestehende .env ist der Live-Zustand.
if [ -e "$ZIEL" ]; then
  echo "services/tresor-api/.env existiert bereits, nichts angefasst."
  exit 0
fi

# Wert holen, ohne ihn anzuzeigen.
hol() {
  local schluessel="$1" datei="$2" zeile
  zeile="$(grep -m1 "^${schluessel}=" "$datei" || true)"
  printf '%s' "$zeile"
}

JWT_ZEILE="$(hol JWT_SECRET "$QUELLE")"
[ -n "$JWT_ZEILE" ] || fehler "JWT_SECRET fehlt in services/notizen-api/.env"
[ "$JWT_ZEILE" = "$(hol JWT_SECRET "$ZWEITE")" ] \
  || fehler "kontakte-api und notizen-api tragen verschiedene JWT_SECRET; nichts angelegt."
ALG_ZEILE="$(hol JWT_ALGORITHM "$QUELLE")"
SUBS_ZEILE="$(hol ALLOWED_SUBS "$QUELLE")"

umask 077
{
  echo "# Angelegt von infra/tresor-env-anlegen.sh, Geheimnisse UEBERNOMMEN"
  echo "# (JWT_SECRET wie notizen-api und kontakte-api: die stempeln, dieser prueft)."
  echo "DATABASE_URL=sqlite:////data/tresor.db"
  printf '%s\n' "$JWT_ZEILE"
  if [ -n "$ALG_ZEILE" ]; then printf '%s\n' "$ALG_ZEILE"; else echo "JWT_ALGORITHM=HS256"; fi
  if [ -n "$SUBS_ZEILE" ]; then printf '%s\n' "$SUBS_ZEILE"; fi
} > "$ZIEL"

echo "angelegt: services/tresor-api/.env"
sed 's/=.*/=…/' "$ZIEL" | grep -v '^#' | sed 's/^/    /'
