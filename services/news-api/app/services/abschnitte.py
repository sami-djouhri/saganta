"""Das Briefing in Abschnitten: eine Fassung fuer Lautsprecher, Handy und App.

Plan `docker/nachrichten/PLAN_EINE_NACHRICHTEN_APP.md`, Neuzuschnitt 28.11.,
Stufe N4: Saganta News baut das Briefing, Home Assistant spielt es. Portiert aus
dem Haushaltsbriefing der Engine (`app/services/briefing_haushalt.py` dort), mit
den Vorgaben vom 06.12.:

- Reihenfolge: Begruessung, DWD-Warnung, Wetter mit Kleidungstipp, Dein Tag,
  Meldungen, Schluss. Kein Ausblick auf morgen.
- Dein Tag: feste Termine, Losgehzeit vor dem ersten Weg, Geburtstage. Keine
  Gewohnheiten, Lernbloecke und Tagesziele.
- Feste Plaetze: ein Gravierendes, drei aus Welt und Deutschland, eine aus
  Technik oder Wissenschaft, eine lokale. 1 bis 2 Minuten.
- Keine Wiederholung ueber drei Tage, auch nicht als neue Story (Zentroide).

Je Abschnitt eine WAV-Datei, damit HA Abschnitt fuer Abschnitt spielt und
„stopp" nach der laufenden Meldung wirkt; fuer Handy und Podcast werden dieselben
Dateien zu einem MP3 zusammengefuegt.
"""
from __future__ import annotations

import base64
import json
import math
import operator
import re
import time
from array import array
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import structlog
from sqlalchemy.orm import Session

from .. import leser_themen as lt
from ..briefing_models import UserBriefing
from ..config import settings
from ..models import EngineStory, FeedItem, LeserProfil
from . import abschnitt_ton, kalender_client, llm_client, wetterlage
from . import sprechtext as st

log = structlog.get_logger()
BERLIN = ZoneInfo("Europe/Berlin")

WORTE_JE_SEKUNDE = 2.0
MELDUNG_WORTE_SCHAETZUNG = 30

_TAGESTYP_SATZ = {
    "arbeit": "Heute ist ein Arbeitstag.",
    "schule": "Heute ist ein Schultag.",
    "urlaub": "Du hast Urlaub.",
    "feiertag": "Heute ist Feiertag.",
    "frei": "Heute ist ein freier Tag.",
    "wochenende": "Heute ist ein freier Tag.",
}
_WOCHENTAG = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
_MONAT = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
          "September", "Oktober", "November", "Dezember"]

_GRUPPEN = [
    ("politik", {"politik", "allgemein"}),
    ("technik", {"technik", "wissenschaft"}),
    ("lokal", {"lokal"}),
]
_GRUPPE_MAX = {"politik": 3, "technik": 1, "lokal": 1}
_GRAVIEREND_MAX = 1
PLAETZE = _GRAVIEREND_MAX + sum(_GRUPPE_MAX.values())
_THEMA_MAX = 2
_DOPPELUNG_AB = 0.30
_RUECKFALL_REGEL = {"frisch_tage": 1.0, "sperrfrist_tage": 3, "thema_aehnlich_ab": 0.76}
_REGEL_GUELTIG_S = 900
_regel_stand: dict = {"zeit": 0.0, "werte": None}
_GLEICHES_THEMA_HEUTE = 0.68
# Eine lokale Wettermeldung sagt, was Warnung und Wetter schon sagen.
_LOKAL_WETTER = re.compile(r"wetter|unwetter|warnung|glätte|glaette|frost|sturm|gewitter", re.I)

# Kalendernamen der erzeugten System-Kalender (kalender `system_calendars.py`).
_KAL_WEGE = "Wege"
_KAL_GEBURTSTAGE = "Geburtstage"


# ── Kandidaten und Auswahl ────────────────────────────────────────────

@dataclass(eq=False)
class Kandidat:
    story: EngineStory
    artikel: list[FeedItem]
    themen: set[str]
    wohnort: str | None
    wert: float
    gravierend: bool
    titel: str
    kerne: set[str] = field(default_factory=set)
    gruppe: str = ""
    vektor: tuple[float, ...] | None = None


