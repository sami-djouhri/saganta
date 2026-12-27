"""Projekt oder Liste, Bedingungen, Herkunft und was der Planer daraus macht.

Sechste Fragerunde (04.11.), `docs/RICHTUNG.md`.
"""
import pytest
from sqlalchemy import create_engine, inspect, text
from app import routes

from test_kalender import kal  # noqa: F401  (Fixture)


def _neu(client, kopf, status=201, **felder):
    antwort = client.post("/api/aufgaben", json={"titel": "Reifen wechseln", **felder}, headers=kopf)
    assert antwort.status_code == status, antwort.text
    return antwort.json()


def _listen(client, kopf):
    return client.get("/api/listen", headers=kopf).json()


# --- Projekt oder Liste ---------------------------------------------------


def test_startlisten_beim_ersten_abruf_in_der_entschiedenen_reihenfolge(client, kopf):
    namen = [l["name"] for l in _listen(client, kopf)]
    assert namen == ["Privat", "Haushalt", "Gesundheit"]
    assert len(_listen(client, kopf)) == 3, "ein zweiter Abruf legt nichts doppelt an"
    vertraulich = {l["name"]: l["vertraulich"] for l in _listen(client, kopf)}
    assert vertraulich == {"Privat": False, "Haushalt": False, "Gesundheit": True}


def test_alle_listen_aufgeloest_kommen_nicht_wieder(client, kopf):
    for l in _listen(client, kopf):
        assert client.delete(f"/api/listen/{l['id']}", headers=kopf).status_code == 204
    assert _listen(client, kopf) == []


def test_liste_anlegen_umbenennen_aufloesen_laesst_die_aufgaben_stehen(client, kopf):
    neu = client.post("/api/listen", json={"name": "Garten"}, headers=kopf).json()
    assert neu["position"] > max(l["position"] for l in _listen(client, kopf) if l["id"] != neu["id"])
    a = _neu(client, kopf, liste_id=neu["id"])
    assert next(l for l in _listen(client, kopf) if l["id"] == neu["id"])["offen"] == 1
    assert client.put(f"/api/listen/{neu['id']}", json={"name": "Balkon"}, headers=kopf).json()["name"] == "Balkon"
    client.delete(f"/api/listen/{neu['id']}", headers=kopf)
    b = client.get(f"/api/aufgaben/{a['id']}", headers=kopf).json()
    assert b["liste_id"] is None, "nach dem Aufloesen steht sie unter Nicht zugeordnet"


def test_projekt_und_liste_zugleich_wird_abgelehnt(client, kopf):
    liste = _listen(client, kopf)[0]
    _neu(client, kopf, status=422, projekt="saganta-aufgaben", liste_id=liste["id"])
    a = _neu(client, kopf, projekt="saganta-aufgaben")
    beide = client.put(f"/api/aufgaben/{a['id']}", json={"projekt": "x", "liste_id": liste["id"]}, headers=kopf)
    assert beide.status_code == 422, "beide zugleich bleibt ein Fehler"
    umgezogen = client.put(f"/api/aufgaben/{a['id']}", json={"projekt": None, "liste_id": liste["id"]}, headers=kopf)
    assert umgezogen.status_code == 200, "in einem Aufruf von Projekt zu Liste ist erlaubt"


def test_nur_das_eine_gesetzt_zieht_um_statt_abzulehnen(client, kopf):
    """Bis 13.11. gab ein einzelnes Feld an einer zugeordneten Aufgabe 422.

    Geaendert, weil die Android-App beim Sammel-Setzen nur `projekt` schickt und
    ihr Offline-Puffer an einer 422 haengen bliebe. Die Regel „genau ein Ort"
    bleibt: das andere Feld wird geleert, nicht beide gesetzt.
    """
    liste = _listen(client, kopf)[0]
    a = _neu(client, kopf, liste_id=liste["id"])
    b = client.put(f"/api/aufgaben/{a['id']}", json={"projekt": "saganta-aufgaben"}, headers=kopf).json()
    assert (b["projekt"], b["liste_id"]) == ("saganta-aufgaben", None)
    c = client.put(f"/api/aufgaben/{a['id']}", json={"liste_id": liste["id"]}, headers=kopf).json()
    assert (c["projekt"], c["liste_id"]) == (None, liste["id"])


