"""Planen und Tag: der Weg zum Kalender, nachgebaut."""
import httpx
import pytest
from jose import jwt

from app import kalender
from app.config import settings


@pytest.fixture
def kal(monkeypatch):
    """Ersetzt den kalender-bff. Haelt fest, was ankam, samt Token."""
    gesehen = []
    antworten = {}

    def aufruf(me, methode, pfad, **kw):
        token = kalender._token(me)
        gesehen.append((methode, pfad, kw, token))
        wert = antworten.get((methode, pfad))
        if isinstance(wert, Exception):
            raise wert
        return wert(kw) if callable(wert) else wert

    monkeypatch.setattr(kalender, "aufruf", aufruf)
    return gesehen, antworten


def _neu(client, kopf, **felder):
    return client.post("/api/aufgaben", json=felder, headers=kopf).json()


def test_token_spricht_fuer_den_aufrufer(kal, client, kopf):
    gesehen, antworten = kal
    antworten[("POST", "/api/assistant/vorschlag")] = {"suggestions": [], "deferred": []}
    client.post("/api/planen", json={"datum": "2026-11-04"}, headers=kopf)
    nutzlast = jwt.decode(gesehen[0][3], settings.jwt_secret, algorithms=["HS256"], audience="kalender-bff")
    assert nutzlast["sub"] == "nutzer-eins"
    assert nutzlast["exp"] - nutzlast["iat"] <= 60


def test_planen_schickt_kandidaten_und_belegtes_und_aendert_nichts(kal, client, kopf):
    gesehen, antworten = kal
    vorrat = _neu(client, kopf, titel="Vorrat", dauer_min=30, energie="hoch", prioritaet="hoch")
    _neu(client, kopf, titel="Spaeter", tag="2026-11-09")
    fest = _neu(client, kopf, titel="Fest")
    client.put(f"/api/aufgaben/{fest['id']}", headers=kopf,
               json={"tag": "2026-11-04", "start": "2026-11-04T10:00:00", "ende": "2026-11-04T11:00:00"})
    zu_voll = _neu(client, kopf, titel="Passt nirgends", dauer_min=600)
    antworten[("POST", "/api/assistant/vorschlag")] = {
        "suggestions": [{"todo_id": vorrat["id"], "title": "Vorrat", "start": "2026-11-04T16:00:00+01:00",
                         "end": "2026-11-04T16:30:00+01:00", "minutes": 30, "reason": "nachmittags"}],
        "deferred": [],
    }
    plan = client.post("/api/planen", json={"datum": "2026-11-04"}, headers=kopf).json()
    anfrage = gesehen[-1][2]["json"]
    ids = {a["id"] for a in anfrage["aufgaben"]}
    assert vorrat["id"] in ids and zu_voll["id"] in ids
    assert fest["id"] not in ids, "was schon eine Zeit hat, ist kein Kandidat"
    assert all(a["title"] != "Spaeter" for a in anfrage["aufgaben"]), "an einen spaeteren Tag geheftet"
    assert anfrage["belegt"] == [{"start": "2026-11-04T10:00:00", "end": "2026-11-04T11:00:00"}]
    eintrag = next(a for a in anfrage["aufgaben"] if a["id"] == vorrat["id"])
    assert eintrag["energy_required"] == "high" and eintrag["priority"] == "hoch"
    assert plan["vorschlaege"][0]["start"].startswith("2026-11-04T16:00")
    assert plan["ohne_fenster"] == ["Passt nirgends"]
    assert not plan["festgelegt"]
    assert client.get(f"/api/aufgaben/{vorrat['id']}", headers=kopf).json()["start"] is None


def test_festlegen_schreibt_zeit_und_tag(kal, client, kopf):
    _, antworten = kal
    a = _neu(client, kopf, titel="A")
    antworten[("POST", "/api/assistant/vorschlag")] = {"suggestions": [
        {"todo_id": a["id"], "title": "A", "start": "2026-11-04T16:00:00+01:00",
         "end": "2026-11-04T16:30:00+01:00", "minutes": 30}], "deferred": []}
    plan = client.post("/api/planen", json={"datum": "2026-11-04", "festlegen": True}, headers=kopf).json()
    assert plan["festgelegt"]
    b = client.get(f"/api/aufgaben/{a['id']}", headers=kopf).json()
    assert b["tag"] == "2026-11-04" and b["start"].startswith("2026-11-04T16:00")


