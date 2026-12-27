"""Fragen an den eigenen Kalender, beantwortet von einem Modell im Haus.

**Der Gegenpol zur Freitext-Eingabe in der App.** Die legt Termine an und
kommt ohne Netz aus, weil ihre Regeln auf dem Geraet liegen. Dies hier ist der
andere Fall: „wann habe ich diese Woche noch zwei Stunden frei" laesst sich
nicht mit Regeln beantworten, sondern braucht ein Modell und die Daten. Also
laeuft es im Haus und nur dort, und die App sagt das, statt einen Knopf grau zu
faerben.

**Das Modell liest nur.** Es bekommt Text und gibt Text. Es legt nichts an,
aendert nichts und loescht nichts, es hat dafuer auch keinen Weg. Eine Antwort,
die danebenliegt, kostet hier nichts ausser einer weiteren Frage; ein Modell mit
Schreibrecht auf den Kalender haette Termine erfunden, an denen die Weckkette
haengt.

**Handeln tut der Chat seit 2026-12-12 trotzdem, aber regelbasiert.** „Ich
rauche gerade" erkennt `absicht()` mit festen Mustern, VOR dem Modell; der Dienst
legt die Pause an und raeumt um sie herum auf (`kalender/backend/pause.py`), die
Antwort baut `pausen_antwort()` aus dem Ergebnis. Alles Weitere (naechste
Gewohnheit schieben, Pause verlaengern, Timer anhalten) sind Knoepfe, die erst
der Mensch drueckt (`POST /api/chat/aktion`). Das geht auch ohne Modell.

**Nur ein Modell im Haus.** Die Termine dieses Hauses gehen an keinen fremden
Dienst (Entscheid 2026-09-20).
Das Gateway kann auch Fremdmodelle vermitteln, deshalb steht die erlaubte Menge
hier als Liste und nicht nur als Vorgabewert: ein Tippfehler in der Umgebung
waere sonst ein stiller Abfluss.
"""
from __future__ import annotations

import re
from datetime import date as _date
from datetime import timedelta
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from .auth import CurrentUser, Me
from .config import settings
from .routes_aufgaben import offene_fuer_chat
from .upstream import authed_kalender_client, upstream

router = APIRouter()

ERLAUBTE_MODELLE = {"homelab-fast", "homelab-smart"}

_SYSTEM = (
    "Du bist der Kalender-Assistent des Nutzers und duzt ihn. Du sprichst locker "
    "und freundlich, wie jemand, der seinen Tag kennt, auf Deutsch und in "
    "hoechstens vier Saetzen. Du bekommst seine Termine, Aufgaben und ein Lagebild "
    "(zuhause, schlaeft, laufende Pause, was gerade dran ist). Nenne konkrete Tage "
    "und Uhrzeiten. Laeuft eine Pause, ist er gerade NICHT bei der geplanten "
    "Sache. Du darfst am Ende eine kurze Rueckfrage stellen, wenn sie ihm hilft. "
    "Du kannst selbst nichts eintragen oder verschieben; schlage es vor und sag, "
    "dass er dafuer die Knoepfe oder den Kalender nutzt. Wenn die Daten die Frage "
    "nicht hergeben, sage das klar, statt etwas zu vermuten."
)


class Zeile(BaseModel):
    rolle: Literal["nutzer", "assistent"]
    text: str = Field(..., min_length=1, max_length=1000)


class FrageIn(BaseModel):
    frage: str = Field(..., min_length=1, max_length=500)
    # Wie weit nach vorn geschaut wird. Mehr Tage heisst mehr Kontext und
    # langsamere Antwort; eine Woche deckt die uebliche Frage ab.
    tage: int = Field(default=7, ge=1, le=31)
    # Der bisherige Verlauf, nur aus der App (nichts wird hier gespeichert).
    # Ohne ihn ist jede Frage die erste, und „und morgen?" versteht niemand.
    verlauf: list[Zeile] = Field(default_factory=list, max_length=12)


