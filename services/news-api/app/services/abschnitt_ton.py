"""Vertonung der Briefing-Abschnitte ueber den tts-gateway (Kokoro, Stimme victoria),
portiert aus der Engine `nachrichten` (N4).

Je Abschnitt eine WAV-Datei: Home Assistant spielt Abschnitt fuer Abschnitt auf
dem Satelliten, damit „stopp" spaetestens nach der laufenden Meldung wirkt
(Plan, Abschnitt „Geklaert vor Stufe 1").

Pegel: Kokoro liefert gemessen RMS 0,044 gegen 0,142 bei XTTS (rund 10 dB
leiser, gemessen hier am 30.10.), und der USB-Lautsprecher spielt mit festem
Pegel. Ohne Anhebung laeuft das Briefing fehlerfrei durch und ist nicht zu
hoeren. Das Image hat kein ffmpeg, deshalb hier eine einfache RMS-Anhebung mit
Spitzenbegrenzung in reinem Python.
"""
from __future__ import annotations

import io
import logging
import math
import time
import wave
from array import array
from pathlib import Path

import httpx

from ..config import settings

logger = logging.getLogger(__name__)

ZIEL_RMS = 0.13          # nahe dem XTTS-Pegel, mit dem der Lautsprecher passte
SPITZE_MAX = 0.89        # rund -1 dBFS


def synthetisiere(text: str) -> bytes | None:
    """WAV-Bytes oder None. 503 `tts_busy` heisst warten, nicht aufgeben."""
    url = settings.tts_url.rstrip("/") + "/api/tts"
    for versuch in range(1, 4):
        try:
            with httpx.Client(timeout=settings.tts_timeout) as c:
                r = c.post(url, data={"text": text, "language": "de"},
                           headers={"X-TTS-Priority": "batch", "Connection": "close"})
            if r.status_code == 503 and "tts_busy" in (r.text or ""):
                time.sleep(5)
                continue
            r.raise_for_status()
            engine = r.headers.get("X-TTS-Engine", "")
            if engine and engine != "kokoro":
                logger.warning("briefing: tts-gateway antwortete mit %s statt kokoro", engine)
            return r.content
        except Exception as exc:
            logger.warning("briefing: TTS-Versuch %d gescheitert (%s)", versuch, str(exc)[:160])
            time.sleep(3)
    return None


def anheben(wav_bytes: bytes) -> tuple[bytes, float]:
    """Pegel auf ZIEL_RMS, ohne SPITZE_MAX zu ueberschreiten. Gibt (wav, sekunden).
    Nur 16-bit PCM wird bearbeitet, alles andere unveraendert durchgereicht."""
    with wave.open(io.BytesIO(wav_bytes), "rb") as w:
        params = w.getparams()
        rohdaten = w.readframes(w.getnframes())
    dauer = params.nframes / float(params.framerate or 1)
    if params.sampwidth != 2 or not rohdaten:
        return wav_bytes, dauer
    proben = array("h")
    proben.frombytes(rohdaten)
    n = len(proben)
    if not n:
        return wav_bytes, dauer
    rms = math.sqrt(sum(p * p for p in proben) / n) / 32768.0
    spitze = max(abs(p) for p in proben) / 32768.0
    if rms <= 0 or spitze <= 0:
        return wav_bytes, dauer
    faktor = min(ZIEL_RMS / rms, SPITZE_MAX / spitze)
    if 0.95 < faktor < 1.05:
        return wav_bytes, dauer
    grenze = 32767
    neu = array("h", (max(-grenze, min(grenze, int(p * faktor))) for p in proben))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams(params)
        w.writeframes(neu.tobytes())
    return out.getvalue(), dauer


def vertone(text: str, ziel: Path) -> float | None:
    """Schreibt die WAV-Datei und gibt ihre Dauer in Sekunden zurueck."""
    roh = synthetisiere(text)
    if not roh:
        return None
    try:
        wav, dauer = anheben(roh)
    except (wave.Error, EOFError) as exc:
        logger.warning("briefing: TTS lieferte kein lesbares WAV (%s)", exc)
        return None
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_suffix(".tmp")
    tmp.write_bytes(wav)
    tmp.replace(ziel)
    return round(dauer, 1)