def test_fremde_kennung_im_vorschlag_wird_nicht_uebernommen(kal, client, kopf):
    """Der Kalender darf nie eine Aufgabe festlegen, die nicht gefragt war."""
    _, antworten = kal
    _neu(client, kopf, titel="A")
    antworten[("POST", "/api/assistant/vorschlag")] = {"suggestions": [
        {"todo_id": "fremd", "title": "X", "start": "2026-11-04T16:00:00", "end": "2026-11-04T16:30:00",
         "minutes": 30}], "deferred": []}
    plan = client.post("/api/planen", json={"datum": "2026-11-04", "festlegen": True}, headers=kopf).json()
    assert plan["vorschlaege"] == []


def test_planen_ohne_kalender_ist_503(kal, client, kopf):
    _, antworten = kal
    antworten[("POST", "/api/assistant/vorschlag")] = kalender.KalenderNichtErreichbar("weg")
    assert client.post("/api/planen", json={"datum": "2026-11-04"}, headers=kopf).status_code == 503


def test_tag_ohne_kalender_bleibt_benutzbar(kal, client, kopf):
    _, antworten = kal
    antworten[("GET", "/api/goals")] = kalender.KalenderNichtErreichbar("weg")
    tag = client.get("/api/tag?datum=2026-11-04", headers=kopf).json()
    assert tag["kalender_erreichbar"] is False and tag["ziele"] == []


def test_tag_reicht_ziele_durch(kal, client, kopf):
    _, antworten = kal
    antworten[("GET", "/api/goals")] = [{"id": "g1", "title": "Laufen", "priority": "A", "status": "planned"}]
    tag = client.get("/api/tag?datum=2026-11-04", headers=kopf).json()
    assert tag["ziele"] == [{"id": "g1", "titel": "Laufen", "prioritaet": "A", "status": "planned"}]


def test_ziel_abhaken_geht_als_status_an_den_kalender(kal, client, kopf):
    gesehen, antworten = kal
    antworten[("PUT", "/api/goals/g1")] = {"id": "g1", "title": "Laufen", "priority": "A", "status": "achieved"}
    z = client.put("/api/ziele/g1", json={"status": "achieved"}, headers=kopf).json()
    assert z["status"] == "achieved"
    assert gesehen[-1][2]["json"] == {"status": "achieved"}


def test_ziel_uebergibt_kennung_nur_wenn_vorhanden(kal, client, kopf):
    gesehen, antworten = kal
    antworten[("POST", "/api/goals")] = {"id": "g1", "title": "Laufen"}
    daten = {"titel": "Laufen", "datum": "2026-12-29"}
    kennung = "lokal-001/auftrag-002"
    for header in ({}, {"Idempotency-Key": kennung}):
        antwort = client.post("/api/ziele", json=daten, headers={**kopf, **header})
        assert antwort.status_code == 201
        assert antwort.json()["id"] == "g1"
        felder = gesehen[-1][2]["json"]
        if header:
            assert felder["anlege_schluessel"] == kennung
        else:
            assert "anlege_schluessel" not in felder
    assert client.post("/api/ziele", json=daten, headers={**kopf, "Idempotency-Key": "x"}).status_code == 422
    assert len(gesehen) == 2


def test_geloeschtes_ziel_bleibt_404(kal, client, kopf):
    _, antworten = kal
    antworten[("DELETE", "/api/goals/g9")] = httpx.HTTPStatusError(
        "404", request=httpx.Request("DELETE", "http://x"), response=httpx.Response(404))
    assert client.delete("/api/ziele/g9", headers=kopf).status_code == 404


