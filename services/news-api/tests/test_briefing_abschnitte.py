"""Briefing in Abschnitten (N4, Owner 06.12.): eine Fassung fuer Lautsprecher und Handy.

Gegengelesen an den Briefings vom 03. bis 06.12.: Hasan an drei Tagen als drei
Stories, der F-16-Absturz zweimal, Routinen im Handy-Text, „05,12.2026"
vorgelesen, die DWD-Warnung ein zweites Mal als Lokalmeldung.
"""
import base64
import io
import os
import time
import unittest
import wave
from array import array
from datetime import date, datetime, timedelta, timezone
from unittest import mock
from zoneinfo import ZoneInfo

os.environ.setdefault("DATABASE_URL", "sqlite://")

from app import routes_satellit as rs  # noqa: E402
from app.briefing_models import UserBriefing  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.ingest import uebernehmen  # noqa: E402
from app.models import EngineStory, UserItemState  # noqa: E402
from app.services import abschnitt_ton, abschnitte as ab, briefing_service as bs  # noqa: E402
from app.services import sprechtext as st  # noqa: E402

BERLIN = ZoneInfo("Europe/Berlin")
SUB = "konto-owner"


def _zentroid(*werte) -> str:
    return base64.b64encode(array("f", werte).tobytes()).decode()


def _zeit(stunden):
    return (datetime.now(timezone.utc) - timedelta(hours=stunden)).isoformat()


def _artikel(i, titel, story_id, *, themen=("politik",), grundwert=40.0, wohnort=None, stunden=2):
    return {"id": i, "titel": titel, "titel_rein": titel, "medium": "tagesschau",
            "quelle": "tagesschau", "url": f"https://example.invalid/{i}",
            "kurztext": f"{titel}. Ein zweiter Satz dazu.", "bezahlartikel": False,
            "erschienen": _zeit(stunden), "abgeholt": _zeit(stunden), "story_id": story_id,
            "grundwert": grundwert, "themen": list(themen), "wohnort": wohnort}


def _story(i, titel, zentroid=None, quellen=3, **extra):
    return {"id": i, "titel": titel, "kurztext": None, "quellen_zahl": quellen,
            "zuletzt": _zeit(1), "gravierend": False, "hinter_schranke": False,
            "zentroid": zentroid, **extra}


def _k(titel, themen, wert, gravierend=False, wohnort=None, vektor=None):
    return ab.Kandidat(story=EngineStory(id=abs(hash(titel)) % 10**6, titel=titel), artikel=[],
                       themen=set(themen), wohnort=wohnort, wert=wert, gravierend=gravierend,
                       titel=titel, kerne=st.kerne(titel), vektor=vektor)


class Basis(unittest.TestCase):
    def setUp(self):
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        self.db = SessionLocal()
        # Kein Netz im Test: die Engine-Regel steht auf dem Rueckfall.
        ab._regel_stand.update(zeit=time.monotonic(), werte=dict(ab._RUECKFALL_REGEL))

    def tearDown(self):
        self.db.close()
        ab._regel_stand.update(zeit=0.0, werte=None)

    def pool(self, artikel, stories):
        uebernehmen(self.db, {"artikel": artikel, "stories": stories, "gesamt": len(artikel)}, {})
        self.db.commit()


class TestDeinTag(unittest.TestCase):
    AB = datetime(2026, 12, 7, 6, 45, tzinfo=BERLIN)

    def test_termine_weg_geburtstag_ohne_routinen(self):
        day = {"day_type": "arbeit", "events": [
            {"title": "Weg zu Arbeit", "calendar": "Wege", "start": "2026-12-07T07:12:00", "all_day": False},
            {"title": "Zahnarzt (Kontrolle)", "calendar": "Termine", "start": "2026-12-07T16:30:00", "all_day": False},
            {"title": "Weg nach Hause", "calendar": "Wege", "start": "2026-12-07T16:00:00", "all_day": False},
            {"title": "Erika Muster (34.)", "calendar": "Geburtstage", "start": "2026-12-07T00:00:00", "all_day": True},
            {"title": "Frueh vorbei", "calendar": "Termine", "start": "2026-12-07T05:00:00", "all_day": False},
        ], "sessions": [{"title": "Lernen fuer CompTIA"}], "goals": [{"title": "Pflanzen giessen"}]}
        text = " ".join(ab.tag_saetze(day, self.AB))
        self.assertIn("Erika Muster hat heute Geburtstag und wird 34.", text)
        self.assertIn("Dein Termin: um 16 Uhr 30 Zahnarzt.", text)
        self.assertIn("Für Arbeit musst du um 7 Uhr 12 los.", text)
        for raus in ("CompTIA", "Pflanzen", "Frueh vorbei", "nach Hause", "Kontrolle"):
            self.assertNotIn(raus, text)

    def test_ohne_kalender_nichts(self):
        self.assertEqual(ab.tag_saetze(None, self.AB), [])
        self.assertEqual(ab.tag_saetze({"events": []}, self.AB), [])