def test_filter_nach_projekt_und_liste(client, kopf):
    liste = _listen(client, kopf)[1]
    p = _neu(client, kopf, projekt="garten")
    l = _neu(client, kopf, liste_id=liste["id"])
    _neu(client, kopf)
    assert [x["id"] for x in client.get("/api/aufgaben?projekt=garten", headers=kopf).json()] == [p["id"]]
    assert [x["id"] for x in client.get(f"/api/aufgaben?liste_id={liste['id']}", headers=kopf).json()] == [l["id"]]


def test_zaehlung_je_projekt(client, kopf, kopf_zwei):
    _neu(client, kopf, projekt="garten")
    erledigt = _neu(client, kopf, projekt="garten")
    client.post(f"/api/aufgaben/{erledigt['id']}/erledigt", headers=kopf)
    _neu(client, kopf_zwei, projekt="garten")
    assert client.get("/api/projekte/zaehlung", headers=kopf).json() == {
        "garten": {"offen": 1, "erledigt": 1, "hoch": 0, "ueberfaellig": 0, "erledigt_7": 1}}


def test_zaehlung_hoch_nur_offene(client, kopf):
    _neu(client, kopf, projekt="garten", prioritaet="hoch")
    _neu(client, kopf, projekt="garten", prioritaet="hoch")
    _neu(client, kopf, projekt="garten", prioritaet="niedrig")
    erledigt = _neu(client, kopf, projekt="garten", prioritaet="hoch")
    client.post(f"/api/aufgaben/{erledigt['id']}/erledigt", headers=kopf)
    assert client.get("/api/projekte/zaehlung", headers=kopf).json() == {
        "garten": {"offen": 3, "erledigt": 1, "hoch": 2, "ueberfaellig": 0, "erledigt_7": 1}}


def test_zaehlung_ueberfaellig_und_erledigt_7(client, kopf):
    """Ueberfaellig zaehlt nur Offene mit Frist vor heute; erledigt_7 nur frische Erledigungen."""
    _neu(client, kopf, projekt="garten", faellig="2020-01-01")
    _neu(client, kopf, projekt="garten", faellig="2999-12-31")
    _neu(client, kopf, projekt="garten")
    alt_erledigt = _neu(client, kopf, projekt="garten", faellig="2020-01-01", erledigt_am="2020-01-02T10:00:00")
    assert client.get(f"/api/aufgaben/{alt_erledigt['id']}", headers=kopf).json()["erledigt"] is True
    frisch = _neu(client, kopf, projekt="garten")
    client.post(f"/api/aufgaben/{frisch['id']}/erledigt", headers=kopf)
    assert client.get("/api/projekte/zaehlung", headers=kopf).json() == {
        "garten": {"offen": 3, "erledigt": 2, "hoch": 0, "ueberfaellig": 1, "erledigt_7": 1}}


def test_projekt_loesen_laesst_aufgaben_stehen_und_trifft_kein_fremdkonto(client, kopf, kopf_zwei):
    a = _neu(client, kopf, projekt="altprojekt")
    fremd = _neu(client, kopf_zwei, projekt="altprojekt")
    antwort = client.post("/api/projekte/altprojekt/loesen", headers=kopf).json()
    assert antwort == {"geloest": 1}
    assert client.get(f"/api/aufgaben/{a['id']}", headers=kopf).json()["projekt"] is None
    assert client.get(f"/api/aufgaben/{fremd['id']}", headers=kopf_zwei).json()["projekt"] == "altprojekt"


