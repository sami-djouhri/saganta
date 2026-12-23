"""Das ProjectDeck-Werkzeug gegen eine erfundene Lage, ohne Netz und ohne Modell."""
import asyncio
from datetime import date

from app.werkzeuge import projekte as pj

LAGE = {
    "heute": "2026-12-21",
    "tage": 42,
    "karten": [
        {"id": 1, "slug": "umzug", "name": "Umzug", "offen": 7, "hoch": 2, "ueberfaellig": 1,
         "schritt": "Kartons bestellen", "naechstes": {"datum": "2026-12-23", "titel": "Übergabe", "art": "termin"}},
        {"id": 2, "slug": "garten", "name": "Garten", "offen": 3, "hoch": 0, "ueberfaellig": 0,
         "schritt": None, "naechstes": None},
    ],
    "projekte": {
        "umzug": {"id": 1, "name": "Umzug"},
        "garten": {"id": 2, "name": "Garten"},
        "garten-beete": {"id": 3, "name": "Hochbeete"},
    },
    "aufgaben_fehlen": False,
    "termine_fehlen": False,
}


def holer(extra=None):
    daten = {"/api/lage": LAGE, **(extra or {})}

    async def holen(pfad, **kw):
        return daten.get(pfad)

    return holen


def antwort(*aktionen, satz="ok"):
    async def frage(kontext):
        frage.kontext = kontext
        return {"antwort": satz, "aktionen": list(aktionen)}

    return frage


def lauf(nachricht, frage, extra=None, frueher=None):
    return asyncio.run(pj.beantworten(holer(extra), date(2026, 12, 21), nachricht, frage, frueher))


def test_kontext_wurzeln_zuerst():
    text, zuordnung = pj.kontext_bauen(LAGE)
    assert text.splitlines()[2:] == ["p-1 Umzug", "p-2 Garten", "p-3 Hochbeete"]
    assert zuordnung["p-3"] == {"slug": "garten-beete", "id": 3, "name": "Hochbeete"}


def test_lage_aus_der_rechnung_nicht_vom_modell():
    r = lauf("was steht an?", antwort({"art": "lage", "ausschnitt": "was steht an", "ziel_id": None, "text": None},
                                      satz="Du hast 99 Aufgaben."))
    assert "99" not in r["antwort"]
    assert "Umzug: 1 überfällig, 2 hoch, 7 offen. Nächster Schritt: Kartons bestellen" in r["antwort"]
    assert "Übergabe (übermorgen)" not in r["antwort"] and "Übergabe (23.12.)" in r["antwort"]


def test_lage_per_regel_wenn_modell_frage_sagt():
    r = lauf("Was ist überfällig?", antwort({"art": "frage", "ausschnitt": "x", "ziel_id": None, "text": None}))
    assert r["antwort"].startswith("• Umzug")


def test_logbuch_karte_mit_aktion():
    r = lauf("hab beim Garten heute die Beete umgegraben",
             antwort({"art": "logbuch", "ausschnitt": "hab beim Garten heute die Beete umgegraben",
                      "ziel_id": "p-2", "text": "Beete umgegraben"}))
    assert len(r["karten"]) == 1
    k = r["karten"][0]
    assert k["text"] == "Logbuch Garten: Beete umgegraben"
    a = k["optionen"][0]["daten"]["aktion"]
    assert a["aktion"] == "logbuch" and a["projekt_id"] == 2 and a["eintraege"] == ["Beete umgegraben"]
    assert len(a["schluessel"]) >= 8


def test_aufgabe_karte_traegt_slug():
    r = lauf("bei den Hochbeeten muss ich Erde bestellen",
             antwort({"art": "aufgabe", "ausschnitt": "Erde bestellen", "ziel_id": "p-3", "text": "Erde bestellen"}))
    a = r["karten"][0]["optionen"][0]["daten"]["aktion"]
    assert a == {**a, "aktion": "aufgabe", "projekt": "garten-beete", "eintraege": ["Erde bestellen"]}


def test_geratene_kennung_faellt_weg():
    # Das Modell nennt p-1 (Umzug), die Nachricht spricht vom Garten.
    r = lauf("beim Garten Zaun streichen",
             antwort({"art": "aufgabe", "ausschnitt": "Zaun streichen", "ziel_id": "p-1", "text": "Zaun streichen"}))
    assert r["karten"][0]["optionen"][0]["daten"]["aktion"]["projekt"] == "garten"


def test_ohne_projekt_verworfen():
    r = lauf("Zaun streichen",
             antwort({"art": "aufgabe", "ausschnitt": "Zaun streichen", "ziel_id": None, "text": "Zaun streichen"}))
    assert r["karten"] == [] and "kein Projekt" in r["verworfen"][0]["grund"]


def test_abgeschriebener_text_faellt_auf_ausschnitt():
    r = lauf("Garten: Rasen gemäht",
             antwort({"art": "logbuch", "ausschnitt": "Rasen gemäht", "ziel_id": "p-2", "text": "Beete umgegraben"}))
    assert r["karten"][0]["optionen"][0]["daten"]["aktion"]["eintraege"] == ["Rasen gemäht"]


def test_schritt_wurzel_und_unterprojekt():
    r = lauf("wie steht der Umzug?", antwort({"art": "schritt", "ausschnitt": "x", "ziel_id": "p-1", "text": None}))
    assert r["antwort"].startswith("Umzug: 7 offen, 1 überfällig. Nächster Schritt: Kartons bestellen.")
    extra = {"/api/projects/3": {"next_action": None},
             "/api/projects/3/aufgaben": [
                 {"titel": "Holz kaufen", "prioritaet": "mittel", "faellig": None},
                 {"titel": "Erde bestellen", "prioritaet": "hoch", "faellig": "2026-12-22"}]}
    r = lauf("was ist bei den Hochbeeten dran?",
             antwort({"art": "schritt", "ausschnitt": "x", "ziel_id": "p-3", "text": None}), extra)
    assert r["antwort"] == "Hochbeete: als Nächstes Erde bestellen (fällig morgen)."


def test_gleichstand_ist_undeutlich():
    zuordnung = {"p-1": {"slug": "a", "id": 1, "name": "Saganta Kalender"},
                 "p-2": {"slug": "b", "id": 2, "name": "Saganta Notizen"}}
    assert pj.projekt_finden({"ziel_id": None}, zuordnung, "bei Saganta was tun") is None
    assert pj.projekt_finden({"ziel_id": None}, zuordnung, "bei den Notizen was tun")["slug"] == "b"