def test_planen_schickt_das_fenster_des_tages(kal, client, kopf):
    """Der Planer bekommt das Fenster mit, statt dass sein Vorschlag verworfen wird."""
    gesehen, antworten = kal
    antworten[("POST", "/api/assistant/vorschlag")] = {"suggestions": [], "deferred": []}
    tagsueber = _neu(client, kopf, titel="Video-Ident", dauer_min=30,
                     zeitfenster=[{"tage": [0, 1, 2, 3, 4], "von": "09:00", "bis": "18:00"}])
    mittags = _neu(client, kopf, titel="Mittags", tageszeit="mittags")
    beides = _neu(client, kopf, titel="Beides", tageszeit="nachmittags",
                  zeitfenster=[{"tage": [3], "von": "09:00", "bis": "16:00"}])
    frei = _neu(client, kopf, titel="Frei")
    nur_wochenende = _neu(client, kopf, titel="Wochenende",
                          zeitfenster=[{"tage": [5, 6], "von": "10:00", "bis": "12:00"}])
    getrennt = _neu(client, kopf, titel="Getrennt", tageszeit="abends",
                    zeitfenster=[{"tage": [3], "von": "08:00", "bis": "10:00"}])
    plan = client.post("/api/planen", json={"datum": "2026-11-12"}, headers=kopf).json()
    nach_id = {a["id"]: a for a in gesehen[-1][2]["json"]["aufgaben"]}
    assert nach_id[tagsueber["id"]]["fenster"] == [{"von": "09:00", "bis": "18:00"}]
    assert nach_id[mittags["id"]]["fenster"] == [{"von": "11:00", "bis": "14:00"}]
    assert nach_id[beides["id"]]["fenster"] == [{"von": "14:00", "bis": "16:00"}], "geschnitten"
    assert "fenster" not in nach_id[frei["id"]]
    assert nur_wochenende["id"] not in nach_id and getrennt["id"] not in nach_id
    zurueck = {z["aufgabe_id"]: z["grund"] for z in plan["zurueck"]}
    assert zurueck[nur_wochenende["id"]] == "zeitfenster"
    assert zurueck[getrennt["id"]] == "zeitfenster"


def test_vorschlag_ausserhalb_des_fensters_bleibt_verworfen(kal, client, kopf):
    """Der Riegel bleibt, falls ein Kalender das Fenster nicht kennt."""
    _, antworten = kal
    a = _neu(client, kopf, titel="Tagsueber",
             zeitfenster=[{"tage": [3], "von": "09:00", "bis": "18:00"}])
    antworten[("POST", "/api/assistant/vorschlag")] = {"suggestions": [
        {"todo_id": a["id"], "title": "Tagsueber", "start": "2026-11-12T20:00:00",
         "end": "2026-11-12T20:30:00", "minutes": 30}], "deferred": []}
    plan = client.post("/api/planen", json={"datum": "2026-11-12", "festlegen": True}, headers=kopf).json()
    assert plan["vorschlaege"] == []
    assert plan["zurueck"][0]["grund"] == "zeitfenster"
    assert client.get(f"/api/aufgaben/{a['id']}", headers=kopf).json()["start"] is None


def _belegungen(gesehen):
    return [kw["json"]["eintraege"] for m, p, kw, _ in gesehen
            if (m, p) == ("PUT", "/api/planung/belegungen/aufgaben")]


def test_zeit_setzen_meldet_die_ganze_liste(kal, client, kopf):
    gesehen, _ = kal
    a = _neu(client, kopf, titel="Video-Ident")
    assert _belegungen(gesehen) == [], "ohne Uhrzeit gibt es nichts zu melden"
    client.put(f"/api/aufgaben/{a['id']}", headers=kopf,
               json={"start": "2099-11-14T13:00:00", "ende": "2099-11-14T14:00:00"})
    assert _belegungen(gesehen)[-1] == [{"id": a["id"], "titel": "Video-Ident",
                                         "start": "2099-11-14T13:00:00",
                                         "ende": "2099-11-14T14:00:00"}]


