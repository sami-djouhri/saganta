"""Sprechtext fuer das Briefing: saeubern, zusammenfassen, pruefen.

Portiert aus dem Haushaltsbriefing der Engine `nachrichten` (Plan
`PLAN_EINE_NACHRICHTEN_APP.md`, Neuzuschnitt 28.11., Stufe N4: Saganta News baut
das Briefing). Die Regeln sind dort an echten Briefings gemessen; die Belege
stehen jeweils am Muster.

Gepruefte Modellfassung oder Textvorlage, nie etwas dazwischen: eine Fassung,
die eine Pruefung nicht besteht, wird ganz verworfen. Die Vorlage ist
langweiliger, aber sie behauptet nichts, was nicht in der Quelle steht.
"""
from __future__ import annotations

import html
import logging
import re

from ..config import settings
from . import llm_client

logger = logging.getLogger(__name__)

# ── Saeubern ──────────────────────────────────────────────────────────

# Herkunftsmarke am Titelanfang (`heise+ | ...`): sagt etwas ueber die Quelle,
# vorgelesen ist sie Geraeusch.
_QUELLMARKE = re.compile(r"^\s*(?:heise\+|heise online)\s*\|\s*", re.I)
_HTML_TAG = re.compile(r"<[^>]*>")
# „Der Artikel X erschien zuerst auf the-decoder.de."
_ABSPANN = re.compile(r"\s*Der Artikel\b.*$", re.S)
# Autorenzeile am Ende der tagesschau-Kurztexte: „Von Susanne Henn."
_AUTORENZEILE = re.compile(
    r"\s*\bVon\s+[A-ZÄÖÜ][\w.\-]*(?:\s+(?:und\s+)?[A-ZÄÖÜ][\w.\-]*){1,5}\.?\s*$"
)
# Programmhinweis („tagesschau 20:00 Uhr") und Tages-Sammelzeile der Fachpresse.
_SENDUNGSHINWEIS = re.compile(r"^\S+\s+\d{1,2}:\d{2}\s+Uhr$")
_SAMMELZEILE = re.compile(
    r"^(?:Montag|Dienstag|Mittwoch|Donnerstag|Freitag|Samstag|Sonntag)\s*:", re.I
)
# Sendungs- und Kolumnennamen vor dem Titel; vorgelesen klingt „Europamagazin:
# Ein Aufschwung ..." wie eine Nachricht ueber ein Magazin.
_SENDUNGSMARKE = re.compile(
    r"^\s*(?:Europamagazin|Weltspiegel|Bericht aus Berlin|Tagesthemen|"
    r"Bit-Rauschen|Liveblog|Podcast|Essay|Kommentar|Meinung|Analyse|Deep Read)\s*:\s*",
    re.I,
)
# Dachzeile der Agenturtitel: „Raffineriekrise - SPD forderte ...". Ein
# Doppelpunkt traegt die Pause an der richtigen Stelle.
_DACHWORT = r"(?!-(?:\s|$))[^\s:]+"
_DACHZEILE = re.compile(rf"^((?:{_DACHWORT}\s){{0,3}}{_DACHWORT})\s+-\s+")
_GEDANKENSTRICH = re.compile("\\s*[\u2013\u2014]\\s*")
_SATZENDE = (".", "?", "!")


