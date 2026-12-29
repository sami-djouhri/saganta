"""Vertrag an der Schnittstelle: verpackte Schluessel hinein, verpackte hinaus."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from .config import settings


class TresorAn(BaseModel):
    """Die verpackten Schluessel, wie der Browser sie beim Einrichten erzeugt."""

    kdf: str = Field(default="PBKDF2-SHA256", max_length=32)
    # Untergrenze statt freier Wahl: eine Rundenzahl, die der Browser
    # vorschlaegt, kann ein veraenderter Browser auch auf 1 setzen. Der Server
    # kann die Ableitung nicht nachrechnen, aber er kann Unsinn ablehnen.
    # 310.000 ist die OWASP-Empfehlung fuer PBKDF2-HMAC-SHA256 (Stand 2026),
    # dieselbe Zahl steht in krypto.ts der Notizen-App.
    kdf_iterationen: int = Field(ge=310_000, le=10_000_000)

    salz_passphrase: str = Field(min_length=1, max_length=64)
    wrap_passphrase: str = Field(min_length=1, max_length=settings.tresor_max_feld_bytes)
    wrap_passphrase_iv: str = Field(min_length=1, max_length=32)

    salz_wiederherstellung: str = Field(min_length=1, max_length=64)
    wrap_wiederherstellung: str = Field(min_length=1, max_length=settings.tresor_max_feld_bytes)
    wrap_wiederherstellung_iv: str = Field(min_length=1, max_length=32)


class PassphraseAn(BaseModel):
    """Nur der Passphrase-Zweig, fuer den Wechsel des Passworts.

    Der Wiederherstellungs-Zweig bleibt dabei unberuehrt. Wer die Passphrase
    wechselt, soll nicht nebenbei seinen ausgedruckten Notfallzettel entwerten,
    ohne es zu merken.
    """

    kdf: str = Field(default="PBKDF2-SHA256", max_length=32)
    kdf_iterationen: int = Field(ge=310_000, le=10_000_000)
    salz_passphrase: str = Field(min_length=1, max_length=64)
    wrap_passphrase: str = Field(min_length=1, max_length=settings.tresor_max_feld_bytes)
    wrap_passphrase_iv: str = Field(min_length=1, max_length=32)


class TresorAus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kdf: str
    kdf_iterationen: int
    salz_passphrase: str
    wrap_passphrase: str
    wrap_passphrase_iv: str
    salz_wiederherstellung: str
    wrap_wiederherstellung: str
    wrap_wiederherstellung_iv: str
    erstellt_am: datetime
    geaendert_am: datetime
