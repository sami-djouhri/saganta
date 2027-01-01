"""Wurzel-Pakete holen: Reihenfolge, Rueckweg und das Fail-soft-Urteil."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from jose import jwt

from saganta_dienst import tresor_wurzel

GEHEIM = "test-geheimnis-nur-fuer-die-testsuite"


def _server(antworten: dict[str, int], gesehen: list):
    """Ein Wegwerf-Dienst: Status je Zielgruppe, zeichnet die Zielgruppen auf."""

    class Griff(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            token = self.headers["Authorization"].removeprefix("Bearer ")
            aud = jwt.get_unverified_claims(token)["aud"]
            jwt.decode(token, GEHEIM, algorithms=["HS256"], audience=aud)
            gesehen.append((self.path, aud))
            status = antworten.get(aud, 500)
            self.send_response(status)
            self.end_headers()
            if status == 200:
                self.wfile.write(json.dumps({"quelle": aud}).encode())

        def do_POST(self):  # noqa: N802
            token = self.headers["Authorization"].removeprefix("Bearer ")
            aud = jwt.get_unverified_claims(token)["aud"]
            jwt.decode(token, GEHEIM, algorithms=["HS256"], audience=aud)
            laenge = int(self.headers.get("Content-Length", "0"))
            gesehen.append((self.path, aud, json.loads(self.rfile.read(laenge))))
            status = antworten.get(aud, 500)
            self.send_response(status)
            self.end_headers()
            if status == 200:
                self.wfile.write(json.dumps({"quelle": aud, "neu": True}).encode())

        def do_PUT(self):  # noqa: N802
            token = self.headers["Authorization"].removeprefix("Bearer ")
            aud = jwt.get_unverified_claims(token)["aud"]
            jwt.decode(token, GEHEIM, algorithms=["HS256"], audience=aud)
            laenge = int(self.headers.get("Content-Length", "0"))
            gesehen.append(("PUT", self.path, aud, json.loads(self.rfile.read(laenge))))
            status = antworten.get(aud, 500)
            self.send_response(status)
            self.end_headers()
            if status == 201:
                self.wfile.write(json.dumps({"quelle": aud, "angelegt": True}).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Griff)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


@pytest.fixture
def dienst():
    laufend = []

    def starten(antworten):
        gesehen = []
        srv, url = _server(antworten, gesehen)
        laufend.append(srv)
        return url, gesehen

    yield starten
    for srv in laufend:
        srv.shutdown()


def test_erste_quelle_gewinnt(dienst):
    url, gesehen = dienst({"tresor-api": 200, "tagebuch-api": 200})
    zustand, pakete = tresor_wurzel.pakete_holen(
        "nutzer-eins", [(url, "tresor-api"), (url, "tagebuch-api")], GEHEIM
    )
    assert (zustand, pakete) == ("ok", {"quelle": "tresor-api"})
    assert gesehen == [("/api/tresor", "tresor-api")]


def test_rueckweg_wenn_der_neue_noch_leer_ist(dienst):
    url, gesehen = dienst({"tresor-api": 404, "tagebuch-api": 200})
    zustand, pakete = tresor_wurzel.pakete_holen(
        "nutzer-eins", [(url, "tresor-api"), (url, "tagebuch-api")], GEHEIM
    )
    assert pakete == {"quelle": "tagebuch-api"}
    assert [a for _, a in gesehen] == ["tresor-api", "tagebuch-api"]


def test_rueckweg_wenn_der_neue_nicht_laeuft(dienst):
    url, _ = dienst({"tagebuch-api": 200})
    zustand, pakete = tresor_wurzel.pakete_holen(
        "nutzer-eins", [("http://127.0.0.1:9", "tresor-api"), (url, "tagebuch-api")], GEHEIM
    )
    assert zustand == "ok"


def test_alle_404_heisst_fehlt(dienst):
    url, _ = dienst({"tresor-api": 404, "tagebuch-api": 404})
    assert tresor_wurzel.pakete_holen(
        "x", [(url, "tresor-api"), (url, "tagebuch-api")], GEHEIM
    ) == ("fehlt", None)


def test_unerreichbar_ist_nie_fehlt(dienst):
    """Eine 404 neben einer unerreichbaren Quelle darf nicht zum Einrichten fuehren."""
    url, _ = dienst({"tresor-api": 404})
    assert tresor_wurzel.pakete_holen(
        "x", [(url, "tresor-api"), ("http://127.0.0.1:9", "tagebuch-api")], GEHEIM
    ) == ("nicht_erreichbar", None)


def test_serverfehler_ist_nicht_erreichbar(dienst):
    url, _ = dienst({"tresor-api": 503})
    assert tresor_wurzel.pakete_holen("x", [(url, "tresor-api")], GEHEIM)[0] == "nicht_erreichbar"


def test_leere_urls_werden_uebersprungen(dienst):
    url, _ = dienst({"tresor-api": 200})
    assert tresor_wurzel.pakete_holen("x", [("", "tagebuch-api"), (url, "tresor-api")], GEHEIM)[0] == "ok"
    assert tresor_wurzel.pakete_holen("x", [("", "tresor-api")], GEHEIM) == ("nicht_erreichbar", None)


PAKET = {"kdf": "PBKDF2-SHA256", "kdf_iterationen": 310000, "salz_passphrase": "s",
         "wrap_passphrase": "w", "wrap_passphrase_iv": "i"}


def test_passphrase_geht_an_die_erste_quelle(dienst):
    url, gesehen = dienst({"tresor-api": 200, "tagebuch-api": 200})
    zustand, pakete = tresor_wurzel.passphrase_setzen(
        "nutzer-eins", [(url, "tresor-api"), (url, "tagebuch-api")], PAKET, GEHEIM
    )
    assert (zustand, pakete) == ("ok", {"quelle": "tresor-api", "neu": True})
    assert gesehen == [("/api/tresor/passphrase", "tresor-api", PAKET)]


def test_passphrase_404_geht_zum_rueckweg(dienst):
    """Vor der Abschrift liegt die Wurzel noch im tagebuch-api."""
    url, gesehen = dienst({"tresor-api": 404, "tagebuch-api": 200})
    zustand, _ = tresor_wurzel.passphrase_setzen(
        "nutzer-eins", [(url, "tresor-api"), (url, "tagebuch-api")], PAKET, GEHEIM
    )
    assert zustand == "ok"
    assert [g[1] for g in gesehen] == ["tresor-api", "tagebuch-api"]


def test_passphrase_faellt_bei_unerreichbar_nicht_durch(dienst):
    """Sonst laege die neue Passphrase dort, wo die Wurzel nicht mehr gilt."""
    url, gesehen = dienst({"tagebuch-api": 200})
    assert tresor_wurzel.passphrase_setzen(
        "x", [("http://127.0.0.1:9", "tresor-api"), (url, "tagebuch-api")], PAKET, GEHEIM
    ) == ("nicht_erreichbar", None)
    assert gesehen == []


def test_passphrase_serverfehler_faellt_nicht_durch(dienst):
    url, gesehen = dienst({"tresor-api": 500, "tagebuch-api": 200})
    assert tresor_wurzel.passphrase_setzen(
        "x", [(url, "tresor-api"), (url, "tagebuch-api")], PAKET, GEHEIM
    )[0] == "nicht_erreichbar"
    assert [g[1] for g in gesehen] == ["tresor-api"]


def test_passphrase_ohne_tresor_und_ohne_quelle(dienst):
    url, _ = dienst({"tresor-api": 404})
    assert tresor_wurzel.passphrase_setzen("x", [(url, "tresor-api")], PAKET, GEHEIM) == ("fehlt", None)
    assert tresor_wurzel.passphrase_setzen("x", [("", "tresor-api")], PAKET, GEHEIM) == ("nicht_erreichbar", None)


WURZEL = {**PAKET, "salz_wiederherstellung": "sw", "wrap_wiederherstellung": "ww",
          "wrap_wiederherstellung_iv": "iw"}


def test_wurzel_anlegen_geht_per_put_an_den_tresor_api(dienst):
    url, gesehen = dienst({"tresor-api": 201})
    zustand, pakete = tresor_wurzel.wurzel_anlegen("nutzer-eins", url, "tresor-api", WURZEL, GEHEIM)
    assert (zustand, pakete) == ("ok", {"quelle": "tresor-api", "angelegt": True})
    assert gesehen == [("PUT", "/api/tresor", "tresor-api", WURZEL)]


def test_wurzel_zweites_anlegen_ist_schon_da(dienst):
    """409 vom tresor-api: die bestehende Wurzel bleibt, nichts faellt durch."""
    url, _ = dienst({"tresor-api": 409})
    assert tresor_wurzel.wurzel_anlegen("x", url, "tresor-api", WURZEL, GEHEIM) == ("schon_da", None)


def test_wurzel_unerreichbar_oder_ohne_url(dienst):
    assert tresor_wurzel.wurzel_anlegen("x", "http://127.0.0.1:9", "tresor-api", WURZEL, GEHEIM) == (
        "nicht_erreichbar", None)
    assert tresor_wurzel.wurzel_anlegen("x", "", "tresor-api", WURZEL, GEHEIM) == ("nicht_erreichbar", None)
    url, _ = dienst({"tresor-api": 500})
    assert tresor_wurzel.wurzel_anlegen("x", url, "tresor-api", WURZEL, GEHEIM)[0] == "nicht_erreichbar"


def test_lesen_wertet_409_nicht_als_schon_da(dienst):
    """SCHON_DA gibt es nur beim Anlegen; beim Lesen bleibt ein 409 unerreichbar."""
    url, _ = dienst({"tresor-api": 409})
    assert tresor_wurzel.pakete_holen("x", [(url, "tresor-api")], GEHEIM)[0] == "nicht_erreichbar"


def test_einstellungen_stempeln_es256_mit_eigenem_schluessel(tmp_path):
    """Mit ``einstellungen`` (kid + Schluesseldatei) geht ES256 an den tresor-api (732cecc5)."""
    from types import SimpleNamespace

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    privat = ec.generate_private_key(ec.SECP256R1())
    datei = tmp_path / "schluessel.pem"
    datei.write_text(privat.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()).decode())
    oeffentlich = privat.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    gesehen = []

    class Griff(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            token = self.headers["Authorization"].removeprefix("Bearer ")
            kopf = jwt.get_unverified_header(token)
            nutzlast = jwt.decode(token, oeffentlich, algorithms=["ES256"], audience="tresor-api")
            gesehen.append((kopf["kid"], nutzlast["sub"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"quelle": "tresor-api"}')

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Griff)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        einst = SimpleNamespace(jwt_secret=GEHEIM, jwt_algorithm="HS256",
                                aussteller_kid="notizen-api",
                                aussteller_schluessel_datei=str(datei))
        zustand, pakete = tresor_wurzel.pakete_holen(
            "nutzer-1", [(f"http://127.0.0.1:{srv.server_port}", "tresor-api")], GEHEIM,
            einstellungen=einst)
    finally:
        srv.shutdown()
    assert (zustand, pakete) == ("ok", {"quelle": "tresor-api"})
    assert gesehen == [("notizen-api", "nutzer-1")]


def test_einstellungen_ohne_schluessel_bleiben_hs256(dienst):
    """Ohne kid stempelt der Weg ueber ``einstellungen`` wie bisher HS256."""
    from types import SimpleNamespace

    url, gesehen = dienst({"tresor-api": 200})
    einst = SimpleNamespace(jwt_secret=GEHEIM, jwt_algorithm="HS256",
                            aussteller_kid="", aussteller_schluessel_datei="")
    assert tresor_wurzel.pakete_holen("x", [(url, "tresor-api")], GEHEIM,
                                      einstellungen=einst)[0] == "ok"
    assert gesehen == [("/api/tresor", "tresor-api")]
