"""Themen-Schalter, Rangfolge und Lernen der Leseansicht (seit 2026-11-28).

Uebernommen aus der Engine (`docker/nachrichten/app/services/leser_themen.py`),
als Saganta News die Konten bekam (Entscheid 28.11.: die Engine nimmt
Nachrichten, Saganta News haelt Lesestatus, Profil und Briefing). Welches Thema
ein Artikel traegt und ob er den Wohnort betrifft, rechnet weiter die Engine
und liefert es fertig mit (`FeedItem.themen`, `FeedItem.wohnort`); hier steht
nur, was am Konto haengt.

Regelbasiert, ohne LLM: Schalter je Thema, dazu Lernen aus Daumen und
„gelesen“, nachvollziehbar ueber `warum`.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

VORGABE_DATEI = Path(__file__).with_name("themen.json")
BEISPIEL_DATEI = Path(__file__).with_name("themen.beispiel.json")


def vorgabe_laden(pfad: Path | None = None) -> tuple[dict[str, tuple[str, bool, bool]], str]:
    if pfad is None:
        pfad = Path(os.environ.get("NEWS_THEMEN_DATEI") or
                    (VORGABE_DATEI if VORGABE_DATEI.exists() else BEISPIEL_DATEI))
    roh = json.loads(pfad.read_text(encoding="utf-8"))
    themen = {name: (str(t["name"]), bool(t["app"]), bool(t["briefing"]))
              for name, t in roh["themen"].items()}
    return themen, str(roh.get("wohnort") or "")


def ort_laden(pfad: Path | None = None) -> dict:
    """Ort des Briefings (Name, Koordinaten, DWD-Warnzelle) aus derselben Datei.
    Ohne Koordinaten entfaellt das Wetter, ohne Warnzelle die DWD-Warnung."""
    if pfad is None:
        pfad = Path(os.environ.get("NEWS_THEMEN_DATEI") or
                    (VORGABE_DATEI if VORGABE_DATEI.exists() else BEISPIEL_DATEI))
    roh = json.loads(pfad.read_text(encoding="utf-8"))
    ort = roh.get("ort") or {}
    return {"name": str(ort.get("name") or roh.get("wohnort") or ""),
            "lat": ort.get("lat"), "lon": ort.get("lon"),
            "dwd_warnzelle": str(ort.get("dwd_warnzelle") or "")}


THEMEN, WOHNORT = vorgabe_laden()
ORT = ort_laden()

# Runter wiegt schwerer als hoch: ein Daumen runter ist eine klare Aussage, ein
# hoch oft Hoeflichkeit. Grenzen -1..1, damit kein Thema durch fleissiges Lesen
# alles andere verdraengt.
SCHRITT_HOCH = 0.15
SCHRITT_RUNTER = -0.25
SCHRITT_GELESEN = 0.02
HALBWERT_STUNDEN = 24.0


def _json(text: str | None, leer):
    try:
        wert = json.loads(text) if text else leer
    except (TypeError, ValueError):
        return leer
    return wert if isinstance(wert, type(leer)) else leer


def themen_von(themen_json: str | None) -> list[str]:
    return [t for t in _json(themen_json, []) if t in THEMEN]


def themen_schalter(themen_json: str | None) -> dict[str, dict[str, bool]]:
    """Schalter je Thema; was das Konto nicht gesetzt hat, nimmt die Vorgabe."""
    gesetzt = _json(themen_json, {})
    out = {}
    for name, (_, app, briefing) in THEMEN.items():
        eigen = gesetzt.get(name) or {}
        out[name] = {"app": bool(eigen.get("app", app)),
                     "briefing": bool(eigen.get("briefing", briefing))}
    return out


def gewichte_von(gewichte_json: str | None) -> dict[str, float]:
    return {k: float(v) for k, v in _json(gewichte_json, {}).items()
            if isinstance(v, (int, float))}


def _schluessel(themen: list[str], quelle: str) -> list[str]:
    return [f"thema:{t}" for t in themen] + [f"quelle:{(quelle or '').strip().lower()}"]


def lerne(gewichte_json: str | None, themen: list[str], quelle: str, schritt: float) -> str:
    g = _json(gewichte_json, {})
    for k in _schluessel(themen, quelle):
        g[k] = round(max(-1.0, min(1.0, float(g.get(k, 0.0)) + schritt)), 3)
    return json.dumps(g, ensure_ascii=False, sort_keys=True)


@dataclass
class Bewertung:
    wert: float
    warum: list[str] = field(default_factory=list)


def bewerte(grundwert: float | None, zeit: datetime | None, quelle: str, themen: list[str],
            wohnort: str | None, gewichte: dict[str, float],
            jetzt: datetime | None = None) -> Bewertung:
    """Persoenlicher Rang. Grundwert der Engine (global, unpersoenlich), dann
    Frische, Wohnort und die gelernten Gewichte. `warum` erklaert jeden Faktor."""
    jetzt = jetzt or datetime.now(timezone.utc)
    warum: list[str] = []
    grund = max(1.0, float(grundwert or 0))
    if zeit is not None and zeit.tzinfo is None:
        zeit = zeit.replace(tzinfo=timezone.utc)
    stunden = max(0.0, (jetzt - zeit).total_seconds() / 3600) if zeit else 48.0
    frische = math.pow(0.5, stunden / HALBWERT_STUNDEN)
    wert = grund * (0.25 + 0.75 * frische)
    if WOHNORT and wohnort == WOHNORT:
        wert *= 1.5
        warum.append(WOHNORT)
    w_thema = max((gewichte.get(f"thema:{t}", 0.0) for t in themen), default=0.0)
    w_quelle = gewichte.get(f"quelle:{(quelle or '').strip().lower()}", 0.0)
    if w_thema:
        warum.append(f"Thema {'mehr' if w_thema > 0 else 'weniger'} gewünscht")
    if w_quelle:
        warum.append(f"Quelle {'gern' if w_quelle > 0 else 'ungern'} gelesen")
    wert *= (1 + 0.6 * w_thema) * (1 + 0.3 * w_quelle)
    return Bewertung(wert=round(wert, 3), warum=warum)