class TestAuswahl(unittest.TestCase):
    def test_feste_plaetze(self):
        politik = ["Bundestag beschliesst Haushalt", "Wahl in Frankreich entschieden",
                   "Gipfel in Bruessel vertagt", "Streik bei der Bahn angekuendigt", "Minister tritt zurueck"]
        technik = ["Grafikkarte vorgestellt", "Linux Kernel erschienen"]
        kands = [_k(t, {"politik"}, 100 - i) for i, t in enumerate(politik)]
        kands += [_k(t, {"technik"}, 50 - i) for i, t in enumerate(technik)]
        kands.append(_k("Erdbeben fordert Opfer", {"allgemein"}, 99, gravierend=True))
        kands.append(_k("Stadtfest abgesagt", {"lokal"}, 1, wohnort="Musterstadt"))
        gruppen = [k.gruppe for k in ab.auswahl(kands, ab.PLAETZE)]
        self.assertEqual(gruppen, ["gravierend", "politik", "politik", "politik", "technik", "lokal"])

    def test_gleiches_thema_im_selben_briefing(self):
        v = ab.vektor_von
        kands = [
            _k("Brantner als Co-Chefin bestaetigt", {"politik"}, 90,
               vektor=v(base64.b64decode(_zentroid(1, 0)))),
            _k("Gruene Jugend setzt Vermoegensteuer durch", {"politik"}, 80,
               vektor=v(base64.b64decode(_zentroid(1, 1)))),
            _k("Wahl in Frankreich entschieden", {"politik"}, 70,
               vektor=v(base64.b64decode(_zentroid(0, 1)))),
        ]
        titel = [k.titel for k in ab.auswahl(kands, 6)]
        self.assertEqual(titel, ["Brantner als Co-Chefin bestaetigt", "Wahl in Frankreich entschieden"])


