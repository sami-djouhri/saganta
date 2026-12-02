import os
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "sqlite:////data/shell.db"
    jwt_secret: str = "change-me-shared-with-auth-proxy"
    jwt_algorithm: str = "HS256"

    allowed_subs: Annotated[list[str], NoDecode] = []
    auth_service_url: str = "http://saganta-auth:3000"

    kalender_tenant_secret: str = ""
    postfach_tenant_secret: str = ""

    ziele_mit_mandanten: Annotated[list[str], NoDecode] = ["kalender"]
    owner_sub: str = ""
    loeschantrag_bedenkzeit_tage: int = 7
    # Override per env CORS_ORIGINS="https://a,https://b", sonst Default greift.
    cors_origins: Annotated[list[str], NoDecode] = [
        "https://shell.home.arpa",
    ]

    @field_validator("cors_origins", "allowed_subs", "ziele_mit_mandanten", mode="before")
    @classmethod
    def _split_cors(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    def tenant_geheimnis(self, ziel: str) -> str:
        """Geheimnis des Zieldienstes, oder leer wenn er keines hat.

        Leer heisst hier nicht "kaputt", sondern "dieser Dienst kennt keine
        Mandanten". `nachrichten` ist genau so ein Fall: die Artikel sind fuer alle
        gleich, gewichtet werden die Themen in der Saganta-App, nicht in der Engine.
        Das Gate schickt dorthin deshalb bewusst keinen Mandanten.
        """
        return {
            "kalender": self.kalender_tenant_secret,
            "postfach": self.postfach_tenant_secret,
        }.get(ziel, "")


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