def titel_saeubern(roh: str) -> str:
    """Titel ohne HTML-Entities und Herkunftsmarke. `&amp;` steht in den Feeds
    woertlich, und vorgelesen wird daraus „Ampersand amp Semikolon"."""
    text = html.unescape(roh or "")
    text = _QUELLMARKE.sub("", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def kurztext_saeubern(roh: str) -> str:
    """Kurztext ohne HTML, Feed-Abspann und Autorenzeile. DLF und the-decoder
    liefern `<img alt=...>` vor dem Text; ohne diesen Schritt ging der Alt-Text
    ans Modell und ins Audio."""
    text = html.unescape(_HTML_TAG.sub(" ", roh or ""))
    text = _ABSPANN.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = _AUTORENZEILE.sub("", text).strip()
    return titel_saeubern(text)


def ohne_eigene_nachricht(titel: str) -> bool:
    """Programmhinweis oder Sammelzeile, also nichts zum Vorlesen."""
    t = (titel or "").strip()
    return bool(_SENDUNGSHINWEIS.match(t) or _SAMMELZEILE.match(t))


def ohne_gedankenstrich(text: str) -> str:
    text = _GEDANKENSTRICH.sub(", ", text)
    text = re.sub(r",\s*([,.;:!?])", r"\1", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def als_satz(titel: str) -> str:
    """Schlagzeile als vorlesbarer Satz: ohne Sendungsmarke, Dachzeile mit
    Doppelpunkt, `&` ausgeschrieben, genau ein Satzzeichen am Ende (`?.` las
    das TTS als zwei Pausen und verschluckte die Frage)."""
    text = titel_saeubern(titel)
    if not text:
        return ""
    text = _SENDUNGSMARKE.sub("", text)
    text = _DACHZEILE.sub(r"\1: ", text, count=1)
    text = re.sub(r"\s*&\s*", " und ", text)
    text = re.sub(r"([?!]):\s*", r"\1 ", text)
    text = ohne_gedankenstrich(text)
    text = re.sub(r"\s{2,}", " ", text).strip().rstrip(":;,")
    return text if text.endswith(_SATZENDE) else f"{text}."


def saetze(text: str) -> list[str]:
    """Grobe Satzteilung. Abkuerzungen wie „z. B." und Ordnungszahlen („3. Liga")
    trennen nicht, weil danach ein Kleinbuchstabe oder eine Ziffer folgt."""
    teile = re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ„\"])", (text or "").strip())
    return [t.strip() for t in teile if t.strip()]


# ── Sprechfassung ─────────────────────────────────────────────────────

_ZAHL_PUNKT = re.compile(r"(?<=\d)\.(?=\d{1,2}\b)")
_DATUM = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b|\b(\d{2})\.(\d{2})\.(?!\d)")
_MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
           "September", "Oktober", "November", "Dezember"]


def _datum_gesprochen(m: re.Match) -> str:
    if m.group(1):
        tag, monat, jahr = int(m.group(1)), int(m.group(2)), m.group(3)
    else:
        tag, monat, jahr = int(m.group(4)), int(m.group(5)), None
    if not (1 <= tag <= 31 and 1 <= monat <= 12):
        return m.group(0)
    out = f"{tag}. {_MONATE[monat - 1]}"
    if jahr:
        out += f" {jahr}"
    return out


def fuers_ohr(text: str) -> str:
    """Letzter Schritt vor dem TTS. Was auf dem Bildschirm stoert und beim
    Vorlesen falsch klingt: Dezimalpunkt („7.8" wird „sieben punkt acht"),
    Zeichen statt Worte, Anfuehrungszeichen, die manche Stimmen mitsprechen."""
    t = text or ""
    t = _DATUM.sub(_datum_gesprochen, t)
    t = _ZAHL_PUNKT.sub(",", t)
    t = re.sub(r"\s*%", " Prozent", t)
    t = re.sub(r"\s*€", " Euro", t)
    t = re.sub(r"\s*&\s*", " und ", t)
    t = re.sub(r"[«»„“”\"]", "", t)
    t = re.sub(r"(?<!\w)'|'(?!\w)", "", t)
    t = ohne_gedankenstrich(t)
    return re.sub(r"\s{2,}", " ", t).strip()


def wortzahl(text: str) -> int:
    return len((text or "").split())


# ── Pruefungen ────────────────────────────────────────────────────────