class TestKandidaten(Basis):
    def test_zentroid_kommt_an(self):
        self.pool([_artikel(1, "Haushalt beschlossen", 10)], [_story(10, "Haushalt", _zentroid(0.6, 0.8))])
        s = self.db.get(EngineStory, 10)
        self.assertAlmostEqual(ab._aehnlich(ab.vektor_von(s.zentroid), ab.vektor_von(s.zentroid)), 1.0, places=5)

    def test_keine_wiederholung_auch_als_neue_story(self):
        """Hasan kam an drei Tagen als drei Stories."""
        self.pool([_artikel(1, "Gericht erlaubt Hinrichtung", 10, stunden=30),
                   _artikel(2, "Todesschuetzen meldeten sich freiwillig", 11),
                   _artikel(3, "Kampfjet stuerzt ueber Meerenge ab", 12),
                   _artikel(4, "Gestern gesendet, heute mit mehr Quellen", 13)],
                  [_story(10, "a", _zentroid(1, 0.2, 0)), _story(11, "b", _zentroid(1, 0.4, 0), quellen=6),
                   _story(12, "c", _zentroid(0.6, 0, 1), quellen=6), _story(13, "d", None, quellen=9)])
        vorgestern = datetime.now(BERLIN).date() - timedelta(days=2)
        self.db.add(UserBriefing(sub=SUB, briefing_date=vorgestern, content={"abschnitte": [
            {"art": "meldung", "story_ids": [10]}, {"art": "meldung", "story_ids": [13]}]}))
        self.db.commit()
        ids = {k.story.id for k in ab.kandidaten(self.db, SUB, datetime.now(BERLIN), {"politik"}, {})}
        self.assertNotIn(11, ids)   # 0,98 zum gesendeten Thema
        self.assertNotIn(13, ids)   # dieselbe Story, auch mit mehr Quellen nicht
        self.assertIn(12, ids)      # 0,50: anderes Thema
        # Ein anderes Konto hat nichts gehoert und bekommt alles.
        andere = {k.story.id for k in ab.kandidaten(self.db, "konto-b", datetime.now(BERLIN), {"politik"}, {})}
        self.assertTrue({11, 12, 13} <= andere)

    def test_uebergang_sperrt_was_die_engine_sprach(self):
        self.pool([_artikel(1, "Hinrichtung vollstreckt", 40)], [_story(40, "h")])
        gestern = datetime.now(BERLIN).date() - timedelta(days=1)
        self.db.add(UserBriefing(sub=SUB, briefing_date=gestern, content={"gesendet_story_ids": [40]}))
        self.db.commit()
        self.assertEqual(ab.kandidaten(self.db, SUB, datetime.now(BERLIN), {"politik"}, {}), [])

    def test_vorsatz_kreis_mit_artikel(self):
        k = _k("Chor laedt ein", {"lokal"}, 1, wohnort="Kreis Mettmann")
        k.gruppe = "lokal"
        self.assertEqual(ab._vorsatz(k, False, True), "Aus dem Kreis Mettmann. ")
        k.wohnort = "Musterstadt"
        self.assertEqual(ab._vorsatz(k, False, True), "Aus Musterstadt. ")

    def test_lokal_ohne_wettermeldung_und_ohne_bezahlschranke(self):
        self.pool([_artikel(1, "Kreis Mettmann: Neue Wetter-Warnung gilt", 20, themen=("lokal",)),
                   _artikel(2, "Wochenmarkt bekommt neue Haendler", 21, themen=("lokal",)),
                   _artikel(3, "Nur hinter der Schranke", 22)],
                  [_story(20, "w"), _story(21, "m"), _story(22, "s", hinter_schranke=True)])
        ids = {k.story.id for k in ab.kandidaten(self.db, SUB, datetime.now(BERLIN), {"politik", "lokal"}, {})}
        self.assertEqual(ids, {21})


def _wav(n=2400):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(array("h", [3000 if i % 2 else -3000 for i in range(n)]).tobytes())
    return out.getvalue()


class TestRegelAusDerEngine(unittest.TestCase):
    """Frische, Sperrfrist und Schwelle kommen aus GET /api/regeln der Engine."""

    def setUp(self):
        ab._regel_stand.update(zeit=0.0, werte=None)

    def tearDown(self):
        ab._regel_stand.update(zeit=0.0, werte=None)

    def _antwort(self, briefing, status=200):
        a = mock.Mock(status_code=status)
        a.json.return_value = {"konsumenten": {"briefing": briefing}}
        a.raise_for_status.side_effect = None if status == 200 else RuntimeError(status)
        c = mock.MagicMock()
        c.__enter__.return_value.get.return_value = a
        return mock.patch.object(ab.httpx, "Client", return_value=c)

    def test_werte_der_engine(self):
        with self._antwort({"frisch_tage": 2.0, "sperrfrist_tage": 5, "thema_aehnlich_ab": 0.8}):
            r = ab.briefing_regel()
        self.assertEqual((r["frisch_tage"], r["sperrfrist_tage"], r["thema_aehnlich_ab"]), (2.0, 5, 0.8))

    def test_unsinn_behaelt_rueckfall(self):
        with self._antwort({"frisch_tage": 0, "sperrfrist_tage": "drei", "thema_aehnlich_ab": True}):
            r = ab.briefing_regel()
        self.assertEqual(r, ab._RUECKFALL_REGEL)

    def test_engine_weg_rueckfall_und_kurz_gemerkt(self):
        with mock.patch.object(ab.httpx, "Client", side_effect=OSError("weg")) as c:
            self.assertEqual(ab.briefing_regel(), ab._RUECKFALL_REGEL)
            ab.briefing_regel()
        self.assertEqual(c.call_count, 1)

    def test_zwischenspeicher(self):
        with self._antwort({"frisch_tage": 1.5, "sperrfrist_tage": 3, "thema_aehnlich_ab": 0.76}) as c:
            ab.briefing_regel()
            ab.briefing_regel()
        self.assertEqual(c.call_count, 1)


