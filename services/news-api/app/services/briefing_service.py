"""Orchestrierung: Profil/Delivery-Verwaltung, Briefing-Generierung (Assembly +
optional Audio), Retention und Webhook-Auslösung. Alles pro `sub`.
"""
from __future__ import annotations

import os
import secrets
from datetime import date, datetime, timedelta, timezone

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..briefing_models import BriefingProfile, DeliveryConfig, UserBriefing
from ..models import UserItemState
from ..config import settings
from saganta_dienst import tarife

from zoneinfo import ZoneInfo

from . import abschnitte, briefing_assembly, briefing_tts, delivery, kalender_client
from . import interest_taxonomy as tax
from . import plans

BERLIN = ZoneInfo("Europe/Berlin")

log = structlog.get_logger()


def get_or_create_profile(db: Session, sub: str) -> BriefingProfile:
    prof = db.get(BriefingProfile, sub)
    if prof is None:
        prof = BriefingProfile(sub=sub, interests=list(tax.DEFAULT_INTERESTS))
        db.add(prof)
        try:
            db.commit()
        except IntegrityError:
            # Paralleler Erstaufruf hat die Zeile eben angelegt: nehmen, nicht 500.
            db.rollback()
            vorhanden = db.get(BriefingProfile, sub)
            if vorhanden is None:
                raise
            return vorhanden
        db.refresh(prof)
    return prof


def profil_mit_tarif(db: Session, me) -> BriefingProfile:
    """Holt das Profil und gleicht seinen Tarif am Konto ab.

    Warum ``briefing_profiles.plan`` trotz der Umstellung bleibt: der
    Briefing-Scheduler laeuft ohne Anfrage und sieht deshalb nie einen Token.
    Er braucht den Tarif als lesbaren Wert in dieser Datenbank. Die Spalte ist
    seit dem 02.09.2026 aber kein eigener Bestand mehr, sondern ein **Spiegel**
    des Kontos: die Wahrheit steht in ``user.plan`` der auth-DB und kommt mit
    jeder Anfrage im ``plan``-Claim mit.

    Der Abgleich passiert hier, weil dies die eine Stelle ist, an der ein
    angemeldeter Nutzer und sein Profil zusammentreffen. Aendert der Owner die
    Kostenbremse am Konto oder wird die Datenbank restauriert, zieht der
    Spiegel hier nach; das ist die billigere Absicherung gegen zwei Wahrheiten.
    """
    prof = get_or_create_profile(db, me.sub)
    konto_tarif = tarife.normalisiere(getattr(me, "plan", None))
    if (prof.plan or tarife.FREI) != konto_tarif:
        log.info(
            "briefing.tarif.spiegel_nachgezogen",
            sub=me.sub, vorher=prof.plan, nachher=konto_tarif,
        )
        prof.plan = konto_tarif
        db.commit()
        db.refresh(prof)
    return prof


def get_or_create_delivery(db: Session, sub: str) -> DeliveryConfig:
    dc = db.get(DeliveryConfig, sub)
    if dc is None:
        dc = DeliveryConfig(sub=sub, feed_token=secrets.token_urlsafe(24))
        db.add(dc)
        try:
            db.commit()
        except IntegrityError:
            # Paralleler Erstaufruf hat die Zeile eben angelegt: nehmen, nicht 500.
            db.rollback()
            vorhanden = db.get(DeliveryConfig, sub)
            if vorhanden is None:
                raise
            return vorhanden
        db.refresh(dc)
    return dc


def rotate_feed_token(db: Session, sub: str) -> DeliveryConfig:
    dc = get_or_create_delivery(db, sub)
    dc.feed_token = secrets.token_urlsafe(24)
    db.commit()
    db.refresh(dc)
    return dc


