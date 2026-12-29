#!/usr/bin/env python3
"""Aufrufgraph der Backend-Token aus dem Code, Abgleich mit der Ausstellerdatei.

Wofuer (Aufgabe 732cecc5, Welle 1): beim Umstieg von einem gemeinsamen HS256-
Schluessel auf ES256 je Aussteller traegt ``infra/aussteller/aussteller.json`` je
ausstellendem Dienst die Zielgruppen, die er ansprechen darf (die Kante im
Aufrufgraphen, gelesen von ``saganta_dienst.aussteller``). Fehlt dort eine Kante,
die der Code benutzt, scheitert der Aufruf nach dem Umstieg mit 401; steht dort
eine, die der Code nicht mehr benutzt, bleibt eine Berechtigung liegen. Beides
faellt erst im Betrieb auf, deshalb leitet dieses Skript die Kanten aus dem Code
ab und die CI vergleicht (``services/_geteilt/tests/test_aufrufgraph.py``).

Regel: eine Einheit ist ``apps/<name>`` oder ``services/<name>``; ihr Schluesselname
(``kid``) ist der Ordnername. Eine Einheit stempelt, wenn ihr Code eine der
Stempel-Marken enthaelt. Jede bekannte Zielgruppe, die in ihrem Code als ganzes
String-Literal steht (nicht in Kommentarzeilen, nicht in Tests), ist eine Kante.
Pakete unter ``packages/`` zaehlen fuer jede App, die sie in ihrer package.json
nennt. Die Regel liest bewusst breit: die Stempel stehen in fuenf Formen im Code
(inline ``jwt.encode``, ``_token(me, '...')``, ``token_fuer``, ``tresor_wurzel``,
ein Zielwoerterbuch im assistent-api). Eine zu breite Kante zeigt die Fundstelle,
eine fehlende zeigt nichts; deshalb lieber breit und von Hand durchsehen.

Bekannte Zielgruppen: die Empfaenger unter ``services/`` (``EXPECTED_AUDIENCE`` /
``ERWARTETE_ZIELGRUPPE`` in ``app/auth.py``) plus ``AUSSERHALB`` (Empfaenger in
anderen Repos oder hinter dem auth-proxy).

  scripts/aufrufgraph.py              Kanten mit Fundstellen zeigen
  scripts/aufrufgraph.py --pruefen    Abgleich mit der Ausstellerdatei (Exit 1 bei Abweichung)
  scripts/aufrufgraph.py --schreiben  Ausstellerdatei auf den Code-Stand bringen
                                      (oeffentliche Schluessel und Sperren bleiben)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
DATEI = WURZEL / "infra" / "aussteller" / "aussteller.json"

# Empfaenger ausserhalb von services/ (eigene Repos, Mobil-Kette ueber den auth-proxy).
AUSSERHALB = {
    "lager-api", "mealprep-api", "fitness-api", "einkaufsliste-api", "lifeops",
}

STEMPEL_MARKEN = (
    "jwt.encode(", "issueBackendToken(", "dienst_token(", "aussteller.stempel(",
    "tresor_wurzel.",
)
ENDUNGEN = {".py", ".ts", ".js", ".mjs"}
AUSLASSEN_ORDNER = {
    "node_modules", ".svelte-kit", "build", "dist", "tests", "test", "__pycache__",
    ".venv", "venv", "scripts", "e2e",
}
KOMMENTAR = re.compile(r"^\s*(#|//|\*|/\*)")
EMPFAENGER = re.compile(
    r"^(?:EXPECTED_AUDIENCE|ERWARTETE_ZIELGRUPPE)\s*=\s*[\"']([a-z0-9-]+)[\"']", re.M)


def _quellen(ordner: Path):
    for pfad in sorted(ordner.rglob("*")):
        if not pfad.is_file() or pfad.suffix not in ENDUNGEN:
            continue
        teile = set(pfad.relative_to(ordner).parts[:-1])
        if teile & AUSLASSEN_ORDNER:
            continue
        name = pfad.name
        if ".test." in name or ".spec." in name or name.startswith("test_"):
            continue
        yield pfad


def empfaenger() -> dict[str, str]:
    """Zielgruppe -> Dienst, aus ``services/*/app/auth.py``."""
    gefunden: dict[str, str] = {}
    for auth in sorted(WURZEL.glob("services/*/app/auth.py")):
        m = EMPFAENGER.search(auth.read_text(encoding="utf-8"))
        if m:
            gefunden[m.group(1)] = auth.parents[1].name
    return gefunden


def _paket_namen() -> dict[str, Path]:
    namen = {}
    for pj in WURZEL.glob("packages/*/package.json"):
        try:
            namen[json.loads(pj.read_text(encoding="utf-8"))["name"]] = pj.parent
        except (ValueError, KeyError):
            continue
    return namen