def vektor_von(zentroid: bytes | None) -> tuple[float, ...] | None:
    """Normierter Zentroid (float32 wie in der Engine-Spalte). Reines Python:
    ein paar tausend Skalarprodukte am Tag rechtfertigen kein numpy im Image."""
    if not zentroid or len(zentroid) % 4:
        return None
    v = array("f")
    v.frombytes(zentroid)
    n = math.sqrt(sum(x * x for x in v))
    return tuple(x / n for x in v) if n else None


def zentroid_aus_text(text: str | None) -> bytes | None:
    if not text:
        return None
    try:
        return base64.b64decode(text)
    except (ValueError, TypeError):
        return None


def _aehnlich(a: tuple[float, ...] | None, b: tuple[float, ...] | None) -> float:
    if a is None or b is None or len(a) != len(b):
        return 0.0
    return sum(map(operator.mul, a, b))


def _utc(t: datetime | None) -> datetime | None:
    if t is None:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def briefing_regel() -> dict:
    """Regel `briefing` aus der Engine, 15 min zwischengespeichert, sonst Rueckfall.

    Nur Zahlen mit plausiblem Bereich werden uebernommen; ein Feld, das fehlt
    oder unsinnig ist, behaelt den Rueckfallwert (eine leere Antwort darf das
    Briefing nicht auf 0 Tage Frische stellen)."""
    jetzt = time.monotonic()
    if _regel_stand["werte"] is not None and jetzt - _regel_stand["zeit"] < _REGEL_GUELTIG_S:
        return _regel_stand["werte"]
    werte = dict(_RUECKFALL_REGEL)
    try:
        with httpx.Client(timeout=5.0) as c:
            r = c.get(f"{settings.nachrichten_url}/api/regeln")
        r.raise_for_status()
        roh = (r.json().get("konsumenten") or {}).get("briefing") or {}
        grenzen = {"frisch_tage": (0.25, 14), "sperrfrist_tage": (0, 30), "thema_aehnlich_ab": (0.5, 0.99)}
        for feld, (lo, hi) in grenzen.items():
            v = roh.get(feld)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi:
                werte[feld] = v
            else:
                log.warning("briefing.regel.feld", feld=feld, wert=str(v)[:40])
    except Exception as exc:
        log.warning("briefing.regel.error", error=str(exc)[:160])
        # Kurz merken, damit ein Ausfall nicht jeden Aufruf 5 s kostet.
        _regel_stand.update(zeit=jetzt - _REGEL_GUELTIG_S + 60, werte=werte)
        return werte
    _regel_stand.update(zeit=jetzt, werte=werte)
    return werte


def schon_gesendet(db: Session, sub: str, tag: date) -> tuple[set[int], list[tuple[float, ...]]]:
    """(Story-IDs, Zentroide) der Meldungen dieses Kontos aus den letzten Tagen."""
    ids: set[int] = set()
    for ub in db.query(UserBriefing).filter(
            UserBriefing.sub == sub,
            UserBriefing.briefing_date >= tag - timedelta(days=int(briefing_regel()["sperrfrist_tage"])),
            UserBriefing.briefing_date < tag).all():
        inhalt = ub.content or {}
        for a in inhalt.get("abschnitte") or []:
            ids.update(a.get("story_ids") or [])
        ids.update(inhalt.get("gesendet_story_ids") or [])
    vektoren = []
    if ids:
        for s in db.query(EngineStory).filter(EngineStory.id.in_(ids)).all():
            v = vektor_von(s.zentroid)
            if v is not None:
                vektoren.append(v)
    return ids, vektoren


def _themen(item: FeedItem) -> list[str]:
    try:
        werte = json.loads(item.themen or "[]")
    except ValueError:
        return []
    return [t for t in werte if isinstance(t, str)]


# Die Namen stehen in themen.json (Fassung des Hauses), nicht im Code.
_NUR_APP = frozenset(k for k, (_, app, briefing) in lt.THEMEN.items() if app and not briefing)