def test_weitere_projekte_und_filter_ueber_mehrere(client, kopf):
    """Ein Zuhause, an weitere Projekte geheftet (U3, 15.11.); der Filter nimmt Kommalisten."""
    bot = _neu(client, kopf, projekt="garten-bot", weitere_projekte=["discord-bots", "discord-bots", "garten-bot"])
    assert bot["weitere_projekte"] == ["discord-bots"]
    web = _neu(client, kopf, projekt="garten-web")
    _neu(client, kopf, projekt="lager")
    ids = lambda q: sorted(x["id"] for x in client.get(f"/api/aufgaben?projekt={q}", headers=kopf).json())
    assert ids("discord-bots") == [bot["id"]]
    assert ids("garten-bot,garten-web") == sorted([bot["id"], web["id"]])
    leer = client.put(f"/api/aufgaben/{bot['id']}", json={"weitere_projekte": None}, headers=kopf).json()
    assert leer["weitere_projekte"] is None
    assert ids("discord-bots") == []


def test_weitere_projekte_brauchen_slugs(client, kopf):
    _neu(client, kopf, status=422, weitere_projekte=["Kein Slug"])


def test_projekt_loesen_nimmt_es_auch_aus_weiteren(client, kopf):
    a = _neu(client, kopf, projekt="garten-bot", weitere_projekte=["altprojekt", "discord-bots"])
    assert client.post("/api/projekte/altprojekt/loesen", headers=kopf).json() == {"geloest": 1}
    assert client.get(f"/api/aufgaben/{a['id']}", headers=kopf).json()["weitere_projekte"] == ["discord-bots"]


# --- Wo, wartet -----------------------------------------------------------


def test_kein_feld_wer(client, kopf):
    """Eine Aufgabe hat kein Feld fuer eine Zustaendigkeit."""
    assert "wer" not in _neu(client, kopf)


def test_bestimmter_ort_braucht_einen_namen_und_andere_orte_keinen(client, kopf):
    _neu(client, kopf, status=422, wo="ort")
    a = _neu(client, kopf, wo="ort", ort_name="Gym")
    b = client.put(f"/api/aufgaben/{a['id']}", json={"wo": "telefon"}, headers=kopf).json()
    assert b["wo"] == "telefon" and b["ort_name"] is None


def test_wartet_mit_grund_bis_er_geleert_wird(client, kopf):
    a = _neu(client, kopf, wartet_grund="Antwort vom Vermieter")
    assert a["wartet"]
    assert not client.put(f"/api/aufgaben/{a['id']}", json={"wartet_grund": None}, headers=kopf).json()["wartet"]


def test_wartet_bis_datum_und_danach_nicht_mehr(client, kopf):
    assert _neu(client, kopf, wartet_bis="2099-01-01", wartet_grund="erst dann")["wartet"]
    assert not _neu(client, kopf, wartet_bis="2020-01-01", wartet_grund="vorbei")["wartet"]


def test_wartet_auf_aufgabe_bis_die_erledigt_oder_geloescht_ist(client, kopf):
    vorher = _neu(client, kopf, titel="Angebot einholen")
    danach = _neu(client, kopf, titel="Auftrag erteilen", wartet_auf_id=vorher["id"])
    assert danach["wartet"]
    client.post(f"/api/aufgaben/{vorher['id']}/erledigt", headers=kopf)
    assert not client.get(f"/api/aufgaben/{danach['id']}", headers=kopf).json()["wartet"]
    client.post(f"/api/aufgaben/{vorher['id']}/offen", headers=kopf)
    client.delete(f"/api/aufgaben/{vorher['id']}", headers=kopf)
    b = client.get(f"/api/aufgaben/{danach['id']}", headers=kopf).json()
    assert b["wartet_auf_id"] is None and not b["wartet"]


def test_auf_sich_selbst_warten_wird_abgelehnt(client, kopf):
    a = _neu(client, kopf)
    assert client.put(f"/api/aufgaben/{a['id']}", json={"wartet_auf_id": a["id"]}, headers=kopf).status_code == 422