def generate_for_sub(
    db: Session,
    sub: str,
    for_date: date | None = None,
    force: bool = False,
    with_audio: bool | None = None,
) -> UserBriefing | None:
    """Erzeugt (oder holt) das Briefing eines Users für einen Tag."""
    prof = get_or_create_profile(db, sub)
    if not prof.enabled and not force:
        return None
    for_date = for_date or datetime.now(timezone.utc).date()

    existing = (
        db.query(UserBriefing)
        .filter(UserBriefing.sub == sub, UserBriefing.briefing_date == for_date)
        .one_or_none()
    )
    if existing and not force:
        return existing

    content = briefing_assembly.assemble(db, prof, for_date)

    if existing:
        existing.content = content
        existing.audio_path = None
        existing.audio_mime = None
        ub = existing
    else:
        ub = UserBriefing(sub=sub, briefing_date=for_date, content=content)
        db.add(ub)
    db.commit()
    db.refresh(ub)

    do_audio = audio_erlaubt(prof) if with_audio is None else with_audio
    if do_audio and briefing_tts.available():
        render_audio(db, sub, for_date)  # synchron (Scheduler-Pfad läuft eh im Hintergrund)

    if sub != satellit_sub(db):
        _fire_webhook(db, sub, ub)
    return ub


def satellit_sub(db: Session) -> str | None:
    """Das Konto, dessen Briefing der Lautsprecher spielt (Plan 28.11.: das des
    Owners). Eingestellt, sonst das einzige aktive Profil mit Ton, sonst das
    erste Admin-Konto. Keine Kennung im Quelltext."""
    if settings.satellit_sub:
        return settings.satellit_sub
    profile = (db.query(BriefingProfile)
               .filter(BriefingProfile.enabled.is_(True), BriefingProfile.audio_enabled.is_(True)).all())
    if len(profile) == 1:
        return profile[0].sub
    return settings.admin_subs[0] if settings.admin_subs else None


def startzeit(sub: str, tag: date, prof: BriefingProfile | None) -> tuple[datetime, str]:
    """Wann der Lautsprecher spielt: Aufstehzeit plus Versatz, sonst die Wunschzeit."""
    try:
        aufstehen = kalender_client.fetch_aufstehen(sub, tag)
    except Exception:
        aufstehen = None
    for wert, quelle, plus in ((aufstehen, "aufstehen", settings.briefing_nach_aufstehen_min),
                               (prof.delivery_time if prof else None, "wunschzeit", 0),
                               ("06:30", "vorgabe", 0)):
        try:
            h, m = (int(x) for x in (wert or "").split(":")[:2])
            basis = datetime(tag.year, tag.month, tag.day, h, m, tzinfo=BERLIN)
            return basis + timedelta(minutes=plus), quelle
        except (ValueError, TypeError):
            continue
    raise AssertionError("unerreichbar")


def push_senden(db: Session, sub: str, tag: date, grund: str) -> bool:
    """Push aufs Handy fuer das Briefing des Tages, hoechstens einmal.
    `grund`: `abwesend` (HA) oder `rueckfall` (kein Abschnitt gehoert)."""
    ub = (db.query(UserBriefing)
          .filter(UserBriefing.sub == sub, UserBriefing.briefing_date == tag).one_or_none())
    if ub is None:
        return False
    inhalt = dict(ub.content or {})
    if inhalt.get("push"):
        return False
    inhalt["push"] = {"am": datetime.now(timezone.utc).isoformat(), "grund": grund}
    ub.content = inhalt
    db.commit()
    _fire_webhook(db, sub, ub)
    log.info("briefing.push", sub=sub, tag=tag.isoformat(), grund=grund)
    return True


def gehoert(db: Session, sub: str, tag: date, nr: int) -> bool:
    """Ein Abschnitt lief auf dem Lautsprecher: vermerken und seine Artikel als
    gelesen setzen (Plan: was vorgelesen wurde, gilt in der App als gelesen)."""
    ub = (db.query(UserBriefing)
          .filter(UserBriefing.sub == sub, UserBriefing.briefing_date == tag).one_or_none())
    if ub is None:
        return False
    inhalt = dict(ub.content or {})
    liste = [dict(a) for a in inhalt.get("abschnitte") or []]
    treffer = next((a for a in liste if a.get("nr") == nr), None)
    if treffer is None:
        return False
    jetzt = datetime.now(timezone.utc)
    treffer["gehoert_am"] = jetzt.isoformat(timespec="seconds")
    inhalt["abschnitte"] = liste
    ub.content = inhalt
    for item_id in treffer.get("item_ids") or []:
        zustand = db.get(UserItemState, (sub, item_id))
        if zustand is None:
            db.add(UserItemState(sub=sub, item_id=item_id, read=True, read_at=jetzt))
        elif not zustand.read:
            zustand.read, zustand.read_at = True, jetzt
    db.commit()
    return True