def test_abhaken_verschieben_loeschen_nehmen_die_zeit_wieder_raus(kal, client, kopf):
    gesehen, _ = kal
    zeit = {"start": "2099-11-14T13:00:00", "ende": "2099-11-14T14:00:00"}
    for schritt in ("erledigt", "verschieben", "loeschen"):
        a = _neu(client, kopf, titel=schritt)
        client.put(f"/api/aufgaben/{a['id']}", headers=kopf, json=zeit)
        if schritt == "erledigt":
            client.post(f"/api/aufgaben/{a['id']}/erledigt", headers=kopf)
        elif schritt == "verschieben":
            client.post(f"/api/aufgaben/{a['id']}/verschieben", headers=kopf, json={"tag": None})
        else:
            client.delete(f"/api/aufgaben/{a['id']}", headers=kopf)
        assert all(e["id"] != a["id"] for e in _belegungen(gesehen)[-1]), schritt


def test_dauer_ohne_ende_und_vergangenes(kal, client, kopf):
    gesehen, _ = kal
    a = _neu(client, kopf, titel="Mit Dauer", dauer_min=45)
    client.put(f"/api/aufgaben/{a['id']}", headers=kopf, json={"start": "2099-11-14T13:00:00"})
    assert _belegungen(gesehen)[-1][0]["ende"] == "2099-11-14T13:45:00"
    b = _neu(client, kopf, titel="Vorbei")
    client.put(f"/api/aufgaben/{b['id']}", headers=kopf,
               json={"start": "2020-01-01T10:00:00", "ende": "2020-01-01T11:00:00"})
    assert all(e["id"] != b["id"] for e in _belegungen(gesehen)[-1])


def test_kalender_weg_speichern_klappt_trotzdem(kal, client, kopf):
    _, antworten = kal
    antworten[("PUT", "/api/planung/belegungen/aufgaben")] = kalender.KalenderNichtErreichbar("weg")
    a = _neu(client, kopf, titel="Trotzdem")
    r = client.put(f"/api/aufgaben/{a['id']}", headers=kopf,
                   json={"start": "2099-11-14T13:00:00", "ende": "2099-11-14T14:00:00"})
    assert r.status_code == 200


def test_verpasste_zeit_wird_wieder_kandidat(kal, client, kopf):
    """Gestern um 16 Uhr eingeplant und liegen geblieben: heute wieder planbar."""
    gesehen, antworten = kal
    alt = _neu(client, kopf, titel="Liegengeblieben", tag="2026-11-03",
               start="2026-11-03T16:00:00", ende="2026-11-03T16:30:00")
    heute_fest = _neu(client, kopf, titel="Heute fest", tag="2026-11-04",
                      start="2026-11-04T09:00:00", ende="2026-11-04T10:00:00")
    antworten[("POST", "/api/assistant/vorschlag")] = {"suggestions": [], "deferred": []}
    client.post("/api/planen", json={"datum": "2026-11-04"}, headers=kopf)
    ids = {a["id"] for a in gesehen[-1][2]["json"]["aufgaben"]}
    assert alt["id"] in ids, "eine verpasste Zeit darf nicht dauerhaft sperren"
    assert heute_fest["id"] not in ids, "eine Zeit am Plantag bleibt fest"


def test_belegt_nimmt_die_dauer_wenn_das_ende_fehlt(kal, client, kopf):
    gesehen, antworten = kal
    _neu(client, kopf, titel="Ohne Ende", tag="2026-11-04", start="2026-11-04T10:00:00", dauer_min=45)
    antworten[("POST", "/api/assistant/vorschlag")] = {"suggestions": [], "deferred": []}
    client.post("/api/planen", json={"datum": "2026-11-04"}, headers=kopf)
    assert gesehen[-1][2]["json"]["belegt"] == [{"start": "2026-11-04T10:00:00", "end": "2026-11-04T10:45:00"}]


