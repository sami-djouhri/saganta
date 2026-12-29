import os
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Upstream nativer kalender-Container (cc-core). LAN-Fallback: host:8085.
    kalender_base_url: str = "http://kalender:8085"
    kalender_timeout_seconds: float = 5.0
    kalender_schreib_timeout_seconds: float = 20.0
    aufgaben_api_url: str = "http://saganta-aufgaben-api:8000"
    aufgaben_timeout_seconds: float = 5.0
    kontakte_api_url: str = "http://saganta-kontakte-api:8000"
    kontakte_timeout_seconds: float = 3.0

    kalender_tenant_secret: str = ""

    # LLM-Gateway (LiteLLM, OpenAI-Format) fuer POST /api/chat. Leer => der
    # Endpunkt antwortet mit 503 statt still nichts zu koennen. Das Modell muss
    # in `routes_chat.ERLAUBTE_MODELLE` stehen: die Termine dieses Hauses gehen
    # an keinen fremden Dienst, und das Gateway koennte auch dorthin vermitteln.
    llm_gateway_url: str = ""
    llm_gateway_key: str = ""
    llm_model: str = "homelab-fast"
    # Jemand wartet auf diese Antwort, anders als beim naechtlichen Briefing in
    # news-api. Laenger als eine halbe Minute ist keine Antwort mehr.
    llm_timeout_seconds: float = 30.0
    assistent_timeout_seconds: float = 180.0

    jwt_secret: str = "change-me-shared-with-auth-proxy"
    jwt_algorithm: str = "HS256"
    # Ausstellerdatei fuer ES256-Token (732cecc5), infra/aussteller/aussteller.json.
    # Leer = nur HS256.
    aussteller_datei: str = ""
    # Eigener Schluessel als Aussteller (732cecc5, saganta_dienst.aussteller).
    # Beide leer = HS256. Gesetzt nur ueber /etc/saganta-aussteller/env/kalender-bff.env,
    # die die Freigabe saganta-aussteller-kalender-bff mit dem Schluessel anlegt.
    aussteller_kid: str = ""
    aussteller_schluessel_datei: str = ""

    allowed_subs: Annotated[list[str], NoDecode] = []

    cors_origins: Annotated[list[str], NoDecode] = [
        "https://shell.home.arpa",
        "https://calendar.home.arpa",
    ]

    @field_validator("cors_origins", "allowed_subs", mode="before")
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
