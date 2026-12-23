"""Der eine Schreibweg des Assistenten: ``POST /api/aktion``.

Sprach-Eingang und Chat-Karten schreiben beide hierueber. Eine Aktion ist ein
kleines, geprueftes Rezept (``einkauf``, ``aufgabe``, ``notiz``, ``logbuch``);
der Dienst stempelt dafuer ein 60-s-Token mit dem ``sub`` des Aufrufers und
ruft die Ziel-App auf. Damit schreibt der Assistent nie mehr, als die App des
Nutzers selbst schreiben duerfte.

Jede Aktion traegt einen ``schluessel``. Kommt derselbe ein zweites Mal
(Antwort abgerissen, die App schickt nochmal), legt keine App doppelt an:
Einkaufsliste ueber die Op-Kennung, Aufgaben und Notizen ueber
``anlege_schluessel``. Das Logbuch kennt keinen Schluessel; ein Doppel dort
ist ein sichtbarer, loeschbarer Eintrag und kein Datenverlust.

Zurueckgenommen wird nur, was diese Aktion angelegt hat (die Kennung kommt
aus ihrer Antwort): Einkauf per Op ``loeschen``, Aufgabe und Notiz in den
Papierkorb der App, Logbuch-Eintrag geloescht.
"""
from __future__ import annotations

import hashlib
import re
import uuid
from collections.abc import Awaitable, Callable
from datetime import date as _date
from datetime import timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

#: ``rufen(ziel, methode, pfad, rumpf)`` an eine App im Namen des Aufrufers.
Rufen = Callable[[str, str, str, Any], Awaitable[Any]]

ZIELE = ("einkaufsliste", "aufgaben", "notizen", "projectdeck")
NAMEN = {"einkauf": "Einkaufsliste", "aufgabe": "Aufgaben", "notiz": "Notizen", "logbuch": "Logbuch"}


class AbrufFehler(Exception):
    """Die Ziel-App antwortet nicht oder mit einem Fehler."""


class Aktion(BaseModel):
    aktion: Literal["einkauf", "aufgabe", "notiz", "logbuch"]
    #: Einkauf: je Eintrag ein Text wie "2 l Milch". Sonst genau einer.
    eintraege: list[str] = Field(..., min_length=1, max_length=20)
    #: Projekt-Slug (Aufgabe) bzw. Projekt-Kennung als Text (Logbuch).
    projekt: str | None = Field(default=None, max_length=120)
    projekt_id: int | None = None
    #: Nur Aufgabe: Tag, an dem sie dran ist, bzw. Frist.
    tag: _date | None = None
    faellig: _date | None = None
    schluessel: str = Field(..., min_length=8, max_length=48, pattern=r"^[A-Za-z0-9_-]+$")

    @model_validator(mode="after")
    def _pruefen(self) -> "Aktion":
        self.eintraege = [e.strip() for e in self.eintraege if e and e.strip()]
        if not self.eintraege:
            raise ValueError("leerer Eintrag")
        if any(len(e) > 2000 for e in self.eintraege):
            raise ValueError("Eintrag zu lang")
        if self.aktion != "einkauf" and len(self.eintraege) != 1:
            raise ValueError(f"{self.aktion} nimmt genau einen Eintrag")
        if self.aktion == "einkauf" and any(len(e) > 200 for e in self.eintraege):
            raise ValueError("Einkaufseintrag zu lang")
        if self.aktion == "logbuch" and self.projekt_id is None:
            raise ValueError("logbuch braucht projekt_id")
        return self


class Rueckgaengig(BaseModel):
    aktion: Literal["einkauf", "aufgabe", "notiz", "logbuch"]
    ids: list[str] = Field(..., min_length=1, max_length=20)
    projekt_id: int | None = None


def neuer_schluessel() -> str:
    return uuid.uuid4().hex


def _abgeleitet(schluessel: str, i: int, laenge: int = 32) -> str:
    """Stabile Kennung je Eintrag: derselbe Schluessel ergibt dieselbe Kennung."""
    return hashlib.sha256(f"{schluessel}:{i}".encode()).hexdigest()[:laenge]


def _uuid_aus(schluessel: str, i: int) -> str:
    return str(uuid.UUID(_abgeleitet(schluessel, i)))


def notiz_titel(text: str) -> str:
    """Erster Satz bzw. erste Zeile, hoechstens 80 Zeichen."""
    erste = re.split(r"(?<=[.!?])\s|\n", text.strip(), maxsplit=1)[0].strip()
    erste = erste.rstrip(".!?").strip()
    if len(erste) > 80:
        erste = erste[:79].rsplit(" ", 1)[0] + "…"
    return erste or "Sprachnotiz"