def test_tag_folgt_der_zeit(kal, client, kopf):
    # Beim Anlegen gewinnt die Zeit gegen einen widersprechenden Tag.
    a = _neu(client, kopf, titel="A", tag="2026-11-01", start="2026-11-05T09:00:00", ende="2026-11-05T10:00:00")
    assert a["tag"] == "2026-11-05"
    # Nur eine Zeit gesetzt: der Tag zieht mit.
    b = client.put(f"/api/aufgaben/{a['id']}", headers=kopf,
                   json={"start": "2026-11-07T09:00:00", "ende": "2026-11-07T10:00:00"}).json()
    assert b["tag"] == "2026-11-07"
    # Nur ein anderer Tag gesetzt: verschieben, die alte Zeit faellt weg.
    c = client.put(f"/api/aufgaben/{a['id']}", headers=kopf, json={"tag": "2026-11-09"}).json()
    assert c["tag"] == "2026-11-09" and c["start"] is None and c["ende"] is None
    # Derselbe Tag noch einmal geschickt aendert an einer passenden Zeit nichts.
    client.put(f"/api/aufgaben/{a['id']}", headers=kopf,
               json={"start": "2026-11-09T08:00:00", "ende": "2026-11-09T08:30:00"})
    d = client.put(f"/api/aufgaben/{a['id']}", headers=kopf, json={"tag": "2026-11-09", "titel": "A2"}).json()
    assert d["start"].startswith("2026-11-09T08:00")


def _fristen(gesehen):
    return [kw["json"]["eintraege"] for m, p, kw, _ in gesehen
            if (m, p) == ("PUT", "/api/planung/faelligkeiten/aufgaben")]


def test_frist_setzen_meldet_die_ganze_liste(kal, client, kopf):
    gesehen, _ = kal
    a = _neu(client, kopf, titel="Ohne Frist")
    assert _fristen(gesehen) == [], "ohne Frist gibt es nichts zu melden"
    client.put(f"/api/aufgaben/{a['id']}", headers=kopf,
               json={"faellig": "2026-12-10", "prioritaet": "hoch", "dauer_min": 20})
    eintrag = _fristen(gesehen)[-1][0]
    assert eintrag["id"] == a["id"] and eintrag["faellig"] == "2026-12-10"
    assert (eintrag["prioritaet"], eintrag["dauer_min"], eintrag["ab"]) == ("hoch", 20, None)
    assert eintrag["energie"] in ("niedrig", "mittel", "hoch")
    # Auch eine geplante Aufgabe behaelt ihre Frist in der Meldung.
    client.put(f"/api/aufgaben/{a['id']}", headers=kopf,
               json={"start": "2099-11-14T13:00:00", "ende": "2099-11-14T14:00:00"})
    assert [e["id"] for e in _fristen(gesehen)[-1]] == [a["id"]]


def test_abhaken_und_loeschen_nehmen_die_frist_raus(kal, client, kopf):
    gesehen, _ = kal
    for schritt in ("erledigt", "loeschen", "frist_weg"):
        a = _neu(client, kopf, titel=schritt, faellig="2026-12-10")
        assert any(e["id"] == a["id"] for e in _fristen(gesehen)[-1]), schritt
        if schritt == "erledigt":
            client.post(f"/api/aufgaben/{a['id']}/erledigt", headers=kopf)
        elif schritt == "loeschen":
            client.delete(f"/api/aufgaben/{a['id']}", headers=kopf)
        else:
            client.put(f"/api/aufgaben/{a['id']}", headers=kopf, json={"faellig": None})
        assert all(e["id"] != a["id"] for e in _fristen(gesehen)[-1]), schritt


def test_frist_traegt_wiedervorlage_und_ist_je_konto(kal, client, kopf, kopf_zwei):
    gesehen, _ = kal
    a = _neu(client, kopf, titel="Warten", faellig="2026-12-10", wartet_bis="2026-12-20")
    _neu(client, kopf_zwei, titel="Fremd", faellig="2026-12-10")
    assert _fristen(gesehen)[-2] == [{**_fristen(gesehen)[-2][0], "id": a["id"], "ab": "2026-12-20"}]
    assert [e["titel"] for e in _fristen(gesehen)[-1]] == ["Fremd"]


