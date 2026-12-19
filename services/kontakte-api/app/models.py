"""Ein Kontakt: Name, Wege zu ihm, seine Tage und woran er haengt.

Seit 2026-11-07 der eine Ort fuer Kontakte (vorher die Tabelle ``contacts`` im
Kalender, von dort mit denselben Kennungen umgezogen). Der Kalender bekommt nach
jeder Aenderung den Stand der Geburtstage und Jahrestage gespiegelt
(``abgleich.py``) und erinnert daran.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import JSON, BigInteger, Date, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def jetzt() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def neue_kennung() -> str:
    return str(uuid.uuid4())


class Kontakt(Base):
    __tablename__ = "kontakte"
    __table_args__ = (
        Index("ix_kontakte_owner_name", "owner_sub", "name"),
        # Umzugskennung (``kalender:<id>``): eindeutig je Mandant, damit ein
        # zweiter Umzug nichts doppelt anlegt.
        Index("uq_kontakte_herkunft", "owner_sub", "herkunft", unique=True),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=neue_kennung)
    owner_sub: Mapped[str] = mapped_column(String(128), index=True)
    name: Mapped[str] = mapped_column(String(200))
    telefon: Mapped[str | None] = mapped_column(String(50), nullable=True)
    email: Mapped[str | None] = mapped_column(String(300), nullable=True)
    adresse: Mapped[str | None] = mapped_column(String(300), nullable=True)
    #: Wohnort auf der Karte (``orte.py``). Aus der Adresse ueber die
    #: Offline-Adresssuche aufgeloest oder von Hand gesetzt.
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    #: ``None`` = noch nicht gesucht, ``gefunden``, ``nicht_gefunden``, ``hand``.
    ort_stand: Mapped[str | None] = mapped_column(String(16), nullable=True)
    #: ``adresse`` (Hausnummer), ``strasse``, ``ort`` oder ``hand``.
    ort_genauigkeit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    geburtstag: Mapped[date | None] = mapped_column(Date, nullable=True)
    jahrestage: Mapped[list | None] = mapped_column(JSON, nullable=True)
    gruppe: Mapped[str | None] = mapped_column(String(60), nullable=True)
    #: Verknuepfte Termine, ``[{"ref": "<event-id>", "label": "...", "start": "..."}]``.
    #: Die Beschriftung ist eine Kopie, wie in der notizen-api: benennt jemand
    #: den Termin um, bleibt lesbar, worauf sich der Kontakt bezog.
    termine: Mapped[list | None] = mapped_column(JSON, nullable=True)
    notiz: Mapped[str | None] = mapped_column(Text, nullable=True)
    herkunft: Mapped[str | None] = mapped_column(String(64), nullable=True)
    chiffre: Mapped[str | None] = mapped_column(Text, nullable=True)
    spiegel: Mapped[list | None] = mapped_column(JSON, nullable=True)
    telefone: Mapped[list | None] = mapped_column(JSON, nullable=True)
    emails: Mapped[list | None] = mapped_column(JSON, nullable=True)
    adressen: Mapped[list | None] = mapped_column(JSON, nullable=True)
    #: ``[{"bezeichnung": "Blog", "url": "https://..."}]``
    links: Mapped[list | None] = mapped_column(JSON, nullable=True)
    #: ``[{"art": "Schwester", "kontakt_id": "<id>" | null, "name": "..."}]``
    beziehungen: Mapped[list | None] = mapped_column(JSON, nullable=True)
    #: Profilbild: Base64 (JPEG/PNG) oder, bei verschluesseltem Kontakt, das
    #: Chiffrat davon. Eigene Spalte, damit die Liste es nicht mitschleppt.
    bild: Mapped[str | None] = mapped_column(Text, nullable=True)
    #: Wechselt mit jedem Bild; die Geraete halten das Bild unter dieser Kennung vor.
    bild_stand: Mapped[str | None] = mapped_column(String(16), nullable=True)
    #: Hoechster Stand der Felder, mit dem der Kontakt geschrieben wurde (``schemas.FELDER_STAND``).
    felder_stand: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: Papierkorb: gesetzt = geloescht, nach ``papierkorb_tage`` endgueltig weg.
    geloescht_am: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    erstellt_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt)
    geaendert_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt, onupdate=jetzt)


class KontaktTresor(Base):
    """Die verpackten Schluessel eines Kontos (``routes_tresor.py``).

    Der Kontakt-Schluessel (KK) liegt hier ausschliesslich unter dem
    Tagebuch-Schluessel verpackt; den oeffnet nur, wer die Passphrase oder den
    Notfallzettel hat. Der private Einwurf-Schluessel liegt unter KK. Der
    Dienst kann aus keinem dieser Felder etwas oeffnen, er braucht nur
    ``einwurf_pub``, um Klartext zu versiegeln.
    """
    __tablename__ = "kontakt_tresore"

    owner_sub: Mapped[str] = mapped_column(String(128), primary_key=True)
    kk_wrap: Mapped[str] = mapped_column(String(200))
    kk_iv: Mapped[str] = mapped_column(String(40))
    einwurf_pub: Mapped[str] = mapped_column(String(400))
    einwurf_priv: Mapped[str] = mapped_column(String(800))
    einwurf_priv_iv: Mapped[str] = mapped_column(String(40))
    erstellt_am: Mapped[datetime] = mapped_column(DateTime, default=jetzt)


class AbgleichOffen(Base):
    """Merker: der Kalender hat den letzten Stand dieses Mandanten nicht bekommen.

    Faellt der Kalender beim Speichern aus, bleibt der Kontakt gespeichert, und
    der Abgleich wird nachgeholt (naechste Aenderung oder Hintergrundlauf).
    Ohne den Merker fehlte der neue Geburtstag im Kalender, ohne dass es jemand
    merkt: ein fehlender Termin sieht aus wie kein Termin.
    """
    __tablename__ = "abgleich_offen"

    owner_sub: Mapped[str] = mapped_column(String(128), primary_key=True)
    email: Mapped[str] = mapped_column(String(300), default="")
    seit: Mapped[datetime] = mapped_column(DateTime, default=jetzt)
    fehler: Mapped[str] = mapped_column(String(300), default="")
    #: Stand (time_ns) des juengsten gescheiterten Versuchs. Ein Erfolg mit
    #: kleinerem Stand darf den Merker nicht loeschen.
    stand: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
