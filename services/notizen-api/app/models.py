"""Datenmodell.

Jede Tabelle traegt ``owner_sub``. Das ist keine Doppelung der Beziehung
Notiz→Notizbuch, sondern Absicht: so kann *jede* Abfrage direkt auf den
Mandanten filtern, ohne vorher joinen zu muessen. Ein vergessener Join ist die
haeufigste Art, aus Mandantentrennung ein Leck zu machen.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .util import jetzt

# Verknuepfbare Gegenstuecke. Der Dienst speichert nur Typ + Kennung + Beschriftung
# und faellt damit *nicht* in eine Abhaengigkeit zu Kalender, ProjectDeck oder
# Briefkasten: aufgeloest wird im BFF, der die Quellen ohnehin kennt. Ein neuer
# Typ kostet hier nichts ausser einem Eintrag.
VERKNUEPFUNGS_TYPEN = {
    "termin",   # Kalender-Event (uuid)
    "aufgabe",  # Aufgabe im Aufgaben-Dienst (uuid), seit 05.11. auch Projektaufgaben
    "ziel",     # Kalender-Goal
    "projekt",  # ProjectDeck-Projekt (slug)
    "kontakt",  # Kalender-Kontakt
    "brief",    # Briefkasten-Brief
}

FREIGABE_MODI = {"offen", "chiffriert"}


class Notizbuch(Base):
    __tablename__ = "notizbuecher"
    __table_args__ = (UniqueConstraint("owner_sub", "name", name="uq_notizbuch_owner_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_sub: Mapped[str] = mapped_column(String(128), index=True)
    name: Mapped[str] = mapped_column(String(120))
    farbe: Mapped[str | None] = mapped_column(String(20), default=None)
    sortierung: Mapped[int] = mapped_column(Integer, default=0)
    gemeinsam: Mapped[bool] = mapped_column(Boolean, default=False)
    projekt: Mapped[str | None] = mapped_column(String(120), default=None, index=True)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt)
    geaendert_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt, onupdate=jetzt)

    notizen: Mapped[list["Notiz"]] = relationship(back_populates="notizbuch")


class Notiz(Base):
    __tablename__ = "notizen"
    __table_args__ = (
        # Ein wiederholtes Anlegen (Antwort abgerissen, die Warteschlange der
        # App schickt nochmal) trifft dieselbe Zeile statt eine zweite anzulegen.
        Index("uq_notizen_anlege_schluessel", "owner_sub", "anlege_schluessel", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_sub: Mapped[str] = mapped_column(String(128), index=True)
    notizbuch_id: Mapped[int | None] = mapped_column(
        ForeignKey("notizbuecher.id", ondelete="SET NULL"), default=None, index=True
    )
    titel: Mapped[str] = mapped_column(String(300), default="")
    inhalt: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(String(400), default="")
    angeheftet: Mapped[bool] = mapped_column(Boolean, default=False)
    archiviert: Mapped[bool] = mapped_column(Boolean, default=False)
    # ``dauerhaft`` oder ``bis_erledigt``: dann legt der Dienst die Notiz ab
    # (archiviert), sobald alle verknuepften Aufgaben erledigt sind (``ablegen.py``).
    lebensdauer: Mapped[str] = mapped_column(String(20), default="dauerhaft")
    privat: Mapped[bool] = mapped_column(Boolean, default=False)
    chiffre: Mapped[str | None] = mapped_column(Text, default=None)
    # Wer die Notiz angelegt hat, wenn es nicht der Mensch selbst war (etwa
    # "Assistent" im gemeinsamen Buch). Eine sichtbare Angabe, keine Pruefung.
    herkunft: Mapped[str | None] = mapped_column(String(60), default=None)
    anlege_schluessel: Mapped[str | None] = mapped_column(String(64), default=None)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt)
    geaendert_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt, onupdate=jetzt)

    notizbuch: Mapped[Notizbuch | None] = relationship(back_populates="notizen")
    anhaenge: Mapped[list["Anhang"]] = relationship(
        back_populates="notiz", cascade="all, delete-orphan"
    )
    verknuepfungen: Mapped[list["Verknuepfung"]] = relationship(
        back_populates="notiz", cascade="all, delete-orphan"
    )
    freigaben: Mapped[list["Freigabe"]] = relationship(back_populates="notiz")
    staende: Mapped[list["NotizStand"]] = relationship(cascade="all, delete-orphan")


class Anhang(Base):
    __tablename__ = "anhaenge"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_sub: Mapped[str] = mapped_column(String(128), index=True)
    notiz_id: Mapped[int] = mapped_column(
        ForeignKey("notizen.id", ondelete="CASCADE"), index=True
    )
    dateiname: Mapped[str] = mapped_column(String(200))
    mime: Mapped[str] = mapped_column(String(100))
    groesse: Mapped[int] = mapped_column(Integer, default=0)
    # Name in der Ablage, eine UUID, nie der hochgeladene Dateiname. Damit ist
    # der Pfad unabhaengig davon, was im Namen steht.
    ablage: Mapped[str] = mapped_column(String(80), unique=True)
    pruefsumme: Mapped[str] = mapped_column(String(64), default="")
    # Bei privaten Notizen ist die Datei im Geraet verschluesselt (IV + Chiffrat),
    # Name und Typ stehen dann nur in ``meta_chiffre``; ``dateiname`` und
    # ``mime`` tragen Platzhalter.
    chiffriert: Mapped[bool] = mapped_column(Boolean, default=False)
    meta_chiffre: Mapped[str | None] = mapped_column(Text, default=None)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt)

    notiz: Mapped[Notiz] = relationship(back_populates="anhaenge")


class Verknuepfung(Base):
    __tablename__ = "verknuepfungen"
    __table_args__ = (
        UniqueConstraint("notiz_id", "typ", "ref", name="uq_verknuepfung_notiz_ziel"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_sub: Mapped[str] = mapped_column(String(128), index=True)
    notiz_id: Mapped[int] = mapped_column(
        ForeignKey("notizen.id", ondelete="CASCADE"), index=True
    )
    typ: Mapped[str] = mapped_column(String(20), index=True)
    ref: Mapped[str] = mapped_column(String(200), index=True)
    # Beschriftung zum Zeitpunkt des Verknuepfens. Bewusst eine Kopie: benennt
    # jemand den Termin um, zeigt die Notiz weiter, worauf sie sich bezog, und
    # die Liste bleibt lesbar, auch wenn die Quelle gerade nicht erreichbar ist.
    label: Mapped[str] = mapped_column(String(300), default="")
    erstellt_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt)

    notiz: Mapped[Notiz] = relationship(back_populates="verknuepfungen")


class Freigabe(Base):
    """Ein teilbarer Link auf eine Notiz.

    Zwei Betriebsarten, und der Unterschied ist grundsaetzlich:

    * ``offen``, der Link zeigt die Notiz *live*. Aendert sich die Notiz,
      aendert sich, was der Empfaenger sieht. Der Server kann mitlesen.
    * ``chiffriert``, der Link traegt einen *Schnappschuss* als Chiffrat. Der
      Schluessel entsteht im Browser und erreicht den Server nie (er steht im
      URL-Fragment, das nicht mitgesendet wird, oder wird aus einem Passwort
      abgeleitet). Der Server kann nicht mitlesen, und deshalb kann er auch
      nicht live spiegeln, eine spaetere Aenderung der Notiz erreicht diesen
      Link nicht mehr.
    """

    __tablename__ = "freigaben"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    merkmal: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    owner_sub: Mapped[str] = mapped_column(String(128), index=True)
    # SET NULL statt CASCADE: ein verschluesselter Schnappschuss soll die
    # Loeschung der Notiz ueberleben duerfen. Offene Freigaben laufen dann ins
    # Leere und melden das ehrlich (410), statt auf eine fremde Zeile zu zeigen.
    notiz_id: Mapped[int | None] = mapped_column(
        ForeignKey("notizen.id", ondelete="SET NULL"), default=None, index=True
    )
    modus: Mapped[str] = mapped_column(String(20), default="offen")

    # --- nur bei modus='chiffriert' -------------------------------------
    chiffrat: Mapped[str | None] = mapped_column(Text, default=None)
    iv: Mapped[str | None] = mapped_column(String(64), default=None)
    kdf_salz: Mapped[str | None] = mapped_column(String(64), default=None)
    kdf_iterationen: Mapped[int | None] = mapped_column(Integer, default=None)
    algo: Mapped[str | None] = mapped_column(String(40), default=None)
    # 'fragment' = Schluessel steht hinter dem # der Adresse;
    # 'passwort'  = Empfaenger leitet ihn aus einem vereinbarten Passwort ab.
    schluessel_quelle: Mapped[str | None] = mapped_column(String(20), default=None)

    # --- nur bei modus='offen' ------------------------------------------
    passwort_hash: Mapped[str | None] = mapped_column(String(64), default=None)
    passwort_salz: Mapped[str | None] = mapped_column(String(32), default=None)
    mit_anhaengen: Mapped[bool] = mapped_column(Boolean, default=True)

    # --- Lebenszyklus ----------------------------------------------------
    ablauf_am: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    max_abrufe: Mapped[int | None] = mapped_column(Integer, default=None)
    abrufe: Mapped[int] = mapped_column(Integer, default=0)
    fehlversuche: Mapped[int] = mapped_column(Integer, default=0)
    widerrufen_am: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    letzter_abruf_am: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    notiz_titel_kopie: Mapped[str] = mapped_column(String(300), default="")
    erstellt_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt)

    notiz: Mapped[Notiz | None] = relationship(back_populates="freigaben")

    # --- abgeleiteter Zustand -------------------------------------------
    @property
    def verbraucht(self) -> bool:
        return self.max_abrufe is not None and self.abrufe >= self.max_abrufe

    @property
    def abgelaufen(self) -> bool:
        return self.ablauf_am is not None and self.ablauf_am <= jetzt()

    @property
    def gesperrt(self) -> bool:
        """Zu oft falsches Passwort, die Freigabe macht dicht."""
        from .config import settings

        return self.fehlversuche >= settings.freigabe_max_fehlversuche

    def zustand(self) -> str:
        if self.widerrufen_am is not None:
            return "widerrufen"
        if self.gesperrt:
            return "gesperrt"
        if self.abgelaufen:
            return "abgelaufen"
        if self.verbraucht:
            return "verbraucht"
        if self.modus == "offen" and self.notiz_id is None:
            return "quelle_weg"
        return "aktiv"


class Papierkorb(Base):
    """Geloeschte Notizen, 30 Tage wiederherstellbar (seit 2026-11-07).

    Eine eigene Tabelle statt einer Loeschmarke an `notizen`: so muss keine
    der vielen Leserouten (Liste, Suche, Verknuepfte, oeffentliche Freigaben)
    lernen, Geloeschtes auszublenden. Eine vergessene Stelle haette sonst eine
    geloeschte Notiz weiter lesbar gelassen, im schlimmsten Fall ueber einen
    oeffentlichen Link. Hier liegt eine Kopie als JSON; die Notiz selbst wird
    wie zuvor geloescht. Anhaenge kommen nicht mit zurueck (ihre Dateien sind weg).
    """

    __tablename__ = "papierkorb"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_sub: Mapped[str] = mapped_column(String(128), index=True)
    alte_id: Mapped[int] = mapped_column(Integer)
    titel: Mapped[str] = mapped_column(String(300), default="")
    daten: Mapped[str] = mapped_column(Text)
    geloescht_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt, index=True)



class NotizStand(Base):
    """Fruehere Staende einer Notiz, hoechstens fuenf je Notiz (seit 2026-11-14).

    Abgelegt wird der Stand **vor** einer Aenderung an Titel, Text oder Tags,
    und nur, wenn er seit mindestens ``STAND_RUHE_MINUTEN`` unveraendert war.
    Die Ruhezeit ist der Kern: wer zehnmal hintereinander speichert, haette
    sonst nach dem fuenften Mal den Stand von vor der Sitzung verloren, und
    genau den will man zurueck, wenn man sich verschrieben hat. So bleibt je
    Arbeitssitzung der Stand davor.

    CASCADE an der Notiz: eine geloeschte Notiz nimmt ihre Staende mit. Der
    Papierkorb haelt eine eigene Kopie des letzten Stands.
    """

    __tablename__ = "notiz_staende"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_sub: Mapped[str] = mapped_column(String(128), index=True)
    notiz_id: Mapped[int] = mapped_column(
        ForeignKey("notizen.id", ondelete="CASCADE"), index=True
    )
    titel: Mapped[str] = mapped_column(String(300), default="")
    inhalt: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(String(400), default="")
    # Stand einer privaten Notiz: nur verschluesselt, die Spalten oben leer.
    chiffre: Mapped[str | None] = mapped_column(Text, default=None)
    # Wann dieser Stand gespeichert worden war, also ``geaendert_am`` der Notiz
    # zu dem Zeitpunkt. Das zeigt die Oberflaeche, nicht den Moment der Ablage.
    stand_vom: Mapped[datetime] = mapped_column(DateTime)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt)


class NotizVerweis(Base):
    """Zwei Notizen, von Hand miteinander verbunden (seit 2026-11-20).

    Ungerichtet: gespeichert wird jedes Paar genau einmal, die kleinere Kennung
    in ``a_id``. So kann es nicht zwei Zeilen fuer dieselbe Verbindung geben,
    von denen beim Loesen nur eine faellt.

    Eine eigene Tabelle statt eines siebten Typs ``notiz`` in
    ``verknuepfungen``: dort zeigt ``ref`` auf etwas ausserhalb des Dienstes
    und haengt an keinem Fremdschluessel. Eine geloeschte Zielnotiz liesse
    einen Verweis ins Leere stehen, und eine aus dem Papierkorb geholte bekaeme
    eine neue Kennung, auf die nichts mehr zeigt. Hier faellt die Zeile per
    CASCADE mit jeder der beiden Notizen.

    ``[[Titel]]`` im Text braucht keine Zeile: diese Verweise werden beim Lesen
    aus dem Text bestimmt (``routes_netz``), sonst gaebe es zwei Wahrheiten.
    """

    __tablename__ = "notiz_verweise"
    __table_args__ = (UniqueConstraint("a_id", "b_id", name="uq_notiz_verweis_paar"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_sub: Mapped[str] = mapped_column(String(128), index=True)
    a_id: Mapped[int] = mapped_column(ForeignKey("notizen.id", ondelete="CASCADE"), index=True)
    b_id: Mapped[int] = mapped_column(ForeignKey("notizen.id", ondelete="CASCADE"), index=True)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt)


class NotizTresor(Base):
    """Der Notiz-Schluessel eines Kontos, verpackt (seit 2026-11-22).

    Der Dienst kann nichts hiervon oeffnen. ``nk_wrap`` ist der Notiz-
    Schluessel (NK, 32 Byte), mit AES-GCM unter dem Datenschluessel des
    Tagebuchs verschluesselt; den oeffnet nur, wer die Tagebuch-Passphrase oder
    den Notfallzettel hat. So gibt es eine Passphrase fuer beides, und doch
    oeffnet der Notiz-Schluessel allein kein Tagebuch.

    ``einwurf_pub`` ist der oeffentliche Teil eines P-256-Schluesselpaars.
    Damit versiegelt der Dienst, was im Klartext ankommt (``Notiz dazu`` aus
    einer anderen App, aeltere Clients, der Bestand beim Einrichten), ohne es
    danach wieder lesen zu koennen. Der private Teil liegt unter NK.
    """

    __tablename__ = "notiz_tresore"

    owner_sub: Mapped[str] = mapped_column(String(128), primary_key=True)
    nk_wrap: Mapped[str] = mapped_column(String(200))
    nk_iv: Mapped[str] = mapped_column(String(40))
    einwurf_pub: Mapped[str] = mapped_column(String(400))
    einwurf_priv: Mapped[str] = mapped_column(String(800))
    einwurf_priv_iv: Mapped[str] = mapped_column(String(40))
    erstellt_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt)


# -- Keine Kennung zweimal, solange der Papierkorb sie haelt -------------------
# SQLite ohne AUTOINCREMENT vergibt max(id)+1. Wird die hoechste Notiz
# geloescht und danach eine neue angelegt, bekommt sie genau diese Kennung. Der
# Papierkorb merkt sich aber Kennungen (`alte_id`, und in `daten.verbunden` die
# verbundenen Notizen): holt man eine Notiz zurueck, die mit der geloeschten
# verbunden war, haengte sie sich still an die fremde neue. Gleiche Loesung wie
# im Lager (lager 61ee65f): beim Anlegen zaehlt die hoechste Kennung im Korb mit,
# statt die Tabelle mit AUTOINCREMENT neu zu bauen. Nach 30 Tagen faellt der
# Eintrag und gibt seine Kennung frei.

from sqlalchemy import event, text  # noqa: E402


def _kennung_nicht_wiedervergeben(mapper, connection, ziel) -> None:
    if ziel.id is not None or connection.dialect.name != "sqlite":
        return
    korb = connection.execute(text(
        "SELECT MAX(m) FROM ("
        " SELECT MAX(alte_id) AS m FROM papierkorb"
        " UNION ALL SELECT MAX(CAST(v.value AS INTEGER)) FROM papierkorb,"
        " json_each(papierkorb.daten, '$.verbunden') AS v)"
    )).scalar() or 0
    if not korb:
        return
    hoch = connection.execute(text("SELECT MAX(id) FROM notizen")).scalar() or 0
    if korb > hoch:
        ziel.id = korb + 1


event.listen(Notiz, "before_insert", _kennung_nicht_wiedervergeben)
