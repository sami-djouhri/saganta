#!/usr/bin/env python3
"""Tests fuer konto_soll.py, ohne pytest lauffaehig: python3 scripts/test_konto_soll.py"""
from __future__ import annotations

import ast
import importlib.util
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("konto_soll", HIER / "konto_soll.py")
konto_soll = importlib.util.module_from_spec(spec)
spec.loader.exec_module(konto_soll)

CROSS_CHECK = Path.home() / "control-map" / "scripts" / "cross_check.py"


def _mit_map(text: str) -> None:
    datei = Path(tempfile.mkdtemp()) / "services.yaml"
    datei.write_text(text, encoding="utf-8")
    konto_soll.SERVICES_YAML = datei
    konto_soll._cache = None


def test_retired_ruht():
    _mit_map("- id: a\n  host: host\n  container: alt-api\n  expected_state: retired\n")
    assert konto_soll.ruht("alt-api") == "retired"


def test_leerer_zustand_soll_laufen():
    _mit_map("- id: b\n  host: host\n  container: neu-api\n")
    assert konto_soll.ruht("neu-api") is None


def test_anderer_wirt_zaehlt_nicht():
    _mit_map("- id: c\n  host: node1\n  container: fremd-api\n  expected_state: stopped\n")
    assert konto_soll.ruht("fremd-api") is None


def test_deckt_alle_ruhezustaende_der_control_map():
    """RUHEND darf keinen Wert aus cross_check.NON_RUNNING_STATES auslassen."""
    if not CROSS_CHECK.exists():
        print("  uebersprungen: control-map fehlt")
        return
    baum = ast.parse(CROSS_CHECK.read_text(encoding="utf-8"))
    kanon = None
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Assign) and any(
            isinstance(z, ast.Name) and z.id == "NON_RUNNING_STATES" for z in knoten.targets
        ):
            kanon = ast.literal_eval(knoten.value)
    assert kanon, "NON_RUNNING_STATES nicht gefunden"
    fehlt = set(kanon) - konto_soll.RUHEND
    assert not fehlt, f"RUHEND fehlt {sorted(fehlt)}"


if __name__ == "__main__":
    for name, f in sorted(globals().items()):
        if name.startswith("test_") and callable(f):
            f()
            print(f"ok {name}")
