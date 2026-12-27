"""Die Aufgaben selbst: anlegen, aendern, leeren, verschieben, Mandantengrenze."""
from conftest import token_fuer


def _neu(client, kopf, **felder):
    antwort = client.post("/api/aufgaben", json={"titel": "Reifen wechseln", **felder}, headers=kopf)
    assert antwort.status_code == 201, antwort.text
    return antwort.json()


def test_ohne_token_kein_zugriff(client):
    assert client.get("/api/aufgaben").status_code == 401


def test_fremde_zielgruppe_wird_abgelehnt(client):
    kopf = {"Authorization": f"Bearer {token_fuer('nutzer-eins', aud='kalender-bff')}"}
    assert client.get("/api/aufgaben", headers=kopf).status_code == 401


def test_anlegen_mit_nur_titel_liegt_im_vorrat(client, kopf):
    a = _neu(client, kopf)
    assert a["prioritaet"] == "mittel"
    assert a["faellig"] is None and a["tag"] is None and a["start"] is None
    assert [x["id"] for x in client.get("/api/aufgaben", headers=kopf).json()] == [a["id"]]


def test_erstellt_am_wird_ausgeliefert_und_bleibt_beim_aendern(client, kopf):
    """Das Alter einer Aufgabe muss lesbar sein; geaendert_am springt bei jeder Notiz."""
    a = _neu(client, kopf)
    assert a["erstellt_am"]
    b = client.put(f"/api/aufgaben/{a['id']}", json={"notiz": "Stand nachgetragen"}, headers=kopf).json()
    assert b["erstellt_am"] == a["erstellt_am"]
    assert client.get("/api/aufgaben", headers=kopf).json()[0]["erstellt_am"] == a["erstellt_am"]


def test_leerer_titel_und_vierte_prioritaet_werden_abgelehnt(client, kopf):
    assert client.post("/api/aufgaben", json={"titel": "   "}, headers=kopf).status_code == 422
    assert client.post("/api/aufgaben", json={"titel": "x", "prioritaet": "dringend"}, headers=kopf).status_code == 422


def test_null_leert_weglassen_laesst_stehen(client, kopf):
    """Der Fehler, den der kalender-bff bis zum 13.09. hatte: Leeren ging nicht."""
    a = _neu(client, kopf, faellig="2026-11-04", notiz="im Keller", dauer_min=30)
    b = client.put(f"/api/aufgaben/{a['id']}", json={"faellig": None, "prioritaet": "hoch"}, headers=kopf).json()
    assert b["faellig"] is None
    assert b["prioritaet"] == "hoch"
    assert b["notiz"] == "im Keller", "nicht geschicktes Feld darf nicht geleert werden"
    assert b["dauer_min"] == 30


def test_titel_null_wird_abgelehnt(client, kopf):
    a = _neu(client, kopf)
    assert client.put(f"/api/aufgaben/{a['id']}", json={"titel": None}, headers=kopf).status_code == 422


def test_zeit_mit_offset_wird_berliner_wanduhrzeit(client, kopf):
    a = _neu(client, kopf)
    b = client.put(f"/api/aufgaben/{a['id']}", headers=kopf, json={
        "start": "2026-11-04T15:00:00+00:00", "ende": "2026-11-04T15:30:00+00:00"}).json()
    assert b["start"].startswith("2026-11-04T16:00")


def test_abhaken_zweimal_behaelt_den_zeitpunkt(client, kopf):
    a = _neu(client, kopf)
    erst = client.post(f"/api/aufgaben/{a['id']}/erledigt", headers=kopf).json()
    zweit = client.post(f"/api/aufgaben/{a['id']}/erledigt", headers=kopf).json()
    assert erst["erledigt"] and erst["erledigt_am"] == zweit["erledigt_am"]
    assert client.get("/api/aufgaben", headers=kopf).json() == []
    assert [x["id"] for x in client.get("/api/aufgaben?erledigte=true", headers=kopf).json()] == [a["id"]]
    offen = client.post(f"/api/aufgaben/{a['id']}/offen", headers=kopf).json()
    assert not offen["erledigt"] and offen["erledigt_am"] is None


def test_verschieben_zaehlt_und_nimmt_die_zeit_weg(client, kopf):
    a = _neu(client, kopf, faellig="2026-11-03")
    client.put(f"/api/aufgaben/{a['id']}", headers=kopf, json={
        "tag": "2026-11-03", "start": "2026-11-03T16:00:00", "ende": "2026-11-03T16:30:00"})
    b = client.post(f"/api/aufgaben/{a['id']}/verschieben", json={"tag": "2026-11-04"}, headers=kopf).json()
    assert b["tag"] == "2026-11-04" and b["start"] is None and b["verschoben"] == 1
    assert b["faellig"] == "2026-11-03", "die Frist bleibt"
    c = client.post(f"/api/aufgaben/{a['id']}/verschieben", json={}, headers=kopf).json()
    assert c["tag"] is None and c["verschoben"] == 2