def test_fristen_alle_melden_je_konto(kal, client, kopf, kopf_zwei):
    from app import belegung
    gesehen, _ = kal
    _neu(client, kopf, titel="Eins", faellig="2026-12-10")
    _neu(client, kopf_zwei, titel="Zwei", faellig="2026-12-11")
    _neu(client, kopf_zwei, titel="Ohne Frist")
    gesehen.clear()
    assert belegung.fristen_alle_melden() == 0
    gemeldet = sorted(len(e) for e in _fristen(gesehen))
    assert gemeldet == [1, 1]


def test_kalender_weg_frist_speichern_klappt_trotzdem(kal, client, kopf):
    _, antworten = kal
    antworten[("PUT", "/api/planung/faelligkeiten/aufgaben")] = kalender.KalenderNichtErreichbar("weg")
    r = client.post("/api/aufgaben", json={"titel": "Trotzdem", "faellig": "2026-12-10"}, headers=kopf)
    assert r.status_code == 201


def test_fristen_alle_melden_auch_ohne_offene_frist(kal, client, kopf):
    """Scheitert die leere Meldung nach der letzten erledigten Frist, heilt der Tageslauf."""
    from app import belegung
    gesehen, antworten = kal
    a = _neu(client, kopf, titel="Letzte", faellig="2026-12-10")
    antworten[("PUT", "/api/planung/faelligkeiten/aufgaben")] = kalender.KalenderNichtErreichbar("weg")
    client.post(f"/api/aufgaben/{a['id']}/erledigt", headers=kopf)
    antworten.pop(("PUT", "/api/planung/faelligkeiten/aufgaben"))
    gesehen.clear()
    assert belegung.fristen_alle_melden() == 0
    assert _fristen(gesehen) == [[]], "das Konto meldet leer, statt still zu bleiben"


def test_fristen_alle_melden_nach_geloeschter_letzter_aufgabe(kal, client, kopf):
    from app import belegung
    gesehen, _ = kal
    a = _neu(client, kopf, titel="Weg", faellig="2026-12-10")
    client.delete(f"/api/aufgaben/{a['id']}", headers=kopf)
    gesehen.clear()
    belegung.fristen_alle_melden()
    assert _fristen(gesehen) == [[]]


def _vertrauliche_liste(client, kopf, vertraulich=True):
    return client.post("/api/listen", json={"name": "Arzt", "vertraulich": vertraulich}, headers=kopf).json()


def test_liste_vertraulich_schalten_meldet_beide_spiegel_neu(kal, client, kopf):
    gesehen, _ = kal
    liste = _vertrauliche_liste(client, kopf, vertraulich=False)
    _neu(client, kopf, titel="Zahnarzt", liste_id=liste["id"], faellig="2026-12-10",
         start="2099-11-14T13:00:00", ende="2099-11-14T14:00:00")
    assert _fristen(gesehen)[-1][0]["titel"] == "Zahnarzt"
    gesehen.clear()
    client.put(f"/api/listen/{liste['id']}", json={"vertraulich": True}, headers=kopf)
    assert [e["titel"] for e in _fristen(gesehen)[-1]] == ["privater Termin"]
    assert [e["titel"] for e in _belegungen(gesehen)[-1]] == ["privater Termin"]
    gesehen.clear()
    client.put(f"/api/listen/{liste['id']}", json={"vertraulich": False}, headers=kopf)
    assert [e["titel"] for e in _fristen(gesehen)[-1]] == ["Zahnarzt"]


def test_liste_umbenennen_meldet_nichts(kal, client, kopf):
    gesehen, _ = kal
    liste = _vertrauliche_liste(client, kopf)
    gesehen.clear()
    client.put(f"/api/listen/{liste['id']}", json={"name": "Praxis"}, headers=kopf)
    assert _fristen(gesehen) == [] and _belegungen(gesehen) == []


def test_vertrauliche_liste_aufloesen_meldet_titel_wieder(kal, client, kopf):
    gesehen, _ = kal
    liste = _vertrauliche_liste(client, kopf)
    _neu(client, kopf, titel="Zahnarzt", liste_id=liste["id"], faellig="2026-12-10")
    assert _fristen(gesehen)[-1][0]["titel"] == "privater Termin"
    gesehen.clear()
    assert client.delete(f"/api/listen/{liste['id']}", headers=kopf).status_code == 204
    assert [e["titel"] for e in _fristen(gesehen)[-1]] == ["Zahnarzt"]


