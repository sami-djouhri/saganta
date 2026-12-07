"""Ladezeit der Startabfragen mit erfundenen Daten in Alltagsmenge (seit 2026-11-21).

Ziel 2026-11-06: den letzten Stand unter 0,5 s sehen, frische Daten binnen
2 s. Den letzten Stand zeigen die Apps aus ihrem Zwischenspeicher; dieser Test
misst den zweiten Teil am Dienst selbst, im gebauten Image, ohne Netz und ohne
echte Daten (gemessen wurde einmal, Entscheid gegen eine Dauermessung).

Er ist zugleich ein Riegel: die Schranke liegt bei einem Viertel des Ziels, weil
Netz, BFF und Darstellung dazukommen. Die gemessenen Werte stehen als Warnung im
Testbericht.
"""

import statistics
import time
import warnings
from datetime import date, datetime, timedelta

from app.db import SessionLocal
from app.models import Aufgabe, Liste

ANZAHL = 600          # offene und erledigte Aufgaben eines Haushalts nach einem Jahr
WIEDERHOLUNGEN = 15
SCHRANKE_S = 0.5


def _fuellen(sub: str) -> None:
    heute = date(2026, 11, 21)
    with SessionLocal() as db:
        listen = [Liste(owner_sub=sub, name=f"Liste {i}") for i in range(6)]
        db.add_all(listen)
        db.flush()
        for i in range(ANZAHL):
            db.add(Aufgabe(
                owner_sub=sub,
                titel=f"Erfundene Aufgabe {i}",
                notiz="Probetext " * 20 if i % 3 == 0 else None,
                prioritaet=("hoch", "mittel", "niedrig")[i % 3],
                faellig=heute + timedelta(days=i % 40) if i % 4 == 0 else None,
                tag=heute + timedelta(days=i % 14) if i % 5 == 0 else None,
                projekt=f"projekt-{i % 12}" if i % 2 == 0 else None,
                liste_id=listen[i % 6].id if i % 2 == 1 else None,
                unteraufgaben=[{"text": f"Teil {j}", "erledigt": j == 0} for j in range(i % 4)] or None,
                erledigt=i % 3 == 2,
                erledigt_am=datetime(2026, 11, 1) if i % 3 == 2 else None,
            ))
        db.commit()


def _messen(client, kopf, pfad: str) -> tuple[float, float]:
    zeiten = []
    for _ in range(WIEDERHOLUNGEN):
        start = time.perf_counter()
        r = client.get(pfad, headers=kopf)
        zeiten.append(time.perf_counter() - start)
        assert r.status_code == 200, r.text
    zeiten.sort()
    return statistics.median(zeiten), zeiten[int(len(zeiten) * 0.9) - 1]


def test_startabfragen_bleiben_unter_der_schranke(client, kopf):
    _fuellen("nutzer-eins")
    ergebnis = {}
    for pfad in ("/api/aufgaben", "/api/aufgaben?erledigte=true", "/api/listen"):
        median, p90 = _messen(client, kopf, pfad)
        ergebnis[pfad] = (median, p90)
        assert p90 < SCHRANKE_S, f"{pfad}: p90 {p90 * 1000:.0f} ms"
    warnings.warn("Ladezeit aufgaben-api ({} Aufgaben): {}".format(
        ANZAHL, ", ".join(f"{p} median {m * 1000:.0f} ms, p90 {q * 1000:.0f} ms" for p, (m, q) in ergebnis.items())))