class TestErzeugen(Basis):
    def test_reihenfolge_und_text(self):
        self.pool([_artikel(1, "Regierung einigt sich auf Rentenpaket", 30, grundwert=60)],
                  [_story(30, "Rente", _zentroid(1, 0))])
        day = {"day_type": "arbeit", "events": [
            {"title": "Weg zu Arbeit", "calendar": "Wege", "start": "2099-01-01T07:12:00", "all_day": False}]}
        start = datetime.now(BERLIN).replace(hour=6, minute=45)
        with mock.patch.object(ab.kalender_client, "fetch_day_context", return_value=day), \
                mock.patch.object(ab.wetterlage, "warnungen", return_value=[
                    {"titel": "Amtliche Warnung vor Frost", "stufe": 1, "bis": "10 Uhr"}]), \
                mock.patch.object(ab.wetterlage, "vorhersage", return_value={
                    "code": 61, "min": 1, "max": 6, "regen_prozent": 70, "wind_kmh": 20}), \
                mock.patch.object(ab.llm_client, "gateway_lebt", return_value=False), \
                mock.patch.object(ab, "_quelltext_der_engine", return_value=None), \
                mock.patch.object(abschnitt_ton, "synthetisiere", return_value=_wav()), \
                mock.patch.object(ab.settings, "audio_dir", "/tmp/news-api-test-audio"):
            erg = ab.erzeuge(self.db, SUB, start.date(), start)
        arten = [a["art"] for a in erg["abschnitte"]]
        self.assertEqual(arten[:4], ["begruessung", "warnung", "wetter", "tag"])
        self.assertEqual(arten[-1], "schluss")
        self.assertIn("meldung", arten)
        self.assertIn("Heute ist ein Arbeitstag.", erg["abschnitte"][0]["text"])
        self.assertIn("Regenschirm", erg["abschnitte"][2]["text"])
        meldung = next(a for a in erg["abschnitte"] if a["art"] == "meldung")
        self.assertEqual(meldung["herkunft"], "vorlage_modell_stumm")
        self.assertEqual(meldung["story_ids"], [30])
        self.assertTrue(all(a["dauer_s"] for a in erg["abschnitte"]))
        self.assertEqual(ab.herkunft_gesamt(erg["statistik"]), "deterministisch_llm_stumm")
        self.assertNotIn("Ausblick", ab.sprechtext(erg["abschnitte"]))


class TestPushUndGehoert(Basis):
    def _briefing(self, start, abschnitte, **extra):
        ub = UserBriefing(sub=SUB, briefing_date=start.date(),
                          content={"satellit": {"start": start.isoformat()}, "abschnitte": abschnitte, **extra})
        self.db.add(ub)
        self.db.commit()
        return ub

    def test_rueckfall_nur_ohne_gehoert_und_nach_frist(self):
        start = datetime(2026, 12, 7, 7, 0, tzinfo=BERLIN)
        inhalt = {"satellit": {"start": start.isoformat()}, "abschnitte": [{"nr": 1}]}
        self.assertFalse(bs.rueckfall_push_faellig(inhalt, start + timedelta(minutes=10)))
        self.assertTrue(bs.rueckfall_push_faellig(inhalt, start + timedelta(minutes=31)))
        gehoert = {**inhalt, "abschnitte": [{"nr": 1, "gehoert_am": "x"}]}
        self.assertFalse(bs.rueckfall_push_faellig(gehoert, start + timedelta(minutes=31)))
        self.assertFalse(bs.rueckfall_push_faellig({**inhalt, "push": {"am": "x"}},
                                                   start + timedelta(minutes=31)))

    def test_push_hoechstens_einmal(self):
        start = datetime.now(BERLIN)
        self._briefing(start, [{"nr": 1}])
        with mock.patch.object(bs, "_fire_webhook") as feuer:
            self.assertTrue(bs.push_senden(self.db, SUB, start.date(), "abwesend"))
            self.assertFalse(bs.push_senden(self.db, SUB, start.date(), "rueckfall"))
        self.assertEqual(feuer.call_count, 1)

    def test_gehoert_setzt_gelesen(self):
        self.pool([_artikel(1, "Haushalt beschlossen", 10)], [_story(10, "Haushalt")])
        item_id = self.db.query(ab.FeedItem).one().id
        start = datetime.now(BERLIN)
        self._briefing(start, [{"nr": 1, "art": "begruessung"},
                               {"nr": 2, "art": "meldung", "item_ids": [item_id]}])
        self.assertTrue(bs.gehoert(self.db, SUB, start.date(), 2))
        self.assertFalse(bs.gehoert(self.db, SUB, start.date(), 9))
        self.assertTrue(self.db.get(UserItemState, (SUB, item_id)).read)
        ub = self.db.query(UserBriefing).one()
        self.assertTrue(ub.content["abschnitte"][1]["gehoert_am"])
        self.assertFalse(bs.rueckfall_push_faellig(ub.content, start + timedelta(hours=2)))


