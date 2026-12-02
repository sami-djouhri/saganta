#!/usr/bin/env bash
# Prueft, ob jede Marken-Klasse, die das Markup benutzt, im gebauten CSS auch
# wirklich als Regel ankommt.
#
# WARUM ES DIESE PROBE GIBT
# Ein unbekannter Utility-Name ist in Tailwind kein Fehler, sondern schlicht
# nichts: kein Build bricht, keine Warnung erscheint, die Klasse steht im HTML
# und wirkt nur nicht. Das ist zweimal unbemerkt passiert.
#   1) `duration-fast`, `duration-base` und `ease-saganta` standen an 171
#      Stellen im Markup. Definiert waren sie ausschliesslich in einem
#      Tailwind-v3-Preset, das bei v4 kein Build einbindet. Keine dieser 171
#      Stellen hat je eine Regel erzeugt.
#   2) `bg-warm-950` und `text-warm-200` in shell/settings zeigten auf Stufen,
#      die es in der Palette nicht gab. Die Hinweisbox blieb ohne Hintergrund
#      und ohne Textfarbe, sah wegen des vorhandenen Rahmens aber fast richtig
#      aus.
#
# Die Probe misst am GEBAUTEN CSS, nicht an der Konfiguration. Eine Prüfung, die
# nur nachsieht, ob ein Token irgendwo definiert ist, haette Fall 1 durchgelassen:
# dort war alles sauber definiert, nur eben in einer Datei, die niemand liest.
#
# Aufruf:  scripts/design-tokens-probe.sh [app ...]     (ohne Argument: alle)
# Ende:    rc=0 alles angekommen, rc=1 mindestens eine Klasse wirkungslos.

set -uo pipefail
cd "$(dirname "$0")/.." || exit 2

