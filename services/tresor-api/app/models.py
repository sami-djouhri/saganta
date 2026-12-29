"""Datenmodell des Tresor-Dienstes: die verpackten Schluessel, sonst nichts.

Der Tresor ist die Wurzel fuer Tagebuch-, Notizen- und Kontakt-Tresor (eine
Passphrase fuer alle drei). Er lag bis zum Stilllegen des Tagebuchs im
tagebuch-api; dieser Dienst hat dieselbe Tabelle in derselben Form, damit das
Kopieren eine Zeile fuer Zeile pruefbare Abschrift ist und keine Umrechnung.
"""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def jetzt() -> datetime:
    return datetime.now(timezone.utc)


class Tresor(Base):
    """Die verpackten Schluessel eines Mandanten.

    Es gibt genau einen Datenschluessel (DEK) je Konto, und er liegt hier
    ausschliesslich verpackt: einmal unter der Passphrase, einmal unter dem
    Wiederherstellungsschluessel. Beide oeffnen denselben DEK.

    Das ist der Grund, warum ein Passphrasenwechsel nichts kostet: es wird nur
    das eine Paket neu verschnuert, nicht der Bestand neu verschluesselt. Und es
    ist der Grund, warum ein vergessenes Passwort nicht das Ende ist, solange
    der Wiederherstellungsschluessel existiert.

    Der Server kann aus keinem dieser Felder den DEK gewinnen. Er sieht Salz,
    Rundenzahl und zwei Chiffrate.
    """

    __tablename__ = "tresore"

    owner_sub: Mapped[str] = mapped_column(String(128), primary_key=True)

    #: Ableitungsverfahren, heute PBKDF2-SHA256. Steht als Text da, damit ein
    #: spaeterer Wechsel (etwa auf Argon2id) am Bestand erkennbar ist, statt
    #: stillschweigend anders gerechnet zu werden.
    kdf: Mapped[str] = mapped_column(String(32), nullable=False, default="PBKDF2-SHA256")
    kdf_iterationen: Mapped[int] = mapped_column(Integer, nullable=False)

    #: Passphrase-Zweig
    salz_passphrase: Mapped[str] = mapped_column(String(64), nullable=False)
    wrap_passphrase: Mapped[str] = mapped_column(Text, nullable=False)
    wrap_passphrase_iv: Mapped[str] = mapped_column(String(32), nullable=False)

    #: Wiederherstellungs-Zweig. Gleiches Verfahren, anderes Salz, anderer
    #: Einmalwert. Dasselbe Salz fuer beide Zweige waere kein sofortiger Bruch,
    #: aber es verknuepfte zwei Geheimnisse ohne Not.
    salz_wiederherstellung: Mapped[str] = mapped_column(String(64), nullable=False)
    wrap_wiederherstellung: Mapped[str] = mapped_column(Text, nullable=False)
    wrap_wiederherstellung_iv: Mapped[str] = mapped_column(String(32), nullable=False)

    erstellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=jetzt)
    geaendert_am: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=jetzt, onupdate=jetzt
    )