def kandidaten(db: Session, sub: str, jetzt: datetime, themen_an: set[str],
               gewichte: dict[str, float]) -> list[Kandidat]:
    jetzt_utc = jetzt.astimezone(timezone.utc)
    regel = briefing_regel()
    seit = jetzt_utc - timedelta(days=regel["frisch_tage"])
    stories = db.query(EngineStory).filter(EngineStory.zuletzt >= seit).all()
    if not stories:
        return []
    nach_story: dict[int, list[FeedItem]] = {}
    for item in db.query(FeedItem).filter(FeedItem.story_id.in_([s.id for s in stories])).all():
        zeit = _utc(item.published_at or item.fetched_at)
        if zeit is not None and zeit >= seit - timedelta(hours=12):
            nach_story.setdefault(item.story_id, []).append(item)
    gesendet, gesendet_vektoren = schon_gesendet(db, sub, jetzt.astimezone(BERLIN).date())
    out: list[Kandidat] = []
    for s in stories:
        arts = nach_story.get(s.id) or []
        if not arts:
            continue
        if s.id in gesendet:
            continue
        vektor = vektor_von(s.zentroid)
        if any(_aehnlich(vektor, v) >= regel["thema_aehnlich_ab"] for v in gesendet_vektoren):
            continue
        themen: set[str] = set()
        wohnort = None
        bester, bester_wert = None, -1.0
        for a in arts:
            t = _themen(a)
            themen.update(t)
            wohnort = wohnort or a.wohnort
            wert = lt.bewerte(a.grundwert, a.published_at or a.fetched_at, a.author or "",
                              t, a.wohnort, gewichte, jetzt_utc).wert
            if wert > bester_wert:
                bester, bester_wert = a, wert
        titel = st.titel_saeubern(bester.title)
        if not themen or "sport" in themen or st.ohne_eigene_nachricht(titel):
            continue
        if s.hinter_schranke:
            continue
        if "lokal" in themen and _LOKAL_WETTER.search(titel):
            continue
        passend = themen & themen_an
        if not passend or passend <= _NUR_APP:
            # Themen nur fuer die App (in themen.json app ja, briefing nein):
            # ins Briefing kommt davon nur Gravierendes (Plan).
            if not (s.gravierend and themen & (_NUR_APP | {"politik", "allgemein"})):
                continue
        quellen = s.quellen_zahl or 1
        wert = bester_wert * (1 + 0.5 * min(quellen - 1, 6))
        out.append(Kandidat(story=s, artikel=arts, themen=themen, wohnort=wohnort,
                            wert=round(wert, 3), gravierend=bool(s.gravierend), titel=titel,
                            kerne=st.kerne(titel), vektor=vektor))
    out.sort(key=lambda k: -k.wert)
    return out


def _zu_aehnlich(a: set[str], b: set[str]) -> bool:
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) >= _DOPPELUNG_AB


def gruppe_von(k: Kandidat) -> str:
    for name, themen in _GRUPPEN:
        if k.themen & themen:
            return name
    return "politik"


def auswahl(kands: list[Kandidat], meldungen_max: int) -> list[Kandidat]:
    """Regelbasiert: Gravierendes zuerst, Lokales mindestens einmal wenn da,
    feste Plaetze, keine Doppelungen, hoechstens zwei je Themen-Kern."""
    gewaehlt: list[Kandidat] = []
    kern_zaehler: dict[str, int] = {}
    gruppe_zaehler: dict[str, int] = {}

    def passt(k: Kandidat) -> bool:
        if any(_zu_aehnlich(k.kerne, g.kerne) for g in gewaehlt):
            return False
        if any(_aehnlich(k.vektor, g.vektor) >= _GLEICHES_THEMA_HEUTE for g in gewaehlt):
            return False
        return not any(kern_zaehler.get(x, 0) >= _THEMA_MAX for x in k.kerne)

    def nimm(k: Kandidat) -> None:
        gewaehlt.append(k)
        for x in k.kerne:
            kern_zaehler[x] = kern_zaehler.get(x, 0) + 1
        gruppe_zaehler[k.gruppe] = gruppe_zaehler.get(k.gruppe, 0) + 1

    for k in [k for k in kands if k.gravierend][:_GRAVIEREND_MAX]:
        if passt(k):
            k.gruppe = "gravierend"
            nimm(k)
    lokal = next((k for k in kands if "lokal" in k.themen and k not in gewaehlt), None)
    reserviert = 1 if lokal is not None else 0
    deckel = dict(_GRUPPE_MAX)
    if not any(gruppe_von(k) == "technik" for k in kands):
        deckel["politik"] += deckel["technik"]
    for k in kands:
        if len(gewaehlt) >= meldungen_max - reserviert:
            break
        if k in gewaehlt or not passt(k):
            continue
        g = gruppe_von(k)
        if gruppe_zaehler.get(g, 0) >= deckel[g]:
            continue
        k.gruppe = g
        nimm(k)
        if g == "lokal":
            reserviert = 0
    if reserviert and lokal is not None and lokal not in gewaehlt and passt(lokal):
        lokal.gruppe = "lokal"
        nimm(lokal)
    reihenfolge = {"gravierend": 0, "politik": 1, "technik": 2, "lokal": 3}
    return sorted(gewaehlt, key=lambda k: (reihenfolge.get(k.gruppe, 1), -k.wert))


