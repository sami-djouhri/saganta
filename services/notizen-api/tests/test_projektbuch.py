"""Notizbuch je Projekt: die erste Notiz dazu am Projekt legt das Buch an."""


def _notiz_am_projekt(client, kopf, slug="garten", label="Garten", **mehr):
    r = client.post(
        "/api/notizen",
        json={"titel": "Beet planen", "verknuepfung": {"typ": "projekt", "ref": slug, "label": label}, **mehr},
        headers=kopf,
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_erste_notiz_legt_das_buch_an_die_zweite_nutzt_es(client, kopf):
    erste = _notiz_am_projekt(client, kopf)
    zweite = _notiz_am_projekt(client, kopf)
    assert erste["notizbuch_id"] is not None
    assert zweite["notizbuch_id"] == erste["notizbuch_id"]
    buecher = client.get("/api/notizbuecher", headers=kopf).json()
    assert [(b["name"], b["projekt"], b["anzahl_notizen"]) for b in buecher] == [("Garten", "garten", 2)]


def test_filter_nach_projekt(client, kopf):
    _notiz_am_projekt(client, kopf)
    client.post("/api/notizbuecher", json={"name": "Haushalt"}, headers=kopf)
    treffer = client.get("/api/notizbuecher", params={"projekt": "garten"}, headers=kopf).json()
    assert [b["name"] for b in treffer] == ["Garten"]
    assert client.get("/api/notizbuecher", params={"projekt": "fehlt"}, headers=kopf).json() == []


def test_ausdruecklich_gewaehltes_buch_gewinnt(client, kopf):
    buch = client.post("/api/notizbuecher", json={"name": "Eingang"}, headers=kopf).json()
    n = _notiz_am_projekt(client, kopf, notizbuch_id=buch["id"])
    assert n["notizbuch_id"] == buch["id"]
    assert client.get("/api/notizbuecher", params={"projekt": "garten"}, headers=kopf).json() == []


def test_vorhandenes_buch_gleichen_namens_wird_uebernommen(client, kopf):
    buch = client.post("/api/notizbuecher", json={"name": "Garten"}, headers=kopf).json()
    n = _notiz_am_projekt(client, kopf)
    assert n["notizbuch_id"] == buch["id"]
    assert client.get("/api/notizbuecher", headers=kopf).json()[0]["projekt"] == "garten"


def test_name_eines_anderen_projekts_bekommt_den_slug(client, kopf):
    _notiz_am_projekt(client, kopf, slug="garten", label="Garten")
    n = _notiz_am_projekt(client, kopf, slug="garten-2", label="Garten")
    namen = {b["projekt"]: b["name"] for b in client.get("/api/notizbuecher", headers=kopf).json()}
    assert namen == {"garten": "Garten", "garten-2": "Garten (garten-2)"}
    assert n["notizbuch_id"] is not None


def test_je_projekt_hoechstens_ein_buch_und_loesen(client, kopf):
    erste = _notiz_am_projekt(client, kopf)
    anderes = client.post("/api/notizbuecher", json={"name": "Zweites"}, headers=kopf).json()
    r = client.put(f"/api/notizbuecher/{anderes['id']}", json={"name": "Zweites", "projekt": "garten"}, headers=kopf)
    assert r.status_code == 409
    r = client.put(f"/api/notizbuecher/{erste['notizbuch_id']}", json={"name": "Garten", "projekt": ""}, headers=kopf)
    assert r.status_code == 200 and r.json()["projekt"] is None
    r = client.put(f"/api/notizbuecher/{anderes['id']}", json={"name": "Zweites", "projekt": "garten"}, headers=kopf)
    assert r.status_code == 200 and r.json()["projekt"] == "garten"
    # Ohne Feld bleibt die Zuordnung (aeltere Clients senden es nicht)
    r = client.put(f"/api/notizbuecher/{anderes['id']}", json={"name": "Zweites"}, headers=kopf)
    assert r.json()["projekt"] == "garten"


def test_projektbuch_bleibt_in_der_eigenen_spur(client, kopf, kopf_zwei):
    _notiz_am_projekt(client, kopf)
    n = _notiz_am_projekt(client, kopf_zwei)
    eigene = client.get("/api/notizbuecher", headers=kopf_zwei).json()
    assert [b["id"] for b in eigene] == [n["notizbuch_id"]]
    assert len(client.get("/api/notizbuecher", headers=kopf).json()) == 1


def test_andere_verknuepfung_legt_kein_buch_an(client, kopf):
    r = client.post(
        "/api/notizen",
        json={"titel": "x", "verknuepfung": {"typ": "termin", "ref": "t1", "label": "Termin"}},
        headers=kopf,
    )
    assert r.json()["notizbuch_id"] is None
    assert client.get("/api/notizbuecher", headers=kopf).json() == []
