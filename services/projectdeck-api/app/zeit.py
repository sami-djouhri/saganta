"""Zeit und Aufwand je Projekt (2026-11-30).

Es gibt keine eigene Zeiterfassung. Gezaehlt wird, was ohnehin schon da ist:

* **Termine** im Kalender mit diesem Projekt (``Event.projekt``), ganztaegige
  nicht, sie sagen nichts ueber Arbeitszeit;
* **erledigte Aufgaben** mit ihrer Dauer (``dauer_min``, sonst ``ende - start``),
  gezaehlt in der Woche, in der sie erledigt wurden.

Fuer die laufende Woche zaehlt ausserdem, was **verplant** ist: alle Termine
der Woche, auch die noch kommenden, plus offene Aufgaben, die in dieser Woche
eingeplant sind. Das ist die Zahl, die gegen das Wochenbudget steht.

Eine erledigte Aufgabe ohne Dauer zaehlt null Minuten und wird als
``ohne_dauer`` mitgeteilt, statt still eine Schaetzung einzusetzen.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

#: Ein einzelner Termin zaehlt hoechstens so lange (ein vergessener Endzeitpunkt
#: macht sonst aus einer Besprechung eine Woche).
TERMIN_HOECHSTENS_MIN = 12 * 60


def wochenanfang(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _zeit(wert) -> datetime | None:
    """ISO-Zeit ohne Zeitzone lesen; Termine und Aufgaben stehen in Ortszeit."""
    if not wert:
        return None
    s = str(wert)
    if len(s) < 16:
        return None
    try:
        return datetime.fromisoformat(s[:19])
    except ValueError:
        return None


def _tag(wert) -> date | None:
    if not wert:
        return None
    try:
        return date.fromisoformat(str(wert)[:10])
    except ValueError:
        return None


def termin_minuten(t: dict) -> int:
    if t.get("all_day"):
        return 0
    start = _zeit(t.get("start") or t.get("start_at"))
    ende = _zeit(t.get("end") or t.get("end_at"))
    if start is None or ende is None or ende <= start:
        return 0
    return min(int((ende - start).total_seconds() // 60), TERMIN_HOECHSTENS_MIN)


def aufgabe_minuten(a: dict) -> int | None:
    """Dauer einer Aufgabe; ``None``, wenn sie keine hat."""
    if a.get("dauer_min"):
        return int(a["dauer_min"])
    start, ende = _zeit(a.get("start")), _zeit(a.get("ende"))
    if start and ende and ende > start:
        return int((ende - start).total_seconds() // 60)
    return None


def termin_tag(t: dict) -> date | None:
    return _tag(t.get("start") or t.get("start_at"))


def auswerten(
    heute: date,
    wochen: int,
    budget_min: int,
    termine: list[dict],
    erledigte: list[dict],
    offene: list[dict],
    jetzt: datetime | None = None,
) -> dict:
    """Minuten je Woche (aelteste zuerst, laufende Woche zuletzt) und die laufende Woche im Detail."""
    jetzt = jetzt or datetime.combine(heute, datetime.max.time())
    diese = wochenanfang(heute)
    anfaenge = [diese - timedelta(weeks=i) for i in range(wochen - 1, -1, -1)]
    je = {w: {"termine_min": 0, "aufgaben_min": 0} for w in anfaenge}
    letzte: date | None = None
    ohne_dauer = 0

    verplant = 0
    for t in termine:
        tag = termin_tag(t)
        if tag is None:
            continue
        w = wochenanfang(tag)
        minuten = termin_minuten(t)
        if w == diese:
            verplant += minuten
        start = _zeit(t.get("start") or t.get("start_at"))
        # Geleistet ist ein Termin erst, wenn er angefangen hat.
        if minuten and start is not None and start <= jetzt and w in je:
            je[w]["termine_min"] += minuten
            letzte = max(letzte or tag, tag)

    for a in erledigte:
        tag = _tag(a.get("erledigt_am"))
        if tag is None:
            continue
        letzte = max(letzte or tag, tag)
        w = wochenanfang(tag)
        if w not in je:
            continue
        minuten = aufgabe_minuten(a)
        if minuten is None:
            ohne_dauer += 1
        else:
            je[w]["aufgaben_min"] += minuten

    for a in offene:
        tag = _tag(a.get("start") or a.get("tag"))
        if tag is not None and wochenanfang(tag) == diese:
            verplant += aufgabe_minuten(a) or 0

    liste = [{"von": w.isoformat(), "woche": f"{w.isocalendar()[0]}-W{w.isocalendar()[1]:02d}",
              **je[w], "summe_min": je[w]["termine_min"] + je[w]["aufgaben_min"]} for w in anfaenge]
    vergangene = liste[:-1]
    schnitt = round(sum(w["summe_min"] for w in vergangene) / len(vergangene)) if vergangene else 0
    return {
        "budget_min": budget_min,
        "wochen": liste,
        "diese_woche": {
            "geleistet_min": liste[-1]["summe_min"],
            "verplant_min": verplant,
            "frei_min": max(budget_min - verplant, 0) if budget_min else None,
        },
        "schnitt_min": schnitt,
        "ohne_dauer": ohne_dauer,
        "letzte_arbeit": letzte.isoformat() if letzte else None,
    }
