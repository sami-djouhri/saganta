"""Wer an welchem Termin haengt, aus Saganta Kontakte (seit 2026-12-13).

Die Kontakte-App speichert Verweise auf Termine (`termine[].ref`). Das
Kalender-Web fragt `GET /api/verweise/termine` der kontakte-api serverseitig
selbst; die App spricht nur mit diesem BFF und bekommt hier dieselbe Antwort
durchgereicht, unveraendert: nur Termine, an denen jemand haengt, private
Kontakte ohne Namen.

Den Abgleich mit den sichtbaren Terminen (Einzeltermin ueber die Basis,
Serie ueber das Vorkommen) macht der Aufrufer, wie im Web
(`apps/kalender/src/lib/kontaktverweise.ts`).

Das Token stempelt der BFF selbst, mit `aud=kontakte-api` und dem `sub`
des schon geprueften Aufrufers, 60 Sekunden gueltig. Der `sub` kommt nie aus
einem Parameter.
"""
import time

import httpx
from fastapi import APIRouter, HTTPException, status
from jose import jwt

from .auth import CurrentUser, Me
from .config import settings

router = APIRouter()

ZIELGRUPPE = "kontakte-api"


def _token(me: Me) -> str:
    jetzt = int(time.time())
    return jwt.encode(
        {"iss": "saganta", "sub": me.sub, "email": me.email, "aud": ZIELGRUPPE,
         "iat": jetzt, "exp": jetzt + 60},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def _gut(eintrag: object) -> bool:
    return (isinstance(eintrag, dict) and isinstance(eintrag.get("id"), str)
            and isinstance(eintrag.get("privat"), bool) and isinstance(eintrag.get("name"), str))


@router.get("/api/kontakte/verweise/termine")
async def kontakte_an_terminen(me: Me = CurrentUser) -> dict:
    """Termin-Kennung -> Liste {id, privat, name}; nur Termine mit Kontakt.

    ⚠️ 503, wenn der Dienst nicht antwortet: die App zeigt dann schlicht keine
    Zeile „Mit" (fail-soft beim Aufrufer), es gibt nichts Falsches anzubieten.
    """
    try:
        async with httpx.AsyncClient(
            base_url=settings.kontakte_api_url, timeout=settings.kontakte_timeout_seconds
        ) as klient:
            r = await klient.get(
                "/api/verweise/termine",
                headers={"Authorization": f"Bearer {_token(me)}", "Accept": "application/json"},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Kontakte-Dienst nicht erreichbar") from exc
    if r.status_code >= 500:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"Kontakte-Dienst {r.status_code}")
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text[:200])
    roh = r.json()
    if not isinstance(roh, dict):
        return {}
    ergebnis: dict[str, list] = {}
    for ref, liste in roh.items():
        if isinstance(ref, str) and ref and isinstance(liste, list):
            gut = [{"id": k["id"], "privat": k["privat"], "name": "" if k["privat"] else k["name"]}
                   for k in liste if _gut(k)]
            if gut:
                ergebnis[ref] = gut
    return ergebnis