APPS=("$@")
if [ ${#APPS[@]} -eq 0 ]; then
  APPS=(aufgaben kalender kontakte news notizen post projectdeck shell tagebuch)
fi

# Marken-Namensraeume: das sind die, die es ohne Definition nicht gibt. Tailwinds
# eigene Farben (slate, emerald) sind immer da und deshalb nicht Gegenstand.
# Beim Erweitern der Palette HIER nachziehen. Ein fehlender Name heisst nicht,
# dass die Probe meckert, sondern dass sie wegsieht und trotzdem gruen meldet.
MARKE='(accent|warm|akzent|kupfer|surface|surface-2|text|muted|border|border-stark|erfolg|info|warnung|fehler)'
PRAEFIX='(bg|text|border|ring|from|to|divide|outline|decoration|shadow|accent)'
# Eigene Utilities ohne Theme-Namensraum, die per @utility entstehen muessen.
EIGEN='duration-fast duration-base duration-slow ease-saganta'

gesamt_fehler=0
gebaut=0

TOKENQUELLE='packages/design-tokens/src/theme.css'
JUENGSTE=$(find "$TOKENQUELLE" packages/ui/src -type f \
  \( -name '*.css' -o -name '*.svelte' -o -name '*.ts' \) \
  ! -name '*.test.ts' ! -name '*.spec.ts' \
  -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -1 | cut -d' ' -f2-)
[ -z "$JUENGSTE" ] && JUENGSTE="$TOKENQUELLE"

for app in "${APPS[@]}"; do
  # WACHE 1: Gibt es die App ueberhaupt noch? Ohne `src/` hat sie kein
  # Markup, und die Klassenliste unten fuellt sich dann allein aus
  # `packages/ui/src`. Das Ergebnis liest sich wie eine gepruefte App.
  if [ ! -d "apps/$app/src" ]; then
    printf '%-13s FEHLER: apps/%s/src existiert nicht. Entweder ist die App entfernt\n' "$app" "$app"
    printf '%-13s        (dann hier austragen) oder der Baum ist unvollstaendig.\n' ''
    gesamt_fehler=$((gesamt_fehler + 1))
    continue
  fi

  ausgabe="apps/$app/.svelte-kit/output/client/_app/immutable/assets"
  css=$(ls "$ausgabe"/*.css 2>/dev/null | head -1)
  if [ -z "$css" ]; then
    printf '%-13s uebersprungen (nicht gebaut, `npx vite build` in apps/%s)\n' "$app" "$app"
    continue
  fi

  if [ "$JUENGSTE" -nt "$css" ]; then
    printf '%-13s FEHLER: gebautes CSS ist aelter als %s.\n' "$app" "$JUENGSTE"
    printf '%-13s        Geprueft wuerde ein ueberholter Stand. `npx vite build` in apps/%s.\n' '' "$app"
    gesamt_fehler=$((gesamt_fehler + 1))
    continue
  fi
  gebaut=$((gebaut + 1))

  # Was das Markup dieser App benutzt, samt der geteilten Komponenten: die
  # werden ueber @source mitgescannt und gehoeren damit in dieselbe Rechnung.
  benutzt=$(grep -rhoE "\\b${PRAEFIX}-${MARKE}(-[a-z0-9]+)?\\b" \
    "apps/$app/src" packages/ui/src 2>/dev/null | sort -u)

  fehlend=()
  for klasse in $benutzt; do
    # Der Name muss im CSS vorkommen. Nicht auf `.name{` pruefen: wird eine
    # Klasse nur als `hover:`- oder `md:`-Variante benutzt, heisst der Selektor
    # `.hover\:name:hover` und ein Punkt-Praefix-Test meldet sie falsch als
    # fehlend. Genau daran ist der erste Entwurf dieser Probe gescheitert.
    grep -qF -- "$klasse" "$css" || fehlend+=("$klasse")
  done
  for klasse in $EIGEN; do
    grep -rqF -- "$klasse" "apps/$app/src" packages/ui/src 2>/dev/null || continue
    grep -qF -- "$klasse" "$css" || fehlend+=("$klasse")
  done

  for name in $(find "apps/$app/src" packages/ui/src -type f \
        \( -name '*.svelte' -o -name '*.css' \) -print0 2>/dev/null \
      | xargs -0 perl -0777 -pe 's{/\*.*?\*/}{}gs; s{^\s*//.*$}{}gm' 2>/dev/null \
      | grep -oE 'var\(--color-[a-z0-9-]+' | sed 's/^var(//' | sort -u); do
    grep -qF -- "$name:" "$css" || fehlend+=("undefiniert-$name")
  done

  # Alle `@font-face`-Bloecke, Anfuehrungszeichen und Leerraum entfernt, damit
  # `font-family: 'Instrument Serif'` und `font-family:"InstrumentSerif"` gleich
  # aussehen.
  faces=$(grep -o '@font-face[^}]*}' "$css" 2>/dev/null | tr -d "'\" " || true)
  for familie in 'Instrument Serif' 'Inter Variable'; do
    grep -qF -- "$familie" "$css" || continue
    kompakt=${familie// /}
    printf '%s' "$faces" | grep -qF "font-family:$kompakt" \
      || fehlend+=("Schrift-ohne-@font-face:$kompakt")
  done

  if [ ${#fehlend[@]} -eq 0 ]; then
    anzahl=$(echo "$benutzt" | grep -c . )
    printf '%-13s ok, alle %s benutzten Marken-Klassen sind im CSS\n' "$app" "$anzahl"
  else
    printf '%-13s WIRKUNGSLOS: %s\n' "$app" "${fehlend[*]}"
    gesamt_fehler=$((gesamt_fehler + ${#fehlend[@]}))
  fi
done

quelle_s=$(stat -c %Y "$JUENGSTE")
if command -v docker >/dev/null 2>&1; then
  for app in "${APPS[@]}"; do
    bild=$(docker inspect -f '{{.Image}}' "saganta-$app" 2>/dev/null) || {
      printf '%-13s ausgerollt: kein Container saganta-%s\n' "$app" "$app"; continue; }
    gebaut_am=$(docker image inspect -f '{{.Created}}' "$bild" 2>/dev/null)
    bild_s=$(date -d "$gebaut_am" +%s 2>/dev/null || echo 0)
    if [ "$bild_s" -lt "$quelle_s" ]; then
      printf '%-13s ausgerollt VERALTET: Image %s, Quelle %s (%s)\n' "$app" \
        "$(date -d "@$bild_s" '+%F %R')" "$(date -d "@$quelle_s" '+%F %R')" "$JUENGSTE"
    else
      printf '%-13s ausgerollt ok: Image %s juenger als die Quelle\n' "$app" "$(date -d "@$bild_s" '+%F %R')"
    fi
  done
fi

theme_fehler=$(perl -0777 -pe 's{/\*.*?\*/}{}gs' "$TOKENQUELLE" \
  | grep -cE "prefers-color-scheme|\[data-theme" || true)
if [ "$theme_fehler" -eq 0 ]; then
  echo "Nur dunkel ok: kein heller Zweig und kein Theme-Selektor in $TOKENQUELLE."
else
  echo "Nur dunkel VERLETZT: $theme_fehler Zeile(n) mit prefers-color-scheme oder [data-theme in $TOKENQUELLE."
fi
gesamt_fehler=$((gesamt_fehler + theme_fehler))

echo
if [ "$gebaut" -eq 0 ]; then
  echo "Nichts geprueft: keine App war gebaut. Das ist KEIN Bestehen."
  exit 2
fi
if [ "$gesamt_fehler" -eq 0 ]; then
  if [ "$gebaut" -lt "${#APPS[@]}" ]; then
    echo "Teilweise geprueft: $gebaut von ${#APPS[@]} Apps. Die uebrigen waren nicht"
    echo "gebaut und sind damit UNGEPRUEFT, nicht in Ordnung. Das ist kein Bestehen."
    exit 2
  fi
  echo "Bestanden (alle ${#APPS[@]} Apps geprueft): jede benutzte Marken-Klasse kommt im gebauten CSS an."
  exit 0
fi
echo "Durchgefallen: $gesamt_fehler Klasse(n) stehen im Markup, erzeugen aber keine Regel."
echo "Entweder die Stufe in packages/design-tokens/src/theme.css ergaenzen oder"
echo "die Klasse im Markup auf eine vorhandene aendern."
exit 1
