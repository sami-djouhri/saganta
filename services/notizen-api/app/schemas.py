from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import FREIGABE_MODI, VERKNUEPFUNGS_TYPEN

# --- Notizbuecher --------------------------------------------------------


class NotizbuchAn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    farbe: str | None = Field(default=None, max_length=20)
    sortierung: int = 0
    # Gemeinsam: Notizen darin duerfen im Klartext liegen (sicht.py).
    # ``None`` beim Aendern: unveraendert lassen.
    gemeinsam: bool | None = None
    # Slug des Projekts, dem das Buch gehoert; ``None`` unveraendert, ``""`` loest.
    projekt: str | None = Field(default=None, max_length=120)


class NotizbuchAus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    farbe: str | None
    sortierung: int
    erstellt_am: datetime
    anzahl_notizen: int = 0
    gemeinsam: bool = False
    projekt: str | None = None
    # Verknuepfte Aufgaben ueber alle nicht archivierten Notizen des Buchs, fuer
    # den Ring je Buch; ``None``, wenn der Aufgaben-Dienst nicht antwortet.
    aufgaben_offen: int | None = None
    aufgaben_erledigt: int | None = None


# --- Verknuepfungen ------------------------------------------------------


class VerknuepfungAn(BaseModel):
    typ: str
    ref: str = Field(min_length=1, max_length=200)
    label: str = Field(default="", max_length=300)

    @field_validator("typ")
    @classmethod
    def _typ_bekannt(cls, v: str) -> str:
        if v not in VERKNUEPFUNGS_TYPEN:
            raise ValueError(f"Unbekannter Verknuepfungstyp: {v}")
        return v


class VerknuepfungAus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    typ: str
    ref: str
    label: str
    erstellt_am: datetime
    #: Nur bei Typ ``aufgabe``: ``offen``, ``erledigt`` oder ``fehlt`` (geloescht
    #: oder im Papierkorb). ``None``, wenn der Aufgaben-Dienst nicht antwortet.
    stand: str | None = None


# --- Anhaenge ------------------------------------------------------------


class AnhangAus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    dateiname: str
    mime: str
    groesse: int
    erstellt_am: datetime
    #: Datei im Geraet verschluesselt; echter Name und Typ in ``meta_chiffre``.
    chiffriert: bool = False
    meta_chiffre: str | None = None


# --- Notizen -------------------------------------------------------------

#: ``bis_erledigt``: abgelegt, sobald alle verknuepften Aufgaben erledigt sind.
Lebensdauer = Literal["dauerhaft", "bis_erledigt"]


class NotizAn(BaseModel):
    titel: str = Field(default="", max_length=300)
    inhalt: str = ""
    notizbuch_id: int | None = None
    tags: list[str] = Field(default_factory=list)
    angeheftet: bool = False
    archiviert: bool = False
    lebensdauer: Lebensdauer = "dauerhaft"
    # Eine Notiz, die in einer anderen App entsteht, kommt mit ihrem
    # Gegenstueck zur Welt: der Knopf „Notiz dazu" im Kalender, in den Aufgaben
    # und im ProjectDeck schickt beides in EINEM Aufruf.
    #
    # Der Grund ist nicht Bequemlichkeit, sondern dass es den Halbzustand
    # nicht geben darf. Zwei Aufrufe (erst anlegen, dann verknuepfen) koennen
    # zwischen sich abbrechen, und was dann bleibt, ist eine titellose Notiz
    # ohne Bezug in einem Bestand, in dem niemand sie sucht: die Gegenseite
    # findet sie nicht (keine Verknuepfung), und in der Notizen-App sieht sie
    # aus wie ein versehentlich angelegter leerer Eintrag. Hier laeuft beides
    # in einer Transaktion, also entsteht entweder beides oder nichts.
    verknuepfung: VerknuepfungAn | None = None
    # Private Notiz, im Geraet verschluesselt: dann bleiben titel/inhalt/tags
    # leer und ``chiffre`` traegt alles (Aufbau in krypto.py).
    chiffre: str | None = None
    herkunft: str | None = Field(default=None, max_length=60)
    # Kennung des Anlege-Auftrags (Warteschlange der App). Derselbe Schluessel
    # ein zweites Mal liefert die schon angelegte Notiz statt einer neuen.
    anlege_schluessel: str | None = Field(default=None, min_length=8, max_length=64)