async def ausfuehren(a: Aktion, rufen: Rufen) -> dict:
    """Schreibt die Aktion. Antwort: ``{aktion, ids, satz, rueckgaengig}``."""
    if a.aktion == "einkauf":
        ids = [_uuid_aus(a.schluessel, i) for i in range(len(a.eintraege))]
        ops = [{"op": f"as-{_abgeleitet(a.schluessel, i, 40)}", "art": "anlegen", "id": k, "eingabe": t}
               for i, (k, t) in enumerate(zip(ids, a.eintraege, strict=True))]
        antwort = await rufen("einkaufsliste", "POST", "/api/abgleich", {"ops": ops})
        abgelehnt = {str(x.get("op")): x.get("grund") for x in (antwort or {}).get("abgelehnt") or []}
        ok = [(k, t) for op, k, t in zip(ops, ids, a.eintraege, strict=True) if op["op"] not in abgelehnt]
        if not ok:
            raise AbrufFehler("Einkaufsliste lehnte ab: " + "; ".join(str(g) for g in abgelehnt.values())[:200])
        namen = [t for _, t in ok]
        satz = (_aufzaehlung(namen) + (" steht" if len(namen) == 1 else " stehen") + " auf der Einkaufsliste.")
        if abgelehnt:
            satz += f" {len(abgelehnt)} abgelehnt."
        return _ergebnis(a, [k for k, _ in ok], satz)

    text = a.eintraege[0]
    if a.aktion == "aufgabe":
        rumpf: dict[str, Any] = {"titel": text[:500], "anlege_schluessel": a.schluessel}
        if a.projekt:
            rumpf["projekt"] = a.projekt
        if a.tag:
            rumpf["tag"] = a.tag.isoformat()
        if a.faellig:
            rumpf["faellig"] = a.faellig.isoformat()
        neu = await rufen("aufgaben", "POST", "/api/aufgaben", rumpf)
        return _ergebnis(a, [str(neu["id"])], f"Aufgabe angelegt: {text[:80]}")

    if a.aktion == "notiz":
        rumpf = {"titel": notiz_titel(text), "inhalt": text, "herkunft": "sprache",
                 "anlege_schluessel": a.schluessel}
        neu = await rufen("notizen", "POST", "/api/notizen", rumpf)
        return _ergebnis(a, [str(neu["id"])], f"Notiz angelegt: {rumpf['titel']}")

    # logbuch
    neu = await rufen("projectdeck", "POST", f"/api/projects/{a.projekt_id}/logbuch", {"text": text[:4000]})
    kennung = str(neu["id"]).lstrip("l")
    return _ergebnis(a, [kennung], "Im Logbuch vermerkt.")


async def zuruecknehmen(r: Rueckgaengig, rufen: Rufen) -> dict:
    if r.aktion == "einkauf":
        ops = [{"op": f"ar-{_abgeleitet(k, 0, 40)}", "art": "loeschen", "id": k} for k in r.ids]
        await rufen("einkaufsliste", "POST", "/api/abgleich", {"ops": ops})
    elif r.aktion == "aufgabe":
        for k in r.ids:
            await rufen("aufgaben", "DELETE", f"/api/aufgaben/{_pfadteil(k)}", None)
    elif r.aktion == "notiz":
        for k in r.ids:
            await rufen("notizen", "DELETE", f"/api/notizen/{_pfadteil(k)}", None)
    else:
        if r.projekt_id is None:
            raise ValueError("logbuch braucht projekt_id")
        for k in r.ids:
            await rufen("projectdeck", "DELETE", f"/api/projects/{r.projekt_id}/logbuch/{_pfadteil(k)}", None)
    return {"satz": "Zurückgenommen."}


def _pfadteil(k: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", k):
        raise ValueError("ungueltige Kennung")
    return k


def _ergebnis(a: Aktion, ids: list[str], satz: str) -> dict:
    zurueck: dict[str, Any] = {"aktion": a.aktion, "ids": ids}
    if a.aktion == "logbuch":
        zurueck["projekt_id"] = a.projekt_id
    return {"aktion": a.aktion, "ids": ids, "satz": satz, "rueckgaengig": zurueck}


def _aufzaehlung(namen: list[str]) -> str:
    if len(namen) == 1:
        return namen[0]
    return ", ".join(namen[:-1]) + " und " + namen[-1]


def tag_wort(wort: str, heute: _date) -> _date | None:
    w = wort.lower().replace("ü", "ue")
    return {"heute": heute, "morgen": heute + timedelta(days=1),
            "uebermorgen": heute + timedelta(days=2)}.get(w)