def test_zeitfenster_wird_geprueft(client, kopf):
    gut = _neu(client, kopf, zeitfenster=[{"tage": [4, 0, 0], "von": "08:00", "bis": "12:00"}], tageszeit="morgens")
    assert gut["zeitfenster"] == [{"tage": [0, 4], "von": "08:00", "bis": "12:00"}]
    _neu(client, kopf, status=422, zeitfenster=[{"tage": [7], "von": "08:00", "bis": "12:00"}])
    _neu(client, kopf, status=422, zeitfenster=[{"tage": [1], "von": "12:00", "bis": "08:00"}])
    _neu(client, kopf, status=422, zeitfenster=[{"tage": [1], "von": "8 Uhr", "bis": "12:00"}])
    _neu(client, kopf, status=422, tageszeit="nachts")
    b = client.put(f"/api/aufgaben/{gut['id']}", json={"zeitfenster": None}, headers=kopf).json()
    assert b["zeitfenster"] is None and b["tageszeit"] == "morgens"


def test_unteraufgaben_eine_ebene(client, kopf):
    """Owner 2026-11-06: Checkliste in der Aufgabe, Fortschritt in der Zeile."""
    a = _neu(client, kopf, unteraufgaben=[{"text": "Angebot holen"}, {"text": "Termin machen", "erledigt": True}])
    assert a["unteraufgaben"] == [{"text": "Angebot holen", "erledigt": False},
                                  {"text": "Termin machen", "erledigt": True}]
    b = client.put(f"/api/aufgaben/{a['id']}", json={"unteraufgaben": [{"text": "Angebot holen", "erledigt": True}]},
                   headers=kopf).json()
    assert b["unteraufgaben"] == [{"text": "Angebot holen", "erledigt": True}]
    # Nicht geschickt bleibt, null leert.
    assert client.put(f"/api/aufgaben/{a['id']}", json={"titel": "Dach"}, headers=kopf).json()["unteraufgaben"]
    assert client.put(f"/api/aufgaben/{a['id']}", json={"unteraufgaben": None}, headers=kopf).json()["unteraufgaben"] is None
    _neu(client, kopf, status=422, unteraufgaben=[{"text": ""}])
    _neu(client, kopf, status=422, unteraufgaben=[{"text": "x", "tief": [{"text": "y"}]}])


# --- Herkunft (Umzug) -----------------------------------------------------


def test_herkunft_ist_eindeutig_und_findet_offen_wie_erledigt(client, kopf):
    a = _neu(client, kopf, herkunft="projectdeck:7", projekt="garten")
    _neu(client, kopf, status=409, herkunft="projectdeck:7")
    client.post(f"/api/aufgaben/{a['id']}/erledigt", headers=kopf)
    gefunden = client.get("/api/aufgaben?herkunft=projectdeck:7", headers=kopf).json()
    assert [x["id"] for x in gefunden] == [a["id"]]


def test_erledigt_anlegen_fuer_den_verlauf(client, kopf):
    a = _neu(client, kopf, herkunft="projectdeck:8", erledigt_am="2026-10-01T10:00:00+00:00")
    assert a["erledigt"] and a["erledigt_am"].startswith("2026-10-01T12:00")
    assert client.get("/api/aufgaben", headers=kopf).json() == []


# --- Mandantengrenze ------------------------------------------------------


def test_fremde_liste_fremde_aufgabe_fremde_herkunft(client, kopf, kopf_zwei):
    fremde_liste = _listen(client, kopf_zwei)[0]
    fremde = _neu(client, kopf_zwei, herkunft="projectdeck:1")
    _neu(client, kopf, status=422, liste_id=fremde_liste["id"])
    _neu(client, kopf, status=422, wartet_auf_id=fremde["id"])
    assert client.put(f"/api/listen/{fremde_liste['id']}", json={"name": "x"}, headers=kopf).status_code == 404
    assert client.delete(f"/api/listen/{fremde_liste['id']}", headers=kopf).status_code == 404
    assert client.get("/api/aufgaben?herkunft=projectdeck:1", headers=kopf).json() == []
    eigene = _neu(client, kopf, herkunft="projectdeck:1")
    assert eigene["herkunft"] == "projectdeck:1", "dieselbe Herkunft in zwei Konten ist kein Widerspruch"
    assert len(_listen(client, kopf_zwei)) == len(routes.STARTLISTEN)


