"""Cache und Einzelabruf haengen an der UIDVALIDITY des IMAP-Ordners.

Ohne diese Bindung konnte nach einer Neunummerierung des Ordners dieselbe UID
einen alten gecachten Betreff mit Inhalt und Reply-To einer anderen Nachricht
verbinden. Geprueft wird mit einem nachgebauten Postfach, ohne Netz.
"""

import base64
import os
import sys
import tempfile
import types
from contextlib import contextmanager

import pytest

os.environ.setdefault("JWT_SECRET", "test-geheimnis-nur-fuer-die-testsuite")
os.environ.setdefault(
    "FERNET_KEY",
    base64.urlsafe_b64encode(b"testwert-nicht-echt-32-bytes!!!!").decode(),
)
_DB = os.path.join(tempfile.mkdtemp(prefix="mail-uv-"), "mail.db")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_DB}")


def _ersatz_wenn_fehlt(name: str, **attrs) -> None:
    """Nur fuer Laeufe ausserhalb des Images: fehlende Fremdpakete ersetzen."""
    try:
        __import__(name)
    except ImportError:
        mod = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(mod, k, v)
        sys.modules[name] = mod


class _Leer(Exception):
    pass


_ersatz_wenn_fehlt("structlog", get_logger=lambda *a, **k: types.SimpleNamespace(
    info=lambda *a, **k: None, warning=lambda *a, **k: None, error=lambda *a, **k: None))
_ersatz_wenn_fehlt("imap_tools", AND=lambda **kw: kw, MailBox=object)
_ersatz_wenn_fehlt("imap_tools.errors", MailboxLoginError=_Leer)
_ersatz_wenn_fehlt("cryptography")
_ersatz_wenn_fehlt("cryptography.fernet", Fernet=lambda *a: None, InvalidToken=_Leer)

from app import sync  # noqa: E402
from app.db import Base, SessionLocal  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402

engine = create_engine(f"sqlite:///{_DB}", connect_args={"check_same_thread": False})
SessionLocal.configure(bind=engine)
from app.models import MailAccount, MailMessage  # noqa: E402


class _Nachricht:
    def __init__(self, uid: str, betreff: str, reply_to: str):
        self.uid = uid
        self.subject = betreff
        self.from_ = "absender@example.invalid"
        self.from_values = None
        self.to = ("ich@example.invalid",)
        self.cc = ()
        self.date = None
        self.flags = ()
        self.text = f"Inhalt zu {betreff}"
        self.html = ""
        self.reply_to = (reply_to,)
        self.headers = {}


class _Postfach:
    def __init__(self, uidvalidity: int, nachrichten: list[_Nachricht]):
        self.uidvalidity = uidvalidity
        self.nachrichten = nachrichten
        self.folder = types.SimpleNamespace(
            status=lambda ordner, optionen: {"UIDVALIDITY": self.uidvalidity}
        )

    def fetch(self, kriterium=None, **_):
        if isinstance(kriterium, dict) and "uid" in kriterium:
            return [n for n in self.nachrichten if n.uid == kriterium["uid"]]
        return list(self.nachrichten)


@pytest.fixture
def postfach(monkeypatch):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    konto = MailAccount(
        sub="u1", email="ich@example.invalid", imap_host="imap.example.invalid",
        imap_username="ich", smtp_host="smtp.example.invalid", smtp_username="ich",
        secret_cipher="x",
    )
    db.add(konto)
    db.commit()
    konto_id = konto.id
    db.close()

    zustand = {"box": _Postfach(1, [_Nachricht("7", "Alter Betreff", "alt@example.invalid")])}

    @contextmanager
    def _anmelden(host, port, anmeldung, ordner="INBOX"):
        yield zustand["box"]

    monkeypatch.setattr(sync, "_anmelden", _anmelden)
    return konto_id, zustand


def _cache(konto_id: int) -> list[tuple[str, str]]:
    db = SessionLocal()
    try:
        return sorted(
            (m.uid, m.subject)
            for m in db.query(MailMessage).filter(MailMessage.account_id == konto_id)
        )
    finally:
        db.close()


def test_wechsel_der_uidvalidity_verwirft_den_ordner_cache(postfach):
    konto_id, zustand = postfach
    assert sync._sync_account_blocking(konto_id, "h", 993, None) == (1, None)
    assert [b for _, b in _cache(konto_id)] == ["Alter Betreff"]

    # Server nummeriert neu: dieselbe UID 7 ist jetzt eine andere Nachricht.
    zustand["box"] = _Postfach(2, [_Nachricht("7", "Neuer Betreff", "neu@example.invalid")])
    assert sync._sync_account_blocking(konto_id, "h", 993, None) == (1, None)
    assert _cache(konto_id) == [("2:7", "Neuer Betreff")]


def test_gleiche_uidvalidity_holt_nichts_doppelt(postfach):
    konto_id, _ = postfach
    sync._sync_account_blocking(konto_id, "h", 993, None)
    assert sync._sync_account_blocking(konto_id, "h", 993, None) == (0, None)
    assert len(_cache(konto_id)) == 1


def test_einzelabruf_lehnt_fremde_uidvalidity_ab(postfach):
    konto_id, zustand = postfach
    sync._sync_account_blocking(konto_id, "h", 993, None)
    ((schluessel, _),) = _cache(konto_id)

    geholt = sync.fetch_body_blocking("h", 993, None, "INBOX", schluessel)
    assert geholt["reply_to"] == ["alt@example.invalid"]

    zustand["box"] = _Postfach(2, [_Nachricht("7", "Neuer Betreff", "neu@example.invalid")])
    with pytest.raises(sync.UidvalidityWechsel):
        sync.fetch_body_blocking("h", 993, None, "INBOX", schluessel)
    # Alter Eintrag ohne UIDVALIDITY-Praefix gilt als unbekannt, nicht als passend.
    with pytest.raises(sync.UidvalidityWechsel):
        sync.fetch_body_blocking("h", 993, None, "INBOX", "7")


def test_schluessel_hin_und_zurueck():
    assert sync.uid_zerlegen(sync.uid_schluessel(4711, "99")) == (4711, "99")
    assert sync.uid_zerlegen("99") == (None, "99")
