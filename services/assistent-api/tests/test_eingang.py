"""Sprach-Eingang und Schreibweg, ohne Netz: ``rufen`` ist ein Protokoll-Double."""
import asyncio
from datetime import date

import pytest

from app import aktionen, eingang

HEUTE = date(2026, 12, 21)  # ein Montag


def e(text):
    return eingang.einordnen(text, HEUTE)


@pytest.mark.parametrize("text,eintraege", [
    ("Milch und Eier auf die Liste", ["Milch", "Eier"]),
    ("Milch, Eier und Butter auf die Einkaufsliste setzen.", ["Milch", "Eier", "Butter"]),
    ("Setz bitte 2 l Milch auf die Liste", ["Bitte 2 l Milch"]),
    ("Einkaufsliste: Brot", ["Brot"]),
    ("wir brauchen noch Kaffee", ["Kaffee"]),
    ("Butter ist alle", ["Butter"]),
    ("Käse kaufen", ["Käse"]),
    ("ich muss Klopapier besorgen", ["Klopapier"]),
    ("Okay, Milch auf die Liste", ["Milch"]),
])
def test_einkauf(text, eintraege):
    r = e(text)
    assert r.art == "einkauf"
    # "bitte" nach dem Verb bleibt am Eintrag nur, wenn es nicht vorne steht.
    assert [x.removeprefix("Bitte ") for x in r.eintraege] == [x.removeprefix("Bitte ") for x in eintraege]


@pytest.mark.parametrize("text,titel,tag,faellig", [
    ("Aufgabe: Steuererklärung abgeben", "Steuererklärung abgeben", None, None),
    ("todo Fahrrad reparieren", "Fahrrad reparieren", None, None),
    ("ich muss morgen zur Post", "Zur Post", date(2026, 12, 22), None),
    ("erinnere mich morgen an den Müll", "Den Müll", date(2026, 12, 22), None),
    ("Erinnere mich daran, dass ich Mama anrufe", "Mama anrufe", None, None),
    ("nicht vergessen: Blumen gießen", "Blumen gießen", None, None),
    ("Aufgabe Antrag abgeben bis übermorgen", "Antrag abgeben", None, date(2026, 12, 23)),
])
def test_aufgabe(text, titel, tag, faellig):
    r = e(text)
    assert r.art == "aufgabe"
    assert r.eintraege == [titel]
    assert r.tag == tag and r.faellig == faellig


def test_ausdruecklicher_vorsatz_gewinnt():
    r = e("Aufgabe: Milch auf die Liste setzen")
    assert r.art == "aufgabe" and r.eintraege == ["Milch auf die Liste setzen"]


@pytest.mark.parametrize("text", ["Notiz: Der Zähler steht bei 4711", "notiere Zähler 4711", "merk dir Zähler 4711"])
def test_notiz(text):
    r = e(text)
    assert r.art == "notiz" and "4711" in r.eintraege[0]


@pytest.mark.parametrize("text,erstes", [
    ("Milch", "einkauf"),
    ("Der Handwerker kommt nächste Woche wegen der Heizung", "notiz"),
])
def test_undeutlich_wird_nachgefragt(text, erstes):
    r = e(text)
    assert r.art is None
    assert r.vorschlag[0] == erstes and sorted(r.vorschlag) == ["aufgabe", "einkauf", "notiz"]


def test_leer_und_nur_vorsatz():
    assert e("").art is None and e("").eintraege == []
    assert e("auf die Liste").art is None  # nichts übrig: nachfragen, nicht raten


def test_tageswort_allein_bleibt_titel():
    r = e("Aufgabe: morgen")
    assert r.eintraege == ["Morgen"] and r.tag is None


# ── Schreibweg ───────────────────────────────────────────────────────────

class Protokoll:
    def __init__(self, antworten=None):
        self.aufrufe = []
        self.antworten = antworten or {}

    async def __call__(self, ziel, methode, pfad, rumpf):
        self.aufrufe.append((ziel, methode, pfad, rumpf))
        return self.antworten.get((ziel, methode), {"id": "neu-1"})


def lauf(coro):
    return asyncio.run(coro)


def test_einkauf_stabile_kennungen_je_schluessel():
    p1, p2 = Protokoll({("einkaufsliste", "POST"): {"abgelehnt": []}}), Protokoll({("einkaufsliste", "POST"): {}})
    a = aktionen.Aktion(aktion="einkauf", eintraege=["Milch", "Eier"], schluessel="abcdefgh12")
    r1, r2 = lauf(aktionen.ausfuehren(a, p1)), lauf(aktionen.ausfuehren(a, p2))
    assert r1["ids"] == r2["ids"] and len(set(r1["ids"])) == 2
    ops = p1.aufrufe[0][3]["ops"]
    assert [o["art"] for o in ops] == ["anlegen", "anlegen"]
    assert ops[0]["op"] == p2.aufrufe[0][3]["ops"][0]["op"]  # Wiederholung = dieselbe Op
    assert all(len(o["op"]) <= 64 and len(o["id"]) <= 36 for o in ops)
    assert r1["satz"] == "Milch und Eier stehen auf der Einkaufsliste."
    assert r1["rueckgaengig"] == {"aktion": "einkauf", "ids": r1["ids"]}