class AktionIn(BaseModel):
    aktion: str = Field(..., pattern=r"^(verlaengern|schieben|timer_anhalten)$")
    minuten: int | None = Field(default=None, ge=1, le=30)
    session_id: str | None = Field(default=None, max_length=36)


# ── Absicht: regelbasiert, vor dem Modell ──

_RAUCHEN = re.compile(
    r"\b(rauch(e|en|pause)?|qualm(e|en)?|paff(e|en)?|zigarette|kippe|ziggi|kippchen|smoke|joint)\b"
)
_PAUSE = re.compile(
    r"\b(mach(e)?\s+(mal\s+|kurz\s+|gerade\s+|eben\s+|jetzt\s+)*(eine\s+|ne\s+)?pause"
    r"|kurze\s+pause|bin\s+(mal\s+)?kurz\s+weg|kurz\s+pause)\b"
)
# Fragen und Vergangenes sind keine Meldung: „wann habe ich geraucht?",
# „wie viel rauche ich?", „ich will aufhoeren zu rauchen".
_KEINE_MELDUNG = re.compile(
    r"(\?|\bgeraucht\b|\bwann\b|\bwie\s*viel|\bwie\s+oft\b|\bnicht\b|\bkein(e|en)?\b"
    r"|aufh(ö|oe)r|\bgestern\b|\bmorgen\b|\bstatistik\b)"
)
_MINUTEN = re.compile(r"(\d{1,2})\s*(min|minuten)\b")


def absicht(frage: str) -> dict | None:
    """Ist das eine Pausenmeldung? ``{"art", "minuten"}`` oder ``None``.

    Lieber eine Meldung verpassen als eine erfinden: im Zweifel geht der Text an
    das Modell, und das kann nichts eintragen.
    """
    t = " ".join(frage.lower().split())
    if _KEINE_MELDUNG.search(t):
        return None
    art = "rauchen" if _RAUCHEN.search(t) else ("pause" if _PAUSE.search(t) else None)
    if art is None:
        return None
    m = _MINUTEN.search(t)
    minuten = max(5, min(30, int(m.group(1)))) if m else 5
    return {"art": art, "minuten": minuten}


def _uhr(wert: str | None) -> str:
    return (wert or "")[11:16]


def pausen_antwort(d: dict) -> str:
    """Der Antworttext aus dem Ergebnis des Dienstes. Kein Modell, keine Erfindung."""
    p = d["pause"]
    name = "Rauchpause" if p.get("art") == "rauchen" else "Pause"
    if p.get("doppelt"):
        saetze = [f"Die {name} stand schon, sie geht jetzt bis {_uhr(p['ende'])}."]
    else:
        saetze = [f"Alles klar, {name} von {_uhr(p['start'])} bis {_uhr(p['ende'])} ist eingetragen."]
    for b in d.get("betroffen") or []:
        titel, art = b["titel"], b["aktion"]
        if art == "verlaengert":
            saetze.append(f"{titel} hängt die {b['verloren_min']} Minuten hinten dran "
                          f"und geht jetzt bis {_uhr(b['neu']['ende'])}.")
        elif art == "gekuerzt":
            saetze.append(f"{titel} verliert dabei {b['verloren_min']} Minuten, "
                          "dahinter ist kein Platz.")
        elif art == "verschoben":
            saetze.append(f"{titel} rückt hinter die Pause auf {_uhr(b['neu']['start'])}.")
        elif art == "verkuerzt":
            saetze.append(f"{titel} beginnt erst nach der Pause um {_uhr(b['neu']['start'])}.")
    for t in d.get("termine") or []:
        saetze.append(f"Laut Kalender läuft gerade „{t['titel']}“, das lasse ich, wie es ist.")
    if d.get("timer"):
        saetze.append(f"Dein Timer „{d['timer'].get('titel')}“ läuft noch. Soll ich ihn anhalten?")
    naechste = d.get("naechste")
    if naechste and not any(b["session_id"] == naechste["session_id"] for b in d.get("betroffen") or []):
        if any(b["aktion"] == "gekuerzt" for b in d.get("betroffen") or []):
            saetze.append(f"Soll ich {naechste['titel']} ({_uhr(naechste['start'])}) etwas schieben?")
        else:
            saetze.append(f"Danach steht {naechste['titel']} um {_uhr(naechste['start'])} an.")
    elif not d.get("betroffen") and not d.get("termine"):
        saetze.append("Gerade ist nichts geplant, genieß die Pause.")
    return " ".join(saetze)


