"""Saganta Kontakte: Bestand, Papierkorb, Tage, Kalender-Spiegel und Umzug."""
from datetime import date, timedelta

import pytest

from app import kalender
from app.models import AbgleichOffen
from app.tage import jahrestag_kennung


@pytest.fixture
def kal(monkeypatch):
    """Ersetzt den kalender-bff. Haelt fest, was ankam."""
    gesehen: list[tuple[str, str, str, object]] = []
    antworten: dict = {}

    def aufruf(me, methode, pfad, **kw):
        gesehen.append((me.sub, methode, pfad, kw.get("json")))
        antwort = antworten.get((methode, pfad))
        if isinstance(antwort, Exception):
            raise antwort
        return antwort

    monkeypatch.setattr(kalender, "aufruf", aufruf)
    return gesehen, antworten


def _abgleiche(gesehen):
    return [j["eintraege"] for _, m, p, j in gesehen if (m, p) == ("PUT", "/api/contacts/abgleich")]


def test_anlegen_lesen_aendern(kal, client, kopf):
    r = client.post("/api/kontakte", json={"name": " Anna ", "telefon": "0151 123", "email": "",
                                          "gruppe": "Familie"}, headers=kopf)
    assert r.status_code == 201, r.text
    k = r.json()
    assert k["name"] == "Anna" and k["email"] is None and k["jahrestage"] == []
    r = client.patch(f"/api/kontakte/{k['id']}", json={"adresse": "Hauptstr. 1"}, headers=kopf)
    assert r.json()["adresse"] == "Hauptstr. 1" and r.json()["telefon"] == "0151 123"
    # Ohne Geburtstag und Jahrestag hat der Kalender nichts zu erfahren.
    assert _abgleiche(kal[0]) == []


def test_leerer_name_abgelehnt(kal, client, kopf):
    assert client.post("/api/kontakte", json={"name": "  "}, headers=kopf).status_code == 422
    k = client.post("/api/kontakte", json={"name": "B"}, headers=kopf).json()
    assert client.patch(f"/api/kontakte/{k['id']}", json={"name": None}, headers=kopf).status_code == 422


def test_mandanten_getrennt(kal, client, kopf, kopf_zwei):
    k = client.post("/api/kontakte", json={"name": "Geheim"}, headers=kopf).json()
    assert client.get("/api/kontakte", headers=kopf_zwei).json()["kontakte"] == []
    assert client.get(f"/api/kontakte/{k['id']}", headers=kopf_zwei).status_code == 404
    assert client.patch(f"/api/kontakte/{k['id']}", json={"name": "x"}, headers=kopf_zwei).status_code == 404
    assert client.delete(f"/api/kontakte/{k['id']}", headers=kopf_zwei).status_code == 404


def test_suche_und_gruppen(kal, client, kopf):
    client.post("/api/kontakte", json={"name": "Anna", "gruppe": "Familie"}, headers=kopf)
    client.post("/api/kontakte", json={"name": "Bert", "email": "bert@example.invalid",
                                      "gruppe": "Arbeit"}, headers=kopf)
    client.post("/api/kontakte", json={"name": "cem"}, headers=kopf)
    namen = [k["name"] for k in client.get("/api/kontakte", headers=kopf).json()["kontakte"]]
    assert namen == ["Anna", "Bert", "cem"]  # ohne Ruecksicht auf Gross/Klein
    assert [k["name"] for k in client.get("/api/kontakte?suche=EXAMPLE", headers=kopf).json()["kontakte"]] == ["Bert"]
    assert [k["name"] for k in client.get("/api/kontakte?gruppe=Familie", headers=kopf).json()["kontakte"]] == ["Anna"]
    assert client.get("/api/gruppen", headers=kopf).json() == ["Arbeit", "Familie"]


