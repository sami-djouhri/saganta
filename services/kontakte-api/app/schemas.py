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


#: Arten je Liste. Die Oberflaechen zeigen sie als Wort an; ``sonst`` heisst
#: schlicht „Telefon“, „E-Mail“ oder „Adresse“.
TelefonArt = Literal["mobil", "privat", "arbeit", "sonst"]
MailArt = Literal["privat", "arbeit", "sonst"]
AdressArt = Literal["wohnung", "arbeit", "sonst"]


class _Eintrag(BaseModel):
    @field_validator("wert", mode="before", check_fields=False)
    @classmethod
    def _trimmen(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v


class Telefon(_Eintrag):
    art: TelefonArt = "sonst"
    wert: str = Field(min_length=1, max_length=50)


class Mail(_Eintrag):
    art: MailArt = "sonst"
    wert: str = Field(min_length=1, max_length=300)


class Adresse(_Eintrag):
    art: AdressArt = "sonst"
    wert: str = Field(min_length=1, max_length=300)


class Verweis(BaseModel):
    """Eine Webseite oder ein Profil. Nur http(s), sonst waere ein
    ``javascript:``-Link in der Oberflaeche ausfuehrbarer Code."""
    bezeichnung: str = Field(default="", max_length=80)
    url: str = Field(min_length=1, max_length=500, pattern=r"^https?://\S+$")

    @field_validator("bezeichnung", "url", mode="before")
    @classmethod
    def _trimmen(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v


class Beziehung(BaseModel):
    """„Schwester“, „Partner“, „Chefin“: zu einem anderen Kontakt oder nur mit Namen.

    ``name`` ist die Kopie beim Verknuepfen; verschwindet der andere Kontakt,
    bleibt lesbar, wer gemeint war. Die Gegenrichtung („ist Schwester von“)
    bildet die Oberflaeche aus den Beziehungen der anderen Kontakte.
    """
    art: str = Field(min_length=1, max_length=60)
    kontakt_id: str | None = Field(default=None, max_length=36)
    name: str = Field(default="", max_length=200)

    @field_validator("art", "name", mode="before")
    @classmethod
    def _trimmen(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v

    @model_validator(mode="after")
    def _wen(self) -> "Beziehung":
        if not self.kontakt_id and not self.name:
            raise ValueError("Beziehung braucht einen Kontakt oder einen Namen")
        return self


FELDER_STAND = 3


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
    #: Alle Nummern, Mails und Adressen. Das Einzelfeld davor bleibt der erste
    #: Eintrag (bei Adressen die Wohnung), so lesen aeltere Clients weiter mit.
    telefone: list[Telefon] | None = Field(default=None, max_length=10)
    emails: list[Mail] | None = Field(default=None, max_length=10)
    adressen: list[Adresse] | None = Field(default=None, max_length=5)
    links: list[Verweis] | None = Field(default=None, max_length=10)
    beziehungen: list[Beziehung] | None = Field(default=None, max_length=30)
    #: Welchen Stand der Felder der Client kennt (``FELDER_STAND``); fehlt = 1.
    felder_stand: int | None = Field(default=None, ge=1, le=99)

    @field_validator("telefon", "email", "adresse", "gruppe", "notiz", mode="before")
    @classmethod
    def _leer(cls, v: object) -> object:
        return _leer_zu_none(v)


#: Felder, die neben einem Chiffrat nicht im Klartext stehen duerfen.
KLARTEXT_FELDER = ("name", "telefon", "email", "adresse", "geburtstag", "jahrestage",
                   "gruppe", "notiz", "lat", "lon", "telefone", "emails", "adressen",
                   "links", "beziehungen")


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
    telefone: list[Telefon] = []
    emails: list[Mail] = []
    adressen: list[Adresse] = []
    links: list[Verweis] = []
    beziehungen: list[Beziehung] = []
    felder_stand: int = 1
    #: Kennung des Profilbilds (wechselt mit jedem neuen Bild), ``None`` = keins.
    #: Das Bild selbst holt ``GET /api/kontakte/{id}/bild``.
    bild_stand: str | None = None
    geloescht_am: datetime | None = None
    erstellt_am: datetime
    geaendert_am: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def privat(self) -> bool:
        """Verschluesselt: Name und Inhalt liegen nur im Chiffrat."""
        return self.chiffre is not None

    @field_validator("jahrestage", "termine", "spiegel", "telefone", "emails", "adressen",
                     "links", "beziehungen", mode="before")
    @classmethod
    def _liste(cls, v: object) -> object:
        return v or []

    @field_validator("felder_stand", mode="before")
    @classmethod
    def _stand(cls, v: object) -> object:
        return v or 1

    @model_validator(mode="after")
    def _altbestand(self) -> "KontaktAus":
        """Ein Kontakt von vor den Listen zeigt sein Einzelfeld als einzigen Eintrag."""
        if self.chiffre is None:
            if not self.telefone and self.telefon:
                self.telefone = [Telefon(wert=self.telefon)]
            if not self.emails and self.email:
                self.emails = [Mail(wert=self.email)]
            if not self.adressen and self.adresse:
                self.adressen = [Adresse(art="wohnung", wert=self.adresse)]
        return self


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


class Sammelauswahl(BaseModel):
    """Mehrere Kontakte auf einmal, fuer die Massenaktionen in Web und App."""
    ids: list[str] = Field(min_length=1, max_length=500)


class SammelErgebnis(BaseModel):
    #: Kennungen, die wirklich verschoben wurden. Fremde, unbekannte und schon
    #: verschobene fehlen hier, ohne dass die ganze Anfrage scheitert.
    ids: list[str]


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


class Bild(BaseModel):
    """Ein Profilbild: JPEG oder PNG als Base64, ODER das Chiffrat davon.

    Die Geraete verkleinern vor dem Hochladen (Kante 256 px). Der Deckel ist
    grosszuegig, damit auch ein PNG mit wenig Kompression durchgeht.
    """
    bild: str | None = Field(default=None, max_length=400_000)
    chiffre: str | None = Field(default=None, max_length=600_000)

    @model_validator(mode="after")
    def _eins(self) -> "Bild":
        if (self.bild is None) == (self.chiffre is None):
            raise ValueError("genau eins von bild und chiffre")
        return self