def aktion_antwort(aktion: str, d: dict) -> str:
    if aktion == "schieben":
        return f"Erledigt: {d['titel']} beginnt jetzt um {_uhr(d['neu'])}."
    if aktion == "verlaengern":
        return f"Pause geht jetzt bis {_uhr(d['pause']['ende'])}."
    g = d.get("gestoppt") or {}
    return f"Timer angehalten{' (' + str(g.get('minuten')) + ' min)' if g.get('minuten') else ''}."


def _modell() -> str | None:
    """Das konfigurierte Modell, falls es eines im Haus ist."""
    name = (settings.llm_model or "").strip()
    return name if name in ERLAUBTE_MODELLE else None


async def _kontext(tage: int, me: Me) -> tuple[str, int]:
    """Termine und Aufgaben des Fensters als Klartext fuer das Modell."""
    heute = _date.today()
    bis = heute + timedelta(days=tage)
    async with authed_kalender_client() as client:
        try:
            r = await client.get(
                "/api/mobile/bootstrap",
                params={"start": heute.isoformat(), "end": bis.isoformat()},
            )
        except httpx.HTTPError as e:
            raise HTTPException(502, f"kalender upstream unreachable: {e}") from e
    if r.status_code >= 400:
        raise HTTPException(r.status_code, f"kalender error: {r.text[:200]}")
    daten = r.json() if r.content else {}
    eigene = await offene_fuer_chat(me, heute.isoformat(), bis.isoformat())
    if eigene is not None:
        daten = {**daten, "todos": eigene}

    zeilen: list[str] = [f"Heute ist {heute.isoformat()} ({heute.strftime('%A')})."]
    tagestypen = {t.get("date"): t.get("type") for t in daten.get("daytypes") or []}
    if tagestypen:
        zeilen.append("Tagestypen: " + ", ".join(
            f"{tag}={typ}" for tag, typ in sorted(tagestypen.items()) if typ
        ))

    termine = daten.get("events") or []
    zeilen.append(f"Termine ({len(termine)}):")
    for e in termine:
        # Bewusst nur Titel und Zeit. Beschreibung und Ort bleiben hier, auch
        # wenn das Modell im Haus laeuft: was nicht gebraucht wird, wird nicht
        # weitergereicht.
        start = str(e.get("start") or "")[:16].replace("T", " ")
        ende = str(e.get("end") or "")[11:16]
        ganztags = " (ganztaegig)" if e.get("all_day") else ""
        zeilen.append(f"- {start} bis {ende}{ganztags}: {e.get('title')}")

    aufgaben = [t for t in (daten.get("todos") or []) if not t.get("completed")]
    if aufgaben:
        zeilen.append(f"Offene Aufgaben ({len(aufgaben)}):")
        for t in aufgaben:
            frist = t.get("due_date") or "ohne Frist"
            zeilen.append(f"- {t.get('title')} ({frist})")

    lage = await _lagebild()
    if lage:
        zeilen.append(lage)
    return "\n".join(zeilen), len(termine)


