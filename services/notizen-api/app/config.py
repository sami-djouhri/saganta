import os
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "sqlite:////data/notizen.db"

    jwt_secret: str = "change-me-shared-with-auth-proxy"
    jwt_algorithm: str = "HS256"
    # Ausstellerdatei fuer ES256-Token (732cecc5): oeffentliche Schluessel und
    # Kanten je Aussteller, infra/aussteller/aussteller.json. Leer = nur HS256.
    aussteller_datei: str = ""
    # Eigener Schluessel als Aussteller (732cecc5, saganta_dienst.aussteller).
    # Beide leer = HS256. Gesetzt nur ueber /etc/saganta-aussteller/env/notizen-api.env,
    # die die Freigabe saganta-aussteller-notizen-api mit dem Schluessel anlegt.
    aussteller_kid: str = ""
    aussteller_schluessel_datei: str = ""

    allowed_subs: Annotated[list[str], NoDecode] = []

    cors_origins: Annotated[list[str], NoDecode] = [
        "https://notizen.home.arpa",
        "https://notizen.saganta.de",
    ]

    # --- Anhaenge -------------------------------------------------------
    anhang_verzeichnis: str = "/data/anhaenge"
    # Je Datei. 20 MiB deckt Fotos und uebliche PDF-Scans ab.
    anhang_max_bytes: int = 20 * 1024 * 1024
    # Gesamtvorrat je Nutzer. Verhindert, dass ein Konto die Platte fuellt.
    anhang_quote_bytes: int = 500 * 1024 * 1024

    # --- Freigaben ------------------------------------------------------
    # Obergrenze fuer die Lebensdauer eines Links. Ohne Deckel lebt ein
    # versehentlich geteilter Link ewig weiter.
    freigabe_max_tage: int = 365
    # Groesse des Chiffrats einer verschluesselten Freigabe (Base64). Der Server
    # kann den Inhalt nicht pruefen, also begrenzen wir wenigstens die Menge.
    freigabe_max_chiffrat_bytes: int = 4 * 1024 * 1024
    # Fehlversuche je Freigabe, bevor sie sich selbst sperrt. Schuetzt ein
    # schwaches Freigabe-Passwort gegen Durchprobieren.
    freigabe_max_fehlversuche: int = 10

    # --- Stand verknuepfter Aufgaben --------------------------------------
    # Der Aufgaben-Dienst liefert, ob eine verknuepfte Aufgabe erledigt ist
    # (app/aufgaben_stand.py). Leer schaltet das ab, die Felder bleiben dann None.
    aufgaben_api_url: str = "http://saganta-aufgaben-api:8000"

    # --- Notiz-Tresor ------------------------------------------------------
    # Die verpackten Schluessel des Tagebuchs (eine Passphrase fuer beides,
    # routes_tresor.py). Nur GET /api/tresor, nie Eintraege. Leer schaltet ab.
    tagebuch_api_url: str = "http://saganta-tagebuch-api:8000"
    # Seit dem Stilllegen des Tagebuchs liegen die Pakete im tresor-api
    # (internes Netz tresor-net). Er wird zuerst gefragt; tagebuch_api_url ist
    # nur noch der Rueckweg bis zur belegten Abschrift und wird danach leer.
    tresor_api_url: str = "http://saganta-tresor-api:8000"

    @field_validator("cors_origins", "allowed_subs", mode="before")
    @classmethod
    def _split_liste(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v


settings = Settings()

# Fail-Fast gegen unsichere Default-Secrets: gleiche Linie wie projectdeck-api:
# ein Dienst mit "change-me"-JWT-Secret kann gefaelschte Tokens nicht von echten
# unterscheiden. Fuer lokale Entwicklung: ALLOW_INSECURE_SECRETS=1.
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