# ── Text ──────────────────────────────────────────────────────────────

def _quelltext_der_engine(story_id: int) -> dict | None:
    """Volltext und Titel einer Story aus der Engine; nur fuer die gewaehlten."""
    try:
        with httpx.Client(timeout=10.0) as c:
            r = c.get(f"{settings.nachrichten_url}/api/saganta/quelltext",
                      params={"story_id": story_id})
        return r.json() if r.status_code == 200 else None
    except Exception as exc:
        log.warning("briefing.quelltext.error", story=story_id, error=str(exc)[:160])
        return None


def quelltext(k: Kandidat) -> tuple[str, list[str]]:
    """Quelltext fuers Modell und die Kurztexte fuer die Vorlage."""
    arts = sorted(k.artikel, key=lambda a: -(a.grundwert or 0))
    kurz = [a.summary for a in arts[:3] if a.summary]
    titel = [st.titel_saeubern(a.title) for a in arts[:3]]
    engine = _quelltext_der_engine(k.story.id)
    voll = None
    if engine:
        voll = engine.get("volltext")
        kurz = [x for x in engine.get("kurztexte") or [] if x] or kurz
        titel = [x for x in engine.get("titel") or [] if x] or titel
    teile = list(titel)
    if voll:
        teile.append(voll[:2500])
    teile.extend(st.kurztext_saeubern(x) for x in kurz)
    return "\n".join(t for t in teile if t), kurz


def meldungstext(k: Kandidat, modell_bis: float | None) -> tuple[str, str, list[str]]:
    """(Text, Herkunft, Verwurfsgruende)."""
    quelle, kurz = quelltext(k)
    basis = st.vorlage(k.titel, kurz)
    if modell_bis is None:
        return basis, "vorlage_modell_stumm", []
    rest = modell_bis - time.monotonic()
    if rest < 10:
        return basis, "vorlage_frist", []
    fassung = st.frage_modell(st.als_satz(k.titel), quelle,
                              timeout=min(settings.briefing_meldung_timeout, rest))
    if not fassung:
        return basis, "vorlage_modell_stumm", []
    gruende = st.pruefe(fassung, quelle)
    if gruende:
        return basis, "vorlage_verworfen", gruende
    return fassung, "modell", []


def begruessung(start: datetime, tagestyp: str | None) -> str:
    gruss = "Guten Morgen" if start.hour < 11 else ("Guten Tag" if start.hour < 17 else "Guten Abend")
    satz = f"{gruss}. Heute ist {_WOCHENTAG[start.weekday()]}, der {start.day}. {_MONAT[start.month - 1]}."
    if tagestyp in _TAGESTYP_SATZ:
        satz += " " + _TAGESTYP_SATZ[tagestyp]
    return satz


def _vorsatz(k: Kandidat, erste_gravierend: bool, erste_lokal: bool) -> str:
    if erste_gravierend:
        return "Das Wichtigste zuerst. "
    if k.gruppe == "lokal" and erste_lokal:
        if not k.wohnort:
            return "Aus der Region. "
        return f"Aus dem {k.wohnort}. " if k.wohnort.startswith("Kreis ") else f"Aus {k.wohnort}. "
    return ""


# ── Dein Tag ──────────────────────────────────────────────────────────

def _zeitpunkt(iso: str | None) -> datetime | None:
    try:
        t = datetime.fromisoformat(iso or "")
    except ValueError:
        return None
    return t.astimezone(BERLIN) if t.tzinfo else t.replace(tzinfo=BERLIN)


def uhrzeit(t: datetime) -> str:
    """So, wie man es sagt: „7 Uhr", „6 Uhr 42"."""
    return f"{t.hour} Uhr" if t.minute == 0 else f"{t.hour} Uhr {t.minute}"


_KLAMMER = re.compile(r"\s*\([^)]*\)")
_ALTER = re.compile(r"\((\d{1,3})\.?\)")


