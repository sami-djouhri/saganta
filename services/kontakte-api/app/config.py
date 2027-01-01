import os
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "sqlite:////data/kontakte.db"
    jwt_secret: str = "change-me-shared-with-auth-proxy"
    jwt_algorithm: str = "HS256"
    # Ausstellerdatei fuer ES256-Token (732cecc5, Kante kalender-bff),
    # infra/aussteller/aussteller.json. Leer = nur HS256.
    aussteller_datei: str = ""
    # Eigener Schluessel als Aussteller (732cecc5, saganta_dienst.aussteller).
    # Beide leer = HS256. Gesetzt nur ueber /etc/saganta-aussteller/env/kontakte-api.env,
    # die die Freigabe saganta-aussteller-kontakte-api mit dem Schluessel anlegt.
    aussteller_kid: str = ""
    aussteller_schluessel_datei: str = ""

    allowed_subs: Annotated[list[str], NoDecode] = []
    cors_origins: Annotated[list[str], NoDecode] = ["https://kontakte.home.arpa"]

    # Der Kalender spiegelt Geburtstage und Jahrestage und erinnert daran.
    # Dieser Dienst spricht ihn im Namen des Aufrufers an, mit einem eigenen
    # kurzlebigen Token fuer `kalender-bff`, gestempelt mit demselben
    # Schluessel, mit dem die BFFs ihre Token stempeln (`jwt_secret`).
    kalender_bff_url: str = "http://saganta-kalender-bff:8000"

    # Offline-Adresssuche des Karten-Portals (node1). Loest die Adresse eines
    # Kontakts in eine Koordinate auf (``orte.py``). Leer = aus, dann bleibt
    # ``ort_stand`` leer und nichts verlaesst den Dienst.
    adresssuche_url: str = "http://192.0.2.10:8144/adressen"

    # Die verpackten Schluessel des Tagebuchs (eine Passphrase fuer Tagebuch,
    # Notizen und Kontakte, routes_tresor.py). Nur GET /api/tresor, nie
    # Eintraege. Leer schaltet ab.
    tagebuch_api_url: str = "http://saganta-tagebuch-api:8000"
    # Seit dem Stilllegen des Tagebuchs liegen die Pakete im tresor-api
    # (internes Netz tresor-net). Er wird zuerst gefragt; tagebuch_api_url ist
    # nur noch der Rueckweg bis zur belegten Abschrift und wird danach leer.
    tresor_api_url: str = "http://saganta-tresor-api:8000"

    papierkorb_tage: int = 30

    @field_validator("cors_origins", "allowed_subs", mode="before")
    @classmethod
    def _split_liste(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v


settings = Settings()

# Fail-Fast gegen unsichere Default-Secrets, gleiche Linie wie die Schwestern.
_UNSICHERE_SECRETS = {
    "change-me-shared-with-auth-proxy",
    "change-me",
    "change-me-in-production",
}
if settings.jwt_secret in _UNSICHERE_SECRETS and os.environ.get("ALLOW_INSECURE_SECRETS") != "1":
    raise RuntimeError(
        "FATAL: jwt_secret ist ein unsicherer Default-Wert. Echtes Secret via "
        ".env (JWT_SECRET=...) setzen oder ALLOW_INSECURE_SECRETS=1 fuer lokale Dev."
    )