def test_geburtstag_und_jahrestag_gehen_in_den_kalender(kal, client, kopf):
    gesehen, _ = kal
    k = client.post("/api/kontakte", json={
        "name": "Anna", "geburtstag": "1995-03-10",
        "jahrestage": [{"bezeichnung": "Hochzeitstag", "datum": "2020-06-20"}],
    }, headers=kopf).json()
    letzte = _abgleiche(gesehen)[-1]
    assert letzte == [
        {"id": k["id"], "name": "Anna", "birthday": "1995-03-10", "art": "geburtstag"},
        {"id": jahrestag_kennung(k["id"], "Hochzeitstag", "2020-06-20"),
         "name": "Hochzeitstag Anna", "birthday": "2020-06-20", "art": "jahrestag"},
    ]
    # Eine Notiz aendert nichts am Kalender.
    vorher = len(_abgleiche(gesehen))
    client.patch(f"/api/kontakte/{k['id']}", json={"notiz": "mag Tee"}, headers=kopf)
    assert len(_abgleiche(gesehen)) == vorher
    # Loeschen nimmt beide Tage aus dem Kalender.
    client.delete(f"/api/kontakte/{k['id']}", headers=kopf)
    assert _abgleiche(gesehen)[-1] == []


def test_kalender_weg_kontakt_bleibt_und_abgleich_wird_nachgeholt(kal, client, kopf):
    gesehen, antworten = kal
    antworten[("PUT", "/api/contacts/abgleich")] = kalender.KalenderNichtErreichbar("weg")
    r = client.post("/api/kontakte", json={"name": "Anna", "geburtstag": "1995-03-10"}, headers=kopf)
    assert r.status_code == 201
    liste = client.get("/api/kontakte", headers=kopf).json()
    assert liste["kalender_aktuell"] is False and len(liste["kontakte"]) == 1

    from app import abgleich
    from app.db import SessionLocal

    del antworten[("PUT", "/api/contacts/abgleich")]
    db = SessionLocal()
    try:
        assert abgleich.nachholen(db) == 1
        assert db.query(AbgleichOffen).count() == 0
    finally:
        db.close()
    assert client.get("/api/kontakte", headers=kopf).json()["kalender_aktuell"] is True
    assert _abgleiche(gesehen)[-1][0]["name"] == "Anna"


def test_papierkorb(kal, client, kopf):
    k = client.post("/api/kontakte", json={"name": "Anna"}, headers=kopf).json()
    assert client.delete(f"/api/kontakte/{k['id']}", headers=kopf).status_code == 204
    assert client.get("/api/kontakte", headers=kopf).json()["kontakte"] == []
    korb = client.get("/api/papierkorb", headers=kopf).json()
    assert [x["id"] for x in korb] == [k["id"]] and korb[0]["geloescht_am"]
    r = client.post(f"/api/papierkorb/{k['id']}/wiederherstellen", headers=kopf)
    assert r.status_code == 200 and r.json()["geloescht_am"] is None
    client.delete(f"/api/kontakte/{k['id']}", headers=kopf)
    assert client.delete(f"/api/papierkorb/{k['id']}", headers=kopf).status_code == 204
    assert client.get("/api/papierkorb", headers=kopf).json() == []


def test_papierkorb_leert_sich_nach_30_tagen(kal, client, kopf):
    from app.db import SessionLocal
    from app.models import Kontakt, jetzt

    k = client.post("/api/kontakte", json={"name": "Alt"}, headers=kopf).json()
    client.delete(f"/api/kontakte/{k['id']}", headers=kopf)
    db = SessionLocal()
    db.get(Kontakt, k["id"]).geloescht_am = jetzt() - timedelta(days=31)
    db.commit()
    db.close()
    assert client.get("/api/papierkorb", headers=kopf).json() == []


def test_anstehend(kal, client, kopf):
    heute = date.today()
    in_drei = heute + timedelta(days=3)
    client.post("/api/kontakte", json={"name": "Anna", "geburtstag": in_drei.replace(year=in_drei.year - 30).isoformat()}, headers=kopf)
    client.post("/api/kontakte", json={"name": "Bert", "jahrestage": [
        {"bezeichnung": "Kennenlerntag", "datum": heute.replace(year=heute.year - 2).isoformat()}]}, headers=kopf)
    client.post("/api/kontakte", json={"name": "Fern", "geburtstag": (heute + timedelta(days=40)).replace(year=1990).isoformat()}, headers=kopf)
    a = client.get("/api/anstehend?tage=30", headers=kopf).json()
    assert [(x["name"], x["art"], x["in_tagen"], x["zahl"]) for x in a] == [
        ("Bert", "jahrestag", 0, 2), ("Anna", "geburtstag", 3, 30)]