_FUELLWOERTER = frozenset({
    "nach", "ueber", "über", "beim", "eine", "einen", "einer", "eines", "noch",
    "doch", "aber", "auch", "sich", "sein", "ihre", "mehr", "wird", "wurde",
    "will", "kann", "koennen", "können", "soll", "sollen", "ohne", "gegen",
    "schon", "immer", "wieder", "dann", "denn", "dass", "wenn", "weil", "sind",
    "haben", "hatte", "worden", "werden", "diese", "dieser", "dieses", "alle",
    "jetzt", "heute", "laut", "statt", "erst", "einst", "bereits", "neue",
    "neuen", "neues", "mehrere", "weiter", "weitere", "nicht", "zwei", "drei",
    "sowie", "damit", "dabei", "zudem", "unter", "seit", "einem", "seine",
    "seiner", "seinen", "ihrem", "ihren", "ihrer", "deren", "dessen", "wurden",
    "habe", "hätten", "waren", "sagte", "sagt", "erklärte", "berichtet",
})
_KERN_LAENGE = 6
ERFUNDEN_MAX = 0.25


def kerne(text: str) -> set[str]:
    """Wortanfaenge fester Laenge ohne Fuellwoerter. Wortanfang statt Wort,
    weil Deutsch Komposita bildet: Notfallmedizin und Notfallversorgung teilen
    kein ganzes Wort."""
    worte = "".join(c if c.isalnum() else " " for c in (text or "").lower()).split()
    return {w[:_KERN_LAENGE] for w in worte if len(w) > 3 and w not in _FUELLWOERTER}


def erfundener_anteil(text: str, quelle: str) -> float:
    worte = kerne(text)
    if not worte:
        return 0.0
    return len(worte - kerne(quelle)) / len(worte)


_ZAHL = re.compile(r"\d+(?:[.,]\d+)*")


def _zahlwert(roh: str) -> str:
    """„1.200" und „1200" sind dieselbe Zahl, „7,8" und „7.8" auch."""
    teile = re.split(r"[.,]", roh)
    if len(teile) > 1 and all(len(t) == 3 for t in teile[1:]):
        return "".join(teile)                     # Tausenderpunkte
    return roh.replace(",", ".")


def zahlen_ohne_beleg(text: str, quelle: str) -> list[str]:
    """Zahlen der Fassung, die in der Quelle nicht vorkommen.

    Eine falsche Zahl ist der Fehler, der beim Hoeren am wenigsten auffaellt
    und am meisten schadet: „30 Tote" statt „13" klingt genauso glaubwuerdig.
    Die Wortpruefung sieht ihn nicht, weil eine Zahl kein Wortkern ist.
    """
    belegt = {_zahlwert(z) for z in _ZAHL.findall(quelle or "")}
    return sorted({z for z in _ZAHL.findall(text or "") if _zahlwert(z) not in belegt})


# „X will belegt haben", „soll gesagt haben": die Quelle gibt eine Behauptung wieder.
_BEHAUPTUNG = re.compile(
    r"\b(?:will|wollen|soll|sollen)\b(?:\s+\S+){0,8}?\s+(\w{4,})\s+haben\b"
)
# Kleingeschrieben und ohne IGNORECASE: „Will DePue" ist ein Name.
_VORBEHALT = re.compile(
    r"\b(?:will|wollen|soll|sollen|(?i:angeblich|laut|behauptet|behaupten|"
    r"nach eigenen Angaben|eigenen Angaben zufolge|nach Angaben))\b"
)


def behauptung_verloren(text: str, quelle: str) -> list[str]:
    """Partizipien, die in der Quelle als Behauptung stehen und in der Fassung
    als Tatsache. 14.11. (news-api): „will erstmals belegt haben" wurde zu
    „hat erstmals belegt"; jedes Wort stand in der Quelle, nur das Modalverb fehlte."""
    partizipien = {m.lower() for m in _BEHAUPTUNG.findall(quelle or "")}
    if not partizipien:
        return []
    verloren = []
    for satz in saetze(text):
        worte = {w.lower() for w in re.findall(r"\w+", satz)}
        for p in partizipien & worte:
            if not _VORBEHALT.search(satz):
                verloren.append(p)
    return sorted(set(verloren))


