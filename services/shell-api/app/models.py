from datetime import date, datetime, timezone

from sqlalchemy import JSON, Date, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserSettings(Base):
    __tablename__ = "user_settings"

    sub: Mapped[str] = mapped_column(String(128), primary_key=True)
    theme: Mapped[str] = mapped_column(String(16), default="auto")
    locale: Mapped[str] = mapped_column(String(8), default="de-DE")
    pinned_apps: Mapped[list[str]] = mapped_column(JSON, default=list)
    extra: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Loeschantrag(Base):
    """Ein beantragtes Loeschen des eigenen Kontos, ausgefuehrt nach der Bedenkzeit.

    Warum ein Antrag und keine Loeschroute: ein Konto liegt in zwoelf
    Diensten, vier davon nativ ohne Route, und die Anmeldung selbst bekommt
    bewusst keinen Netzweg (Entscheid 08.11., `docs/KONTO_LOESCHEN.md`).
    Hier steht nur der Wunsch; geloescht wird auf dem Wirt von
    interne Notiz mit `scripts/konto-loeschen.py`. Die
    Bedenkzeit (Entscheid 21.11.: 7 Tage) macht den Knopf ruecknehmbar.

    Faellt mit dem Konto: steht im Loeschplan (`konto.py`), der letzte
    erfolgreiche Lauf entfernt also auch den Antrag.
    """

    __tablename__ = "loeschantrag"

    sub: Mapped[str] = mapped_column(String(128), primary_key=True)
    gestellt_am: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    faellig_am: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    versuche: Mapped[int] = mapped_column(Integer, default=0)
    letzter_fehler: Mapped[str | None] = mapped_column(Text, nullable=True)


class Koerper(Base):
    """Die Koerperdaten eines Kontos: der eine Ort, den Fitness und MealPrep lesen.

    Entscheid 24.10., Schnitt am 21.11.: bis dahin lagen Groesse und
    Gewicht dreifach (mealprep `user_profile` + `body_metric`, fitness
    `nutzerprofil` + eigenes `body_metric`) und das Geburtsdatum nirgends
    (fitness kannte nur das Jahr). Hier stehen nur die **aktuellen** Werte; der
    Verlauf von Gewicht und Koerperfett bleibt in Fitness, das beim Erfassen
    einer Messung den aktuellen Wert hierher schreibt.

    Alle Felder duerfen leer sein: ein leeres Feld heisst „nicht angegeben", und
    die Leser entscheiden selbst ueber ihre Vorgabe (mealprep rechnet ohne
    Geburtsdatum mit 30 Jahren und sagt das).
    """

    __tablename__ = "koerper"

    sub: Mapped[str] = mapped_column(String(128), primary_key=True)
    geburtsdatum: Mapped[date | None] = mapped_column(Date, nullable=True)
    groesse_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    gewicht_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    koerperfett_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    # "m" oder "w": die Formeln (Mifflin-St Jeor, Startgewichte) kennen zwei Werte.
    geschlecht: Mapped[str | None] = mapped_column(String(1), nullable=True)
    aktualisiert_am: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
