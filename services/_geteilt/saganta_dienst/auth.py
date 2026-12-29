"""JWT-Pruefung am Dienst-Eingang, geteilt von allen Saganta-Backends.

Die Kette ist immer dieselbe: der BFF stempelt mit ``issueBackendToken`` ein
kurzlebiges Token auf die Zielgruppe des Backends, das Backend prueft
Signatur, Aussteller und Zielgruppe und laesst nur zugelassene ``sub`` durch.

Zwei Signaturen (seit 26.12., Aufgabe 732cecc5): ES256 je Aussteller mit ``kid``
im Kopf (``saganta_dienst.aussteller``, Ausstellerdatei aus ``aussteller_datei``)
und das alte HS256 mit dem gemeinsamen ``jwt_secret``. HS256 gilt, bis ein Dienst
``jwt_hs256_erlaubt = False`` setzt, also bis alle seine Aufrufer umgestellt sind.
Das Verfahren waehlt der Kopf, die Pruefung je Verfahren ist fest: ein Token mit
``alg: HS256`` wird nie mit einem oeffentlichen Schluessel geprueft und umgekehrt.

Warum das hier liegt und nicht als Kopie in jedem Dienst: bis zum 02.09.2026
lag es acht Mal, in acht leicht abweichenden Fassungen. Der Unterschied war
nirgends beabsichtigt, aber er war wirksam: fuenf Dienste antworteten auf eine
Anfrage *ganz ohne* ``Authorization``-Kopf mit 422 statt 401, weil dort
``Header(...)`` statt ``Header(default=None)`` stand. Eine Aenderung an der
Auth-Grenze musste achtmal gemacht und achtmal einzeln ausgerollt werden. Genau
das ging am 30.08. beim Health-Filter schief, der in sieben von acht Diensten
monatelang nicht griff.
"""
from __future__ import annotations

from contextvars import ContextVar
from typing import Any, Protocol

from fastapi import Header, HTTPException, status
from jose import JWTError, jwt
from pydantic import BaseModel, Field

from . import aussteller, dienstschluessel, tokenzaehler

AUSSTELLER = "saganta"

# Request-lokaler Mandant. Dienste, die an einen nativen Backend-Dienst
# weiterreichen (kalender-bff, projectdeck-api), lesen ihn und setzen ihn dort
# als ``X-Saganta-Sub``, statt headerlos auf dessen Vorgabe zu fallen.
# ``None`` heisst: kein angemeldeter Pfad.
#
# Deshalb ist die Abhaengigkeit unten async. Eine sync-Dependency laesst
# FastAPI im Threadpool laufen, und ein dort gesetzter ContextVar-Wert ist im
# Route-Handler wieder weg. Das gilt einheitlich fuer alle Dienste, auch fuer
# die, die heute keinen nativen Client haben: sonst waere der Tag, an dem einer
# hinzukommt, der Tag, an dem die Isolation still ausfaellt.
aktueller_sub: ContextVar[str | None] = ContextVar("aktueller_sub", default=None)


class Me(BaseModel):
    """Der angemeldete Nutzer, so wie ihn die Routen sehen."""

    sub: str
    email: str = ""
    name: str | None = None
    groups: list[str] = Field(default_factory=list)


class Einstellungen(Protocol):
    """Was die Pruefung aus der Dienst-Konfiguration braucht.

    Bewusst ein Protocol statt eines Imports: jeder Dienst hat sein eigenes
    ``config.settings`` mit eigenen Zusatzfeldern, geteilt sind nur diese zwei
    (plus das optionale ``allowed_subs``).
    """

    jwt_secret: str
    jwt_algorithm: str


