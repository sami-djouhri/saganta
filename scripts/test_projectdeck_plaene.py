#!/usr/bin/env python3
"""Tests fuer projectdeck-plaene.py, ohne pytest lauffaehig: python3 scripts/test_projectdeck_plaene.py"""
from __future__ import annotations

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("plaene", Path(__file__).resolve().parent / "projectdeck-plaene.py")
plaene = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plaene)

LANG = ("Der 404-Riegel auf host ist die Zusicherung und steht; der Tunnel-Ingress mit den 16 Namen "
        "ist der Ausloeser und laeuft noch, also sicher aber unaufgeraeumt.")


def test_umbenannt_mit_angehaengter_zusammenfassung_wird_erkannt():
    bestand = [{"title": "Cloudflare aufräumen", "description": LANG + "\n\nZusammengefasst am 22.11.:\n- mehr"}]
    treffer = plaene.umbenannte_aufgabe({"title": "tunnel-schliessen.sh laufen lassen", "description": LANG}, bestand)
    assert treffer is bestand[0]


def test_zeilenumbrueche_aendern_nichts():
    bestand = [{"title": "x", "description": LANG.replace("; ", ";\n")}]
    assert plaene.umbenannte_aufgabe({"title": "y", "description": LANG}, bestand) is bestand[0]


def test_kurzer_textbaustein_gilt_nicht_als_umbenannt():
    baustein = "Vorschlag aus der Android-Runde 20.11., nicht begonnen. [interne Notiz]"
    bestand = [{"title": "Widget", "description": baustein + " Owner 28.11."}]
    assert plaene.umbenannte_aufgabe({"title": "Offline-Seite", "description": baustein}, bestand) is None


def test_andere_beschreibung_ist_neu():
    bestand = [{"title": "x", "description": "ganz etwas anderes " * 10}]
    assert plaene.umbenannte_aufgabe({"title": "y", "description": LANG}, bestand) is None


def test_ohne_beschreibung_ist_neu():
    assert plaene.umbenannte_aufgabe({"title": "y"}, [{"title": "x", "description": None}]) is None




def test_wartefelder_gehen_an_den_dienst():
    aus = plaene.dienstform({"wartet_bis": "2027-01-15", "wartet_grund": "g"}, teil=True)
    assert aus == {"wartet_bis": "2027-01-15", "wartet_grund": "g"}


def test_leere_aenderung_bricht_mit_klarer_meldung_ab():
    deck = plaene.Deck("http://x.invalid", "t")
    try:
        deck.aufgabe_aendern(1, "abc", {"unbekannt": 1})
    except SystemExit as fehler:
        assert "nichts zu aendern" in str(fehler)
    else:
        raise AssertionError("kein Abbruch")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok {name}")