async def _lagebild() -> str:
    """Zuhause, Schlaf, Pause, was dran ist. Fail-soft: fehlt es, fehlt nur der Satz."""
    try:
        r = await upstream("GET", "/api/zeit/zustand", timeout=10)
        z = r.json()
    except Exception:
        return ""
    teile = [f"Jetzt ist {_uhr(z.get('jetzt'))} Uhr."]
    if z.get("zuhause") is not None:
        teile.append("Er ist zuhause." if z["zuhause"] else "Er ist unterwegs.")
    if (z.get("schlaf") or {}).get("schlaeft"):
        teile.append("Laut Home Assistant schlaeft er.")
    if z.get("pause"):
        teile.append(f"Er macht gerade {z['pause'].get('titel')} bis {_uhr(z['pause'].get('ende'))}.")
    if z.get("jetzt_dran"):
        j = z["jetzt_dran"]
        teile.append(f"Geplant ist gerade {j['titel']} bis {_uhr(j['ende'])}.")
    if z.get("naechste"):
        teile.append(f"Als naechstes: {z['naechste']['titel']} um {_uhr(z['naechste']['start'])}.")
    if z.get("timer"):
        teile.append(f"Timer laeuft: {z['timer'].get('titel')}.")
    return "Lagebild: " + " ".join(teile)


@router.post("/api/chat")
async def frage_stellen(data: FrageIn, me: Me = CurrentUser) -> dict:
    """Eine Frage zum eigenen Kalender, beantwortet von einem Modell im Haus.

    Eine Pausenmeldung („ich rauche gerade") handelt sofort und ohne Modell.
    """
    gemeldet = absicht(data.frage)
    if gemeldet is not None:
        r = await upstream("POST", "/api/zeit/pause", json={**gemeldet, "quelle": "chat"}, timeout=30)
        d = r.json()
        return {"antwort": pausen_antwort(d), "modell": None, "termine_im_kontext": 0,
                "absicht": "pause", "aktionen": d.get("aktionen") or [], "pause": d.get("pause")}

    modell = _modell()
    if not settings.llm_gateway_url or not modell:
        # ⚠️ 503 und nicht 200 mit einem Hinweistext: ein Aufrufer, der eine
        # Antwort bekommt, kann nicht unterscheiden, ob das Modell geschwiegen
        # oder gar nicht geantwortet hat.
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Kein Modell im Haus konfiguriert. Gesetzt sein muessen "
            "LLM_GATEWAY_URL und ein LLM_MODEL aus "
            f"{sorted(ERLAUBTE_MODELLE)}.",
        )

    kontext, anzahl = await _kontext(data.tage, me)
    nutzer = f"{kontext}\n\nFrage: {data.frage}"

    url = settings.llm_gateway_url.rstrip("/") + "/v1/chat/completions"
    kopf = {}
    if settings.llm_gateway_key:
        kopf["Authorization"] = f"Bearer {settings.llm_gateway_key}"
    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
            r = await client.post(
                url,
                json={
                    "model": modell,
                    "messages": [
                        {"role": "system", "content": _SYSTEM},
                        *[{"role": "user" if z.rolle == "nutzer" else "assistant", "content": z.text}
                          for z in data.verlauf],
                        {"role": "user", "content": nutzer},
                    ],
                    "max_tokens": 400,
                    "temperature": 0.2,
                },
                headers=kopf,
            )
        r.raise_for_status()
        inhalt = (r.json().get("choices") or [{}])[0].get("message", {}).get("content")
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Modell nicht erreichbar: {str(e)[:200]}") from e

    text = inhalt.strip() if isinstance(inhalt, str) else ""
    if not text:
        # Ein leeres Ergebnis ist bei Thinking-Modellen der Normalfall eines zu
        # knappen Token-Budgets, nicht ein Fehler des Gateways. Als Erfolg
        # zurueckgegeben saehe es aus, als haette das Modell nichts zu sagen.
        raise HTTPException(502, "Das Modell hat nichts geantwortet.")

    return {"antwort": text, "modell": modell, "termine_im_kontext": anzahl,
            "absicht": None, "aktionen": []}


@router.post("/api/chat/aktion")
async def aktion_ausfuehren(data: AktionIn, me: Me = CurrentUser) -> dict:
    """Ein Folgeknopf aus einer Chat-Antwort. Erst hier wird geschoben oder verlaengert."""
    r = await upstream("POST", "/api/zeit/pause/aktion", json=data.model_dump(exclude_none=True),
                       timeout=30)
    d = r.json()
    return {"antwort": aktion_antwort(data.aktion, d), "ergebnis": d}
