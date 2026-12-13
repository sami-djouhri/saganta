"""Anlege-Schluessel: derselbe Auftrag zweimal legt nur eine Notiz an.

Anlass (Durchsicht W4, 2026-12-09): der POST kommt beim Dienst an, die Antwort
reisst ab, die Warteschlange der App schickt denselben Auftrag noch einmal.
Ohne Schluessel entstand dabei eine zweite, gleiche Notiz.
"""

from sqlalchemy import inspect, text

from app import db as dbmodul


def _anzahl(client, kopf) -> int:
    return len(client.get("/api/notizen", headers=kopf).json())


def test_zweimal_derselbe_schluessel_gibt_dieselbe_notiz(client, kopf):
    rumpf = {"titel": "Einkauf", "inhalt": "Milch", "anlege_schluessel": "1797000000000-0-a3f"}
    erst = client.post("/api/notizen", json=rumpf, headers=kopf)
    nochmal = client.post("/api/notizen", json=rumpf, headers=kopf)
    assert erst.status_code == 201
    assert nochmal.status_code == 200
    assert nochmal.json()["id"] == erst.json()["id"]
    assert _anzahl(client, kopf) == 1


def test_ohne_schluessel_bleibt_es_bei_zwei_notizen(client, kopf):
    for _ in range(2):
        assert client.post("/api/notizen", json={"titel": "Gleich"}, headers=kopf).status_code == 201
    assert _anzahl(client, kopf) == 2


def test_schluessel_gilt_je_konto(client, kopf, kopf_zwei):
    rumpf = {"titel": "Gleich", "anlege_schluessel": "geraet-auftrag-1"}
    a = client.post("/api/notizen", json=rumpf, headers=kopf)
    b = client.post("/api/notizen", json=rumpf, headers=kopf_zwei)
    assert a.status_code == b.status_code == 201
    assert a.json()["id"] != b.json()["id"]


def test_wiederholung_mit_verknuepfung_legt_keine_zweite_an(client, kopf):
    rumpf = {
        "titel": "Zur Aufgabe",
        "anlege_schluessel": "geraet-auftrag-2",
        "verknuepfung": {"typ": "aufgabe", "ref": "a-1", "label": "x"},
    }
    erst = client.post("/api/notizen", json=rumpf, headers=kopf).json()
    nochmal = client.post("/api/notizen", json=rumpf, headers=kopf)
    assert nochmal.status_code == 200
    assert nochmal.json()["id"] == erst["id"]
    assert len(nochmal.json()["verknuepfungen"]) == 1
    assert _anzahl(client, kopf) == 1


def test_wettlauf_trifft_den_index_und_antwortet_mit_der_vorhandenen(client, kopf, monkeypatch):
    """Zweiter Auftrag kommt an, bevor der erste committet ist: die Vorabsuche
    findet nichts, erst der Index haelt ihn auf."""
    from app import routes_notizen

    rumpf = {"titel": "Zugleich", "anlege_schluessel": "geraet-auftrag-3"}
    erst = client.post("/api/notizen", json=rumpf, headers=kopf).json()
    echt = routes_notizen._mit_schluessel
    aufrufe = []

    def erst_blind(db, sub, schluessel):
        aufrufe.append(schluessel)
        return None if len(aufrufe) == 1 else echt(db, sub, schluessel)

    monkeypatch.setattr(routes_notizen, "_mit_schluessel", erst_blind)
    zweit = client.post("/api/notizen", json=rumpf, headers=kopf)
    assert zweit.status_code == 200
    assert zweit.json()["id"] == erst["id"]
    assert len(aufrufe) == 2
    assert _anzahl(client, kopf) == 1


def test_zu_kurzer_schluessel_wird_abgelehnt(client, kopf):
    r = client.post("/api/notizen", json={"titel": "x", "anlege_schluessel": "kurz"}, headers=kopf)
    assert r.status_code == 422


def test_bestand_ohne_spalte_bekommt_spalte_und_index(tmp_path, monkeypatch):
    """Ein Bestand von vor dem Schluessel: Spalte und Index kommen beim Start,
    und ein zweiter Start aendert nichts mehr."""
    from sqlalchemy import create_engine

    alt = create_engine(f"sqlite:///{tmp_path / 'alt.db'}")
    with alt.begin() as conn:
        conn.execute(text("CREATE TABLE notizen (id INTEGER PRIMARY KEY, owner_sub VARCHAR(128))"))
        conn.execute(text("INSERT INTO notizen (owner_sub) VALUES ('a'), ('a')"))
    monkeypatch.setattr(dbmodul, "engine", alt)
    dbmodul._spalten_nachziehen()
    dbmodul._spalten_nachziehen()
    insp = inspect(alt)
    assert "anlege_schluessel" in {c["name"] for c in insp.get_columns("notizen")}
    index = {i["name"]: i for i in insp.get_indexes("notizen")}
    assert index["uq_notizen_anlege_schluessel"]["unique"]
    # Zwei alte Notizen ohne Schluessel vertragen den Index (NULL ist nie gleich).
    with alt.begin() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM notizen")).scalar() == 2
