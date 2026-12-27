"""Das Werkzeug für ProjectDeck (KI-Chat Stufe 4, erstes Werkzeug nach MealPrep).

Gleiche Arbeitsteilung wie dort: das Modell versteht, Regeln rechnen. Es
liefert je Wunsch eine Art, den wörtlichen Ausschnitt, eine Projektkennung
(``p-3``) aus der Liste und bei Logbuch und Aufgabe den Text. Was drückt und
was als Nächstes dran ist, kommt nie vom Modell, sondern aus ``/api/lage``
(dieselbe Rechnung wie die Startseite des ProjectDeck).

Hier wird nichts geschrieben. Eine Karte trägt eine fertige Aktion für
``POST /api/aktion`` dieses Dienstes (``logbuch`` oder ``aufgabe``); erst der
Tipp in der App schreibt, im Namen des Nutzers.
"""
from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from datetime import date as _date
from typing import Any

from ..aktionen import neuer_schluessel
from .mealprep import norm

APP = "projectdeck"
ZIELGRUPPE = "projectdeck-api"

ARTEN = ["frage", "lage", "schritt", "logbuch", "aufgabe"]

SYSTEM = """Du bist der Projekt-Assistent. Du änderst nichts selbst, du machst Vorschläge, die der Nutzer bestätigt.
Antworte als JSON nach dem vorgegebenen Schema: "antwort" ist ein kurzer deutscher Satz, "aktionen" eine Liste, je Wunsch genau eine Aktion.

Jede Aktion hat diese Felder (null, wenn nicht zutreffend):
- art: was getan werden soll.
- ausschnitt: der Teil der Nachricht, der zu DIESEM Wunsch gehört, Wort für Wort kopiert.
- ziel_id: Kennung eines Projekts aus der Liste (p-...), wenn ein Projekt gemeint ist.
- text: bei logbuch der Eintrag, bei aufgabe der Titel der Aufgabe, in den Worten des Nutzers.

Arten:
- lage: Fragen, was ansteht, was drückt, was überfällig ist, über alle Projekte. Zahlen nennst du nie, die rechnet das Programm.
- schritt: Fragen, was bei einem Projekt als Nächstes dran ist oder wie es steht.
- logbuch: der Nutzer berichtet, was er an einem Projekt getan oder entschieden hat.
- aufgabe: der Nutzer will an einem Projekt etwas erledigen lassen oder nicht vergessen.
- frage: alles andere.

Regeln: Kennungen nur aus der Liste. Bezieht sich der Nutzer auf eine frühere Nachricht, schreibe den ganzen Wunsch neu in den ausschnitt.

Beispiele (die Kennungen sind erfunden):
"was steht diese Woche an?" -> lage.
"wie weit ist der Umzug?" (Umzug ist p-2) -> schritt, ziel_id "p-2".
"hab beim Garten heute die Beete umgegraben" (Garten ist p-5) -> logbuch, ziel_id "p-5", text "Beete umgegraben".
"beim Garten muss ich noch Erde bestellen" (Garten ist p-5) -> aufgabe, ziel_id "p-5", text "Erde bestellen"."""

_N = {"type": ["string", "null"]}
_FELDER = ["art", "ausschnitt", "ziel_id", "text"]
SCHEMA = {
    "type": "object",
    "properties": {
        "antwort": {"type": "string"},
        "aktionen": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "art": {"type": "string", "enum": ARTEN},
                    "ausschnitt": {"type": "string"},
                    "ziel_id": _N,
                    "text": _N,
                },
                "required": _FELDER,
                "additionalProperties": False,
            },
        },
    },
    "required": ["antwort", "aktionen"],
    "additionalProperties": False,
}

Holen = Callable[..., Awaitable[Any]]

_REGEL_LAGE = re.compile(
    r"\b(was\s+(steht|liegt|drueckt|brennt)|ueberfaellig|wichtigst\w*|anstehend\w*|diese\s+woche|"
    r"was\s+ist\s+(heute\s+)?dran|lage)\b")


class Verworfen(Exception):
    pass


class AbrufFehler(Exception):
    """ProjectDeck antwortet nicht oder mit einem Fehler."""


def kontext_bauen(lage: dict) -> tuple[str, dict[str, dict]]:
    """Projektliste mit Kurzkennungen; Wurzeln zuerst, in der Reihenfolge der Lage."""
    projekte = lage.get("projekte") or {}
    wurzeln = [k.get("slug") for k in lage.get("karten") or []]
    reihe = [s for s in wurzeln if s in projekte] + sorted(
        (s for s in projekte if s not in wurzeln), key=lambda s: str(projekte[s].get("name", "")).lower())
    zuordnung: dict[str, dict] = {}
    zeilen = [f"Heute: {lage.get('heute')}", "Projekte:"]
    for i, slug in enumerate(reihe, 1):
        p = projekte[slug]
        kurz = f"p-{i}"
        zuordnung[kurz] = {"slug": slug, "id": p.get("id"), "name": p.get("name") or slug}
        zeilen.append(f"{kurz} {p.get('name') or slug}")
    return "\n".join(zeilen), zuordnung


