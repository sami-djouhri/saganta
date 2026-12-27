"""Dauerhafte, sperrbare Dienstschluessel neben den Nutzer-JWT.

Wofuer: Ein Werkzeug ohne Signiergeheimnis (Automatik-Konto, ZIELBILD 113 B1)
braucht einen dauerhaften Zugang zu genau einem Dienst. Ein JWT taugt dafuer
nicht: ausstellen kann es nur, wer das Geheimnis kennt, und das Geheimnis
stempelt Token fuer jeden Dienst. Ein Dienstschluessel gilt dagegen nur dort,
wo sein Hash eingetragen ist.

Die Schluesseldatei (JSON-Liste, Pfad aus ``dienstschluessel_datei`` der
Dienst-Einstellungen) traegt je Schluessel::

    {"name": "automatik", "sha256": "<hex>", "sub": "<mandant>",
     "zielgruppe": "projectdeck-api", "gesperrt": false, "grund": ""}

* Im Dienst liegt nur der SHA-256, nie der Schluessel selbst.
* ``zielgruppe`` muss zum pruefenden Dienst passen: eine Datei, die versehentlich
  in einen zweiten Dienst eingehaengt wird, oeffnet dort nichts.
* ``gesperrt: true`` wirkt ohne Neustart. Die Datei wird bei jeder Aenderung
  ihres mtime neu gelesen. Das ist der Hebel fuer die Selbstheilung: ein
  auffaelliger Schluessel wird gesperrt, indem man die Datei umschreibt.
* Fehlt die Datei oder ist sie kaputt, gilt kein Schluessel (fail closed);
  der JWT-Weg bleibt davon unberuehrt.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import threading
from typing import Any

PRAEFIX = "sgk_"

log = logging.getLogger("saganta_dienst.dienstschluessel")


class Gesperrt(Exception):
    """Der Schluessel ist bekannt, aber gesperrt."""

    def __init__(self, name: str, grund: str):
        super().__init__(name)
        self.name = name
        self.grund = grund


def hash_von(schluessel: str) -> str:
    return hashlib.sha256(schluessel.encode("utf-8")).hexdigest()


def ist_dienstschluessel(token: str) -> bool:
    return token.startswith(PRAEFIX)


class Schluesselbund:
    def __init__(self, pfad: str):
        self.pfad = pfad
        self._mtime: float | None = None
        self._eintraege: list[dict[str, Any]] = []
        self._sperre = threading.Lock()

    def _laden(self) -> list[dict[str, Any]]:
        try:
            mtime = os.stat(self.pfad).st_mtime_ns
        except OSError:
            self._mtime, self._eintraege = None, []
            return []
        with self._sperre:
            if mtime != self._mtime:
                try:
                    with open(self.pfad, encoding="utf-8") as f:
                        roh = json.load(f)
                    if not isinstance(roh, list):
                        raise ValueError("keine Liste")
                    self._eintraege = [e for e in roh if isinstance(e, dict)
                                       and e.get("sha256") and e.get("sub") and e.get("name")]
                except (OSError, ValueError) as e:
                    log.error("Dienstschluessel-Datei unbrauchbar, kein Schluessel gilt: %s", e)
                    self._eintraege = []
                self._mtime = mtime
            return self._eintraege

    def pruefe(self, schluessel: str, zielgruppe: str) -> dict[str, Any] | None:
        """Nutzlast wie aus einem JWT, ``None`` bei unbekanntem Schluessel.

        Wirft ``Gesperrt``, wenn der Schluessel passt, aber gesperrt ist.
        """
        soll = hash_von(schluessel)
        treffer = None
        # Alle Eintraege vergleichen, nicht beim ersten Treffer aufhoeren:
        # die Laufzeit verraet sonst die Position in der Liste.
        for e in self._laden():
            if hmac.compare_digest(str(e["sha256"]).lower(), soll) and e.get("zielgruppe") == zielgruppe:
                treffer = e
        if treffer is None:
            return None
        if treffer.get("gesperrt"):
            raise Gesperrt(treffer["name"], str(treffer.get("grund") or ""))
        name = str(treffer["name"])
        return {
            "sub": str(treffer["sub"]),
            "iss": "saganta",
            "aud": zielgruppe,
            "email": "",
            "name": f"dienst:{name}",
            "groups": ["dienst", f"dienst:{name}"],
            "plan": treffer.get("plan"),
        }


_buende: dict[str, Schluesselbund] = {}
_buende_sperre = threading.Lock()


def bund_fuer(pfad: str) -> Schluesselbund:
    with _buende_sperre:
        if pfad not in _buende:
            _buende[pfad] = Schluesselbund(pfad)
        return _buende[pfad]
