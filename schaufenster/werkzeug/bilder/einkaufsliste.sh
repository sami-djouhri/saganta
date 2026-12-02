#!/usr/bin/env bash
# Bild der Einkaufsliste fuer saganta.de, aus einer Einwegkopie mit erfundenen Daten.
#
# Der Dienst laeuft aus seinem gebauten Image, ohne Netz, mit leerer Datenbank
# im tmpfs und ohne .env. Lager, MealPrep und Finanzen sind Attrappen
# (einkaufsliste.json), die Handeintraege kommen ueber den eigenen Abgleich.
set -euo pipefail
HIER=$(cd "$(dirname "$0")" && pwd)
C=sf-einkaufsliste
BILD=einkaufsliste-einkaufsliste

aufraeumen() { docker rm -f "$C" "$C-attrappe" >/dev/null 2>&1 || true; }
trap aufraeumen EXIT
aufraeumen

docker run -d --name "$C" --network none --read-only --tmpfs /tmp \
  --tmpfs /app/data:uid=1000,gid=1000 --user 1000:1000 \
  -e DATABASE_URL=sqlite:////app/data/app.db -e DEFAULT_OWNER_SUB=muster \
  -e LAGER_BASE_URL=http://127.0.0.1:9101 -e MEALPREP_BASE_URL=http://127.0.0.1:9102 \
  -e FINANZEN_BASE_URL=http://127.0.0.1:9103 -e FINANZEN_API_KEY=attrappe \
  "$BILD" >/dev/null

docker run -d --name "$C-attrappe" --network "container:$C" --user 1000:1000 \
  -v "$HIER:/werkzeug:ro" --entrypoint python "$BILD" \
  /werkzeug/attrappe.py /werkzeug/einkaufsliste.json >/dev/null

# Warten, bis die Migration durch ist und der Dienst antwortet.
docker exec "$C" python -c "
import time, urllib.request
for _ in range(60):
    try:
        urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2); break
    except Exception: time.sleep(1)
"

# Handeintraege wie getippt, dazu ein Haken, damit „Im Korb“ etwas zeigt.
docker exec -i "$C" python - <<'PY'
import json, urllib.request, uuid
def abgleich(*ops):
    body = json.dumps({"ops": list(ops), "neu_rechnen": True}).encode()
    r = urllib.request.Request("http://127.0.0.1:8000/api/abgleich", body,
                               {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r))
def op(art, **f):
    return {"op": str(uuid.uuid4()), "art": art, **f}
abgleich(*[op("anlegen", id=str(uuid.uuid4()), eingabe=t) for t in
           ("6 Eier", "Brot", "2 Zitronen", "Backpapier")])
liste = abgleich()
brot = next(e for e in liste["eintraege"] if "Brot" in e.get("name", ""))
abgleich(op("abhaken", id=brot["id"]))
print("Einträge:", len(abgleich()["eintraege"]))
PY

bash "$HIER/foto.sh" einkaufsliste "$C" http://127.0.0.1:8000/ 1280 860