# --- Planer ---------------------------------------------------------------


def _plan(client, kopf, kal, datum="2026-11-04", **antwort):
    gesehen, antworten = kal
    antworten[("POST", "/api/assistant/vorschlag")] = {"suggestions": [], "deferred": [], **antwort}
    plan = client.post("/api/planen", json={"datum": datum}, headers=kopf).json()
    return plan, gesehen[-1][2]["json"]


def test_planer_laesst_wartende_und_unterwegs_aus(kal, client, kopf):  # noqa: F811
    du = _neu(client, kopf, titel="Meins", wo="rechner")
    _neu(client, kopf, titel="Wartet", wartet_grund="Rueckruf")
    _neu(client, kopf, titel="Wartet bis morgen", wartet_bis="2026-11-05")
    frei = _neu(client, kopf, titel="Ab heute frei", wartet_bis="2026-11-04", wo="telefon")
    _neu(client, kopf, titel="Baumarkt", wo="unterwegs")
    _neu(client, kopf, titel="Training", wo="ort", ort_name="Gym")
    plan, anfrage = _plan(client, kopf, kal)
    assert {a["id"] for a in anfrage["aufgaben"]} == {du["id"], frei["id"]}
    assert sorted(plan["ohne_fenster"]) == ["Ab heute frei", "Meins"], \
        "Wartende und Unterwegs sind keine Kandidaten, also auch nicht ohne Fenster"


def test_planer_zeitfenster_wochentag_und_uhrzeit(kal, client, kopf):  # noqa: F811
    nur_montag = _neu(client, kopf, titel="Praxis", zeitfenster=[{"tage": [0], "von": "08:00", "bis": "12:00"}])
    vormittag = _neu(client, kopf, titel="Amt", zeitfenster=[{"tage": [2], "von": "08:00", "bis": "12:00"}])
    abends = _neu(client, kopf, titel="Lesen", tageszeit="abends")
    plan, anfrage = _plan(client, kopf, kal, suggestions=[
        {"todo_id": vormittag["id"], "title": "Amt", "start": "2026-11-04T11:30:00",
         "end": "2026-11-04T12:30:00", "minutes": 60},
        {"todo_id": abends["id"], "title": "Lesen", "start": "2026-11-04T19:00:00",
         "end": "2026-11-04T19:30:00", "minutes": 30},
    ])
    assert nur_montag["id"] not in {a["id"] for a in anfrage["aufgaben"]}
    gruende = {z["aufgabe_id"]: z["grund"] for z in plan["zurueck"]}
    assert gruende == {nur_montag["id"]: "zeitfenster", vormittag["id"]: "zeitfenster"}, \
        "11:30 bis 12:30 ragt ueber das Fenster hinaus"
    assert [v["aufgabe_id"] for v in plan["vorschlaege"]] == [abends["id"]]
    assert plan["ohne_fenster"] == []


def test_planer_tageszeit_verwirft_falsche_lage(kal, client, kopf):  # noqa: F811
    morgens = _neu(client, kopf, titel="Laufen", tageszeit="morgens")
    plan, _ = _plan(client, kopf, kal, suggestions=[
        {"todo_id": morgens["id"], "title": "Laufen", "start": "2026-11-04T16:00:00",
         "end": "2026-11-04T16:30:00", "minutes": 30}])
    assert plan["vorschlaege"] == [] and plan["zurueck"][0]["grund"] == "tageszeit"



