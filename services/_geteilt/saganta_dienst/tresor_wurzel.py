"""Die verpackten Wurzel-Schluessel holen (eine Passphrase fuer Tagebuch, Notizen, Kontakte).

Notizen- und Kontakt-Tresor sind unter dem Datenschluessel verpackt, dessen
Pakete (Passphrase- und Wiederherstellungs-Zweig) in einem eigenen Dienst
liegen. Bis zum Stilllegen des Tagebuchs war das der tagebuch-api, seither ist
es der tresor-api. Beide Abnehmer holen die Pakete hier, lesend, und reichen sie
an das Geraet durch; geoeffnet wird nur dort.

Die Quellen werden der Reihe nach gefragt. Die erste mit ``ok`` gewinnt. So kann
der tagebuch-api als Rueckweg hinter dem tresor-api stehen, bis die Abschrift
belegt ist (Befehls-Freigabe ``saganta-tresor-umzug``); danach steht er nicht
mehr in der Liste.

Fail-soft: antwortet keine Quelle mit ``ok``, ist das Ergebnis ``fehlt``, wenn
mindestens eine Quelle sicher "nicht eingerichtet" (404) gesagt hat und keine
unerreichbar war, sonst ``nicht_erreichbar``. Ein unerreichbarer Dienst darf
nie als "kein Tresor" gelten: die Oberflaeche fuehrte sonst durchs Einrichten
eines zweiten Tresors, und der machte alles darunter unlesbar.
"""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Sequence

from jose import jwt

from . import aussteller

log = logging.getLogger("saganta_dienst.tresor_wurzel")

FRIST_S = 4.0

OK = "ok"
FEHLT = "fehlt"
NICHT_ERREICHBAR = "nicht_erreichbar"
SCHON_DA = "schon_da"


def _token(sub: str, zielgruppe: str, geheimnis: str, algorithmus: str, einstellungen=None) -> str:
    # Mit ``einstellungen`` stempelt der Abnehmer ueber aussteller.dienst_token
    # (ES256 mit eigenem Schluessel, sobald aussteller_kid und
    # aussteller_schluessel_datei gesetzt sind, sonst HS256; 732cecc5).
    if einstellungen is not None:
        return aussteller.dienst_token(einstellungen, sub=sub, email="", zielgruppe=zielgruppe)
    jetzt_s = int(time.time())
    return jwt.encode(
        {"iss": "saganta", "sub": sub, "aud": zielgruppe, "iat": jetzt_s, "exp": jetzt_s + 60},
        geheimnis,
        algorithm=algorithmus,
    )


def _eine_quelle(
    sub: str,
    url: str,
    zielgruppe: str,
    geheimnis: str,
    algorithmus: str,
    schreiben: dict | None = None,
    anlegen: bool = False,
    einstellungen=None,
):
    kopf = {
        "Authorization": f"Bearer {_token(sub, zielgruppe, geheimnis, algorithmus, einstellungen)}",
        "Accept": "application/json",
    }
    if schreiben is None:
        anfrage = urllib.request.Request(url.rstrip("/") + "/api/tresor", headers=kopf)
    else:
        kopf["Content-Type"] = "application/json"
        anfrage = urllib.request.Request(
            url.rstrip("/") + ("/api/tresor" if anlegen else "/api/tresor/passphrase"),
            data=json.dumps(schreiben).encode(),
            headers=kopf,
            method="PUT" if anlegen else "POST",
        )
    try:
        with urllib.request.urlopen(anfrage, timeout=FRIST_S) as antwort:
            return OK, json.loads(antwort.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return FEHLT, None
        if anlegen and exc.code == 409:
            return SCHON_DA, None
        log.warning("tresor_wurzel.fehler zielgruppe=%s status=%s", zielgruppe, exc.code)
        return NICHT_ERREICHBAR, None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        log.warning("tresor_wurzel.nicht_erreichbar zielgruppe=%s fehler=%s", zielgruppe, repr(exc)[:200])
        return NICHT_ERREICHBAR, None


def pakete_holen(
    sub: str,
    quellen: Sequence[tuple[str, str]],
    geheimnis: str,
    algorithmus: str = "HS256",
    *,
    einstellungen=None,
) -> tuple[str, dict | None]:
    """(status, pakete) aus der ersten Quelle, die ``ok`` sagt.

    ``quellen`` sind Paare ``(url, zielgruppe)``; ein Paar mit leerer URL wird
    uebersprungen. Ohne eine einzige URL ist das Ergebnis ``nicht_erreichbar``.
    """
    gesehen = []
    for url, zielgruppe in quellen:
        if not url:
            continue
        zustand, pakete = _eine_quelle(sub, url, zielgruppe, geheimnis, algorithmus, einstellungen=einstellungen)
        if zustand == OK:
            return OK, pakete
        gesehen.append(zustand)
    if gesehen and NICHT_ERREICHBAR not in gesehen:
        return FEHLT, None
    return NICHT_ERREICHBAR, None


def passphrase_setzen(
    sub: str,
    quellen: Sequence[tuple[str, str]],
    paket: dict,
    geheimnis: str,
    algorithmus: str = "HS256",
    *,
    einstellungen=None,
) -> tuple[str, dict | None]:
    """Den neu verpackten Passphrase-Zweig dort ablegen, wo die Wurzel liegt.

    Dieselbe Reihenfolge wie ``pakete_holen``, aber strenger: nur ein 404
    ("hier ist kein Tresor") fuehrt zur naechsten Quelle. Ist eine Quelle
    unerreichbar, endet der Versuch mit ``nicht_erreichbar``.

    Fiele das Schreiben bei einem unerreichbaren tresor-api auf den
    Rueckweg durch, laege die neue Passphrase im tagebuch-api, waehrend die
    Wurzel im tresor-api die alte behaelt. Sobald der wieder antwortet, gaelte
    still die alte Passphrase, und der Mensch haelt seine neue fuer falsch.
    """
    gefragt = False
    for url, zielgruppe in quellen:
        if not url:
            continue
        gefragt = True
        zustand, pakete = _eine_quelle(
            sub, url, zielgruppe, geheimnis, algorithmus, schreiben=paket, einstellungen=einstellungen
        )
        if zustand == FEHLT:
            continue
        return zustand, pakete
    return (FEHLT, None) if gefragt else (NICHT_ERREICHBAR, None)


def wurzel_anlegen(
    sub: str,
    url: str,
    zielgruppe: str,
    pakete: dict,
    geheimnis: str,
    algorithmus: str = "HS256",
    *,
    einstellungen=None,
) -> tuple[str, dict | None]:
    """Die Wurzel eines neuen Kontos anlegen, genau einmal (seit 2026-12-28).

    Bis zum Stilllegen des Tagebuchs entstand sie nur in dessen Oberflaeche.
    Verpackt wird im Geraet, hier laeuft nur das Paket an den tresor-api durch.

    Anders als Lesen und Passphrase-Wechsel gibt es hier nur eine Quelle und
    keinen Rueckweg: eine neue Wurzel entsteht nie im tagebuch-api.
    ``schon_da`` heisst, dass der tresor-api den zweiten Versuch abgelehnt hat
    (409); die bestehende Wurzel bleibt dabei unberuehrt.
    """
    if not url:
        return NICHT_ERREICHBAR, None
    return _eine_quelle(
        sub, url, zielgruppe, geheimnis, algorithmus, schreiben=pakete, anlegen=True, einstellungen=einstellungen
    )