def _datum(d: str | None, heute: _date) -> str:
    if not d:
        return ""
    try:
        t = _date.fromisoformat(d[:10])
    except ValueError:
        return d
    tage = (t - heute).days
    if tage == 0:
        return "heute"
    if tage == 1:
        return "morgen"
    if tage < 0:
        return f"seit {-tage} Tagen überfällig" if tage < -1 else "seit gestern überfällig"
    return f"{t:%d.%m.}"


def lage_text(lage: dict, heute: _date, hoechstens: int = 5) -> str:
    """Was drückt, in der Reihenfolge der ProjectDeck-Startseite."""
    karten = lage.get("karten") or []
    if not karten:
        return "Es gibt keine laufenden Projekte."
    zeilen = []
    for k in karten[:hoechstens]:
        teile = []
        if k.get("ueberfaellig"):
            teile.append(f"{k['ueberfaellig']} überfällig")
        if k.get("hoch"):
            teile.append(f"{k['hoch']} hoch")
        teile.append(f"{k.get('offen', 0)} offen")
        zeile = f"• {k.get('name')}: " + ", ".join(teile)
        if k.get("schritt"):
            zeile += f". Nächster Schritt: {k['schritt']}"
        n = k.get("naechstes")
        if n and n.get("datum"):
            zeile += f". Als Nächstes: {n.get('titel') or n.get('art')} ({_datum(n['datum'], heute)})"
        zeilen.append(zeile)
    rest = len(karten) - hoechstens
    if rest > 0:
        zeilen.append(f"und {rest} weitere Projekte.")
    hinweis = []
    if lage.get("aufgaben_fehlen"):
        hinweis.append("Die Aufgaben waren nicht erreichbar, die Zahlen sind unvollständig.")
    if lage.get("termine_fehlen"):
        hinweis.append("Die Termine waren nicht erreichbar.")
    return "\n".join(zeilen + hinweis)


def _wichtigste(aufgaben: list[dict]) -> dict | None:
    rang = {"hoch": 0, "mittel": 1, "niedrig": 2}
    offen = [a for a in aufgaben if not a.get("erledigt")]
    if not offen:
        return None
    return min(offen, key=lambda a: (rang.get(str(a.get("prioritaet")), 1),
                                     str(a.get("faellig") or "9999"), str(a.get("titel") or "")))


