"""Zaehlt angenommene Token je Verfahren am Empfaenger (Aufgabe 732cecc5, Schritt 4).

Wozu: ein Dienst darf ``jwt_hs256_erlaubt = False`` erst setzen, wenn kein
HS256-Token mehr bei ihm ankommt. Ob das so ist, steht nirgends im Code (ein
Aufrufer ausserhalb des Repos stempelt vielleicht noch mit dem alten Schluessel),
also wird es am Eingang gemessen. Gezaehlt wird, was die Pruefung *bestanden*
hat; ein abgelehntes Token meldet die Pruefung selbst.

Ausgabe im Container-Log, Logger ``saganta_dienst.tokenzaehler``:

* ``Token-Verfahren neu (notizen-api): ES256:aufgaben-api``: beim ersten Token
  eines Verfahrens (bei ES256 je Aussteller) seit dem Start.
* ``Token-Verfahren (notizen-api) in 900 s: ES256:aufgaben-api=4 HS256=12``:
  hoechstens alle ``ABSTAND`` Sekunden, danach beginnt die Zaehlung neu.

Abfrage: ``docker logs --since 24h <container> 2>&1 | grep Token-Verfahren``.
Kein ``HS256`` mehr ueber einen ganzen Tag mit Verkehr = HS256 dort abschaltbar.

Die Zusammenfassung erscheint mit der ersten Anfrage NACH Ablauf des Abstands,
nicht per Zeitgeber: ohne Verkehr gibt es nichts zu melden, und ein Faden je
Dienst waere mehr Bewegung als die Frage wert ist. Die Zaehlung des letzten
Fensters vor einem Neustart geht dabei verloren; die Neu-Zeile nach dem Start
zeigt das Verfahren trotzdem.
Eigener Handler, weil die Dienste kein Root-Logging einrichten: ein
``log.info`` ginge sonst wortlos verloren (nur WARNING erreicht stderr).
"""
from __future__ import annotations

import logging
import sys
import threading
import time

ABSTAND = 900.0

log = logging.getLogger("saganta_dienst.tokenzaehler")
if not log.handlers:
    _h = logging.StreamHandler(sys.stderr)
    _h.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)
    log.propagate = False

_sperre = threading.Lock()
_zaehler: dict[tuple[str, str], int] = {}
_gesehen: set[tuple[str, str]] = set()
_fenster_beginn: float | None = None


def name_fuer(verfahren: str, aussteller: str | None = None) -> str:
    """``ES256:<kid>`` bei Ausstellern, sonst das Verfahren selbst."""
    return f"{verfahren}:{aussteller}" if aussteller else verfahren


def zaehle(zielgruppe: str, verfahren: str, *, jetzt: float | None = None) -> None:
    """Ein angenommenes Token. Darf nie werfen: Zaehlen ist keine Pruefung."""
    try:
        t = time.monotonic() if jetzt is None else jetzt
        neu = zusammenfassung = None
        global _fenster_beginn
        with _sperre:
            schluessel = (zielgruppe, verfahren)
            if schluessel not in _gesehen:
                _gesehen.add(schluessel)
                neu = schluessel
            if _fenster_beginn is None:
                _fenster_beginn = t
            elif t - _fenster_beginn >= ABSTAND and _zaehler:
                zusammenfassung = (t - _fenster_beginn, dict(_zaehler))
                _zaehler.clear()
                _fenster_beginn = t
            _zaehler[schluessel] = _zaehler.get(schluessel, 0) + 1
        if neu:
            log.info("Token-Verfahren neu (%s): %s", *neu)
        if zusammenfassung:
            dauer, stand = zusammenfassung
            for ziel in sorted({z for z, _ in stand}):
                teile = " ".join(f"{v}={n}" for (z, v), n in sorted(stand.items()) if z == ziel)
                log.info("Token-Verfahren (%s) in %d s: %s", ziel, dauer, teile)
    except Exception:  # pragma: no cover - Zaehlen darf keine Anfrage kosten
        pass


def _zuruecksetzen() -> None:
    """Nur fuer Tests."""
    global _fenster_beginn
    with _sperre:
        _zaehler.clear()
        _gesehen.clear()
        _fenster_beginn = None