def test_einkauf_teilweise_abgelehnt():
    a = aktionen.Aktion(aktion="einkauf", eintraege=["Milch", "Eier"], schluessel="abcdefgh12")
    erste_op = "as-" + aktionen._abgeleitet("abcdefgh12", 0, 40)
    p = Protokoll({("einkaufsliste", "POST"): {"abgelehnt": [{"op": erste_op, "grund": "x"}]}})
    r = lauf(aktionen.ausfuehren(a, p))
    assert len(r["ids"]) == 1 and r["satz"].startswith("Eier steht") and "1 abgelehnt" in r["satz"]


def test_einkauf_ganz_abgelehnt_ist_fehler():
    a = aktionen.Aktion(aktion="einkauf", eintraege=["Milch"], schluessel="abcdefgh12")
    op = "as-" + aktionen._abgeleitet("abcdefgh12", 0, 40)
    p = Protokoll({("einkaufsliste", "POST"): {"abgelehnt": [{"op": op, "grund": "leer"}]}})
    with pytest.raises(aktionen.AbrufFehler):
        lauf(aktionen.ausfuehren(a, p))


def test_aufgabe_mit_schluessel_tag_und_projekt():
    p = Protokoll({("aufgaben", "POST"): {"id": "u-1"}})
    a = aktionen.Aktion(aktion="aufgabe", eintraege=["Zur Post"], tag=date(2026, 12, 22),
                        projekt="haushalt", schluessel="abcdefgh12")
    r = lauf(aktionen.ausfuehren(a, p))
    assert p.aufrufe == [("aufgaben", "POST", "/api/aufgaben", {
        "titel": "Zur Post", "anlege_schluessel": "abcdefgh12", "projekt": "haushalt", "tag": "2026-12-22"})]
    assert r["ids"] == ["u-1"]


def test_notiz_titel_und_herkunft():
    p = Protokoll({("notizen", "POST"): {"id": 7}})
    lang = "Der Zähler steht bei 4711. Ablesen war am Montag."
    a = aktionen.Aktion(aktion="notiz", eintraege=[lang], schluessel="abcdefgh12")
    r = lauf(aktionen.ausfuehren(a, p))
    rumpf = p.aufrufe[0][3]
    assert rumpf["titel"] == "Der Zähler steht bei 4711" and rumpf["inhalt"] == lang
    assert rumpf["herkunft"] == "sprache" and rumpf["anlege_schluessel"] == "abcdefgh12"
    assert r["ids"] == ["7"]


def test_logbuch_und_rueckgaengig():
    p = Protokoll({("projectdeck", "POST"): {"id": "l42"}})
    a = aktionen.Aktion(aktion="logbuch", eintraege=["Beete umgegraben"], projekt_id=5, schluessel="abcdefgh12")
    r = lauf(aktionen.ausfuehren(a, p))
    assert p.aufrufe[0][2] == "/api/projects/5/logbuch"
    assert r["rueckgaengig"] == {"aktion": "logbuch", "ids": ["42"], "projekt_id": 5}
    lauf(aktionen.zuruecknehmen(aktionen.Rueckgaengig(**r["rueckgaengig"]), p))
    assert p.aufrufe[-1] == ("projectdeck", "DELETE", "/api/projects/5/logbuch/42", None)


def test_rueckgaengig_einkauf_loescht_per_op():
    p = Protokoll()
    lauf(aktionen.zuruecknehmen(aktionen.Rueckgaengig(aktion="einkauf", ids=["a-1", "b-2"]), p))
    ops = p.aufrufe[0][3]["ops"]
    assert [o["art"] for o in ops] == ["loeschen", "loeschen"] and [o["id"] for o in ops] == ["a-1", "b-2"]


def test_rueckgaengig_lehnt_pfadtricks_ab():
    with pytest.raises(ValueError):
        lauf(aktionen.zuruecknehmen(aktionen.Rueckgaengig(aktion="notiz", ids=["../konto"]), Protokoll()))


@pytest.mark.parametrize("kw", [
    {"aktion": "aufgabe", "eintraege": ["a", "b"]},
    {"aktion": "logbuch", "eintraege": ["x"]},
    {"aktion": "einkauf", "eintraege": ["  "]},
    {"aktion": "notiz", "eintraege": ["x"], "schluessel": "kurz"},
])
def test_aktion_pruefung(kw):
    with pytest.raises(ValueError):
        aktionen.Aktion(**{"schluessel": "abcdefgh12", **kw})
