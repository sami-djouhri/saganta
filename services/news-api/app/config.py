import os
import json
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


DEFAULT_SEED_FEEDS: list[dict[str, str]] = [
    {"slug": "tagesschau", "name": "Tagesschau", "feed_url": "https://www.tagesschau.de/index~rss2.xml"},
    {"slug": "tagesschau-wirtschaft", "name": "Tagesschau Wirtschaft", "feed_url": "https://www.tagesschau.de/wirtschaft/index~rss2.xml"},
    {"slug": "tagesschau-inland", "name": "Tagesschau Inland", "feed_url": "https://www.tagesschau.de/inland/index~rss2.xml"},
    {"slug": "tagesschau-ausland", "name": "Tagesschau Ausland", "feed_url": "https://www.tagesschau.de/ausland/index~rss2.xml"},
    {"slug": "dlf-nachrichten", "name": "Deutschlandfunk", "feed_url": "https://www.deutschlandfunk.de/nachrichten-100.rss"},
    {"slug": "dw", "name": "Deutsche Welle", "feed_url": "https://rss.dw.com/rdf/rss-de-all"},
    {"slug": "heise", "name": "heise online", "feed_url": "https://www.heise.de/rss/heise-atom.xml"},
    {"slug": "heise-security", "name": "heise Security", "feed_url": "https://www.heise.de/security/feed.xml"},
    {"slug": "t3n", "name": "t3n", "feed_url": "https://t3n.de/rss.xml"},
    {"slug": "netzpolitik", "name": "netzpolitik.org", "feed_url": "https://netzpolitik.org/feed/"},
    {"slug": "sportschau", "name": "Sportschau", "feed_url": "https://www.sportschau.de/index~rss2.xml"},
    {"slug": "wissenschaft", "name": "wissenschaft.de", "feed_url": "https://wissenschaft.de/feed.xml"},
    {"slug": "the-decoder", "name": "The Decoder (KI)", "feed_url": "https://the-decoder.de/feed/"},
    {"slug": "spektrum", "name": "Spektrum der Wissenschaft", "feed_url": "https://www.spektrum.de/alias/rss/spektrum-de-rss-feed/996406"},
    {"slug": "dlf-forschung", "name": "Deutschlandfunk Forschung aktuell", "feed_url": "https://www.deutschlandfunk.de/forschung-aktuell-100.rss"},
    {"slug": "scinexx", "name": "scinexx (Wissen & Medizin)", "feed_url": "https://www.scinexx.de/feed/"},
    {"slug": "tagesschau-wissen", "name": "Tagesschau Wissen", "feed_url": "https://www.tagesschau.de/wissen/index~rss2.xml"},
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "sqlite:////data/news.db"

    # Ingest-Poller
    poll_interval_seconds: int = 900
    feed_fetch_timeout: float = 10.0
    default_feed_page_size: int = 30
    max_feed_page_size: int = 100

    artikel_quelle: str = "engine"
    nachrichten_url: str = "http://nachrichten:8000"
    # Jeder Abruf holt dieses Fenster neu, damit spaeter vergebene Story-
    # Zuordnungen ankommen; beim ersten Lauf das laengere.
    engine_fenster_stunden: int = 6
    engine_erstes_fenster_stunden: int = 48
    engine_timeout: float = 60.0

    # Seed-Quellen (JSON-Liste von {slug,name,feed_url}); leer => DEFAULT_SEED_FEEDS
    seed_feeds: Annotated[list[dict[str, str]], NoDecode] = []

    jwt_secret: str = "change-me-shared-with-auth-proxy"
    jwt_algorithm: str = "HS256"

    allowed_subs: Annotated[list[str], NoDecode] = []

    # Wer darf die Kostenbremse eines Kontos setzen (/admin/set-plan)?
    # Leer = niemand (Endpoint aus).
    admin_subs: Annotated[list[str], NoDecode] = []

    # Interne Adresse des auth-service. Dorthin geht der Tarif, denn er gehoert
    # ans Konto und nicht in briefing_profiles (services/tarif_konto.py).
    # Bewusst als Vorgabe im Code und nicht in der .env: das ist eine
    # Container-Adresse im cc-core-Netz, kein Geheimnis. Leer schaltet den
    # Kontoweg ab, dann bleibt nur der Spiegel in der eigenen Datenbank.
    auth_service_url: str = "http://saganta-auth:3000"

    cors_origins: Annotated[list[str], NoDecode] = [
        "https://shell.home.arpa",
        "https://news.home.arpa",
    ]

    # ── Briefing (Multiuser) ────────────────────────────────────────────────
    # Öffentliche Basis-URL des news-Frontends (für absolute Enclosure-URLs im
    # Podcast-Feed). Leer => relative URLs (funktioniert nur In-App).
    public_base_url: str = ""
    # Tägliche Generierung (in-Process Scheduler), Stunde UTC. 2 UTC = 04:00 CEST,
    # bewusst VOR dem typischen Morgen-Playback (05:00-08:00), damit das MP3 fertig ist.
    briefing_generate_hour_utc: int = 2
    briefing_retention_days: int = 7
    # Zeitfenster, aus dem Artikel für ein Briefing gezogen werden.
    briefing_window_hours: int = 30
    # Max Artikel je Briefing (über alle Sektionen).
    briefing_max_items: int = 12
    briefing_max_same_source: int = 2
    # Wie viele Sprachfassungen ein Scheduler-Durchlauf hoechstens erzeugt.
    # XTTS arbeitet single-threaded und braucht 20 bis 40 Sekunden je Briefing,
    # und die Standard-Wunschzeit ist bei allen 06:30. Ohne Deckel arbeitet der
    # Tick alle faelligen Profile nacheinander ab und belegt den TTS-Dienst um
    # 06:30 fuer Minuten, waehrend Saganta und life-ops denselben brauchen.
    # Ueberzaehlige bekommen ihren Text sofort, die Sprachfassung zieht der
    # naechste Tick nach (der laeuft jede Minute). Das glaettet die Spitze,
    # statt jemanden auszulassen.
    briefing_audio_max_per_tick: int = 2

    briefing_vorlauf_min: int = 45

    # LLM-Gateway (LiteLLM, OpenAI-Format /v1/chat/completions). Leer => keine
    # LLM-Zusammenfassung, Briefing fällt auf Roh-Feed-Summaries zurück (Soft-Fail).
    llm_gateway_url: str = ""
    llm_gateway_key: str = ""
    llm_model: str = "homelab-fast"
    llm_timeout: float = 300.0
    # Kurze Lebensprobe vor dem Aufruf (`llm_client.gateway_lebt`).
    llm_lebenszeichen_timeout: float = 5.0
    llm_model_ausweich: str = "homelab-fast"
    llm_ausweich_timeout: float = 120.0
    # Nach wie vielen Minuten ein Briefing ohne Modell einen zweiten Versuch
    # bekommt (`briefing_sched`). Einmal, nicht in Schleife.
    briefing_llm_nachholen_min: int = 20

    tts_url: str = ""
    tts_speaker: str = "stimme-de-frau.wav"
    tts_language: str = "de"
    tts_timeout: float = 180.0
    # Schreibbares Verzeichnis für gerenderte Briefing-Audios (liegt im /data-Volume,
    # da der Container read_only rootfs hat).
    audio_dir: str = "/data/briefing_audio"

    # Outbound-Webhook (opt-in pro User): Timeout für Zustell-POST.
    webhook_timeout: float = 10.0

    # ── Wetter ("Heute" im Briefing) ────────────────────────────────────────
    # Open-Meteo: kein API-Key, keine Registrierung, kein Homelab-Bezug, damit
    # auch für fremde Nutzer tragfähig. Leerer Wert => Wetter aus (Soft-Fail wie
    # tts_url/llm_gateway: ein fehlendes Wetter darf ein Briefing nie verhindern).
    weather_url: str = "https://api.open-meteo.com/v1/forecast"
    weather_timeout: float = 8.0
    # Neutraler Fallback (geografische Mitte Deutschlands), falls ein Profil noch
    # keinen eigenen Ort hinterlegt hat. Bewusst KEINE echte Wohnadresse im Code:
    # der persönliche Ort gehört ins Profil, nicht ins Repo.
    weather_default_lat: float = 51.16
    weather_default_lon: float = 10.45
    weather_default_place: str = "Deutschland"

    # DWD-Geoserver fuer amtliche Warnungen (Warnzelle in themen.json).
    dwd_url: str = "https://maps.dwd.de/geoserver/dwd/ows"

    briefing_meldung_modell: str = "homelab-fast"
    briefing_meldung_timeout: float = 120.0
    # Gesamtfrist fuer alle Modellaufrufe eines Briefings; danach Textvorlage.
    briefing_modell_frist_s: float = 1200.0
    briefing_minuten: int = 2
    # Wie viele Stunden zurueck eine Story fuer das Briefing frisch ist.
    briefing_fenster_stunden: int = 24
    # Startzeit fuer den Lautsprecher: Aufstehzeit plus diese Minuten.
    briefing_nach_aufstehen_min: int = 15
    briefing_push_rueckfall_min: int = 30
    # Welches Konto der Lautsprecher spielt. Leer: das einzige aktive Profil mit
    # Ton, sonst das erste Admin-Konto.
    satellit_sub: str = ""
    # Adresse, unter der Home Assistant die Abschnitte abholt (host-mode).
    satellit_audio_basis: str = "http://127.0.0.1:8154"
    # Netz der Docker-Bruecken auf dem Wirt; `/api/satellit` nimmt daraus nur die
    # Gateways (x.x.x.1), ueber die ein Aufruf an den Wirtsport ankommt.
    satellit_wirt_netz: str = "10.210.0.0/16"

    kalender_url: str = "http://kalender:8085"
    kalender_feed_token: str = ""
    kalender_timeout: float = 6.0
    # Echtheitsnachweis für X-Saganta-Sub (app/services/tenant_sig.py). Leer = wie
    # bisher, nur der unsignierte Header. Muss identisch zu KALENDER_TENANT_SECRET
    # im nativen Kalender sein.
    kalender_tenant_secret: str = ""

    @field_validator("cors_origins", "allowed_subs", "admin_subs", mode="before")
    @classmethod
    def _split_cors(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @field_validator("seed_feeds", mode="before")
    @classmethod
    def _parse_seed(cls, v: object) -> object:
        if isinstance(v, str):
            v = v.strip()
            return json.loads(v) if v else []
        return v

    def effective_seed_feeds(self) -> list[dict[str, str]]:
        return self.seed_feeds or DEFAULT_SEED_FEEDS


settings = Settings()

_INSECURE_SECRETS = {
    "change-me-shared-with-auth-proxy",
    "change-me",
    "change-me-in-production",
}
if (
    settings.jwt_secret in _INSECURE_SECRETS
    and os.environ.get("ALLOW_INSECURE_SECRETS") != "1"
):
    raise RuntimeError(
        "FATAL: jwt_secret ist ein unsicherer Default-Wert. Echtes Secret via "
        ".env (JWT_SECRET=...) setzen oder ALLOW_INSECURE_SECRETS=1 für lokale Dev."
    )