_META = re.compile(r"^\s*(?:hier (?:ist|sind)|zusammenfassung|gerne|klar|natürlich)\b[^:]*:\s*", re.I)


def modellfassung_saeubern(roh: str) -> str:
    """Kleinmodell-Artefakte weg: Denkbloecke, Meta-Vorspann, Listenzeichen."""
    text = re.sub(r"<think>.*?</think>", " ", roh or "", flags=re.S)
    zeilen = []
    for z in text.splitlines():
        z = re.sub(r"^\s*(\d+[.)]|[-*•])\s+", "", z.strip())
        if z:
            zeilen.append(z)
    text = _META.sub("", " ".join(zeilen))
    text = text.replace("**", "").replace("__", "")
    return ohne_gedankenstrich(text)


def pruefe(fassung: str, quelle: str) -> list[str]:
    """Gruende, aus denen eine Modellfassung verworfen wird. Leer = brauchbar."""
    gruende = []
    n = wortzahl(fassung)
    if n < 12 or n > 45:
        gruende.append(f"laenge:{n}")
    if len(saetze(fassung)) > 3:
        gruende.append("saetze")
    ohne = zahlen_ohne_beleg(fassung, quelle)
    if ohne:
        gruende.append("zahl:" + ",".join(ohne[:3]))
    anteil = erfundener_anteil(fassung, quelle)
    if anteil > ERFUNDEN_MAX:
        gruende.append(f"erfunden:{anteil:.2f}")
    verloren = behauptung_verloren(fassung, quelle)
    if verloren:
        gruende.append("behauptung:" + ",".join(verloren[:2]))
    return gruende


# ── Textvorlage ───────────────────────────────────────────────────────

def vorlage(titel: str, kurztexte: list[str], max_worte: int = 32) -> str:
    """Schlagzeile als Satz, dazu der erste Satz des Kurztexts, der nicht nur
    die Schlagzeile wiederholt. Ohne Modell, ohne Erfindung."""
    kopf = als_satz(titel)
    kopf_kerne = kerne(kopf)
    for roh in kurztexte:
        for satz in saetze(kurztext_saeubern(roh))[:2]:
            k = kerne(satz)
            if not k or len(k & kopf_kerne) / len(k) > 0.6:
                continue
            satz = ohne_gedankenstrich(satz)
            if wortzahl(kopf) + wortzahl(satz) <= max_worte:
                return f"{kopf} {satz}" if satz.endswith(_SATZENDE) else f"{kopf} {satz}."
            break
    return kopf


# ── Modell ────────────────────────────────────────────────────────────

SYSTEM = (
    "Du schreibst Nachrichten fuer ein gesprochenes Morgenbriefing auf Deutsch. "
    "Fasse die Meldung in genau zwei kurzen, sachlichen Saetzen zusammen, zusammen hoechstens 30 Woerter. "
    "Nutze ausschliesslich Angaben aus dem Quelltext, erfinde nichts. "
    "Zahlen nur, wenn sie im Quelltext stehen, und genau so. "
    "Gibt die Quelle eine Behauptung wieder (soll, will, laut), bleibt sie eine Behauptung. "
    "Keine Begruessung, keine Einleitung, keine Wertung, keine Aufzaehlung, keine Gedankenstriche. "
    "Antworte nur mit den zwei Saetzen."
)


def frage_modell(titel: str, quelle: str, timeout: float) -> str | None:
    """Zwei Saetze vom Modell ueber das llm-gateway, None bei Stille."""
    text = llm_client.chat(SYSTEM, f"Schlagzeile: {titel}\n\nQuelltext:\n{quelle}",
                           max_tokens=220, temperature=0.2,
                           model=settings.briefing_meldung_modell, timeout=timeout)
    return modellfassung_saeubern(text or "") or None