def pruefe_bearer(
    authorization: str | None,
    *,
    geheimnis: str,
    algorithmus: str,
    zielgruppe: str,
    erlaubte_subs: list[str] | tuple[str, ...] = (),
    schluesselbund: dienstschluessel.Schluesselbund | None = None,
    ausstellerbund: aussteller.Ausstellerbund | None = None,
    hs256_erlaubt: bool = True,
) -> dict[str, Any]:
    """Prueft den ``Authorization``-Kopf und gibt die Token-Nutzlast zurueck.

    Wirft ``HTTPException`` mit 401 (Token unbrauchbar) oder 403 (Token gueltig,
    aber dieser ``sub`` ist hier nicht zugelassen). Der Unterschied ist keine
    Kosmetik. 401 heisst „melde dich an", 403 heisst „du bist es, aber du darfst
    hier nicht", und nur Letzteres ist die Owner-Bremse.
    """
    if not authorization:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing Authorization header")
    if not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if dienstschluessel.ist_dienstschluessel(token):
        nutzlast = _pruefe_dienstschluessel(token, schluesselbund, zielgruppe)
        if erlaubte_subs and nutzlast["sub"] not in erlaubte_subs:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not authorized")
        tokenzaehler.zaehle(zielgruppe, "Dienstschluessel")
        return nutzlast
    try:
        verfahren = jwt.get_unverified_header(token).get("alg")
    except JWTError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Invalid token: {e}") from e
    if verfahren == aussteller.ALGORITHMUS:
        try:
            nutzlast = aussteller.pruefe(token, ausstellerbund, zielgruppe)
        except aussteller.Unbekannt as e:
            aussteller.log.warning("ES256-Token abgewiesen (%s): %s", zielgruppe, e)
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown token issuer") from e
        except JWTError as e:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Invalid token: {e}") from e
    elif verfahren == algorithmus and hs256_erlaubt:
        try:
            nutzlast = jwt.decode(
                token,
                geheimnis,
                algorithms=[algorithmus],
                audience=zielgruppe,
            )
        except JWTError as e:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Invalid token: {e}") from e
    else:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token algorithm not accepted")
    # Zielgruppe und Ablauf sind Pflicht. Die JWT-Bibliothek prueft beide nur,
    # wenn das Feld im Token STEHT: ein Token ganz ohne ``aud`` gaelte sonst bei
    # jedem Dienst mit demselben Schluessel, eines ohne ``exp`` fuer immer. Die
    # Stempel der Suite setzen beide Felder; was sie nicht traegt, kommt nicht
    # von dort.
    for pflicht in ("aud", "exp"):
        if pflicht not in nutzlast:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Token without {pflicht}")
    if nutzlast.get("iss") != AUSSTELLER:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown issuer")
    sub = nutzlast.get("sub")
    if not sub:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token without sub")
    if erlaubte_subs and sub not in erlaubte_subs:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not authorized")
    # Erst hier zaehlen: nur was alle Pruefungen bestanden hat, zeigt, welches
    # Verfahren ein Aufrufer wirklich benutzt (Grundlage fuers HS256-Abschalten).
    tokenzaehler.zaehle(
        zielgruppe, tokenzaehler.name_fuer(verfahren, nutzlast.get("_aussteller"))
    )
    return nutzlast


def _pruefe_dienstschluessel(token, schluesselbund, zielgruppe) -> dict[str, Any]:
    """Dienstschluessel statt JWT (``saganta_dienst.dienstschluessel``).

    Ohne eingetragenen Schluesselbund gibt es diesen Weg nicht: 401 wie bei
    jedem unbrauchbaren Token, damit ein Dienst ohne Datei nichts verraet.
    """
    if schluesselbund is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    try:
        nutzlast = schluesselbund.pruefe(token, zielgruppe)
    except dienstschluessel.Gesperrt as e:
        dienstschluessel.log.warning("gesperrter Dienstschluessel benutzt: %s", e.name)
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Service key revoked") from e
    if nutzlast is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    return nutzlast


def baue_pruefer(
    *,
    zielgruppe: str,
    einstellungen: Einstellungen,
    me_klasse: type[BaseModel] = Me,
):
    """Erzeugt die FastAPI-Abhaengigkeit fuer den angemeldeten Pfad eines Dienstes.

    ``einstellungen`` wird als Objekt gehalten und seine Felder erst beim Aufruf
    gelesen. Das ist Absicht: die Tests der Dienste stellen ``allowed_subs`` zur
    Laufzeit um, ein beim Bauen eingefrorener Wert wuerde sie stillschweigend
    wirkungslos machen.
    """

    async def verify_jwt(authorization: str | None = Header(default=None)):
        nutzlast = pruefe_bearer(
            authorization,
            geheimnis=einstellungen.jwt_secret,
            algorithmus=einstellungen.jwt_algorithm,
            zielgruppe=zielgruppe,
            erlaubte_subs=getattr(einstellungen, "allowed_subs", ()) or (),
            schluesselbund=_bund(einstellungen),
            ausstellerbund=_aussteller(einstellungen),
            hs256_erlaubt=bool(getattr(einstellungen, "jwt_hs256_erlaubt", True)),
        )
        sub = nutzlast["sub"]
        aktueller_sub.set(sub)
        felder = {
            "sub": sub,
            "email": nutzlast.get("email", ""),
            "name": nutzlast.get("name"),
            "groups": nutzlast.get("groups", []),
        }
        return me_klasse(**felder)

    return verify_jwt


def _bund(einstellungen) -> dienstschluessel.Schluesselbund | None:
    """Schluesselbund aus ``dienstschluessel_datei``; leer oder fehlend = aus."""
    pfad = getattr(einstellungen, "dienstschluessel_datei", "") or ""
    return dienstschluessel.bund_fuer(pfad) if pfad else None


def _aussteller(einstellungen) -> aussteller.Ausstellerbund | None:
    """Ausstellerbund aus ``aussteller_datei``; leer oder fehlend = nur HS256."""
    pfad = getattr(einstellungen, "aussteller_datei", "") or ""
    return aussteller.bund_fuer(pfad) if pfad else None