class NotizPatch(BaseModel):
    titel: str | None = Field(default=None, max_length=300)
    inhalt: str | None = None
    notizbuch_id: int | None = None
    # Unterscheidet „kein Notizbuch" von „Feld nicht angefasst": ohne dieses
    # Flag koennte man eine Notiz nie wieder aus ihrem Notizbuch loesen.
    notizbuch_loesen: bool = False
    tags: list[str] | None = None
    angeheftet: bool | None = None
    archiviert: bool | None = None
    lebensdauer: Lebensdauer | None = None
    # Der Stand, von dem diese Aenderung ausgeht: das ``geaendert_am`` der
    # zuletzt geladenen Fassung. Weicht er vom Bestand ab, hat inzwischen ein
    # anderes Fenster oder Geraet gespeichert, und die Antwort ist 409 statt
    # stillem Ueberschreiben. Ohne das Feld bleibt es beim bisherigen
    # Verhalten (letzter gewinnt), damit aeltere Clients weiterschreiben.
    basis_geaendert_am: datetime | None = None
    # Neuer Inhalt einer privaten Notiz (oder: Notiz wird privat).
    chiffre: str | None = None
    # ``False`` macht eine private Notiz wieder offen; geht nur in einem
    # gemeinsamen Buch und nur mit Klartext im selben Aufruf.
    privat: bool | None = None
    # Erstes Speichern einer Bearbeitung: der bisherige Stand wird abgelegt,
    # auch wenn die Notiz keine zehn Minuten ruhte. Die App speichert laufend
    # selbst; ohne das Feld bekam eine frisch angelegte und gleich weiter
    # bearbeitete Notiz nie einen fruehen Stand.
    neuer_stand: bool = False


class ZaehlerAus(BaseModel):
    """Die vier Zaehler der Liste zum selben Filter, ueber den ganzen Bestand.
    ``offen`` ist ``null``, wenn der Aufgaben-Dienst nicht antwortet, ``heute``
    ohne ``heute_ab``."""

    alle: int
    offen: int | None
    angeheftet: int
    heute: int | None


class NotizKurzAus(BaseModel):
    """Listendarstellung, ohne den vollen Text, dafuer mit Ausschnitt."""

    id: int
    titel: str
    ausschnitt: str
    tags: list[str]
    notizbuch_id: int | None
    angeheftet: bool
    archiviert: bool
    lebensdauer: str = "dauerhaft"
    anzahl_anhaenge: int
    anzahl_verknuepfungen: int
    anzahl_freigaben: int
    erstellt_am: datetime
    geaendert_am: datetime
    #: Stand der verknuepften Aufgaben; ``None``, wenn der Aufgaben-Dienst
    #: nicht antwortet. Fehlende (geloeschte) zaehlen in keinem der beiden.
    aufgaben_offen: int | None = None
    aufgaben_erledigt: int | None = None
    #: Privat: titel/ausschnitt/tags sind leer, ``chiffre`` traegt den Inhalt.
    privat: bool = False
    chiffre: str | None = None
    herkunft: str | None = None