def rueckfall_push_faellig(content: dict | None, jetzt: datetime) -> bool:
    """Start plus Frist vorbei, kein Abschnitt gehoert, noch kein Push."""
    content = content or {}
    if content.get("push"):
        return False
    start_text = (content.get("satellit") or {}).get("start")
    if not start_text or not content.get("abschnitte"):
        return False
    if any(a.get("gehoert_am") for a in content["abschnitte"]):
        return False
    try:
        start = datetime.fromisoformat(start_text)
    except ValueError:
        return False
    return jetzt >= start + timedelta(minutes=settings.briefing_push_rueckfall_min)


def audio_erlaubt(prof: BriefingProfile | None) -> bool:
    """Darf fuer dieses Profil ueberhaupt synthetisiert werden?

    Zwei Bedingungen, und beide muessen halten: der Nutzer will Audio, und sein
    Tarif schliesst es ein. Die Tarif-Bedingung ist seit dem 30.08.2026 dabei,
    weil die Synthese der teure Teil des Briefings ist (XTTS single-threaded,
    20 bis 40 s) und bei offener Registrierung sonst jeder Angemeldete taeglich
    Rechenzeit im Haus bindet.

    An einer Stelle, damit Scheduler und Lesepfad dieselbe Antwort bekommen.
    """
    if not prof or not prof.audio_enabled:
        return False
    return bool(plans.features(prof.plan)["audio"])


def render_audio(db: Session, sub: str, for_date: date | None = None,
                 nur_mit_modell: bool = False) -> bool:
    """Rendert das Audio für ein bereits erzeugtes Briefing (CPU-schwer, ~1-2 min).

    Als eigene Funktion, damit Routen sie via BackgroundTask asynchron aufrufen können,
    ohne den HTTP-Request ~100 s zu blockieren.

    `nur_mit_modell` ist der zweite Versuch des Schedulers: das vorhandene Audio
    wird nur ersetzt, wenn jetzt eine Modellfassung entsteht. Eine zweite
    Textvorlage würde dieselbe Datei neu vertonen und nichts gewinnen.
    """
    if not briefing_tts.available():
        return False
    for_date = for_date or datetime.now(timezone.utc).date()
    ub = (
        db.query(UserBriefing)
        .filter(UserBriefing.sub == sub, UserBriefing.briefing_date == for_date)
        .one_or_none()
    )
    if not ub:
        return False
    prof = db.get(BriefingProfile, sub)
    if not plans.features(prof.plan if prof else None)["audio"]:
        # Auch hier und nicht nur beim Aufrufer: dies ist die einzige Stelle, an
        # der wirklich synthetisiert wird, und damit die einzige, die den Tarif
        # zuverlaessig durchsetzen kann.
        return False
    alt = ub.content or {}
    if nur_mit_modell and any(a.get("gehoert_am") for a in alt.get("abschnitte") or []):
        # Der Lautsprecher spielt oder hat gespielt; die Dateien bleiben stehen.
        return False
    sat = alt.get("satellit") or {}
    if sat.get("start"):
        start, quelle = datetime.fromisoformat(sat["start"]), sat.get("start_quelle")
    else:
        start, quelle = startzeit(sub, for_date, prof)
    erg = abschnitte.erzeuge(db, sub, for_date, start)
    herkunft = abschnitte.herkunft_gesamt(erg["statistik"])
    narration = abschnitte.sprechtext(erg["abschnitte"])
    if nur_mit_modell and herkunft == "deterministisch_llm_stumm":
        log.info("briefing.audio.nachholen_ohne_modell", sub=sub, herkunft=herkunft)
        return False
    wavs = []
    for a in erg["abschnitte"]:
        pfad = abschnitte.audio_pfad(sub, for_date, a["nr"])
        if a.get("dauer_s") and pfad.is_file():
            wavs.append(pfad.read_bytes())
    path, mime = briefing_tts.ablegen(sub, for_date.isoformat(), wavs)
    if path:
        ub.audio_path = path
        ub.audio_mime = mime
        # Festhalten, was WIRKLICH gesprochen wurde, und woher es kam.
        # Bis hierher stand in der Datenbank nur `spoken_text`, also immer die
        # deterministische Fassung, während das Audio je nach Tarif und Tagesform
        # des Modells aus einer anderen Quelle entstand. Wer das Briefing auf dem
        # Bildschirm mit dem Gehörten verglich, sah zwei verschiedene Texte und
        # konnte nicht feststellen, welcher der echte war. `audio_text` ist
        # deshalb der Beleg des Audios, nicht eine zweite Fassung davon.
        inhalt = dict(ub.content or {})
        inhalt["abschnitte"] = erg["abschnitte"]
        inhalt["abschnitte_statistik"] = erg["statistik"]
        inhalt["satellit"] = {"start": start.isoformat(), "start_quelle": quelle}
        inhalt["audio_text"] = narration
        inhalt["audio_text_herkunft"] = herkunft
        inhalt["audio_fertig_um"] = datetime.now(timezone.utc).isoformat()
        if nur_mit_modell:
            inhalt["llm_nachgeholt"] = True
        ub.content = inhalt
        db.commit()
        log.info("briefing.audio.fertig", sub=sub, herkunft=herkunft,
                 zeichen=len(narration))
        return True
    return False


