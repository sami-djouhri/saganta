"""Die Lage ueber alle Projekte (2026-12-05).

Auftrag 05.12.: das ProjectDeck soll alles buendeln und die Haupt-App
sein, nicht eine zweite Aufgabenliste. Die Startseite zeigt deshalb je oberstem
Projekt eine Karte (Summe ueber alle Unterprojekte) und darunter die Zeitleiste
ueber alle Projekte: Termine, Fristen, Meilensteine, eingeplante Arbeit.

Die Zeitleiste kommt aus ``routes_akte.zeitleiste_aus``, derselben Funktion
wie in der Akte; ein Eintrag sieht an beiden Stellen gleich aus.
Faellt ein Nachbar aus, sagt die Antwort es (``aufgaben_fehlen``,
``termine_fehlen``), statt eine Null zu zeigen, die wie gemessen aussieht.
"""
from __future__ import annotations

from datetime import date, timedelta

import httpx
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import aufgaben_dienst, gliederung, nachbarn
from .auth import CurrentUser, Me
from .db import get_db
from .enums import LIVE_STATUSES
from .models import Project, ProjectLogEintrag
from .routes_akte import zeitleiste_aus
from .util import today

router = APIRouter()

#: Ueberfaellige Fristen reichen so weit zurueck in die Zeitleiste.
UEBERFAELLIG_TAGE = 60
_FRISTARTEN = {"frist", "meilenstein", "projektfrist"}


def schritt_im_teilbaum(p: Project, offen: list[dict], teil_slugs: set[str]) -> tuple[str | None, str | None]:
    """Naechster Schritt einer Karte: Freitext, sonst die wichtigste Aufgabe darunter.

    Gibt ``(text, slug)`` zurueck; ``slug`` nennt das Projekt, aus dem die
    Aufgabe stammt, damit die Karte das Unterprojekt dazuschreiben kann. Die
    Rangfolge ist die von ``naechste_aus``, ueber den ganzen Teilbaum.
    """
    if p.next_action:
        return p.next_action, p.slug
    im_teil = [{**a, "projekt": "_", "_zuhause": a["projekt"]} for a in offen if a.get("projekt") in teil_slugs]
    beste = aufgaben_dienst.naechste_aufgabe_aus(im_teil, {"_": p.naechste_aufgabe_id}).get("_")
    if not beste:
        return None, None
    return aufgaben_dienst.schritt_text(beste), beste["_zuhause"]


def zuletzt_bewegt(log_tage: list[date | None], zuletzt_erledigt: str | None) -> date | None:
    """Juengster Tag mit Bewegung: Logbuch (Eintraege, Vermerke) oder erledigte Aufgabe.

    Bis 2026-12-25 zaehlte nur das Logbuch; ein Projekt, in dem diese Woche
    sieben Aufgaben erledigt wurden, stand dann mit „vor 20 Tagen“ da.
    """
    tage = [t for t in log_tage if t]
    if zuletzt_erledigt:
        try:
            tage.append(date.fromisoformat(str(zuletzt_erledigt)[:10]))
        except ValueError:
            pass
    return max(tage, default=None)


@router.get("/lage")
def lage(tage: int = Query(42, ge=1, le=180), me: Me = CurrentUser,
         db: Session = Depends(get_db)) -> dict:
    heute = today()
    alle = [q for q in db.query(Project).filter(Project.owner == me.sub) if q.status in LIVE_STATUSES]
    nach_id = {q.id: q for q in alle}
    eltern, kinder = gliederung.eltern_und_kinder(db, me.sub)
    # Oben steht, wer kein lebendes Oberprojekt hat (ein archiviertes Dach zaehlt nicht).
    wurzeln = [q for q in alle if not any(e in nach_id for e in eltern.get(q.id, []))]
    teil_ids = {w.id: [w.id] + [i for i in gliederung.nachfahren(kinder, w.id) if i in nach_id]
                for w in wurzeln}
    teil_slugs = {wid: {nach_id[i].slug for i in ids} for wid, ids in teil_ids.items()}
    slugs = [q.slug for q in alle]

    try:
        offen = (aufgaben_dienst.aufruf(me, "GET", "/api/aufgaben",
                                        params={"projekt": ",".join(slugs)}) or []) if slugs else []
        aufgaben_fehlen = False
    except (aufgaben_dienst.AufgabenNichtErreichbar, httpx.HTTPStatusError):
        offen, aufgaben_fehlen = [], True
    zaehlung = aufgaben_dienst.zaehlung_gruppen(
        me, {nach_id[wid].slug: sorted(s) for wid, s in teil_slugs.items()})
    termine = nachbarn.termine(me, slugs, str(heute), str(heute + timedelta(days=tage)))

    bis = str(heute + timedelta(days=tage))
    ab_ueberfaellig = str(heute - timedelta(days=UEBERFAELLIG_TAGE))
    zeitleiste = [
        z for z in zeitleiste_aus(db, alle, offen, termine, "")
        if z["datum"] <= bis and (z["datum"] >= str(heute)
                                  or (z["art"] in _FRISTARTEN and z["datum"] >= ab_ueberfaellig))
    ]

    letzte = dict(db.query(ProjectLogEintrag.project_id, func.max(ProjectLogEintrag.datum))
                  .filter(ProjectLogEintrag.project_id.in_(list(nach_id)))
                  .group_by(ProjectLogEintrag.project_id).all())
    je_budget = nachbarn.budgets(me)

    karten = []
    for w in wurzeln:
        ts = teil_slugs[w.id]
        z = {k: (zaehlung or {}).get(w.slug, {}).get(k, 0)
             for k in ("offen", "hoch", "ueberfaellig", "erledigt_7")}
        schritt, schritt_slug = schritt_im_teilbaum(w, offen, ts)
        naechstes = next((e for e in zeitleiste if e["projekt"] in ts and e["datum"] >= str(heute)), None)
        bewegt = zuletzt_bewegt([letzte.get(i) for i in teil_ids[w.id]],
                                (zaehlung or {}).get(w.slug, {}).get("zuletzt_erledigt"))
        budget = None
        if je_budget is not None:
            je = [je_budget[s] for s in ts if s in je_budget]
            if je:
                mit = [e["budget_cent"] for e in je if e.get("budget_cent") is not None]
                ausgaben = sum(e.get("ausgaben_cent") or 0 for e in je)
                budget = {"budget_cent": sum(mit) if mit else None, "ausgaben_cent": ausgaben,
                          "rest_cent": (sum(mit) - ausgaben) if mit else None}
        karten.append({
            "id": w.id, "slug": w.slug, "name": w.name, "status": w.status,
            "unterprojekte": len(teil_ids[w.id]) - 1,
            **z,
            "schritt": schritt,
            "schritt_projekt": schritt_slug if schritt_slug != w.slug else None,
            "naechstes": naechstes,
            "zuletzt_bewegt": bewegt.isoformat() if bewegt else None,
            "budget": budget,
        })
    # Zuerst, was drueckt (ueberfaellig, dann hoch), dann was bald ansteht, dann der Name.
    karten.sort(key=lambda k: (-k["ueberfaellig"], -k["hoch"],
                               (k["naechstes"] or {}).get("datum") or "9999-12-31", k["name"].lower()))
    return {
        "heute": str(heute),
        "tage": tage,
        "karten": karten,
        "zeitleiste": zeitleiste,
        "projekte": {q.slug: {"id": q.id, "name": q.name} for q in alle},
        "aufgaben_fehlen": aufgaben_fehlen or zaehlung is None,
        "termine_fehlen": termine is None,
    }