def test_fremde_aufgabe_ist_unsichtbar(client, kopf, kopf_zwei):
    a = _neu(client, kopf)
    assert client.get("/api/aufgaben", headers=kopf_zwei).json() == []
    for methode, pfad in (("get", ""), ("delete", ""), ("post", "/erledigt")):
        antwort = getattr(client, methode)(f"/api/aufgaben/{a['id']}{pfad}", headers=kopf_zwei)
        assert antwort.status_code == 404, (methode, pfad)
    assert client.put(f"/api/aufgaben/{a['id']}", json={"titel": "x"}, headers=kopf_zwei).status_code == 404


def test_loeschen(client, kopf):
    a = _neu(client, kopf)
    assert client.delete(f"/api/aufgaben/{a['id']}", headers=kopf).status_code == 204
    assert client.delete(f"/api/aufgaben/{a['id']}", headers=kopf).status_code == 404


def test_zeitraum_liefert_geplante_und_plantage_aber_keine_fristen(client, kopf, kopf_zwei):
    """Was der Kalender zeigt: Zeit oder Plantag im Zeitraum, offen, eigene."""
    mit_zeit = _neu(client, kopf, titel="Mit Zeit")
    client.put(f"/api/aufgaben/{mit_zeit['id']}", headers=kopf,
               json={"tag": "2026-11-12", "start": "2026-11-12T10:00:00", "ende": "2026-11-12T10:30:00"})
    plantag = _neu(client, kopf, titel="Plantag", tag="2026-11-13")
    _neu(client, kopf, titel="Nur Frist", faellig="2026-11-12")
    _neu(client, kopf, titel="Danach", tag="2026-11-20")
    _neu(client, kopf, titel="Vorrat")
    erledigt = _neu(client, kopf, titel="Erledigt", tag="2026-11-12")
    client.post(f"/api/aufgaben/{erledigt['id']}/erledigt", headers=kopf)
    _neu(client, kopf_zwei, titel="Fremd", tag="2026-11-12")
    # Letzter Tag eingeschlossen, auch fuer eine Zeit am Abend.
    spaet = _neu(client, kopf, titel="Spaet")
    client.put(f"/api/aufgaben/{spaet['id']}", headers=kopf,
               json={"tag": "2026-11-15", "start": "2026-11-15T22:00:00", "ende": "2026-11-15T23:00:00"})

    r = client.get("/api/aufgaben/zeitraum?von=2026-11-12&bis=2026-11-15", headers=kopf)
    assert r.status_code == 200
    assert sorted(a["titel"] for a in r.json()) == ["Mit Zeit", "Plantag", "Spaet"]


def test_zeitraum_grenzen(client, kopf):
    assert client.get("/api/aufgaben/zeitraum?von=2026-11-12&bis=2026-11-11", headers=kopf).status_code == 422
    assert client.get("/api/aufgaben/zeitraum?von=2026-01-01&bis=2026-12-31", headers=kopf).status_code == 422
    assert client.get("/api/aufgaben/zeitraum?von=2026-11-01&bis=2026-12-31", headers=kopf).status_code == 200


def test_uhrzeit_gleich_beim_anlegen(client, kopf):
    """Schnelleingabe der App (seit 2026-11-15): „morgen 9 Uhr“ geht mit dem Anlegen hinaus."""
    a = _neu(client, kopf, faellig="2026-11-16", start="2026-11-16T09:00:00+01:00", ende="2026-11-16T09:30:00+01:00")
    assert a["start"].startswith("2026-11-16T09:00")
    assert a["ende"].startswith("2026-11-16T09:30")
    falsch = client.post("/api/aufgaben", json={"titel": "x", "start": "2026-11-16T10:00:00", "ende": "2026-11-16T09:00:00"},
                         headers=kopf)
    assert falsch.status_code == 422


def test_stand_nennt_offen_und_erledigt_und_laesst_fremde_weg(client, kopf, kopf_zwei):
    a = client.post("/api/aufgaben", json={"titel": "Offen"}, headers=kopf).json()
    b = client.post("/api/aufgaben", json={"titel": "Fertig"}, headers=kopf).json()
    client.post(f"/api/aufgaben/{b['id']}/erledigt", headers=kopf)
    fremd = client.post("/api/aufgaben", json={"titel": "Fremd"}, headers=kopf_zwei).json()
    r = client.post("/api/aufgaben/stand", json={"ids": [a["id"], b["id"], fremd["id"], "gibt-es-nicht"]}, headers=kopf)
    assert r.status_code == 200
    stand = {e["id"]: e["erledigt"] for e in r.json()}
    assert stand == {a["id"]: False, b["id"]: True}


def test_stand_leer_und_zu_viele(client, kopf):
    assert client.post("/api/aufgaben/stand", json={"ids": []}, headers=kopf).json() == []
    r = client.post("/api/aufgaben/stand", json={"ids": [str(i) for i in range(501)]}, headers=kopf)
    assert r.status_code == 422