def test_umzug_aus_dem_kalender_ist_idempotent(kal, client, kopf):
    gesehen, antworten = kal
    antworten[("GET", "/api/contacts")] = [
        {"id": "11111111-1111-1111-1111-111111111111", "name": "Oma", "birthday": "1940-02-29",
         "email": None, "phone": None, "notes": None, "address": None},
        {"id": "22222222-2222-2222-2222-222222222222", "name": "Hochzeitstag X",
         "birthday": "2020-01-01", "art": "jahrestag"},
    ]
    r = client.post("/api/umzug/kalender", headers=kopf).json()
    assert r == {"gefunden": 2, "uebernommen": 1, "schon_da": 0}
    k = client.get("/api/kontakte/11111111-1111-1111-1111-111111111111", headers=kopf).json()
    assert k["herkunft"] == "kalender:11111111-1111-1111-1111-111111111111"
    assert _abgleiche(gesehen)[-1][0]["id"] == "11111111-1111-1111-1111-111111111111"
    assert client.post("/api/umzug/kalender", headers=kopf).json()["uebernommen"] == 0


def test_umzug_ohne_kalender_ist_502(kal, client, kopf):
    kal[1][("GET", "/api/contacts")] = kalender.KalenderNichtErreichbar("weg")
    assert client.post("/api/umzug/kalender", headers=kopf).status_code == 502


def test_ohne_token_401(client):
    assert client.get("/api/kontakte").status_code in (401, 403)


def test_anlegen_mit_herkunft_ist_wiederholbar(kal, client, kopf, kopf_zwei):
    rumpf = {"name": "Clara", "herkunft": "app:" + "a" * 32, "geburtstag": "1990-05-04"}
    r1 = client.post("/api/kontakte", json=rumpf, headers=kopf)
    assert r1.status_code == 201, r1.text
    r2 = client.post("/api/kontakte", json=rumpf, headers=kopf)
    assert r2.status_code == 200 and r2.json()["id"] == r1.json()["id"]
    assert len(client.get("/api/kontakte", headers=kopf).json()["kontakte"]) == 1
    # Der Kalender erfaehrt den Geburtstag einmal, nicht bei der Wiederholung.
    assert len(_abgleiche(kal[0])) == 1
    # Ein anderer Mandant mit derselben Herkunft bekommt seinen eigenen Kontakt.
    r3 = client.post("/api/kontakte", json=rumpf, headers=kopf_zwei)
    assert r3.status_code == 201 and r3.json()["id"] != r1.json()["id"]


def test_geloeschter_telefonkontakt_kehrt_nicht_zurueck(kal, client, kopf):
    rumpf = {"name": "Dora", "herkunft": "telefon:" + "b" * 32}
    k = client.post("/api/kontakte", json=rumpf, headers=kopf).json()
    assert client.delete(f"/api/kontakte/{k['id']}", headers=kopf).status_code == 204
    r = client.post("/api/kontakte", json=rumpf, headers=kopf)
    assert r.status_code == 200 and r.json()["geloescht_am"] is not None
    assert client.get("/api/kontakte", headers=kopf).json()["kontakte"] == []


def test_herkunft_kalender_und_unsinn_abgelehnt(kal, client, kopf):
    for h in ("kalender:123", "app:XYZ", "telefon:", "app:" + "a" * 60):
        assert client.post("/api/kontakte", json={"name": "E", "herkunft": h}, headers=kopf).status_code == 422, h


def test_abgleich_schickt_einen_wachsenden_stand(kal, client, kopf):
    """Der Kalender verwirft aeltere Vollabgleiche; dafuer muss der Stand wachsen."""
    gesehen, _ = kal
    k = client.post("/api/kontakte", json={"name": "Anna", "geburtstag": "1990-03-10"}, headers=kopf).json()
    client.patch(f"/api/kontakte/{k['id']}", json={"geburtstag": "1990-03-11"}, headers=kopf)
    staende = [j["stand"] for _, m, p, j in gesehen if (m, p) == ("PUT", "/api/contacts/abgleich")]
    assert len(staende) >= 2
    assert all(isinstance(s, int) for s in staende)
    assert staende == sorted(staende) and staende[0] < staende[-1]