class NotizAus(BaseModel):
    id: int
    titel: str
    inhalt: str
    tags: list[str]
    notizbuch_id: int | None
    angeheftet: bool
    archiviert: bool
    lebensdauer: str = "dauerhaft"
    erstellt_am: datetime
    geaendert_am: datetime
    anhaenge: list[AnhangAus]
    verknuepfungen: list[VerknuepfungAus]
    freigaben: list["FreigabeAus"]
    #: Stand der verknuepften Aufgaben; ``None``, wenn der Aufgaben-Dienst
    #: nicht antwortet. Fehlende (geloeschte) zaehlen in keinem der beiden.
    aufgaben_offen: int | None = None
    aufgaben_erledigt: int | None = None
    privat: bool = False
    chiffre: str | None = None
    herkunft: str | None = None


# --- Freigaben -----------------------------------------------------------


class FreigabeAn(BaseModel):
    """Wunsch nach einem teilbaren Link.

    Bei ``modus='chiffriert'`` liefert der Browser das fertige Chiffrat mit;
    ``inhalt`` und ``titel`` der Notiz erreichen den Server dann nicht.
    """

    modus: Literal["offen", "chiffriert"] = "offen"
    ablauf_tage: int | None = Field(default=7, ge=1, le=365)
    max_abrufe: int | None = Field(default=None, ge=1, le=10000)
    # Nur Modus 'offen': der Server prueft es. Bei 'chiffriert' geht das
    # Passwort nie ueber die Leitung: daraus entsteht im Browser der Schluessel.
    passwort: str | None = Field(default=None, min_length=4, max_length=200)
    mit_anhaengen: bool = True

    # --- nur Modus 'chiffriert' -----------------------------------------
    chiffrat: str | None = None
    iv: str | None = Field(default=None, max_length=64)
    kdf_salz: str | None = Field(default=None, max_length=64)
    kdf_iterationen: int | None = Field(default=None, ge=10000, le=5_000_000)
    algo: str | None = Field(default=None, max_length=40)
    schluessel_quelle: Literal["fragment", "passwort"] | None = None

    @field_validator("modus")
    @classmethod
    def _modus_bekannt(cls, v: str) -> str:
        if v not in FREIGABE_MODI:
            raise ValueError(f"Unbekannter Freigabe-Modus: {v}")
        return v


class FreigabeAus(BaseModel):
    id: int
    merkmal: str
    modus: str
    zustand: str
    ablauf_am: datetime | None
    max_abrufe: int | None
    abrufe: int
    passwortgeschuetzt: bool
    mit_anhaengen: bool
    notiz_id: int | None
    notiz_titel: str
    erstellt_am: datetime
    letzter_abruf_am: datetime | None
    # Woher der Empfaenger seinen Schluessel nimmt. Steht hier, weil die
    # Oberflaeche es sonst nicht wissen KANN: bei 'fragment' liegt der
    # Schluessel ausschliesslich hinter dem # der Adresse, die beim Anlegen
    # einmal zu sehen war. Eine Liste, die davon nichts weiss, zeigt die Adresse
    # ohne diesen Teil und damit eine unvollstaendige, die wie eine
    # vollstaendige aussieht. Nie der Schluessel selbst, nur seine Herkunft.
    schluessel_quelle: str | None = None


# --- Oeffentlicher Pfad --------------------------------------------------


class OeffentlicherZustand(BaseModel):
    """Was ein Besucher sieht, *bevor* er die Notiz oeffnet.

    Bewusst arm an Angaben: kein Titel, kein Ausschnitt, kein Hinweis auf den
    Absender. Diese Antwort beantwortet nur die Frage „laesst sich das hier
    oeffnen, und was brauche ich dafuer?", der Inhalt kostet einen zweiten,
    ausdruecklichen Schritt.
    """

    modus: str
    zustand: str
    braucht_passwort: bool
    einmalig: bool
    verbleibende_abrufe: int | None
    ablauf_am: datetime | None
    schluessel_quelle: str | None
    algo: str | None
    kdf_salz: str | None
    kdf_iterationen: int | None


class OeffentlicherAnhang(BaseModel):
    id: int
    dateiname: str
    mime: str
    groesse: int