def _einheiten() -> dict[str, list[Path]]:
    """kid -> Quellordner (eigener Ordner plus genutzte Pakete)."""
    pakete = _paket_namen()
    einheiten: dict[str, list[Path]] = {}
    for ordner in sorted(WURZEL.glob("services/*")):
        if ordner.is_dir() and not ordner.name.startswith("_"):
            einheiten[ordner.name] = [ordner]
    for ordner in sorted(WURZEL.glob("apps/*")):
        if not ordner.is_dir():
            continue
        quellen = [ordner]
        pj = ordner / "package.json"
        if pj.exists():
            daten = json.loads(pj.read_text(encoding="utf-8"))
            for feld in ("dependencies", "devDependencies"):
                for name in daten.get(feld, {}) or {}:
                    if name in pakete:
                        quellen.append(pakete[name])
        einheiten[ordner.name] = quellen
    return einheiten


def graph() -> tuple[dict[str, dict[str, list[str]]], dict[str, str]]:
    """kid -> Zielgruppe -> Fundstellen; dazu die Empfaengerliste."""
    ziele = empfaenger()
    bekannt = set(ziele) | AUSSERHALB
    muster = re.compile(r"[\"'](" + "|".join(sorted(map(re.escape, bekannt))) + r")[\"']")
    kanten: dict[str, dict[str, list[str]]] = {}
    for kid, ordner_liste in _einheiten().items():
        eigene = {z for z, d in ziele.items() if d == kid}
        stempelt = False
        funde: dict[str, list[str]] = {}
        for ordner in ordner_liste:
            for pfad in _quellen(ordner):
                text = pfad.read_text(encoding="utf-8", errors="replace")
                if any(m in text for m in STEMPEL_MARKEN):
                    stempelt = True
                for nr, zeile in enumerate(text.splitlines(), 1):
                    if KOMMENTAR.match(zeile):
                        continue
                    for treffer in muster.finditer(zeile):
                        ziel = treffer.group(1)
                        if ziel in eigene:
                            continue
                        funde.setdefault(ziel, []).append(
                            f"{pfad.relative_to(WURZEL)}:{nr}")
        if stempelt and funde:
            kanten[kid] = dict(sorted(funde.items()))
    return kanten, ziele


def lies_datei() -> dict:
    if not DATEI.exists():
        return {"aussteller": {}}
    return json.loads(DATEI.read_text(encoding="utf-8"))


def abweichungen(kanten, datei) -> list[str]:
    eintraege = datei.get("aussteller", {})
    befunde = []
    for kid in sorted(set(kanten) | set(eintraege)):
        code = set(kanten.get(kid, {}))
        akte = set((eintraege.get(kid) or {}).get("zielgruppen") or [])
        for z in sorted(code - akte):
            befunde.append(f"FEHLT   {kid} -> {z} (Code: {kanten[kid][z][0]})")
        for z in sorted(akte - code):
            befunde.append(f"ZUVIEL  {kid} -> {z} (steht in der Datei, kein Code ruft es)")
    return befunde


def schreiben(kanten, datei) -> dict:
    alt = datei.get("aussteller", {})
    neu = {}
    for kid in sorted(kanten):
        vorher = alt.get(kid) or {}
        neu[kid] = {
            "oeffentlich": vorher.get("oeffentlich", ""),
            "zielgruppen": sorted(kanten[kid]),
            "gesperrt": bool(vorher.get("gesperrt", False)),
        }
    return {
        "_hinweis": (
            "Kanten erzeugt von scripts/aufrufgraph.py --schreiben, geprueft in der CI "
            "(services/_geteilt/tests/test_aufrufgraph.py). Nur oeffentliche Schluessel; "
            "ein leeres 'oeffentlich' heisst: dieser Aussteller stempelt noch HS256, "
            "ein ES256-Token von ihm gilt nirgends (fail closed)."
        ),
        "aussteller": neu,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    wahl = ap.add_mutually_exclusive_group()
    wahl.add_argument("--pruefen", action="store_true")
    wahl.add_argument("--schreiben", action="store_true")
    args = ap.parse_args()
    kanten, ziele = graph()
    if args.schreiben:
        inhalt = schreiben(kanten, lies_datei())
        DATEI.parent.mkdir(parents=True, exist_ok=True)
        DATEI.write_text(json.dumps(inhalt, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")
        print(f"{DATEI.relative_to(WURZEL)}: {len(kanten)} Aussteller, "
              f"{sum(len(v) for v in kanten.values())} Kanten")
        return 0
    if args.pruefen:
        befunde = abweichungen(kanten, lies_datei())
        for b in befunde:
            print(b)
        if befunde:
            print("Abgleich: scripts/aufrufgraph.py (Fundstellen), dann --schreiben")
            return 1
        print(f"Ausstellerdatei passt zum Code ({len(kanten)} Aussteller)")
        return 0
    print("Empfaenger:", ", ".join(f"{z} ({d})" for z, d in sorted(ziele.items())))
    print("Ausserhalb:", ", ".join(sorted(AUSSERHALB)))
    for kid, ziele_kid in kanten.items():
        print(f"\n{kid}")
        for z, orte in ziele_kid.items():
            mehr = f" (+{len(orte) - 1})" if len(orte) > 1 else ""
            print(f"  -> {z:18} {orte[0]}{mehr}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