class TestAppWege(Basis):
    """Ton je Abschnitt und „gehoert“ aus der App, je angemeldetem Konto."""

    _briefing = TestPushUndGehoert._briefing

    def test_gehoert_aus_der_app_wie_am_lautsprecher(self):
        from fastapi import HTTPException
        from app import routes_briefing as rb
        from app.auth import Me
        start = datetime.now(BERLIN)
        self._briefing(start, [{"nr": 1, "art": "begruessung"}])
        self.assertEqual(rb.post_abschnitt_gehoert(rb.AbschnittGehoert(datum=start.date(), nr=1),
                                                    me=Me(sub=SUB), db=self.db), {"ok": True})
        with self.assertRaises(HTTPException):
            rb.post_abschnitt_gehoert(rb.AbschnittGehoert(datum=start.date(), nr=1),
                                      me=Me(sub="anderes-konto"), db=self.db)

    def test_ton_nur_aus_dem_eigenen_ordner(self):
        import tempfile
        from fastapi import HTTPException
        from app import routes_briefing as rb
        from app.auth import Me
        tag = date(2031, 1, 2)
        with tempfile.TemporaryDirectory() as ordner, \
                mock.patch.object(ab.settings, "audio_dir", ordner):
            pfad = ab.audio_pfad(SUB, tag, 1)
            pfad.parent.mkdir(parents=True)
            pfad.write_bytes(b"RIFF")
            self.assertEqual(str(rb.get_abschnitt_ton(tag, 1, me=Me(sub=SUB)).path), str(pfad))
            for sub, nr in ((SUB, 2), ("anderes-konto", 1), (SUB, -1)):
                with self.assertRaises(HTTPException):
                    rb.get_abschnitt_ton(tag, nr, me=Me(sub=sub))


class TestNurVomWirt(unittest.TestCase):
    def test_wirt_ja_reverse_proxy_und_lan_nein(self):
        self.assertTrue(rs.vom_wirt("127.0.0.1"))
        self.assertTrue(rs.vom_wirt("10.210.2.1"))       # Wirt ueber den veroeffentlichten Port
        self.assertFalse(rs.vom_wirt("10.210.2.154"))    # Container, z.B. der Reverse Proxy
        self.assertFalse(rs.vom_wirt("192.0.2.10"))
        self.assertFalse(rs.vom_wirt(""))


class TestSprechtext(unittest.TestCase):
    def test_datum_gesprochen(self):
        self.assertEqual(st.fuers_ohr("am 05.12.2026 hingerichtet"), "am 5. Dezember 2026 hingerichtet")
        self.assertEqual(st.fuers_ohr("Linux 6.12. ist da"), "Linux 6,12. ist da")

    def test_rubrikmarke_weg(self):
        self.assertEqual(st.als_satz("Deep Read: AfD vor Regierungsübernahme"), "AfD vor Regierungsübernahme.")

    def test_frage_mit_doppelpunkt(self):
        self.assertEqual(st.als_satz("Unionsstimmen für AfD-Mann?: CDU droht"),
                         "Unionsstimmen für AfD-Mann? CDU droht.")


if __name__ == "__main__":
    unittest.main()


class TestLaenge(unittest.TestCase):
    """Die Planung muss mit dem gemessenen Sprechtempo in die Minuten passen."""

    def test_voller_tag_bleibt_in_zwei_minuten(self):
        # 70 feste Worte (Begruessung, Wetter, drei Termine, Schluss)
        budget, anzahl = ab.meldungsbudget(2, 70)
        self.assertLessEqual((budget + 70) / 2.0, 120.0)
        self.assertEqual(anzahl, 5)

    def test_ohne_termine_alle_plaetze(self):
        _budget, anzahl = ab.meldungsbudget(2, 30)
        self.assertEqual(anzahl, ab.PLAETZE)

    def test_gegenprobe_mindestens_drei_meldungen(self):
        budget, anzahl = ab.meldungsbudget(1, 200)
        self.assertEqual((budget, anzahl), (0.0, 3))