class OeffentlicherInhalt(BaseModel):
    modus: str
    titel: str
    # Genau eins von beiden ist gesetzt: 'offen' liefert Text, 'chiffriert'
    # liefert das Chiffrat, das nur der Empfaenger aufschliessen kann.
    inhalt: str | None = None
    chiffrat: str | None = None
    iv: str | None = None
    anhaenge: list[OeffentlicherAnhang] = Field(default_factory=list)
    verbleibende_abrufe: int | None = None
    einmalig: bool = False
    # Freigabe-Zugriffsschein fuer die Anhaenge dieses Abrufs (siehe
    # routes_oeffentlich): ohne ihn ist ein Anhang nicht erreichbar.
    anhang_schein: str | None = None


class OeffnenAn(BaseModel):
    passwort: str | None = Field(default=None, max_length=200)


NotizAus.model_rebuild()


class PapierkorbAus(BaseModel):
    """Eine geloeschte Notiz im Papierkorb (30 Tage)."""

    id: int
    titel: str
    geloescht_am: datetime
    #: Wie viele Anhaenge die Notiz hatte; sie kommen nicht mit zurueck.
    anhaenge: int = 0
    privat: bool = False
    chiffre: str | None = None



class StandKurzAus(BaseModel):
    """Ein frueherer Stand in der Liste: ohne Text, mit dessen Laenge."""

    id: int
    titel: str
    stand_vom: datetime
    zeichen: int
    #: Privater Stand: titel leer, zeichen ist die Laenge des Chiffrats.
    chiffre: str | None = None


class StandAus(BaseModel):
    id: int
    titel: str
    inhalt: str
    tags: list[str]
    stand_vom: datetime
    chiffre: str | None = None



class NotizVerweisAus(BaseModel):
    """Eine andere Notiz im Netz der angesehenen, mit Titel von jetzt."""

    id: int
    titel: str
    ausschnitt: str
    notizbuch_id: int | None
    archiviert: bool
    #: Privat: Titel und Ausschnitt leer, die Oberflaeche nimmt sie aus ihrem
    #: entschluesselten Bestand.
    privat: bool = False


class TextVerweisAus(BaseModel):
    """Ein ``[[Titel]]`` im Text und die Notiz, die er meint (``id`` None: gibt es nicht)."""

    text: str
    id: int | None


class NetzAus(BaseModel):
    verbunden: list[NotizVerweisAus]
    erwaehnt_in: list[NotizVerweisAus]
    verweist_auf: list[TextVerweisAus]


class TitelTreffer(BaseModel):
    id: int
    titel: str
    archiviert: bool


class GesamtKnoten(BaseModel):
    id: int
    titel: str
    notizbuch_id: int | None
    archiviert: bool
    angeheftet: bool
    grad: int
    offene_verweise: int
    privat: bool = False
    #: Leer bei privaten Notizen: deren Tags kennt nur das Geraet.
    tags: list[str] = []


class OffenerVerweis(BaseModel):
    """Ein ``[[Titel]]``, zu dem es keine Notiz gibt (seit 2026-12-06).

    Die Netzansicht zeichnet ihn als blassen Knoten, wie Obsidian eine Notiz,
    die erst angelegt werden muss. ``titel`` steht, wie er im Text steht.
    """

    von: int
    titel: str


class GesamtKante(BaseModel):
    """Eine Linie im Netz. Bei ``art`` "text" verweist ``a`` per ``[[ ]]`` auf ``b``."""

    a: int
    b: int
    art: str


class GesamtNetzAus(BaseModel):
    knoten: list[GesamtKnoten]
    kanten: list[GesamtKante]
    offene: list[OffenerVerweis] = []


class VerbindenAn(BaseModel):
    ids: list[int] = Field(min_length=2, max_length=20)


class VerbindenAus(BaseModel):
    neu: int
    vorhanden: int


class VerbundenAn(BaseModel):
    mit: int
