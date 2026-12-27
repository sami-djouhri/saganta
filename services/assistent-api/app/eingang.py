"""Der Sprach-Eingang: ein gesprochener Satz, regelbasiert verteilt.

Kein Modell. Die App schickt den erkannten Text (daheim Parakeet, unterwegs
die Offline-Erkennung im Telefon), hier wird nach festen Wendungen
entschieden:

- Einkaufsliste: „Milch und Eier auf die Liste“, „Einkaufsliste: Brot“,
  „wir brauchen Kaffee“, „Butter ist alle“, „Käse kaufen“.
- Aufgabe: „Aufgabe: Steuer machen“, „erinnere mich an den Müll“,
  „ich muss morgen zur Post“, „nicht vergessen: Blumen gießen“.
- Notiz: „Notiz: …“, „notiere …“, „merk dir …“.

Owner-Wahl 21.12.: Ist das Ziel klar, wird sofort geschrieben (mit
Rückgängig); ist es undeutlich, wird nachgefragt. Undeutlich heißt hier: keine
der Wendungen passt, oder es bleibt nach der Wendung nichts übrig. Dann kommt
eine Karte „Wohin damit?“ mit allen drei Zielen, das wahrscheinlichste zuerst.
Geraten wird nie, auch nicht „sonst Notiz“: ein falsch abgelegter Satz wird
nicht wiedergefunden.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date as _date

from .aktionen import tag_wort

_ENDE = re.compile(r"[\s.!?,;:]+$")
_ANFANG = re.compile(r"^(?:(?:ok(?:ay)?|hey|bitte|also|äh|ähm)[\s,]+)+", re.IGNORECASE)

_LISTE = r"(?:die\s+|meine\s+)?(?:einkaufs)?liste"

#: (art, Muster). Reihenfolge zählt: ausdrückliche Vorsätze zuerst, damit
#: „Aufgabe: Milch auf die Liste setzen“ eine Aufgabe bleibt.
_REGELN: list[tuple[str, re.Pattern[str]]] = [(a, re.compile(m, re.IGNORECASE)) for a, m in [
    ("einkauf", r"^einkauf(?:sliste|en)?\s*[:,]?\s+(?P<x>.+)$"),
    ("aufgabe", r"^(?:neue\s+)?(?:aufgabe|todo|to-do|to do)\s*[:,]?\s+(?P<x>.+)$"),
    ("notiz", r"^(?:neue\s+)?notiz\s*[:,]?\s+(?P<x>.+)$"),
    ("einkauf", rf"^(?:setz|schreib|pack|tu)e?\s+(?P<x>.+?)\s+auf\s+{_LISTE}$"),
    ("einkauf", rf"^(?P<x>.+?)\s+auf\s+{_LISTE}(?:\s+(?:setzen|schreiben|packen|tun))?$"),
    ("einkauf", r"^(?:wir\s+)?brauchen\s+(?:noch\s+)?(?P<x>.+)$"),
    ("einkauf", r"^(?:ich\s+)?(?:muss\s+|soll\s+)?(?P<x>.+?)\s+(?:kaufen|einkaufen|besorgen)$"),
    ("einkauf", r"^(?P<x>.+?)\s+(?:ist|sind)\s+(?:alle|leer|aus|aufgebraucht)$"),
    ("erinnern", r"^erinner(?:e|n)?\s+mich\s+(?:bitte\s+)?(?:daran\s*,?\s*(?:dass\s+ich\s+)?)?(?P<x>.+)$"),
    ("aufgabe", r"^nicht\s+vergessen\s*[:,]?\s+(?P<x>.+)$"),
    ("aufgabe", r"^ich\s+muss\s+(?P<x>.+)$"),
    ("notiz", r"^(?:notier(?:e|en)?|schreib\s+auf|merk(?:e)?(?:\s+dir)?)\s*[:,]?\s+(?P<x>.+)$"),
]]

_TRENNER = re.compile(r"\s*(?:,|\bund\b|\bsowie\b|\bplus\b)\s*", re.IGNORECASE)
_TAGWORT = re.compile(r"\b(bis\s+)?(heute|morgen|übermorgen|uebermorgen)\b", re.IGNORECASE)


@dataclass
class Einordnung:
    art: str | None
    #: Einkauf: Einträge; sonst genau ein Text.
    eintraege: list[str] = field(default_factory=list)
    tag: _date | None = None
    faellig: _date | None = None
    #: Bei ``art is None``: Reihenfolge der Ziele für die Nachfrage.
    vorschlag: list[str] = field(default_factory=list)


def saeubern(text: str) -> str:
    t = re.sub(r"\s+", " ", (text or "")).strip()
    t = _ANFANG.sub("", t)
    return _ENDE.sub("", t).strip()


def einkauf_teilen(x: str) -> list[str]:
    teile = [t.strip() for t in _TRENNER.split(x) if t and t.strip()]
    # „noch“, „bitte“ am Rand gehören nicht zum Eintrag.
    teile = [re.sub(r"^(?:noch|bitte|etwas|ein\s+bisschen)\s+", "", t, flags=re.IGNORECASE) for t in teile]
    return [t[:1].upper() + t[1:] for t in teile if t]


def _tag_aus(x: str, heute: _date) -> tuple[str, _date | None, _date | None]:
    """Ein Tageswort wird Feld und verschwindet aus dem Titel."""
    m = _TAGWORT.search(x)
    if not m:
        return x, None, None
    datum = tag_wort(m.group(2), heute)
    rest = (x[:m.start()] + x[m.end():]).strip()
    rest = re.sub(r"\s{2,}", " ", rest).strip(" ,")
    if not rest:
        return x, None, None
    if m.group(1):
        return rest, None, datum
    return rest, datum, None


def einordnen(text: str, heute: _date) -> Einordnung:
    t = saeubern(text)
    for art, muster in _REGELN:
        m = muster.match(t)
        if not m:
            continue
        x = saeubern(m.group("x"))
        if not x:
            break
        if art == "einkauf":
            teile = einkauf_teilen(x)
            if teile:
                return Einordnung("einkauf", teile)
            break
        if art in ("aufgabe", "erinnern"):
            titel, tag, faellig = _tag_aus(x, heute)
            if art == "erinnern":
                # „erinnere mich morgen an den Müll“: das „an“ gehört zum Verb.
                titel = re.sub(r"^an\s+", "", titel, flags=re.IGNORECASE) or titel
            return Einordnung("aufgabe", [titel[:1].upper() + titel[1:]], tag=tag, faellig=faellig)
        return Einordnung("notiz", [x[:1].upper() + x[1:]])
    # Undeutlich: nachfragen. Kurz und ohne Verb klingt nach Einkauf.
    if not t:
        return Einordnung(None, [], vorschlag=[])
    kurz = len(t.split()) <= 3
    return Einordnung(None, [t], vorschlag=["einkauf", "notiz", "aufgabe"] if kurz
                      else ["notiz", "aufgabe", "einkauf"])
