"""Ladezeit der Notizenliste mit erfundenen Daten in Alltagsmenge (seit 2026-11-21).

Ziel 2026-11-06: frische Daten binnen 2 s. Einmal gemessen im gebauten
Image ohne Netz und ohne echte Daten; bleibt als Riegel mit einem Viertel des
Ziels. Die Werte stehen als Warnung im Testbericht
(`ZEIGE=Ladezeit bash scripts/tests-im-image.sh notizen-api`).
"""

import statistics
import time
import warnings

from app.db import SessionLocal
from app.models import Notiz, Notizbuch

ANZAHL = 1500
WIEDERHOLUNGEN = 15
SCHRANKE_S = 0.5


def test_notizenliste_bleibt_unter_der_schranke(client, kopf):
    sub = "nutzer-eins"
    with SessionLocal() as db:
        buecher = [Notizbuch(owner_sub=sub, name=f"Buch {i}") for i in range(8)]
        db.add_all(buecher)
        db.flush()
        for i in range(ANZAHL):
            db.add(Notiz(owner_sub=sub, notizbuch_id=buecher[i % 8].id if i % 3 else None,
                         titel=f"Erfundene Notiz {i}", inhalt="Probetext mit **Markdown**. " * (5 + i % 40),
                         tags="probe,erfunden" if i % 2 else "", angeheftet=i % 50 == 0, archiviert=i % 7 == 0))
        db.commit()
    zeiten = []
    for _ in range(WIEDERHOLUNGEN):
        start = time.perf_counter()
        r = client.get("/api/notizen", headers=kopf)
        zeiten.append(time.perf_counter() - start)
        assert r.status_code == 200, r.text
    zeiten.sort()
    p90 = zeiten[int(len(zeiten) * 0.9) - 1]
    assert p90 < SCHRANKE_S, f"p90 {p90 * 1000:.0f} ms"
    warnings.warn(f"Ladezeit notizen-api ({ANZAHL} Notizen, {len(r.json())} in der Antwort): "
                  f"/api/notizen median {statistics.median(zeiten) * 1000:.0f} ms, p90 {p90 * 1000:.0f} ms")
