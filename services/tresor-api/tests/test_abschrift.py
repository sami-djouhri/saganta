"""Die einmalige Abschrift aus dem tagebuch-api."""
import json
import subprocess
import sys

import pytest

from app.abschrift import AUSZUG, einspielen, fingerabdruck
from app.db import SessionLocal, init_db
from app.models import Tresor


def _zeile(sub="nutzer-eins", **anders):
    z = {
        "owner_sub": sub,
        "kdf": "PBKDF2-SHA256",
        "kdf_iterationen": 310_000,
        "salz_passphrase": "c2FseC1wYXNz",
        "wrap_passphrase": "dmVycGFja3Rlci1kZWs=",
        "wrap_passphrase_iv": "aXYtcGFzcw==",
        "salz_wiederherstellung": "c2FseC1yZWNvdmVy",
        "wrap_wiederherstellung": "dmVycGFja3Rlci1kZWstMg==",
        "wrap_wiederherstellung_iv": "aXYtcmVjb3Zlcg==",
        "erstellt_am": "2026-11-22T10:00:00+00:00",
        "geaendert_am": "2026-12-01T10:00:00+00:00",
    }
    z.update(anders)
    return z


def test_abschrift_legt_an_und_ist_ueber_die_api_lesbar(client, kopf):
    with SessionLocal() as db:
        ergebnis = einspielen([_zeile(), _zeile("nutzer-zwei")], db)
    assert ergebnis == {"quelle": 2, "neu": 2, "schon_da": 0, "gleich": 2, "abweichend": 0}
    r = client.get("/api/tresor", headers=kopf)
    assert r.status_code == 200
    assert r.json()["wrap_passphrase"] == "dmVycGFja3Rlci1kZWs="


def test_zweiter_lauf_aendert_nichts():
    init_db()
    with SessionLocal() as db:
        einspielen([_zeile()], db)
        ergebnis = einspielen([_zeile()], db)
    assert ergebnis["neu"] == 0 and ergebnis["schon_da"] == 1 and ergebnis["gleich"] == 1


def test_abweichende_zeile_wird_nicht_ueberschrieben(client, kopf):
    """Ein juengerer Tresor hier gewinnt; die Abschrift meldet nur."""
    with SessionLocal() as db:
        einspielen([_zeile(wrap_passphrase="bmV1ZXItc3RhbmQ=")], db)
        ergebnis = einspielen([_zeile()], db)
    assert ergebnis["abweichend"] == 1
    assert client.get("/api/tresor", headers=kopf).json()["wrap_passphrase"] == "bmV1ZXItc3RhbmQ="


def test_fehlendes_feld_bricht_vor_dem_schreiben_ab():
    init_db()
    kaputt = _zeile()
    del kaputt["wrap_wiederherstellung"]
    with SessionLocal() as db:
        with pytest.raises(ValueError):
            einspielen([_zeile("nutzer-zwei"), kaputt], db)
        assert db.query(Tresor).count() == 0


def test_fingerabdruck_haengt_nicht_an_zeitstempeln():
    assert fingerabdruck(_zeile()) == fingerabdruck(_zeile(geaendert_am="2030-01-01T00:00:00"))
    assert fingerabdruck(_zeile()) != fingerabdruck(_zeile(kdf_iterationen=600_000))


def test_auszug_liefert_was_einspielen_braucht(client, kopf, tresor_daten):
    """Der Auszug laeuft im tagebuch-api; dessen Tabelle hat dieselbe Form wie diese.

    Hier gegen die eigene Datenbank gerechnet: er liefert alle Felder, die
    ``einspielen`` verlangt, und auf stdout steht nur das JSON.
    """
    assert client.put("/api/tresor", json=tresor_daten, headers=kopf).status_code == 201
    aus = subprocess.run([sys.executable, "-c", AUSZUG], capture_output=True, text=True, check=True)
    zeilen = json.loads(aus.stdout)
    assert len(zeilen) == 1 and zeilen[0]["owner_sub"] == "nutzer-eins"
    with SessionLocal() as db:
        assert einspielen(zeilen, db)["gleich"] == 1


def test_main_gibt_keine_schluessel_aus():
    init_db()
    aus = subprocess.run(
        [sys.executable, "-m", "app.abschrift"],
        input=json.dumps([_zeile()]), capture_output=True, text=True,
    )
    assert aus.returncode == 0, aus.stderr
    assert "neu=1" in aus.stdout
    assert "dmVycGFja3Rlci1kZWs=" not in aus.stdout + aus.stderr
    assert "nutzer-eins" not in aus.stdout + aus.stderr


def test_main_mit_leerer_quelle_scheitert():
    aus = subprocess.run(
        [sys.executable, "-m", "app.abschrift"], input="[]", capture_output=True, text=True,
    )
    assert aus.returncode == 1