def tag_saetze(day: dict | None, ab: datetime) -> list[str]:
    """Feste Termine, Losgehzeit vor dem ersten Weg, Geburtstage (Owner 06.12.).

    Keine Gewohnheiten, Lernbloecke, Tagesziele und kein Ausblick: das sind
    Plaene des Kalenders, keine Fixpunkte des Tages. Wege und Geburtstage legt
    der Kalender selbst als Termine in eigenen Kalendern an, getrennt wird am
    Kalendernamen, nie am Titel.
    """
    if not day:
        return []
    termine, ganztags, geburtstage, wege = [], [], [], []
    for e in day.get("events") or []:
        kal = e.get("calendar") or ""
        titel = (e.get("title") or "").strip()
        if not titel:
            continue
        if kal == _KAL_GEBURTSTAGE:
            geburtstage.append(titel)
        elif kal == _KAL_WEGE:
            t = _zeitpunkt(e.get("start"))
            if t is not None and titel.startswith("Weg zu "):
                wege.append((t, titel[len("Weg zu "):].strip()))
        elif e.get("all_day"):
            ganztags.append(_KLAMMER.sub("", titel).strip())
        else:
            t = _zeitpunkt(e.get("start"))
            if t is not None and t >= ab - timedelta(minutes=30):
                termine.append((t, _KLAMMER.sub("", titel).strip()))
    saetze: list[str] = []
    for name in geburtstage[:3]:
        alter = _ALTER.search(name)
        rein = _KLAMMER.sub("", name).strip()
        saetze.append(f"{rein} hat heute Geburtstag und wird {alter.group(1)}." if alter
                      else f"{rein} hat heute Geburtstag.")
    if ganztags:
        saetze.append("Heute ganztägig: " + ", ".join(ganztags[:2]) + ".")
    if termine:
        termine.sort()
        teile = [f"um {uhrzeit(t)} {titel}" for t, titel in termine[:3]]
        mehr = len(termine) - 3
        satz = ("Dein Termin: " if len(termine) == 1 else "Deine Termine: ") + ", ".join(teile)
        satz += f", und {mehr} weitere." if mehr > 0 else "."
        saetze.append(satz)
    kommend = sorted(w for w in wege if w[0] >= ab)
    if kommend:
        t, ziel = kommend[0]
        saetze.append(f"Für {_KLAMMER.sub('', ziel).strip()} musst du um {uhrzeit(t)} los.")
    return saetze


# ── Erzeugen ──────────────────────────────────────────────────────────