def test_aeltere_meldung_ueberholt_die_neuere_nicht(kal):
    """abb1d114: zwei Vollstaende aus dem Threadpool, der aeltere kommt zuletzt an."""
    from app import belegung
    from app.auth import Me
    gesehen, _ = kal
    me = Me(sub="reihenfolge-probe", email="")
    alt, neu = belegung.stand(), belegung.stand()
    belegung._senden(me, [{"id": "neu"}], neu)
    belegung._senden(me, [{"id": "alt"}], alt)
    assert _belegungen(gesehen) == [[{"id": "neu"}]], "der aeltere Stand faellt weg"
    belegung._fristen_senden(me, [], alt)
    assert len([1 for m, p, *_ in gesehen if p.endswith("/faelligkeiten/aufgaben")]) == 1, \
        "je Art eine eigene Reihe: Fristen haengen nicht an den Belegungen"


def test_gescheiterter_neuer_stand_laesst_den_aelteren_trotzdem_weg(kal):
    from app import belegung
    from app.auth import Me
    gesehen, antworten = kal
    me = Me(sub="reihenfolge-probe-2", email="")
    alt, neu = belegung.stand(), belegung.stand()
    antworten[("PUT", "/api/planung/belegungen/aufgaben")] = kalender.KalenderNichtErreichbar("weg")
    belegung._senden(me, [{"id": "neu"}], neu)
    antworten.pop(("PUT", "/api/planung/belegungen/aufgaben"))
    belegung._senden(me, [{"id": "alt"}], alt)
    assert _belegungen(gesehen) == [[{"id": "neu"}]]


def test_stempel_ohne_aussteller_bleibt_hs256(monkeypatch):
    monkeypatch.setattr(settings, "aussteller_kid", "")
    monkeypatch.setattr(settings, "aussteller_schluessel_datei", "")
    for ziel in ("kalender-bff", "projectdeck-api"):
        token = kalender.stempel(kalender.Me(sub="u1", email="u1@example.invalid"), ziel)
        assert jwt.get_unverified_header(token)["alg"] == "HS256"
        nutzlast = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], audience=ziel)
        assert nutzlast["sub"] == "u1" and nutzlast["exp"] - nutzlast["iat"] == 60


def test_stempel_mit_aussteller_ist_es256_fuer_beide_kanten(monkeypatch, tmp_path):
    # Welle 2 (732cecc5): dieselbe Umgebung wie die Pilotkante zu notizen-api
    # gilt auch fuer kalender-bff und projectdeck-api; die Kanten stehen in der
    # Ausstellerdatei, eine fremde Zielgruppe bleibt abgewiesen.
    import json

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from saganta_dienst import aussteller

    privat = ec.generate_private_key(ec.SECP256R1())
    datei = tmp_path / "schluessel.pem"
    datei.write_bytes(privat.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    oeffentlich = privat.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    bund_datei = tmp_path / "aussteller.json"
    bund_datei.write_text(json.dumps({"aussteller": {"aufgaben-api": {
        "oeffentlich": oeffentlich, "zielgruppen": ["kalender-bff", "projectdeck-api"]}}}))
    bund = aussteller.Ausstellerbund(str(bund_datei))
    monkeypatch.setattr(settings, "aussteller_kid", "aufgaben-api", raising=False)
    monkeypatch.setattr(settings, "aussteller_schluessel_datei", str(datei), raising=False)

    me = kalender.Me(sub="u1", email="u1@example.invalid")
    for ziel in ("kalender-bff", "projectdeck-api"):
        token = kalender.stempel(me, ziel)
        assert jwt.get_unverified_header(token) == {"alg": "ES256", "kid": "aufgaben-api", "typ": "JWT"}
        assert aussteller.pruefe(token, bund, ziel)["sub"] == "u1"
    with pytest.raises(aussteller.Unbekannt):
        aussteller.pruefe(kalender.stempel(me, "notizen-api"), bund, "notizen-api")
