import os
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "sqlite:////data/tresor.db"
    jwt_secret: str = "change-me-shared-with-auth-proxy"
    jwt_algorithm: str = "HS256"
    # Ausstellerdatei fuer ES256-Token (732cecc5, Kante notizen-api), Wirk-Kopie
    # unter /aussteller. Leer = nur HS256.
    aussteller_datei: str = ""

    allowed_subs: Annotated[list[str], NoDecode] = []

    # Groesse der verpackten Schluessel. Ein DEK ist 32 Byte, verpackt plus
    # Base64 rund 90 Zeichen. Der Deckel faengt nur Unsinn ab.
    tresor_max_feld_bytes: int = 4096

    # Kein CORS: kein Browser spricht diesen Dienst direkt an. Aufrufer sind
    # ausschliesslich Backends im internen Netz tresor-net.

    @field_validator("allowed_subs", mode="before")
    @classmethod
    def _split_liste(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v


settings = Settings()

# Fail-Fast gegen unsichere Default-Secrets: ein Dienst mit "change-me"-Secret
# kann gefaelschte Tokens nicht von echten unterscheiden. Fuer lokale
# Entwicklung: ALLOW_INSECURE_SECRETS=1.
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
