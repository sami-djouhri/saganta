"""Feste Regeln vor und nach dem Modell (KI-Chat, seit 2026-12-22).

Warum: die Eval-Grundlinie vom 13.12. (interne Notiz)
stand bei 54,7 % richtig. Aufgaben anlegen und abhaken traf das Modell nie,
Urlaub ueber einen Zeitraum selten, Serien „ab jetzt" oft mit falschem
Umfang, und 31 Faelle liefen in die Zeitgrenze, darunter Saetze wie
„Donnerstag 10 Uhr Arzttermin". Genau das sind Saetze, die feste Regeln
sicher lesen.

Zwei Stufen, beide ohne Netz und ohne Modell:

1. ``regel_aktionen``: die Nachricht wird an „und" bzw. „;" in Teile
   geschnitten. Erkennen die Regeln JEDEN Teil, ist das die Antwort, und das
   Modell wird nicht gefragt (Millisekunden statt 20 bis 60 s). Bleibt ein Teil
   offen, gilt nichts davon, und das Modell bekommt die ganze Nachricht: ein
   halb erkannter Satz ist schlechter als einer, den das Modell ganz sieht.
2. ``nachschaerfen``: korrigiert die Aktionen des Modells dort, wo eine Regel
   es sicher besser weiss (Umfang bei Serien, „statt" als Verschieben).

Beide liefern Aktionen im Format des Modells (art, ausschnitt, titel,
ziel_id, umfang, typ). Tag, Uhrzeit und Dauer rechnet weiter
``karte_bauen`` aus dem Ausschnitt, und geschrieben wird erst nach einem Tipp.
Eine falsch erkannte Regel kostet also einen Tipp auf „verwerfen", nie einen
Eintrag.

``eintraege`` ist die Zuordnung Kurzkennung -> Eintrag aus
``kontext_bauen`` (Felder ``art`` termin/sitzung/aufgabe, ``title`` bzw.
``habit_name``, ``recurrence_rule`` oder ``serie``). Das Messskript baut
dieselbe Form aus seinem erfundenen Kontext, damit Eval und Dienst denselben
Weg gehen.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

# ── Text ─────────────────────────────────────────────────────────────────

_UMLAUTE = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def _norm(text: str) -> str:
    return (text or "").lower().translate(_UMLAUTE)


def _woerter(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", _norm(text))


#: Woerter, die nie einen Eintrag bezeichnen (sonst traefe „ist" jede Aufgabe).
_FUELL = set("""
der die das den dem des ein eine einen einem einer und oder mit fuer von vom bis
am an auf aus im in zu zum zur ist sind war hab habe hat ich mir mich mein meine
du dir nicht noch schon heute morgen uebermorgen abend uhr nur auch bitte mal
jetzt diese dieser dieses diesen woche ab immer mehr kein keine erst statt
erledigt fertig abhaken hak haken ab gekauft gemacht repariert bezahlt
ueberwiesen geschafft liste aufgabe aufgaben termin termine
montag dienstag mittwoch donnerstag freitag samstag sonntag
""".split())


def _aehnlich(a: str, b: str) -> bool:
    """Gleiches Wort trotz Tippfehler oder Kuerzung.

    „steuer" passt auf „steuererklaerung" (Vorsilbe, mind. 5 Zeichen),
    „stuererklaerung" auf „steuererklaerung" (Aehnlichkeit ab 0,85).
    """
    if a == b:
        return True
    if min(len(a), len(b)) >= 5 and (a.startswith(b) or b.startswith(a)):
        return True
    return min(len(a), len(b)) >= 4 and SequenceMatcher(None, a, b).ratio() >= 0.85


def _name(eintrag: dict) -> str:
    return str(eintrag.get("title") or eintrag.get("habit_name") or "")


def eintrag_finden(teil: str, eintraege: dict[str, dict], art: str) -> str | None:
    """Kurzkennung des Eintrags dieser Art, dessen Name im Teil vorkommt.

    Nur bei eindeutigem Treffer: passen zwei gleich gut, entscheidet das Modell.
    Bei Serien steht jeder Termin einmal in der Liste; gleiche Namen zaehlen
    deshalb als ein Treffer (der frueheste, die Liste ist nach Zeit sortiert).
    """
    woerter = [w for w in _woerter(teil) if w not in _FUELL and len(w) >= 3]
    if not woerter:
        return None
    beste: dict[str, tuple[int, str]] = {}
    for kurz, e in eintraege.items():
        if e.get("art") != art:
            continue
        namenswoerter = [w for w in _woerter(_name(e)) if w not in _FUELL and len(w) >= 3]
        treffer = sum(1 for n in namenswoerter if any(_aehnlich(w, n) for w in woerter))
        if treffer:
            schluessel = _norm(_name(e))
            if schluessel not in beste or beste[schluessel][0] < treffer:
                beste.setdefault(schluessel, (treffer, kurz))
    if not beste:
        return None
    rang = sorted(beste.values(), key=lambda x: -x[0])
    if len(rang) > 1 and rang[0][0] == rang[1][0]:
        return None
    return rang[0][1]


def _ist_serie(eintrag: dict) -> bool:
    return bool(eintrag.get("recurrence_rule") or eintrag.get("serie") or "::" in str(eintrag.get("id") or ""))


# ── Merkmale ─────────────────────────────────────────────────────────────

_TAG = (r"\b(heute|morgen|uebermorgen|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag"
        r"|montags|dienstags|mittwochs|donnerstags|freitags|samstags|sonntags)\b"
        r"|\d{1,2}\.\d{1,2}\.")
_UHRZEIT = r"\b\d{1,2}([:.]\d{2})?\s*uhr\b|\bum\s+\d{1,2}\b|\b\d{1,2}:\d{2}\b|\bhalb\s+\d{1,2}\b"
_ERLEDIGT = (r"\berledigt\b|\bhak\w*\b.*\bab\b|\babhaken\b|\bhaken an\b|\bist (gekauft|fertig|gemacht|bezahlt|ueberwiesen)\b"
             r"|\bhab\w* .*\b(repariert|gemacht|erledigt|gekauft|bezahlt|ueberwiesen|geschafft)\b|\bfertig\b")
_AUFGABE = (r"\baufgabe\b|\bto ?do\b|\bauf die liste\b|\bmerk dir\b|\berinner\w* mich\b|\bich muss noch\b"
            r"|\bich sollte\b|\bnicht vergessen\b")
_ABSAGE = (r"\bfaellt\b.*\baus\b|\bfindet nicht statt\b|\bentfaellt\b|\bsag\w*\b.*\bab\b|\babsagen\b|\bloesch\w*\b|\bstreich\w*\b"
           r"|\bgibt es nicht mehr\b|\bkein\w*\b.*\bmehr\b|\bnicht mehr\b|\b(diesen|dieses|diese)\b.*\bnicht\b$")
_AENDERN = (r"\bschieb\w*\b|\bverschieb\w*\b|\bausnahmsweise\b|\bstatt\b|\bab jetzt\b|\bab sofort\b|\bimmer\b"
            r"|\bkuenftig\b|\bab (dieser|naechste\w*|kommende\w*) (woche|monat)\b|\berst um\b|\bauf\b"
            r"|\blieber\b|\bspaeter\b|\bfrueher\b")
_ABWESEND = r"\b(urlaub|betriebsurlaub|krank\w*|krnak|frei|weg)\b"
_ZEITRAUM = r"\bvom?\b.*\bbis\b|\b(naechste|kommende|diese)\w* woche\b"
#: Was nach einer Frage oder einer Plauderei klingt, faellt nie unter eine Regel.
_FRAGE = r"\?|\b(wann|wie|was|wo|warum|welche\w*|gibt es)\b(?!.*\bnicht mehr\b)"


#: Eine genannte Dauer („2 Stunden", „90 min", „eine halbe Stunde").
_DAUER = (r"\b\d+([.,]\d+)?\s*(min\w*|std|stunden?|h)\b"
          r"|\b(eine|einer|halbe|anderthalb|zwei|drei|vier)\s+(halbe\s+)?stunden?\b")
#: Wer nach Zeit fragt, legt nichts an („habe ich Samstag 2 Stunden Zeit").
_ZEITFRAGE = r"\bhab\w* ich\b|\bzeit\b|\bfrei\b|\bluft\b"
#: „plane mir den Freitag": ein Tag soll verplant werden, kein einzelner Termin.
_PLANEN = r"\b(plan|plane|planen|planst|tagesplan|organisier\w*|strukturier\w*)\b"
#: Eine Frage zaehlt nur dann als Planwunsch, wenn sie eine Aufforderung traegt.
_PLAN_AUFFORDERUNG = (r"\b(plan|plane|organisier\w*|strukturier\w*)\s+(ihn|sie|es|das|den|mir|bitte|mal)\b"
                      r"|\bkannst du\b.*\b(planen|organisieren)\b")
#: Woerter, die in einem Planwunsch neben dem Tag stehen duerfen. Bleibt etwas
#: anderes uebrig („plane morgen 2 Stunden Steuer ein"), ist ein Termin gemeint.
_PLAN_FUELL = set("""
plan plane planen planst tagesplan organisier organisiere organisieren strukturier
strukturiere strukturieren mach mache machst erstell erstelle erstellen tag tages
durch komplett ganz ganzen ihn sie es soll sollte aufteilen einteilen kannst
koenntest wie was besten sinnvoll gut voll naechsten kommenden meinen
""".split())


def _ist_planwunsch(teil: str) -> bool:
    t = _norm(teil)
    if not re.search(_PLANEN, t):
        return False
    if re.search(_FRAGE, t) and not re.search(_PLAN_AUFFORDERUNG, t):
        return False
    ohne_datum = re.sub(r"\d{1,2}\.\d{1,2}\.(\d{2,4})?", " ", t)
    rest = [w for w in re.findall(r"[a-z0-9]+", ohne_datum) if w not in _FUELL and w not in _PLAN_FUELL]
    return not rest


def _hat(muster: str, text: str) -> bool:
    return bool(re.search(muster, _norm(text)))


def _umfang(teil: str) -> str:
    """Umfang bei Serien nach festen Woertern, Reihenfolge ist Vorrang."""
    t = _norm(teil)
    if re.search(r"\bgibt es nicht mehr\b|\bloesch\w* alle\b|\balle termine\b|\bganze serie\b|\bhoer\w* .*\bauf\b|\bkomplett\b", t):
        return "alle"
    if re.search(r"\bnur\b|\bausnahmsweise\b|\beinmalig\b|\bstatt\b|\bdiese woche\b|\b(diesen|dieses|diese)\b", t):
        return "dieser"
    if re.search(r"\bab jetzt\b|\bab sofort\b|\bkuenftig\b|\bin zukunft\b|\bimmer\b|\bnicht mehr\b"
                 r"|\bkein\w*\b.*\bmehr\b|\bab (dieser|naechste\w*|kommende\w*)\b", t):
        return "ab_hier"
    return "dieser"


def _aufgabentitel(teil: str) -> str:
    """„erinner mich, bis Freitag die Miete zu ueberweisen" -> „Miete ueberweisen"."""
    t = teil.strip()
    t = re.sub(r"(?i)^\s*(neue\s+aufgabe|aufgabe|to ?do|pack auf die liste|merk dir(\s+als\s+aufgabe)?"
               r"|erinner\w*\s+mich|ich muss noch|ich sollte)\b\s*[:,]?\s*", "", t)
    t = re.sub(r"(?i)\b(als aufgabe|auf die liste)\b", "", t)
    t = re.sub(r"(?i)\b(bis|für|fuer|am|ab)?\s*(heute|morgen|übermorgen|uebermorgen|montag|dienstag|mittwoch"
               r"|donnerstag|freitag|samstag|sonntag)\b\s*:?", "", t)
    t = re.sub(r"(?i)\b(bis|am|ab)?\s*\d{1,2}\.\d{1,2}\.(\d{2,4})?\s*:?", "", t)
    t = re.sub(r"(?i)^\s*(den|die|das|dem|der)\s+", "", t.strip(" ,:"))
    t = re.sub(r"(?i)\bzu\s+(\w+)\s*$", r"\1", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" ,:.")
    return t[:1].upper() + t[1:] if t else ""


def _aktion(art: str, ausschnitt: str, titel: str | None = None, ziel_id: str | None = None,
            umfang: str | None = None, typ: str | None = None) -> dict:
    return {"art": art, "ausschnitt": ausschnitt.strip(), "titel": titel, "ziel_id": ziel_id,
            "umfang": umfang, "typ": typ, "quelle": "regel"}


# ── Stufe 1: ein Teil, eine Aktion ───────────────────────────────────────

def teil_lesen(teil: str, eintraege: dict[str, dict]) -> dict | None:
    """Eine Aktion fuer einen Teil, oder None, wenn keine Regel sicher passt."""
    t = teil.strip(" ,.;!")
    if t and _ist_planwunsch(t):
        return _aktion("tag_planen", t)
    if not t or _hat(_FRAGE, t):
        return None

    # „hak die Aufgabe X ab" ist Abhaken, nicht Anlegen; nur „neue Aufgabe"
    # und „als Aufgabe" kippen es zum Anlegen.
    if _hat(_ERLEDIGT, t) and not _hat(r"\bneue\b|\bals aufgabe\b|\bto ?do\b", t):
        kurz = eintrag_finden(t, eintraege, "aufgabe")
        return _aktion("aufgabe_erledigt", t, ziel_id=kurz) if kurz else None

    if _hat(_AUFGABE, t):
        titel = _aufgabentitel(t)
        return _aktion("aufgabe_anlegen", t, titel=titel or None) if titel else None

    if _hat(_ABWESEND, t) and not _hat(_ABSAGE + r"|\bschieb", t):
        typ = "krank" if _hat(r"\bkrank\w*|\bkrnak\b", t) else ("frei" if _hat(r"\bfrei\b", t) else "urlaub")
        # „ist Sonntag 3 Stunden frei" fragt nach Zeit und stellt keinen Tagestyp
        # (Verb vorn oder eine Dauer). „ich hab Freitag frei" bleibt eine Angabe.
        if typ == "frei" and (_hat(_DAUER, t) or _hat(r"^(ist|sind|hab|habe|haben|hat|bin)\b", t)):
            return None
        if _hat(_ZEITRAUM, t):
            return _aktion("urlaub_bereich", t, typ=typ)
        if _hat(_TAG, t) and typ in ("krank", "frei", "urlaub") and not _hat(r"\bweg\b", t):
            return _aktion("tagestyp_setzen", t, typ=typ)
        return None

    termin = eintrag_finden(t, eintraege, "termin")
    if termin:
        serie = _ist_serie(eintraege[termin])
        if _hat(_ABSAGE, t) and not _hat(_UHRZEIT, t):
            return _aktion("termin_loeschen", t, ziel_id=termin, umfang=_umfang(t) if serie else None)
        if _hat(_AENDERN, t) and (_hat(_UHRZEIT, t) or _hat(_TAG, t)):
            return _aktion("termin_aendern", t, ziel_id=termin, umfang=_umfang(t) if serie else None)
        return None

    sitzung = eintrag_finden(t, eintraege, "sitzung")
    if sitzung:
        # Eine bekannte Gewohnheit ist nie ein neuer Termin.
        if (_hat(r"\bschieb\w*\b|\bverschieb\w*\b|\bauf\b|\blieber\b|\bspaeter\b|\bfrueher\b", t)
                and (_hat(_TAG, t) or _hat(_UHRZEIT, t))):
            return _aktion("sitzung_verschieben", t, ziel_id=sitzung)
        return None

    # Neuer Termin: Tag und Uhrzeit genannt, nichts deutet auf Aendern oder
    # Absagen, und kein bekannter Eintrag ist gemeint (oben ausgeschlossen).
    if _hat(_UHRZEIT, t) and _hat(_TAG, t) and not _hat(_ABSAGE + "|" + _AENDERN, t):
        return _aktion("termin_anlegen", t)
    if (_hat(_DAUER, t) and _hat(_TAG, t)
            and not _hat(_ABSAGE + "|" + _AENDERN + "|" + _ZEITFRAGE, t)):
        return _aktion("termin_anlegen", t)
    return None


def _teile(nachricht: str, komma: bool) -> list[str]:
    muster = r"\s*[;,]\s*(?:und\s+)?|\s+und\s+(?:dann\s+)?" if komma else r"\s*;\s*|,?\s+und\s+(?:dann\s+)?"
    return [t for t in re.split(muster, nachricht.strip()) if t.strip()]


def regel_aktionen(nachricht: str, eintraege: dict[str, dict]) -> list[dict] | None:
    """Aktionen fuer die ganze Nachricht, oder None, wenn ein Teil offen bleibt.

    Erst mit Komma als Trenner („ich bin morgen krank, sag die Besprechung
    ab"), dann ohne („Geschenk fuer Oma ist gekauft, hak das ab" ist EIN Wunsch).
    """
    for komma in (True, False):
        aktionen = []
        for teil in _teile(nachricht, komma):
            aktion = teil_lesen(teil, eintraege)
            if aktion is None:
                break
            aktionen.append(aktion)
        else:
            if aktionen:
                return aktionen
    return None


def regel_antwort(aktionen: list[dict]) -> str:
    return "Ein Vorschlag." if len(aktionen) == 1 else f"{len(aktionen)} Vorschläge."


def kennung_pruefen(aktion: dict, eintraege: dict[str, dict]) -> str | None:
    """Grund, warum die Aktion verworfen wird, oder None.

    Eine Kennung, die nicht im Kontext stand, oder eine der falschen Art (eine
    Aufgabe „absagen") trifft sonst etwas Falsches. Dienst und Messskript
    fragen beide hier, damit die Messung zeigt, was der Nutzer sieht.
    """
    kurz = str(aktion.get("ziel_id") or "")
    art = aktion.get("art")
    noetig = {"termin_aendern": "termin", "termin_loeschen": "termin",
              "aufgabe_erledigt": "aufgabe", "sitzung_verschieben": "sitzung"}.get(art)
    if not kurz:
        return f"{art} ohne Eintrag aus der Liste" if noetig else None
    ziel = eintraege.get(kurz)
    if ziel is None:
        return f"unbekannte Kennung {kurz}"
    if noetig and ziel.get("art") != noetig:
        return f"{art} passt nicht zu {kurz}"
    return None


# ── Stufe 2: Modell-Aktionen nachschaerfen ───────────────────────────────

#: Ein Satz, der als Frage gebaut ist: Fragezeichen am Ende oder Fragewort vorn.
#: Strenger als ``_FRAGE`` (das auch „Training wie immer" trifft), weil hier
#: Aktionen wegfallen und nicht nur eine Regel schweigt.
_FRAGESATZ = r"\?\s*$|^(wann|wie|was|wo|wer|warum|wieso|weshalb|welche\w*)\b"
#: Was eine Frage zum Auftrag macht („kannst du mir morgen Sport eintragen?").
_AUFTRAG = (r"\b(kannst|koenntest|wuerdest|magst)\s+du\b|\bbitte\b"
            r"|\b(trag\w*|eintragen|leg\w*|anlegen|plan\w*|verschieb\w*|schieb\w*|verleg\w*|sag\w*"
            r"|absagen|loesch\w*|streich\w*|hak\w*|abhaken|setz\w*|erinner\w*|merk\w*|notier\w*"
            r"|buch\w*|aender\w*|entfern\w*)\b")
#: Aktionen, die nichts aendern.
_AUSKUNFT = ("frage", "freie_zeit")
#: Woerter, die keinen Eintrag benennen: Verben des Aenderns, Zeit, Fuerwoerter.
#: Bleibt danach kein Wort, nennt der Satz nichts, und das Modell entscheidet.
_NENNT_NICHTS = set("""
schieb schiebe verschieb verschiebe verschieben verleg verlege verlegen leg lege legen
sag sage absagen loesch loesche loeschen streich streiche streichen entfern entferne
entfernen weg faellt findet statt entfaellt abgesagt worden kann kannst kannste soll
lieber spaeter frueher beginnt faengt erst also eine einer stunde stunden minuten halbe
viertel halb ihn sie es ihm ihr meinen meinem naechste naechsten naechstem kommende
kommenden woche monat vormittag nachmittag mittag abends morgens frueh tag ganze alle
serie komplett ausnahmsweise einmal kuenftig sofort zukunft gibt flach aendern aender
""".split())


def _ist_reine_frage(nachricht: str) -> bool:
    """Frageform ohne jedes Zeichen einer Aenderung.

    Auch Absage, Abhaken und Aufgabe zaehlen als Auftrag: „den Chor gibt es
    nicht mehr, oder was meinst du?" endet mit Fragezeichen und ist eine Absage.
    """
    t = _norm(nachricht).strip()
    if not re.search(_FRAGESATZ, t):
        return False
    return not any(re.search(m, t) for m in (_AUFTRAG, _ABSAGE, _ERLEDIGT, _AUFGABE,
                                             r"\blieber\b|\bspaeter\b|\bfrueher\b"))


def _nennt_anderes(aktion: dict, nachricht: str, ziel: dict) -> bool:
    """Benennt der Satz einen Eintrag, und passt KEINES seiner Woerter zum Ziel?

    Nein heisst: der Satz nennt nichts („verschieb ihn auf 15 Uhr") oder er
    nennt das Ziel. Gelesen werden Nachricht und Ausschnitt, damit eine
    Rueckbeziehung („lieber 15 Uhr" mit Ausschnitt „morgen 15 Uhr Zahnarzt")
    ihren Namen behaelt.
    """
    woerter = [w for w in _woerter(f"{nachricht} {aktion.get('ausschnitt') or ''}")
               if w not in _FUELL and w not in _NENNT_NICHTS and len(w) >= 3 and not w.isdigit()]
    namen = [w for w in _woerter(_name(ziel)) if w not in _FUELL and len(w) >= 3]
    return bool(woerter) and not any(_aehnlich(w, n) for w in woerter for n in namen)


def nachschaerfen(aktionen: list[dict], nachricht: str, eintraege: dict[str, dict]) -> list[dict]:
    """Korrigiert, was eine Regel sicher besser weiss; der Rest bleibt, wie er ist.

    Eine Aktion ``frage`` mit Feld ``rueckfrage`` ersetzt die Antwort des
    Modells (``routes_assistent``): sonst stuende dort „Ich verschiebe ...",
    waehrend keine Karte kommt.
    """
    ergebnis = [dict(a) for a in aktionen if isinstance(a, dict)]

    if _hat(_ERLEDIGT, nachricht) and not _hat(_ABSAGE, nachricht):
        ergebnis = [a for a in ergebnis if a.get("art") != "termin_loeschen"]

    # „nur morgen Training um 17 Uhr statt 18": das Modell sagte den Termin ab
    # und legte einen neuen an. Gemeint ist Verschieben dieses einen Termins.
    if _hat(r"\bstatt\b|\bausnahmsweise\b", nachricht) and "stattdessen" not in _norm(nachricht):
        weg = [a for a in ergebnis if a.get("art") == "termin_loeschen" and a.get("ziel_id")]
        neu = [a for a in ergebnis if a.get("art") == "termin_anlegen"]
        if len(weg) == 1 and len(neu) == 1 and len(ergebnis) == 2:
            ergebnis = [{**weg[0], "art": "termin_aendern", "ausschnitt": nachricht.strip(),
                         "umfang": "dieser", "quelle": "regel+modell"}]

    for a in ergebnis:
        ziel = eintraege.get(str(a.get("ziel_id") or ""))
        if a.get("art") in ("termin_loeschen", "termin_aendern") and ziel and _ist_serie(ziel):
            text = " ".join(filter(None, [a.get("ausschnitt"), nachricht]))
            umfang = _umfang(text)
            if umfang != a.get("umfang"):
                a["umfang"] = umfang
                a["quelle"] = "regel+modell"
        # Aufgabe statt Termin oder Tagesziel, wenn der Satz es sagt.
        if a.get("art") in ("termin_anlegen", "ziel_anlegen") and _hat(_AUFGABE, a.get("ausschnitt") or ""):
            a["art"] = "aufgabe_anlegen"
            a["titel"] = a.get("titel") or _aufgabentitel(a.get("ausschnitt") or "")
            a["quelle"] = "regel+modell"
        # Urlaub ueber einen Zeitraum, den das Modell als einen Tag las.
        if a.get("art") == "tagestyp_setzen" and _hat(_ZEITRAUM, a.get("ausschnitt") or nachricht):
            a["art"] = "urlaub_bereich"
            if not _hat(_ZEITRAUM, a.get("ausschnitt") or ""):
                a["ausschnitt"] = nachricht.strip()
            a["quelle"] = "regel+modell"

    if _ist_reine_frage(nachricht):
        ergebnis = [a for a in ergebnis if a.get("art") in _AUSKUNFT]

    for i, a in enumerate(ergebnis):
        if a.get("art") not in ("termin_aendern", "termin_loeschen"):
            continue
        ziel = eintraege.get(str(a.get("ziel_id") or ""))
        if ziel is None:
            continue
        if _nennt_anderes(a, nachricht, ziel):
            ergebnis[i] = {"art": "frage", "ausschnitt": a.get("ausschnitt"), "titel": None,
                           "ziel_id": None, "umfang": None, "typ": None, "quelle": "regel+modell",
                           "rueckfrage": (f"Diesen Termin finde ich nicht. Meinst du „{_name(ziel)}“? "
                                          "Dann schreib bitte den Namen dazu.")}
    return ergebnis