def gegenpruefen(aktion: dict, nachricht: str, frueher: list[str]) -> dict:
    """Hält das Modell an den Wortlaut (Lehre aus dem MealPrep, 15.11.).

    Ein Text, von dem kein Wort in der Nachricht oder im Verlauf steht, ist
    abgeschrieben (etwa aus dem Beispiel im Systemtext) und fällt auf den
    Ausschnitt zurück. Ein Ausschnitt, der nicht wörtlich dasteht, auf die
    Nachricht.
    """
    aktion = dict(aktion)
    text = norm(nachricht)
    ausschnitt = norm(str(aktion.get("ausschnitt") or ""))
    if not ausschnitt or ausschnitt not in text:
        aktion["ausschnitt"] = nachricht
    bezug = set(norm(" ".join([nachricht, *frueher])).split())
    t = norm(str(aktion.get("text") or ""))
    woerter = [w for w in t.split() if len(w) >= 3]
    if t and woerter and sum(w in bezug for w in woerter) < max(1, len(woerter) // 2):
        aktion["text"] = None
    return aktion


def projekt_finden(aktion: dict, zuordnung: dict[str, dict], nachricht: str) -> dict | None:
    """Kennung des Modells, sonst ein Projektname, der in der Nachricht steht."""
    kennung = str(aktion.get("ziel_id") or "").strip()
    if kennung in zuordnung:
        p = zuordnung[kennung]
        # Nur wenn der Name auch irgendwo anklingt: sonst hat das Modell geraten.
        n = norm(nachricht)
        if any(w in n for w in norm(p["name"]).split() if len(w) >= 3) or norm(p["slug"]) in n:
            return p
    # Rückfall: der Projektname steht in der Nachricht. Gezählt wird, welcher
    # Anteil seiner Wörter vorkommt; ein Gleichstand ist undeutlich, nicht geraten.
    woerter = set(norm(nachricht).split())
    wertung = []
    for p in zuordnung.values():
        teile = [w for w in norm(p["name"]).split() if len(w) >= 3] or norm(p["name"]).split()
        if teile:
            wertung.append((sum(w in woerter for w in teile) / len(teile), p))
    wertung.sort(key=lambda x: -x[0])
    if not wertung or wertung[0][0] < 0.5:
        return None
    if len(wertung) > 1 and wertung[1][0] == wertung[0][0]:
        return None
    return wertung[0][1]


def _karte(art: str, text: str, aktion: dict, hinweis: str | None = None) -> dict:
    return {"art": art, "text": text,
            "optionen": [{"text": "Übernehmen", "daten": {"aktion": {**aktion, "schluessel": neuer_schluessel()}}}],
            "hinweis": hinweis}


async def beantworten(holen: Holen, heute: _date, nachricht: str, frage,
                      frueher: list[str] | None = None) -> dict:
    lage = await holen("/api/lage") or {}
    try:
        heute = _date.fromisoformat(str(lage.get("heute"))[:10])
    except ValueError:
        pass
    kontext, zuordnung = kontext_bauen(lage)
    obj = await frage(kontext)
    aktionen = [gegenpruefen(a, nachricht, frueher or [])
                for a in obj.get("aktionen") or [] if isinstance(a, dict)]
    if _REGEL_LAGE.search(norm(nachricht)) and not any(
            a.get("art") in ("logbuch", "aufgabe", "schritt") for a in aktionen):
        aktionen = [{"art": "lage", "ausschnitt": nachricht}]

    karten: list[dict] = []
    verworfen: list[dict] = []
    fakten: list[str] = []
    for a in aktionen:
        art = a.get("art")
        try:
            if art == "lage":
                if not any(f.startswith("•") or "keine laufenden" in f for f in fakten):
                    fakten.append(lage_text(lage, heute))
                continue
            if art not in ("schritt", "logbuch", "aufgabe"):
                continue
            p = projekt_finden(a, zuordnung, nachricht)
            if p is None:
                raise Verworfen("kein Projekt aus der Liste erkannt; nenne es beim Namen")
            if art == "schritt":
                fakten.append(await schritt_text(holen, lage, p, heute))
                continue
            inhalt = str(a.get("text") or "").strip() or str(a.get("ausschnitt") or "").strip()
            if not inhalt:
                raise Verworfen(f"{art} ohne Text")
            if art == "logbuch":
                karte = _karte(art, f"Logbuch {p['name']}: {inhalt}",
                               {"aktion": "logbuch", "eintraege": [inhalt], "projekt_id": p["id"]})
            else:
                karte = _karte(art, f"Aufgabe in {p['name']}: {inhalt}",
                               {"aktion": "aufgabe", "eintraege": [inhalt[:1].upper() + inhalt[1:]],
                                "projekt": p["slug"]})
        except Verworfen as v:
            verworfen.append({"art": art, "grund": str(v)})
            continue
        except AbrufFehler as e:
            verworfen.append({"art": art, "grund": f"ProjectDeck: {e}"[:200]})
            continue
        karte["id"] = f"k{len(karten) + 1}"
        karten.append(karte)

    antwort = str(obj.get("antwort") or "").strip() or (
        "Hier sind meine Vorschläge." if karten else "Dazu habe ich nichts gefunden.")
    if fakten:
        # Der Satz des Modells entfällt, er könnte Zahlen erfinden.
        antwort = "\n\n".join(fakten) + ("\n\nVorschläge unten." if karten else "")
    return {"antwort": antwort, "karten": karten, "verworfen": verworfen}


async def schritt_text(holen: Holen, lage: dict, p: dict, heute: _date) -> str:
    karte = next((k for k in lage.get("karten") or [] if k.get("slug") == p["slug"]), None)
    if karte is not None:
        zeile = f"{p['name']}: {karte.get('offen', 0)} offen"
        if karte.get("ueberfaellig"):
            zeile += f", {karte['ueberfaellig']} überfällig"
        zeile += "."
        if karte.get("schritt"):
            zeile += f" Nächster Schritt: {karte['schritt']}."
        n = karte.get("naechstes")
        if n and n.get("datum"):
            zeile += f" Als Nächstes: {n.get('titel') or n.get('art')} ({_datum(n['datum'], heute)})."
        return zeile
    projekt = await holen(f"/api/projects/{p['id']}") or {}
    if projekt.get("next_action"):
        return f"{p['name']}: Nächster Schritt: {projekt['next_action']}."
    a = _wichtigste(await holen(f"/api/projects/{p['id']}/aufgaben") or [])
    if a is None:
        return f"{p['name']}: keine offene Aufgabe."
    frist = f" (fällig {_datum(str(a['faellig']), heute)})" if a.get("faellig") else ""
    return f"{p['name']}: als Nächstes {a.get('titel')}{frist}."