def meldungsbudget(minuten: int, fest_worte: int) -> tuple[float, int]:
    """(Worte fuer Meldungen, hoechstens so viele Meldungen) bei `minuten` Laenge.

    `fest_worte` sind Begruessung, Warnung, Wetter, Dein Tag und Schluss. Drei
    Meldungen gibt es immer, auch wenn der Tag voll ist.
    """
    budget = max(0.0, minuten * 60 * WORTE_JE_SEKUNDE - fest_worte)
    return budget, min(PLAETZE, max(3, int(budget // MELDUNG_WORTE_SCHAETZUNG)))



def audio_pfad(sub: str, tag: date, nr: int) -> Path:
    return Path(settings.audio_dir) / sub / "abschnitte" / tag.isoformat() / f"{nr:02d}.wav"


def einstellungen(db: Session, sub: str) -> tuple[set[str], int, dict[str, float]]:
    """(Themen im Briefing, Minuten, Gewichte) aus dem Leserprofil."""
    p = db.get(LeserProfil, sub)
    if p is None:
        return ({k for k, (_, _, im_briefing) in lt.THEMEN.items() if im_briefing},
                settings.briefing_minuten, {})
    themen = {name for name, s in lt.themen_schalter(p.themen_json).items() if s["briefing"]}
    return themen, (p.briefing_minuten or settings.briefing_minuten), lt.gewichte_von(p.gewichte_json)


def erzeuge(db: Session, sub: str, tag: date, start: datetime, jetzt: datetime | None = None,
            mit_ton: bool = True) -> dict:
    """Baut die Abschnitte samt Ton. Gibt {abschnitte, statistik} zurueck;
    schreiben tut der Aufrufer."""
    jetzt = (jetzt or datetime.now(BERLIN)).astimezone(BERLIN)
    t0 = time.monotonic()
    stat: dict = {"herkunft": {}, "verworfen": []}
    themen_an, minuten, gewichte = einstellungen(db, sub)
    try:
        day = kalender_client.fetch_day_context(sub, tag)
    except Exception as exc:  # Zugabe: ohne Kalender kein „Dein Tag"
        log.warning("briefing.abschnitte.kalender", error=str(exc)[:160])
        day = None
    abschnitte: list[dict] = [{"art": "begruessung",
                               "text": begruessung(start, (day or {}).get("day_type"))}]
    ws = wetterlage.warnungen(jetzt)
    stat["dwd"] = "fehler" if ws is None else len(ws)
    if ws:
        abschnitte.append({"art": "warnung", "text": wetterlage.warntext(ws)})
    wetter = wetterlage.vorhersage(tag)
    stat["wetter"] = bool(wetter)
    if wetter:
        abschnitte.append({"art": "wetter", "text": wetterlage.wettertext(wetter)})
    tag_text = " ".join(tag_saetze(day, start))
    if tag_text:
        abschnitte.append({"art": "tag", "text": tag_text})

    fest = sum(st.wortzahl(a["text"]) for a in abschnitte) + 8
    budget, meldungen_max = meldungsbudget(minuten, fest)
    kands = kandidaten(db, sub, jetzt, themen_an, gewichte)
    gewaehlt = auswahl(kands, meldungen_max)
    stat.update(kandidaten=len(kands), gewaehlt=len(gewaehlt), meldungen_max=meldungen_max)

    modell_bis = (time.monotonic() + settings.briefing_modell_frist_s
                  if llm_client.gateway_lebt() else None)
    stat["modell"] = settings.briefing_meldung_modell if modell_bis else "stumm"
    gravierend_gesehen = lokal_gesehen = False
    worte = 0
    for k in gewaehlt:
        text, herkunft, gruende = meldungstext(k, modell_bis)
        if worte and worte + st.wortzahl(text) > budget:
            break
        worte += st.wortzahl(text)
        erste_g = k.gruppe == "gravierend" and not gravierend_gesehen
        erste_l = k.gruppe == "lokal" and not lokal_gesehen
        gravierend_gesehen |= k.gruppe == "gravierend"
        lokal_gesehen |= k.gruppe == "lokal"
        stat["herkunft"][herkunft] = stat["herkunft"].get(herkunft, 0) + 1
        if gruende:
            stat["verworfen"].append({"story": k.story.id, "gruende": gruende})
        abschnitte.append({
            "art": "meldung", "gruppe": k.gruppe,
            "text": _vorsatz(k, erste_g, erste_l) + text,
            "titel": st.titel_saeubern(k.titel),
            "herkunft": herkunft,
            "story_ids": [k.story.id],
            "item_ids": [a.id for a in k.artikel],
            "url": k.artikel[0].link,
        })
    abschnitte.append({"art": "schluss", "text": "Das war dein Briefing. Hab einen guten Tag."})

    ordner = audio_pfad(sub, tag, 1).parent
    for alt in ordner.glob("*.wav") if ordner.is_dir() else []:
        alt.unlink(missing_ok=True)
    dauer_gesamt, ohne_ton = 0.0, 0
    for nr, a in enumerate(abschnitte, start=1):
        a["nr"] = nr
        a["text"] = st.fuers_ohr(a["text"])
        dauer = abschnitt_ton.vertone(a["text"], audio_pfad(sub, tag, nr)) if mit_ton else None
        a["dauer_s"] = dauer
        if dauer is None:
            ohne_ton += 1
        else:
            dauer_gesamt += dauer
    stat.update(abschnitte=len(abschnitte), ohne_ton=ohne_ton, dauer_s=round(dauer_gesamt, 1),
                sekunden_erzeugung=round(time.monotonic() - t0, 1))
    log.info("briefing.abschnitte.erzeugt", sub=sub, tag=tag.isoformat(),
             abschnitte=len(abschnitte), dauer_s=round(dauer_gesamt), herkunft=stat["herkunft"])
    return {"abschnitte": abschnitte, "statistik": stat}


def sprechtext(abschnitte: list[dict]) -> str:
    return " ".join(a.get("text") or "" for a in abschnitte).strip()


def herkunft_gesamt(stat: dict) -> str:
    """Eine Angabe fuer `audio_text_herkunft` (Webhook, Rueckfall-Push)."""
    h = stat.get("herkunft") or {}
    if not h:
        return "abschnitte_ohne_meldung"
    if stat.get("modell") == "stumm":
        # Derselbe Name wie im alten Weg: der briefing-relay meldet damit den Rueckfall.
        return "deterministisch_llm_stumm"
    return "abschnitte" if h.get("modell") else "abschnitte_vorlage"
