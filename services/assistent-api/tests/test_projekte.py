"""Das ProjectDeck-Werkzeug gegen eine erfundene Lage, ohne Netz und ohne Modell."""
import asyncio
from datetime import date

from app.werkzeuge import projekte as pj

LAGE = {
    "heute": "2026-12-21",
    "tage": 42,
    "karten": [
        {"id": 1, "slug": "umzug", "name": "Umzug", "offen": 7, "hoch": 2, "ueberfaellig": 1,
         "erledigt_7": 2, "zuletzt_bewegt": "2026-12-19",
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
    assert r["antwort"].startswith(
        "Umzug: 7 offen, 1 überfällig, diese Woche 2 erledigt, zuletzt vor 2 Tagen bewegt. "
        "Nächster Schritt: Kartons bestellen.")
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


# ── Stand: wo stehen die Projekte ─────────────────────────────────────────

FRAGE = {"art": "frage", "ausschnitt": "x", "ziel_id": None, "text": None}

STAND_LAGE = {**LAGE, "karten": [
    {"id": 1, "slug": "umzug", "name": "Umzug", "offen": 7, "hoch": 2, "ueberfaellig": 1, "erledigt_7": 2,
     "zuletzt_bewegt": "2026-12-19", "schritt": "Kartons bestellen", "naechstes": None},
    {"id": 2, "slug": "garten", "name": "Garten", "offen": 3, "hoch": 0, "ueberfaellig": 0, "erledigt_7": 0,
     "zuletzt_bewegt": "2026-12-01", "schritt": None, "naechstes": None},
    {"id": 4, "slug": "keller", "name": "Keller", "offen": 1, "hoch": 0, "ueberfaellig": 0, "erledigt_7": 0,
     "zuletzt_bewegt": "2026-10-01", "schritt": "Regal", "naechstes": None},
    {"id": 5, "slug": "auto", "name": "Auto", "offen": 0, "hoch": 0, "ueberfaellig": 1, "erledigt_7": 0,
     "zuletzt_bewegt": None, "schritt": None, "naechstes": None},
]}


def stand_lauf(nachricht, *aktionen, extra=None):
    daten = {"/api/lage": STAND_LAGE, **(extra or {})}

    async def holen(pfad, **kw):
        return daten.get(pfad)

    return asyncio.run(pj.beantworten(holen, date(2026, 12, 21), nachricht, antwort(*aktionen, satz="Alles prima, 99 Projekte.")))


def test_stand_ueberblick_in_drei_gruppen():
    text = pj.stand_text(STAND_LAGE, date(2026, 12, 21))
    bewegung, steht, ruht = text.split("\n\n")
    assert bewegung == ("In Bewegung (1):\n• Umzug: 7 offen, 1 überfällig, diese Woche 2 erledigt, "
                        "zuletzt vor 2 Tagen bewegt. Nächster Schritt: Kartons bestellen")
    assert steht == "Steht seit über einer Woche (1):\n• Garten: 3 offen, zuletzt vor 20 Tagen bewegt"
    # Ruhendes nur beim Namen, alphabetisch; Überfälliges bleibt sichtbar.
    assert ruht == "Ruht seit 28 Tagen oder länger (2): Auto (1 überfällig), Keller."


def test_wo_stehen_meine_projekte_per_regel_nicht_vom_modell():
    for satz in ("Wo stehen meine Projekte gerade?", "gib mir einen Überblick",
                 "wie ist der Stand?", "was hat sich bewegt?"):
        r = stand_lauf(satz, FRAGE)
        assert r["antwort"].startswith("In Bewegung (1):"), satz
        assert "99" not in r["antwort"]


def test_schritt_ohne_projekt_wird_ueberblick():
    r = stand_lauf("wie laufen meine Projekte?", {"art": "schritt", "ausschnitt": "x", "ziel_id": None, "text": None})
    assert r["antwort"].startswith("In Bewegung") and r["verworfen"] == []


def test_stand_mit_projekt_ist_projektstand_mit_logbuch():
    logbuch = {"eintraege": [
        {"art": "erledigt", "datum": "2026-12-19", "text": "Kartons gezählt"},
        {"art": "budget", "datum": "2026-12-18", "text": None},
        {"art": "status", "datum": "2026-12-15", "alt": "idee", "neu": "aktiv", "text": None},
        {"art": "eintrag", "datum": "2026-12-14", "text": "Makler angerufen"},
        {"art": "eintrag", "datum": "2026-12-10", "text": "vierter Eintrag, über der Grenze"},
    ]}
    r = stand_lauf("wie steht es um den Umzug?", {"art": "stand", "ausschnitt": "x", "ziel_id": "p-1", "text": None},
                   extra={"/api/projects/1/logbuch": logbuch})
    assert r["antwort"] == (
        "Umzug: 7 offen, 1 überfällig, diese Woche 2 erledigt, zuletzt vor 2 Tagen bewegt. "
        "Nächster Schritt: Kartons bestellen.\nZuletzt:\n• 19.12. erledigt: Kartons gezählt\n"
        "• 15.12. Status idee → aktiv\n• 14.12. Makler angerufen")


def test_logbuch_fehlt_stand_bleibt():
    async def holen(pfad, **kw):
        if pfad.endswith("/logbuch"):
            raise pj.AbrufFehler("HTTP 502")
        return STAND_LAGE if pfad == "/api/lage" else None

    r = asyncio.run(pj.beantworten(holen, date(2026, 12, 21), "wie steht der Garten?",
                                   antwort({"art": "schritt", "ausschnitt": "x", "ziel_id": "p-2", "text": None})))
    assert r["antwort"] == "Garten: 3 offen, zuletzt vor 20 Tagen bewegt." and r["verworfen"] == []


def test_aufgabe_neben_stand_frage_bleibt_karte():
    r = stand_lauf("wie ist der Stand, und beim Garten muss ich Erde bestellen",
                   {"art": "aufgabe", "ausschnitt": "beim Garten muss ich Erde bestellen", "ziel_id": "p-2",
                    "text": "Erde bestellen"})
    assert len(r["karten"]) == 1
