"""Der Aufgaben-Dienst im Speicher, fuer die Tests dieses Dienstes.

Seine eigenen Regeln prueft `services/aufgaben-api/tests`; hier steht nur so
viel, wie die Routen des ProjectDecks brauchen.
"""

import uuid
from datetime import datetime, timezone

import httpx

from app import aufgaben_dienst


def _fehler(code: int, detail: str):
    anfrage = httpx.Request("GET", "http://aufgaben-api")
    antwort = httpx.Response(code, json={"detail": detail}, request=anfrage)
    return httpx.HTTPStatusError(detail, request=anfrage, response=antwort)


class Nachbau:
    """Der Aufgaben-Dienst im Speicher, gerade genug fuer diese Routen."""

    def __init__(self):
        self.aufgaben: dict[str, dict] = {}
        self.aufrufe: list[tuple[str, str, dict]] = []
        self.aus = False

    def __call__(self, me, methode, pfad, **kw):
        self.aufrufe.append((methode, pfad, kw))
        if self.aus:
            raise aufgaben_dienst.AufgabenNichtErreichbar("aus")
        teile = pfad.strip("/").split("/")[1:]  # ohne "api"
        if teile == ["aufgaben"] and methode == "GET":
            p = kw.get("params") or {}
            if "herkunft" in p:
                return [a for a in self.aufgaben.values() if a.get("herkunft") == p["herkunft"]]
            erledigte = bool(p.get("erledigte"))
            slugs = set(p["projekt"].split(",")) if "projekt" in p else None
            return [a for a in self.aufgaben.values()
                    if a["erledigt"] == erledigte and (
                        slugs is None or a["projekt"] in slugs
                        or slugs.intersection(a.get("weitere_projekte") or []))]
        if teile == ["aufgaben"] and methode == "POST":
            a = {"id": str(uuid.uuid4()), "erledigt": False, "wartet": False, "dauer_min": None,
                 "faellig": None, "projekt": None, **kw["json"]}
            self.aufgaben[a["id"]] = a
            return a
        if teile[:2] == ["projekte", "zaehlung"]:
            # Wie der Dienst: eine Aufgabe zaehlt bei Zuhause und weitere_projekte,
            # in einer Gruppe hoechstens einmal.
            gruppen = kw["json"] if teile[2:] == ["gruppen"] else None
            je: dict[str, dict[str, int]] = {}
            for a in self.aufgaben.values():
                slugs = ({a["projekt"]} if a["projekt"] else set()) | set(a.get("weitere_projekte") or [])
                ziele = slugs if gruppen is None else {n for n, g in gruppen.items() if slugs & set(g)}
                for ziel in ziele:
                    z = je.setdefault(ziel, {"offen": 0, "erledigt": 0, "hoch": 0, "ueberfaellig": 0, "erledigt_7": 0})
                    z["erledigt" if a["erledigt"] else "offen"] += 1
                    if not a["erledigt"] and a.get("prioritaet") == "hoch":
                        z["hoch"] += 1
                    if gruppen is not None:
                        tag = str(a.get("erledigt_am") or "")[:10] if a["erledigt"] else ""
                        z["zuletzt_erledigt"] = max(filter(None, [z.get("zuletzt_erledigt"), tag]), default=None)
            if gruppen is not None:
                for name in gruppen:
                    je.setdefault(name, {"offen": 0, "erledigt": 0, "hoch": 0, "ueberfaellig": 0,
                                         "erledigt_7": 0, "zuletzt_erledigt": None})
            return je
        if teile[:1] == ["projekte"] and teile[2:] == ["loesen"]:
            n = 0
            for a in self.aufgaben.values():
                if a["projekt"] == teile[1]:
                    a["projekt"] = None
                    n += 1
            return {"geloest": n}
        if teile[:1] == ["aufgaben"]:
            a = self.aufgaben.get(teile[1])
            if a is None:
                raise _fehler(404, "Aufgabe nicht gefunden")
            if methode == "GET":
                return a
            if methode == "PUT":
                a.update(kw["json"])
                return a
            if methode == "DELETE":
                del self.aufgaben[teile[1]]
                return None
            if teile[2:] == ["erledigt"]:
                a["erledigt"] = True
                a["erledigt_am"] = datetime.now(timezone.utc).isoformat()
                return a
            if teile[2:] == ["offen"]:
                a["erledigt"] = False
                return a
        raise AssertionError(f"unerwarteter Aufruf {methode} {pfad}")