def test_alter_erfolg_loescht_den_merker_eines_neueren_fehlers_nicht(monkeypatch):
    from app import abgleich
    from app.auth import Me
    from app.db import SessionLocal

    me = Me(sub="nutzer-eins", email="nutzer-eins@example.invalid")
    # Der alte Lauf nimmt seinen Stand, dann scheitert ein neuerer, dann kommt
    # der alte erst an.
    staende = iter([100, 200])
    monkeypatch.setattr(abgleich.time, "time_ns", lambda: next(staende))
    with SessionLocal() as db:
        alt = Me(sub=me.sub, email=me.email)

        def aufruf_alt(m, methode, pfad, json=None):
            # Waehrend der alte Lauf unterwegs ist, scheitert der neuere.
            monkeypatch.setattr(kalender, "aufruf", aufruf_weg)
            with SessionLocal() as db2:
                assert abgleich.abgleichen(db2, me) is False

        def aufruf_weg(*a, **k):
            raise kalender.KalenderNichtErreichbar("weg")

        monkeypatch.setattr(kalender, "aufruf", aufruf_alt)
        assert abgleich.abgleichen(db, alt) is True
        assert abgleich.offen(db, me.sub) is True


def test_sammel_papierkorb_und_zurueck(kal, client, kopf, kopf_zwei):
    gesehen, _ = kal
    a = client.post("/api/kontakte", json={"name": "Anna", "geburtstag": "1990-05-01"}, headers=kopf).json()
    b = client.post("/api/kontakte", json={"name": "Bert"}, headers=kopf).json()
    c = client.post("/api/kontakte", json={"name": "Clara"}, headers=kopf).json()
    fremd = client.post("/api/kontakte", json={"name": "Fremd"}, headers=kopf_zwei).json()
    vorher = len(_abgleiche(gesehen))

    r = client.post("/api/papierkorb/sammel", headers=kopf,
                    json={"ids": [a["id"], b["id"], a["id"], fremd["id"], "gibt-es-nicht"]})
    assert r.status_code == 200, r.text
    # Doppelte, fremde und unbekannte Kennungen fallen still heraus.
    assert r.json()["ids"] == [a["id"], b["id"]]
    assert [k["name"] for k in client.get("/api/kontakte", headers=kopf).json()["kontakte"]] == ["Clara"]
    assert {k["id"] for k in client.get("/api/papierkorb", headers=kopf).json()} == {a["id"], b["id"]}
    # Ein Abgleich fuer die ganze Auswahl, und Anna ist darin nicht mehr.
    abgl = _abgleiche(gesehen)
    assert len(abgl) == vorher + 1 and all(e["name"] != "Anna" for e in abgl[-1])
    assert client.get("/api/kontakte", headers=kopf_zwei).json()["kontakte"][0]["name"] == "Fremd"

    # Schon im Papierkorb: ein zweiter Zug verschiebt nichts.
    assert client.post("/api/papierkorb/sammel", headers=kopf, json={"ids": [a["id"]]}).json()["ids"] == []

    r = client.post("/api/papierkorb/sammel/wiederherstellen", headers=kopf,
                    json={"ids": [a["id"], b["id"], c["id"]]})
    assert r.json()["ids"] == [a["id"], b["id"]]
    assert len(client.get("/api/kontakte", headers=kopf).json()["kontakte"]) == 3
    assert any(e["name"] == "Anna" for e in _abgleiche(gesehen)[-1])


def test_sammel_braucht_eine_auswahl(kal, client, kopf):
    assert client.post("/api/papierkorb/sammel", headers=kopf, json={"ids": []}).status_code == 422
    assert client.post("/api/papierkorb/sammel", headers=kopf,
                       json={"ids": [str(i) for i in range(501)]}).status_code == 422
    assert client.post("/api/papierkorb/sammel", json={"ids": ["x"]}).status_code == 401
