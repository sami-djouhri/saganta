"""Signatur je Aussteller (ES256) neben dem alten gemeinsamen HS256-Schluessel.

Wofuer (Aufgabe 732cecc5, Owner-Wahl 26.12. R1.2): bis hierher stempeln und
pruefen alle Saganta-Dienste mit demselben ``SAGANTA_BACKEND_SECRET``. Wer einen
einzigen Dienst uebernimmt, kann damit Token fuer jede Zielgruppe und jeden
Nutzer ausstellen. Neu hat jeder ausstellende Dienst ein eigenes Schluesselpaar;
den privaten Teil kennt nur er, die Empfaenger pruefen mit dem oeffentlichen.

Die Ausstellerdatei (JSON, Pfad aus ``aussteller_datei`` der Dienst-Einstellungen)
traegt je Aussteller::

    {"aussteller": {
        "notizen-bff": {
            "oeffentlich": "-----BEGIN PUBLIC KEY-----\\n...",
            "zielgruppen": ["notizen-api", "aufgaben-api"],
            "gesperrt": false
        }}}

* Der Schluesselname steht im Token-Kopf als ``kid``.
* ``zielgruppen`` ist die Kante im Aufrufgraphen: ein Empfaenger nimmt ein Token
  nur an, wenn er in der Liste seines Ausstellers steht. Eine Datei fuer die ganze
  Suite, weil oeffentliche Schluessel kein Geheimnis sind und der Graph so an
  einer Stelle liegt; wer darf, entscheidet die Kante, nicht der Besitz der Datei.
* ``gesperrt: true`` wirkt ohne Neustart (mtime wird je Anfrage geprueft), wie
  beim Dienstschluessel.
* Fehlt die Datei oder ist sie kaputt, gilt kein ES256-Token (fail closed); der
  alte HS256-Weg bleibt davon unberuehrt, bis ``jwt_hs256_erlaubt`` aus ist.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from typing import Any

from jose import JWTError, jwt

ALGORITHMUS = "ES256"

log = logging.getLogger("saganta_dienst.aussteller")


class Unbekannt(Exception):
    """kid fehlt in der Ausstellerdatei, ist gesperrt oder darf diese Zielgruppe nicht."""


class Ausstellerbund:
    def __init__(self, pfad: str):
        self.pfad = pfad
        self._mtime: float | None = None
        self._eintraege: dict[str, dict[str, Any]] = {}
        self._sperre = threading.Lock()

    def _laden(self) -> dict[str, dict[str, Any]]:
        try:
            mtime = os.stat(self.pfad).st_mtime
        except OSError:
            if self._mtime is not None:
                log.warning("Ausstellerdatei %s fehlt, kein ES256-Token gilt", self.pfad)
            self._mtime, self._eintraege = None, {}
            return {}
        with self._sperre:
            if mtime != self._mtime:
                try:
                    with open(self.pfad, encoding="utf-8") as f:
                        roh = json.load(f)
                    eintraege = roh["aussteller"]
                    if not isinstance(eintraege, dict):
                        raise ValueError("aussteller ist kein Objekt")
                except (OSError, ValueError, KeyError, TypeError) as e:
                    log.error("Ausstellerdatei %s unbrauchbar (%s), kein ES256-Token gilt",
                              self.pfad, e)
                    eintraege = {}
                self._mtime, self._eintraege = mtime, eintraege
            return self._eintraege

    def schluessel(self, kid: str, zielgruppe: str) -> str:
        """Oeffentlicher Schluessel des Ausstellers, wenn er ``zielgruppe`` ansprechen darf."""
        eintrag = self._laden().get(kid)
        if not isinstance(eintrag, dict):
            raise Unbekannt(f"Aussteller {kid!r} unbekannt")
        if eintrag.get("gesperrt"):
            raise Unbekannt(f"Aussteller {kid!r} gesperrt")
        if zielgruppe not in (eintrag.get("zielgruppen") or []):
            raise Unbekannt(f"Aussteller {kid!r} darf {zielgruppe!r} nicht")
        pem = eintrag.get("oeffentlich") or ""
        if "PUBLIC KEY" not in pem:
            # Nie einen privaten Schluessel oder ein HMAC-Geheimnis als Pruefschluessel nehmen.
            raise Unbekannt(f"Aussteller {kid!r} ohne oeffentlichen Schluessel")
        return pem


_buende: dict[str, Ausstellerbund] = {}


def bund_fuer(pfad: str) -> Ausstellerbund:
    if pfad not in _buende:
        _buende[pfad] = Ausstellerbund(pfad)
    return _buende[pfad]


def pruefe(token: str, bund: Ausstellerbund | None, zielgruppe: str) -> dict[str, Any]:
    """Prueft ein ES256-Token und gibt die Nutzlast zurueck; wirft ``Unbekannt``/``JWTError``."""
    if bund is None:
        raise Unbekannt("keine Ausstellerdatei eingetragen")
    kopf = jwt.get_unverified_header(token)
    kid = kopf.get("kid")
    if kopf.get("alg") != ALGORITHMUS or not isinstance(kid, str) or not kid:
        raise Unbekannt("ES256-Token ohne kid")
    pem = bund.schluessel(kid, zielgruppe)
    nutzlast = jwt.decode(token, pem, algorithms=[ALGORITHMUS], audience=zielgruppe)
    nutzlast["_aussteller"] = kid
    return nutzlast


def stempel(nutzlast: dict[str, Any], *, kid: str, privat_pem: str) -> str:
    """ES256-Token mit ``kid`` im Kopf (Gegenstueck in packages/auth/src/backend-token.ts)."""
    return jwt.encode(nutzlast, privat_pem, algorithm=ALGORITHMUS, headers={"kid": kid})


def lies_privat(pfad: str) -> str:
    """Privaten Schluessel des eigenen Dienstes lesen (Datei, nie aus der Umgebung)."""
    with open(pfad, encoding="utf-8") as f:
        pem = f.read()
    if "PRIVATE KEY" not in pem:
        raise ValueError(f"{pfad} enthaelt keinen privaten Schluessel")
    return pem


def dienst_token(einstellungen, *, sub: str, email: str, zielgruppe: str,
                 ttl: int = 60, name: str | None = None) -> str:
    """Kurzlebiges Token im Namen des Aufrufers fuer einen anderen Saganta-Dienst.

    Mit ``aussteller_kid`` und ``aussteller_schluessel_datei`` in den Einstellungen
    stempelt der Dienst ES256 mit eigenem Schluessel, sonst wie bisher HS256 mit
    ``jwt_secret``. So kann jeder Dienst einzeln umgestellt werden.
    """
    jetzt = int(time.time())
    nutzlast: dict[str, Any] = {"iss": "saganta", "sub": sub, "email": email,
                                "aud": zielgruppe, "iat": jetzt, "exp": jetzt + ttl}
    if name is not None:
        nutzlast["name"] = name
    kid = getattr(einstellungen, "aussteller_kid", "") or ""
    datei = getattr(einstellungen, "aussteller_schluessel_datei", "") or ""
    if kid and datei:
        return stempel(nutzlast, kid=kid, privat_pem=lies_privat(datei))
    return jwt.encode(nutzlast, einstellungen.jwt_secret, algorithm=einstellungen.jwt_algorithm)


__all__ = ["ALGORITHMUS", "Ausstellerbund", "JWTError", "Unbekannt", "bund_fuer",
           "dienst_token", "lies_privat", "pruefe", "stempel"]
