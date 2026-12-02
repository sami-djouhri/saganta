from __future__ import annotations

from datetime import date, datetime

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator


def _leer_zu_none(v: object) -> object:
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


class Jahrestag(BaseModel):
    bezeichnung: str = Field(min_length=1, max_length=80)
    datum: date

    @field_validator("bezeichnung", mode="before")
    @classmethod
    def _trimmen(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v


class TerminVerweis(BaseModel):
    ref: str = Field(min_length=1, max_length=120)
    label: str = Field(default="", max_length=300)
    start: str | None = Field(default=None, max_length=40)


class Spiegelzeile(BaseModel):
    """Ein Tag eines verschluesselten Kontakts fuer den Kalender, ohne Jahr und Namen."""
    art: Literal["geburtstag", "jahrestag"]
    md: str = Field(pattern=r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")


class _Felder(BaseModel):
    telefon: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=300)
    adresse: str | None = Field(default=None, max_length=300)
    geburtstag: date | None = None
    jahrestage: list[Jahrestag] | None = Field(default=None, max_length=20)
    gruppe: str | None = Field(default=None, max_length=60)
    termine: list[TerminVerweis] | None = Field(default=None, max_length=50)
    notiz: str | None = Field(default=None, max_length=10000)
    #: Wohnort von Hand (beide oder keiner). ``null`` fuer beide = wieder aus
    #: der Adresse suchen.
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    #: Verschluesselter Inhalt (``sicht.py``). Gesetzt schliesst die
    #: Klartext-Felder aus; nur ``termine`` darf daneben stehen.
    chiffre: str | None = Field(default=None, max_length=64 * 1024)
    #: Vom Geraet gebildet, nur zusammen mit ``chiffre``.
    spiegel: list[Spiegelzeile] | None = Field(default=None, max_length=21)

    @field_validator("telefon", "email", "adresse", "gruppe", "notiz", mode="before")
    @classmethod
    def _leer(cls, v: object) -> object:
        return _leer_zu_none(v)


#: Felder, die neben einem Chiffrat nicht im Klartext stehen duerfen.
KLARTEXT_FELDER = ("name", "telefon", "email", "adresse", "geburtstag", "jahrestage",
                   "gruppe", "notiz", "lat", "lon")


class KontaktNeu(_Felder):
    name: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def _name_oder_chiffre(self) -> "KontaktNeu":
        if self.chiffre is None and not self.name:
            raise ValueError("name fehlt")
        if self.chiffre is not None and any(getattr(self, f) not in (None, []) for f in KLARTEXT_FELDER):
            raise ValueError("neben chiffre steht kein Klartext")
        return self
    #: Kennung der Quelle, macht das Anlegen wiederholbar: ``app:<hex>`` fuer einen
    #: Eintrag aus dem Postausgang der App, ``telefon:<hex>`` fuer einen Kontakt aus
    #: dem Telefonbuch. ``kalender:`` bleibt dem Umzug vorbehalten.
    herkunft: str | None = Field(default=None, pattern=r"^(app|telefon):[0-9a-f]{8,56}$")

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v


class KontaktAenderung(_Felder):
    """Nur gesetzte Felder werden geschrieben; ``null`` leert ein Feld."""
    name: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def _nicht_gemischt(self) -> "KontaktAenderung":
        gesetzt = self.model_fields_set
        if "chiffre" in gesetzt and gesetzt & set(KLARTEXT_FELDER):
            raise ValueError("neben chiffre steht kein Klartext")
        if "spiegel" in gesetzt and "chiffre" not in gesetzt:
            raise ValueError("spiegel nur zusammen mit chiffre")
        return self

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v


class KontaktAus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str = ""
    telefon: str | None = None
    email: str | None = None
    adresse: str | None = None
    geburtstag: date | None = None
    jahrestage: list[Jahrestag] = []
    gruppe: str | None = None
    termine: list[TerminVerweis] = []
    notiz: str | None = None
    herkunft: str | None = None
    lat: float | None = None
    lon: float | None = None
    ort_stand: str | None = None
    ort_genauigkeit: str | None = None
    chiffre: str | None = None
    spiegel: list[Spiegelzeile] = []
    geloescht_am: datetime | None = None
    erstellt_am: datetime
    geaendert_am: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def privat(self) -> bool:
        """Verschluesselt: Name und Inhalt liegen nur im Chiffrat."""
        return self.chiffre is not None

    @field_validator("jahrestage", "termine", "spiegel", mode="before")
    @classmethod
    def _liste(cls, v: object) -> object:
        return v or []


class KontaktListe(BaseModel):
    kontakte: list[KontaktAus]
    #: ``False``, wenn der Kalender den letzten Stand noch nicht hat.
    kalender_aktuell: bool = True


class Anstehend(BaseModel):
    kontakt_id: str
    name: str
    art: str  # "geburtstag" | "jahrestag"
    bezeichnung: str
    datum: date
    in_tagen: int
    #: Alter bzw. wievielter Jahrestag (0 im Jahr des Ereignisses selbst).
    zahl: int


class UmzugErgebnis(BaseModel):
    gefunden: int
    uebernommen: int
    schon_da: int


class Ort(BaseModel):
    """Ein Kontakt als Punkt auf der Karte, nur was die Karte zeigt."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    adresse: str | None = None
    gruppe: str | None = None
    lat: float
    lon: float
    ort_genauigkeit: str | None = None


class KontaktChiffre(BaseModel):
    """Ein verschluesselter Kontakt fuer die Karte: oeffnen kann ihn nur das Geraet."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    chiffre: str


class Orte(BaseModel):
    orte: list[Ort]
    #: Verschluesselte Kontakte; ob und wo sie wohnen, sieht erst das Geraet.
    verschluesselt: list[KontaktChiffre] = []
    #: Kontakte mit Adresse, deren Ort die Adresssuche nicht kennt.
    nicht_gefunden: int = 0
    #: Kontakte mit Adresse, die noch nicht gesucht wurden (Adresssuche weg).
    offen: int = 0


class OrtAnfrage(BaseModel):
    """Eine Adresse, die aufgeloest werden soll. Wird weder gespeichert noch protokolliert."""
    adresse: str = Field(min_length=3, max_length=300)


class OrtFund(BaseModel):
    gefunden: bool
    lat: float | None = None
    lon: float | None = None
    #: ``adresse`` (Hausnummer), ``strasse`` oder ``ort``.
    genauigkeit: str | None = None


class Fundtermin(BaseModel):
    """Ein Termin zum Verknuepfen, aus dem Kalender."""
    ref: str
    label: str
    start: str | None = None


class KontaktVerweis(BaseModel):
    """Welcher Kontakt einen Termin traegt. Nur die Kennung: der Name ist privat."""
    id: str
    privat: bool
    #: Nur bei unverschluesselten Kontakten, sonst leer.
    name: str = ""
