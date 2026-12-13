"""Energie einer Aufgabe vorbelegen statt eintippen (seit 2026-12-12).

Der Owner setzt die Energie nie von Hand, ein leeres Feld hilft dem Planer aber
nicht. Deshalb gibt es eine Vorbelegung aus Titel, Notiz und Dauer, nach
derselben Idee wie `kalender/backend/anstrengung.py` bei den Gewohnheiten:

* **hoch** ab 90 Minuten oder bei einem Stichwort fuer koerperliche oder lange
  Kopfarbeit (putzen, Sport, Umzug, Garten, Steuer, ...)
* sonst **niedrig** bis 15 Minuten oder bei einem Stichwort fuer kurze
  Handgriffe (anrufen, Mail, bestellen, zahlen, ...)
* sonst **mittel**

Ein eigener Wert (`Aufgabe.energie`) gewinnt immer; die Vorbelegung steht
nur daneben (`energie_vorbelegt`) und wird nie gespeichert. So bleibt sichtbar,
was der Owner selbst gesagt hat, und eine bessere Regel wirkt sofort auf alle
Aufgaben ohne eigenen Wert.

Die Stichworte werden am Wortanfang gesucht („putz“ trifft „Bad putzen“ und
„Putzplan“, aber nicht „Kaputz“). Umlaute stehen in beiden Schreibweisen drin.
"""
from __future__ import annotations

import re

HOCH_AB_MIN = 90
NIEDRIG_BIS_MIN = 15

HOCH = (
    "putz", "sport", "training", "joggen", "umzug", "umzieh", "garten", "rasen",
    "aufräum", "aufraeum", "entrümpel", "entruempel", "renovier", "streich",
    "tapezier", "keller", "dachboden", "schlepp", "möbel", "moebel",
    "steuer", "bewerbung", "fenster putz", "wäsche", "waesche", "bügel",
    "buegel", "großeinkauf", "grosseinkauf", "hecke", "holz",
)
NIEDRIG = (
    "anruf", "anrufen", "bezahl", "telefonier", "mail", "e-mail", "email", "bestell",
    "zahl", "überweis", "ueberweis", "kündig", "kuendig", "antwort", "nachfrag",
    "erinner", "termin ausmach", "termin vereinbar", "abmeld", "anmeld",
    "nachricht", "rückmeld", "rueckmeld", "unterschreib", "ausdruck", "druck",
)

_HOCH = re.compile(r"(?<![a-zäöüß])(" + "|".join(map(re.escape, HOCH)) + ")")
_NIEDRIG = re.compile(r"(?<![a-zäöüß])(" + "|".join(map(re.escape, NIEDRIG)) + ")")


def vorbelegt(titel: str | None, notiz: str | None = None, dauer_min: int | None = None) -> str:
    """niedrig | mittel | hoch, immer eine der drei Stufen."""
    text = f"{titel or ''} {notiz or ''}".lower()
    if (dauer_min or 0) >= HOCH_AB_MIN or _HOCH.search(text):
        return "hoch"
    if (dauer_min is not None and dauer_min <= NIEDRIG_BIS_MIN) or _NIEDRIG.search(text):
        return "niedrig"
    return "mittel"


def wirksam(aufgabe) -> str:
    """Eigener Wert, sonst die Vorbelegung. Das nimmt der Planer."""
    return aufgabe.energie or vorbelegt(aufgabe.titel, aufgabe.notiz, aufgabe.dauer_min)