def _fire_webhook(db: Session, sub: str, ub: UserBriefing) -> None:
    dc = db.get(DeliveryConfig, sub)
    if not dc or not dc.webhook_url:
        return
    top = (ub.content or {}).get("top_story") or {}
    audio_url = None
    if dc.feed_token and settings.public_base_url:
        audio_url = f"{settings.public_base_url.rstrip('/')}/briefing/audio/{dc.feed_token}/{ub.briefing_date.isoformat()}"
    delivery.post_webhook(
        dc.webhook_url,
        dc.webhook_secret,
        {
            "event": "briefing.ready",
            "date": ub.briefing_date.isoformat(),
            "title": top.get("title"),
            "item_count": (ub.content or {}).get("item_count", 0),
            "audio_url": audio_url,
            # Woher der gesprochene Text kommt (`llm`, `llm_ausweich`,
            # `deterministisch_…`). Der Empfänger entscheidet, ob er einen
            # Rückfall meldet; hier ist es nur eine Angabe zum Briefing.
            "herkunft": (ub.content or {}).get("audio_text_herkunft"),
        },
    )


def generate_all(db: Session) -> int:
    """Scheduler-Einstieg: Briefings für alle aktivierten Profile erzeugen."""
    profiles = db.query(BriefingProfile).filter(BriefingProfile.enabled.is_(True)).all()
    count = 0
    for prof in profiles:
        try:
            generate_for_sub(db, prof.sub, force=True)
            count += 1
        except Exception as exc:  # ein User darf den Batch nicht killen
            db.rollback()
            log.error("briefing.generate.error", sub=prof.sub, error=str(exc)[:200])
    log.info("briefing.generate_all.done", profiles=count)
    return count


def cleanup(db: Session) -> int:
    """Löscht Briefings + Audios älter als Retention-Fenster."""
    cutoff = datetime.now(timezone.utc).date() - timedelta(days=settings.briefing_retention_days)
    old = db.query(UserBriefing).filter(UserBriefing.briefing_date < cutoff).all()
    n = 0
    for ub in old:
        if ub.audio_path and os.path.exists(ub.audio_path):
            try:
                os.remove(ub.audio_path)
            except OSError:
                pass
        db.delete(ub)
        n += 1
    if n:
        db.commit()
    return n