def test_alte_tabelle_bekommt_die_neuen_spalten(tmp_path, monkeypatch):
    """create_all legt keine Spalten nach; ohne den Nachzug scheitert das erste Lesen."""
    from app import db as db_modul

    alt = create_engine(f"sqlite:///{tmp_path}/alt.db")
    with alt.begin() as conn:
        conn.execute(text(
            "CREATE TABLE aufgaben (id VARCHAR(36) PRIMARY KEY, owner_sub VARCHAR(128) NOT NULL, "
            "titel VARCHAR(500) NOT NULL, erledigt BOOLEAN NOT NULL DEFAULT 0, "
            "wer VARCHAR(10) NOT NULL DEFAULT 'du')"))
        conn.execute(text("INSERT INTO aufgaben (id, owner_sub, titel) VALUES ('a', 'x', 'alt')"))
        conn.execute(text(
            "CREATE TABLE listen (id VARCHAR(36) PRIMARY KEY, owner_sub VARCHAR(128) NOT NULL, "
            "name VARCHAR(100) NOT NULL, position INTEGER NOT NULL DEFAULT 0)"))
        conn.execute(text("INSERT INTO listen (id, owner_sub, name) VALUES ('l', 'x', 'Garten')"))
    monkeypatch.setattr(db_modul, "engine", alt)
    db_modul._spalten_nachziehen()
    db_modul._spalten_nachziehen()  # zweimal: idempotent
    spalten = {c["name"] for c in inspect(alt).get_columns("aufgaben")}
    assert {"projekt", "liste_id", "wartet_grund", "zeitfenster", "herkunft", "turnus_tage"} <= spalten
    with alt.connect() as conn:
        assert conn.execute(text("SELECT vertraulich FROM listen")).scalar() == 0, \
            "alte Listen bleiben nach aussen sichtbar, bis jemand sie vertraulich stellt"
    assert "wer" not in spalten
    with alt.connect() as conn:
        assert conn.execute(text("SELECT titel FROM aufgaben")).scalar() == "alt"
    indizes = {i["name"] for i in inspect(alt).get_indexes("aufgaben")}
    assert "uq_aufgaben_herkunft" in indizes


@pytest.mark.parametrize("pfad", ["/api/listen", "/api/projekte/zaehlung"])
def test_neue_wege_ohne_token_zu(client, pfad):
    assert client.get(pfad).status_code == 401


def test_planer_nimmt_projektaufgaben_nur_geheftet_oder_faellig(kal, client, kopf):  # noqa: F811
    eigene = _neu(client, kopf, titel="Eigene")
    _neu(client, kopf, titel="Projekt im Vorrat", projekt="lager")
    _neu(client, kopf, titel="Projekt spaeter faellig", projekt="lager", faellig="2026-11-20")
    geheftet = _neu(client, kopf, titel="Projekt geheftet", projekt="lager", tag="2026-11-04")
    faellig = _neu(client, kopf, titel="Projekt faellig", projekt="lager", faellig="2026-11-04")
    _, anfrage = _plan(client, kopf, kal)
    assert {a["id"] for a in anfrage["aufgaben"]} == {eigene["id"], geheftet["id"], faellig["id"]}, \
        "Projektaufgaben ohne Tag und ohne Frist bleiben unter Projekte"


def test_zaehlung_kennt_weitere_projekte(client, kopf):
    """Eine angeheftete Aufgabe zaehlt auch beim weiteren Projekt, wie in der Akte."""
    _neu(client, kopf, projekt="medien", weitere_projekte=["filme"])
    _neu(client, kopf, projekt="filme")
    stand = client.get("/api/projekte/zaehlung", headers=kopf).json()
    assert stand["medien"]["offen"] == 1
    assert stand["filme"]["offen"] == 2


