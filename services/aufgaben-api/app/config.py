import os
from datetime import time
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "sqlite:////data/aufgaben.db"
    jwt_secret: str = "change-me-shared-with-auth-proxy"
    jwt_algorithm: str = "HS256"
    # ES256 je Aussteller (732cecc5, saganta_dienst.aussteller). Beide leer = HS256.
    # Gesetzt nur ueber /etc/saganta-aussteller/env/aufgaben-api.env (root-eigen),
    # die das Freigabe-Skript saganta-aussteller-pilot mit dem Schluessel anlegt.
    aussteller_kid: str = ""
    aussteller_schluessel_datei: str = ""
    # Ausstellerdatei fuer eingehende ES256-Token (Kante kalender-bff). Leer = nur HS256.
    aussteller_datei: str = ""

    allowed_subs: Annotated[list[str], NoDecode] = []
    cors_origins: Annotated[list[str], NoDecode] = ["https://aufgaben.home.arpa"]

    # Der Kalender kennt die freie Zeit, die Kapazitaet und die Tagesziele.
    # Dieser Dienst spricht ihn im Namen des Aufrufers an, mit einem eigenen
    # kurzlebigen Token fuer `kalender-bff`, gestempelt mit demselben
    # Schluessel, mit dem die BFFs ihre Token stempeln (`jwt_secret`).
    kalender_bff_url: str = "http://saganta-kalender-bff:8000"

    projectdeck_api_url: str = "http://saganta-projectdeck-api:8000"

    # Beim Loeschen einer Aufgabe raeumt der Dienst ihre Verknuepfungen in den
    # Notizen ab (app/notizen.py). Leer schaltet das ab.
    notizen_api_url: str = "http://saganta-notizen-api:8000"

    # Morgenplan (app/morgenplan.py): ab dieser Uhrzeit bis 12 Uhr belegt der
    # Dienst einmal je Tag und Konto den Tag mit den offenen Aufgaben, wie der
    # Knopf „Tag planen“. Aus mit MORGENPLAN=0.
    morgenplan: bool = True
    morgenplan_uhrzeit: time = time(6, 30)

    # Nur lesender Dienst-Zugang fuer life-ops /today (app/lesezugang.py). Beide
    # leer = die Route gibt es nicht. Das Konto steht hier, nie in der Anfrage.
    lesezugang_token: str = ""
    lesezugang_sub: str = ""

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
