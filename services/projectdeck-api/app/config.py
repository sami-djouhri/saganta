import os
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "sqlite:////data/projectdeck.db"

    jwt_secret: str = "change-me-shared-with-auth-proxy"
    jwt_algorithm: str = "HS256"
    # Ausstellerdatei fuer ES256-Token (732cecc5), infra/aussteller/aussteller.json.
    # Leer = nur HS256.
    aussteller_datei: str = ""
    # Eigener Schluessel als Aussteller (732cecc5, saganta_dienst.aussteller).
    # Beide leer = HS256. Gesetzt nur ueber /etc/saganta-aussteller/env/projectdeck-api.env,
    # die die Freigabe saganta-aussteller-projectdeck-api mit dem Schluessel anlegt.
    aussteller_kid: str = ""
    aussteller_schluessel_datei: str = ""

    # Dauerhafte, sperrbare Dienstschluessel neben dem JWT (Automatik-Konto, ZIELBILD
    # 113 B1; saganta_dienst/dienstschluessel.py). Die Datei traegt nur Hashes und
    # wird bei jeder Aenderung neu gelesen; leer oder fehlend = kein Schluessel gilt.
    dienstschluessel_datei: str = ""

    allowed_subs: Annotated[list[str], NoDecode] = []

    cors_origins: Annotated[list[str], NoDecode] = [
        "https://shell.home.arpa",
        "https://projectdeck.home.arpa",
    ]

    # Native Kalender (cc-apps). LAN-Fallback: http://<wirt>:8085
    kalender_base_url: str = "http://kalender:8085"
    kalender_feed_token: str = "change-me"
    kalender_timeout_seconds: float = 8.0

    # Echtheitsnachweis für X-Saganta-Sub (app/tenant_sig.py). Leer = wie bisher,
    # nur der unsignierte Header. Muss identisch zu KALENDER_TENANT_SECRET im
    # nativen Kalender sein.
    kalender_tenant_secret: str = ""

    aufgaben_api_url: str = "http://saganta-aufgaben-api:8000"
    aufgaben_timeout_seconds: float = 8.0

    kalender_bff_url: str = "http://saganta-kalender-bff:8000"
    kontakte_api_url: str = "http://saganta-kontakte-api:8000"
    notizen_api_url: str = "http://saganta-notizen-api:8000"
    finanzen_url: str = "http://finanzen:8000"
    finanzen_leseschluessel: str = ""
    nachbar_timeout_seconds: float = 6.0

    llm_enabled: bool = False
    llm_base_url: str = ""
    llm_model: str = ""
    # Schluessel fuer den `llm-gateway`. Er fehlte, und damit war dieser
    # Dienst strukturell auf einen Direktaufruf festgelegt: der Gateway
    # antwortet ohne Bearer mit 401. Die Hausregel will LLM-Verkehr ueber den
    # Gateway (Budget, Key-Store, Fallback-Kette); ohne dieses Feld liess sie
    # sich hier nicht einhalten, auch wenn man wollte.
    llm_api_key: str = ""
    llm_timeout_seconds: float = 30.0

    # Projekte (Slugs), die keine naechste Aktion brauchen, etwa eine reine
    # Sammelstelle fuer Aufgaben. Sammelprojekte mit Unterprojekten sind ohnehin
    # ausgenommen (rules.py); das hier ist fuer die Faelle ohne Kinder.
    ohne_naechste_aktion: Annotated[list[str], NoDecode] = []

    @field_validator("cors_origins", "allowed_subs", "ohne_naechste_aktion", mode="before")
    @classmethod
    def _split_cors(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v


settings = Settings()

_INSECURE_SECRETS = {
    "change-me-shared-with-auth-proxy",
    "change-me",
    "change-me-in-production",
}
if (
    settings.jwt_secret in _INSECURE_SECRETS
    and os.environ.get("ALLOW_INSECURE_SECRETS") != "1"
):
    raise RuntimeError(
        "FATAL: jwt_secret ist ein unsicherer Default-Wert. Echtes Secret via "
        ".env (JWT_SECRET=...) setzen oder ALLOW_INSECURE_SECRETS=1 für lokale Dev."
    )