def test_zaehlung_gruppen_zaehlt_jede_aufgabe_einmal(client, kopf, kopf_zwei):
    """Im Teilbaum medien+filme zaehlt die angeheftete Aufgabe einmal, nicht zweimal."""
    _neu(client, kopf, projekt="medien", weitere_projekte=["filme"], prioritaet="hoch")
    _neu(client, kopf, projekt="filme")
    _neu(client, kopf_zwei, projekt="medien")
    stand = client.post("/api/projekte/zaehlung/gruppen", headers=kopf, json={
        "teilbaum": ["medien", "filme"], "nur_filme": ["filme"], "leer": ["nichts"]}).json()
    assert stand["teilbaum"]["offen"] == 2
    assert stand["teilbaum"]["hoch"] == 1
    assert stand["nur_filme"]["offen"] == 2
    assert stand["leer"] == {"offen": 0, "erledigt": 0, "hoch": 0, "ueberfaellig": 0, "erledigt_7": 0,
                             "zuletzt_erledigt": None}
    assert stand["teilbaum"]["zuletzt_erledigt"] is None


def test_zaehlung_gruppen_nennt_die_juengste_erledigung(client, kopf, kopf_zwei):
    """zuletzt_erledigt: juengster Erledigungstag im Teilbaum, fremde Konten zaehlen nicht."""
    _neu(client, kopf, projekt="filme", erledigt_am="2026-11-02T09:00:00")
    _neu(client, kopf, projekt="medien", erledigt_am="2026-12-20T23:30:00")
    _neu(client, kopf, projekt="medien")
    _neu(client, kopf_zwei, projekt="medien", erledigt_am="2026-12-24T08:00:00")
    stand = client.post("/api/projekte/zaehlung/gruppen", headers=kopf, json={
        "teilbaum": ["medien", "filme"], "nur_filme": ["filme"]}).json()
    assert stand["teilbaum"]["zuletzt_erledigt"] == "2026-12-20"
    assert stand["nur_filme"]["zuletzt_erledigt"] == "2026-11-02"
    # Die Zaehlung je Slug bleibt ohne das Feld (aufgaben-umzug.py vergleicht sie genau).
    assert "zuletzt_erledigt" not in client.get("/api/projekte/zaehlung", headers=kopf).json()["filme"]


def test_planer_erbt_die_projektfrist_mit_vierzehn_tagen_vorlauf(kal, client, kopf, monkeypatch):  # noqa: F811
    """Frist vererben (2026-12-22): ohne eigene Frist zaehlt die des Projekts, ab 14 Tagen davor."""
    from datetime import date

    from app import projekte

    monkeypatch.setattr(projekte, "fristen", lambda me: {"lager": date(2026, 11, 18), "garten": date(2026, 11, 19)})
    nah = _neu(client, kopf, titel="Frist in 14 Tagen", projekt="lager")
    _neu(client, kopf, titel="Frist in 15 Tagen", projekt="garten")
    angeheftet = _neu(client, kopf, titel="Ueber weiteres Projekt", projekt="ohne-frist", weitere_projekte=["lager"])
    _neu(client, kopf, titel="Eigene Frist spaeter", projekt="lager", faellig="2026-11-10")
    _, anfrage = _plan(client, kopf, kal)
    nach_id = {a["id"]: a for a in anfrage["aufgaben"]}
    assert set(nach_id) == {nah["id"], angeheftet["id"]}, "eigene Frist geht vor, 15 Tage sind zu frueh"
    assert nach_id[nah["id"]]["due_date"] == "2026-11-18"


def test_planer_ohne_projekte_dienst_plant_wie_vorher(kal, client, kopf, monkeypatch):  # noqa: F811
    import httpx

    from app import projekte
    from app.config import settings

    def kaputt(*a, **kw):
        raise httpx.ConnectError("weg")

    monkeypatch.setattr(settings, "projectdeck_api_url", "http://projekte.example.invalid")
    monkeypatch.setattr(httpx.Client, "get", kaputt)
    eigene = _neu(client, kopf, titel="Eigene")
    _neu(client, kopf, titel="Projekt im Vorrat", projekt="lager")
    _, anfrage = _plan(client, kopf, kal)
    assert [a["id"] for a in anfrage["aufgaben"]] == [eigene["id"]]
    assert projekte.geerbte_frist("x", None, {}) is None
