"""Anlege-Schluessel gegen doppeltes Anlegen, Energie-Vorbelegung, „nur diese planen“,
neutrale Belegung fuer vertrauliche Listen (alle seit 2026-12-12)."""
import pytest

from app.energie import vorbelegt

from test_kalender import _belegungen, kal  # noqa: F401


def _neu(client, kopf, status=201, **felder):
    antwort = client.post("/api/aufgaben", json={"titel": "Reifen wechseln", **felder}, headers=kopf)
    assert antwort.status_code == status, antwort.text
    return antwort.json()


# --- Anlege-Schluessel ----------------------------------------------------


def test_derselbe_schluessel_zweimal_legt_einmal_an(client, kopf):
    erste = _neu(client, kopf, anlege_schluessel="lokal-1-1/abc-123")
    zweite = _neu(client, kopf, status=200, anlege_schluessel="lokal-1-1/abc-123")
    assert zweite["id"] == erste["id"]
    alle = client.get("/api/aufgaben", headers=kopf).json()
    assert [a["id"] for a in alle] == [erste["id"]]


def test_schluessel_gilt_je_konto_und_ohne_schluessel_wie_bisher(client, kopf, kopf_zwei):
    eigene = _neu(client, kopf, anlege_schluessel="gleicher-schluessel")
    fremde = _neu(client, kopf_zwei, anlege_schluessel="gleicher-schluessel")
    assert eigene["id"] != fremde["id"]
    _neu(client, kopf)
    _neu(client, kopf)
    assert len(client.get("/api/aufgaben", headers=kopf).json()) == 3


def test_wiederholung_nach_aenderung_liefert_den_neuen_stand(client, kopf):
    a = _neu(client, kopf, anlege_schluessel="schluessel-aenderung")
    client.put(f"/api/aufgaben/{a['id']}", json={"titel": "Winterreifen"}, headers=kopf)
    nochmal = _neu(client, kopf, status=200, titel="Reifen wechseln", anlege_schluessel="schluessel-aenderung")
    assert nochmal["titel"] == "Winterreifen", "die Wiederholung ueberschreibt nichts"


def test_zu_kurzer_schluessel_wird_abgelehnt(client, kopf):
    _neu(client, kopf, status=422, anlege_schluessel="kurz")


# --- Energie --------------------------------------------------------------


@pytest.mark.parametrize("titel,dauer,erwartet", [
    ("Bad putzen", None, "hoch"),
    ("Steuererklärung", None, "hoch"),
    ("Irgendwas", 120, "hoch"),
    ("Arzt anrufen", None, "niedrig"),
    ("Mail an Vermieter", None, "niedrig"),
    ("Rechnung bezahlen", None, "niedrig"),
    ("Zahnarzt", None, "mittel"),  # „zahl“ nur als Wortanfang, „Zahn“ trifft nicht
    ("Miete zahlen", None, "niedrig"),
    ("Irgendwas", 10, "niedrig"),
    ("Sport", 10, "hoch"),
    ("Kaputze flicken", None, "mittel"),
    ("Buch lesen", 45, "mittel"),
])
def test_vorbelegung(titel, dauer, erwartet):
    assert vorbelegt(titel, None, dauer) == erwartet


def test_vorbelegung_steht_daneben_eigener_wert_bleibt(client, kopf):
    a = _neu(client, kopf, titel="Keller entrümpeln")
    assert a["energie"] is None and a["energie_vorbelegt"] == "hoch"
    b = _neu(client, kopf, titel="Keller entrümpeln", energie="niedrig")
    assert b["energie"] == "niedrig"


def test_planer_bekommt_die_vorbelegung(kal, client, kopf):  # noqa: F811
    gesehen, antworten = kal
    antworten[("POST", "/api/assistant/vorschlag")] = {"suggestions": [], "deferred": []}
    a = _neu(client, kopf, titel="Fenster putzen")
    b = _neu(client, kopf, titel="Fenster putzen", energie="niedrig")
    client.post("/api/planen", json={"datum": "2026-11-04"}, headers=kopf)
    nach_id = {x["id"]: x for x in gesehen[-1][2]["json"]["aufgaben"]}
    assert nach_id[a["id"]]["energy_required"] == "high"
    assert nach_id[b["id"]]["energy_required"] == "low"


# --- Nur diese planen -----------------------------------------------------


def test_nur_plant_und_legt_allein_die_gewaehlten_fest(kal, client, kopf):  # noqa: F811
    gesehen, antworten = kal
    a = _neu(client, kopf, titel="A")
    b = _neu(client, kopf, titel="B")
    antworten[("POST", "/api/assistant/vorschlag")] = lambda kw: {"suggestions": [
        {"todo_id": x["id"], "title": x["title"], "start": "2026-11-04T16:00:00",
         "end": "2026-11-04T16:30:00", "minutes": 30} for x in kw["json"]["aufgaben"]], "deferred": []}
    plan = client.post("/api/planen", json={"datum": "2026-11-04", "festlegen": True, "nur": [b["id"]]},
                       headers=kopf).json()
    assert [v["aufgabe_id"] for v in plan["vorschlaege"]] == [b["id"]]
    assert [x["id"] for x in gesehen[0][2]["json"]["aufgaben"]] == [b["id"]]
    assert client.get(f"/api/aufgaben/{a['id']}", headers=kopf).json()["start"] is None
    assert client.get(f"/api/aufgaben/{b['id']}", headers=kopf).json()["start"] is not None


# --- Vertrauliche Listen nach aussen neutral ------------------------------


def test_belegung_aus_vertraulicher_liste_ohne_titel(kal, client, kopf):  # noqa: F811
    gesehen, _ = kal
    listen = {l["name"]: l["id"] for l in client.get("/api/listen", headers=kopf).json()}
    zeit = {"start": "2099-11-14T13:00:00", "ende": "2099-11-14T13:30:00"}
    geheim = _neu(client, kopf, titel="Termin Psychotherapie", liste_id=listen["Gesundheit"], **zeit)
    offen = _neu(client, kopf, titel="Reifen", liste_id=listen["Haushalt"], **zeit)
    titel = {e["id"]: e["titel"] for e in _belegungen(gesehen)[-1]}
    assert titel[geheim["id"]] == "privater Termin"
    assert titel[offen["id"]] == "Reifen"
