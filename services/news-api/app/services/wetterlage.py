"""Wetter, DWD-Warnungen und Kleidungstipp fuer das Briefing (portiert aus der
Engine `nachrichten`, N4). Ort, Koordinaten und Warnzelle stehen in
`themen.json` (privat), nicht im Code.

Beides ist Zugabe: faellt ein Abruf aus, entfaellt der Abschnitt, das Briefing
bleibt gueltig.

- Tagesvorhersage: Open-Meteo, ohne Schluessel.
- Warnungen: DWD-Geoserver (WFS), Warnzelle der Gemeinde (dieselbe Zelle wie
  die HA-Integration `dwd_weather_warnings`).
- Kleidungstipp: regelbasiert aus Hoechstwert, Tiefstwert, Regen und Wind.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx

from .. import leser_themen as lt
from ..config import settings

logger = logging.getLogger(__name__)
BERLIN = ZoneInfo("Europe/Berlin")

_WMO = {
    0: "klar", 1: "überwiegend klar", 2: "teils bewölkt", 3: "bedeckt",
    45: "neblig", 48: "neblig mit Reif",
    51: "leichter Nieselregen", 53: "Nieselregen", 55: "starker Nieselregen",
    56: "gefrierender Nieselregen", 57: "starker gefrierender Nieselregen",
    61: "leichter Regen", 63: "Regen", 65: "starker Regen",
    66: "gefrierender Regen", 67: "starker gefrierender Regen",
    71: "leichter Schneefall", 73: "Schneefall", 75: "starker Schneefall",
    77: "Schneegriesel",
    80: "leichte Schauer", 81: "Schauer", 82: "kräftige Schauer",
    85: "leichte Schneeschauer", 86: "Schneeschauer",
    95: "Gewitter", 96: "Gewitter mit Hagel", 99: "schweres Gewitter mit Hagel",
}
_SCHNEE = {71, 73, 75, 77, 85, 86}
_GLAETTE = {56, 57, 66, 67}


def vorhersage(tag: date) -> dict | None:
    if not settings.weather_url or lt.ORT["lat"] is None:
        return None
    params = {
        "latitude": lt.ORT["lat"],
        "longitude": lt.ORT["lon"],
        "daily": ("weather_code,temperature_2m_min,temperature_2m_max,"
                  "precipitation_probability_max,precipitation_sum,wind_speed_10m_max"),
        "timezone": "Europe/Berlin",
        "start_date": tag.isoformat(),
        "end_date": tag.isoformat(),
    }
    try:
        with httpx.Client(timeout=10.0) as c:
            r = c.get(settings.weather_url, params=params)
            r.raise_for_status()
            daily = r.json().get("daily") or {}
    except Exception as exc:
        logger.warning("briefing: Wetter nicht abrufbar (%s)", str(exc)[:160])
        return None

    def erster(name):
        werte = daily.get(name) or []
        return werte[0] if werte else None

    out = {
        "code": erster("weather_code"),
        "min": erster("temperature_2m_min"),
        "max": erster("temperature_2m_max"),
        "regen_prozent": erster("precipitation_probability_max"),
        "regen_mm": erster("precipitation_sum"),
        "wind_kmh": erster("wind_speed_10m_max"),
    }
    return out if out["max"] is not None else None


def kleidungstipp(w: dict) -> str:
    """Ein Satz, regelbasiert. Reihenfolge: Grundschicht nach Hoechstwert, dann
    was der Morgen zusaetzlich verlangt (Frost, Glaette, Regen, Wind)."""
    tmax, tmin = w.get("max"), w.get("min")
    code = w.get("code")
    regen = w.get("regen_prozent") or 0
    wind = w.get("wind_kmh") or 0
    if tmax is None:
        return ""
    if tmax < 1:
        teil = "Winterjacke, Mütze und Handschuhe"
    elif tmax < 8:
        teil = "eine warme Jacke"
    elif tmax < 15:
        teil = "eine Jacke oder einen dicken Pullover"
    elif tmax < 21:
        teil = "eine leichte Jacke"
    else:
        teil = "leichte Kleidung, eine Jacke brauchst du nicht"
    zusatz = []
    if code in _SCHNEE:
        zusatz.append("feste Schuhe")
    if regen >= 50:
        zusatz.append("einen Regenschirm" if wind < 45 else "eine Regenjacke, Schirm lohnt bei dem Wind nicht")
    satz = f"Zieh {teil} an" if not teil.startswith("leichte Kleidung") else f"Heute reicht {teil}"
    if zusatz:
        satz += ", und nimm " + " und ".join(zusatz) + " mit"
    satz += "."
    if code in _GLAETTE or (tmin is not None and tmin <= 0 and (regen >= 30 or code in _SCHNEE)):
        satz += " Morgens kann es glatt sein."
    elif tmin is not None and tmin <= 0:
        satz += " Am Morgen gibt es Frost."
    return satz


def wettertext(w: dict | None) -> str:
    if not w:
        return ""
    teile = []
    beschreibung = _WMO.get(w.get("code"), "")
    ort = lt.ORT["name"]
    teile.append(f"Das Wetter in {ort}: {beschreibung}." if beschreibung else f"Das Wetter in {ort}.")
    if w.get("min") is not None:
        teile.append(f"{round(w['min'])} bis {round(w['max'])} Grad.")
    else:
        teile.append(f"Bis {round(w['max'])} Grad.")
    regen = w.get("regen_prozent")
    if regen is not None and regen >= 30:
        teile.append(f"Regenwahrscheinlichkeit {round(regen)} Prozent.")
    tipp = kleidungstipp(w)
    if tipp:
        teile.append(tipp)
    return " ".join(teile)


# ── DWD ───────────────────────────────────────────────────────────────

_STUFE = {"Minor": 1, "Moderate": 2, "Severe": 3, "Extreme": 4}


def _sprechbar(text: str) -> str:
    """DWD schreibt das Ereignis in Grossbuchstaben („WARNUNG vor WINDBÖEN"); ein
    TTS buchstabiert solche Woerter gern. Ganz grosse Woerter werden normal."""
    return " ".join(w.capitalize() if len(w) > 1 and w.isupper() else w for w in (text or "").split())


def _uhrzeit(iso: str | None) -> str | None:
    if not iso:
        return None
    try:
        t = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(BERLIN)
    except ValueError:
        return None
    return f"{t.hour} Uhr" if t.minute == 0 else f"{t.hour} Uhr {t.minute}"


def warnungen(jetzt: datetime | None = None) -> list[dict] | None:
    """Gueltige oder heute beginnende Warnungen der Gemeinde, staerkste zuerst.
    None = Abruf gescheitert (anders als [] = keine Warnung)."""
    if not lt.ORT["dwd_warnzelle"]:
        return []
    params = {
        "service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "typeName": "dwd:Warnungen_Gemeinden", "outputFormat": "application/json",
        "CQL_FILTER": f"WARNCELLID='{lt.ORT['dwd_warnzelle']}'",
    }
    try:
        with httpx.Client(timeout=15.0) as c:
            r = c.get(settings.dwd_url, params=params)
            r.raise_for_status()
            features = r.json().get("features") or []
    except Exception as exc:
        logger.warning("briefing: DWD nicht abrufbar (%s)", str(exc)[:160])
        return None
    jetzt = (jetzt or datetime.now(BERLIN)).astimezone(BERLIN)
    tagesende = jetzt.replace(hour=23, minute=59)
    out, gesehen = [], set()
    for f in features:
        p = f.get("properties") or {}
        if p.get("STATUS") != "Actual" or p.get("MSGTYPE") == "Cancel":
            continue
        try:
            beginn = datetime.fromisoformat((p.get("ONSET") or "").replace("Z", "+00:00"))
            if beginn.astimezone(BERLIN) > tagesende:
                continue
        except ValueError:
            pass
        titel = _sprechbar(p.get("HEADLINE") or "")
        if not titel or titel in gesehen:
            continue
        gesehen.add(titel)
        out.append({"titel": titel, "stufe": _STUFE.get(p.get("SEVERITY"), 1),
                    "bis": _uhrzeit(p.get("EXPIRES"))})
    out.sort(key=lambda w: -w["stufe"])
    return out


def warntext(ws: list[dict]) -> str:
    if not ws:
        return ""
    saetze = []
    for w in ws[:3]:
        satz = f"{w['titel']} für {lt.ORT['name']}"
        satz += f", gültig bis {w['bis']}." if w.get("bis") else "."
        saetze.append(satz)
    return "Zuerst eine Wetterwarnung des Deutschen Wetterdienstes. " + " ".join(saetze)
