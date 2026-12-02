#!/usr/bin/env python3
"""Die Betriebs-Anleitungen als Notizen spiegeln, im gemeinsamen Buch „Anleitungen“.

Die Quelle bleibt interne Notiz (Git-gepflegt, dort sucht auch der
Anleitungs-Adapter des knowledge-gateway). Bis 2026-11-29 waren die Anleitungen in
der Wissen-App nur als Auszug sichtbar, ohne Ziel zum Anklicken, und in den Notizen
gar nicht. Owner-Wahl am selben Tag: lesbar in der Notizen-App.

Eine Datei wird eine Notiz, erkannt an ``herkunft = anleitung:<datei>``. Der Lauf ist
idempotent: unveraenderte Notizen bleiben unberuehrt, eine geaenderte Datei
ueberschreibt die Notiz mit ``neuer_stand``, der vorige Stand liegt dann unter
„Staende“ (auch eine Bearbeitung in der App geht so nicht verloren). Eine Datei, die
es nicht mehr gibt, wird archiviert, nie geloescht.

Das Buch ist **gemeinsam**: nur dort duerfen Notizen im Klartext liegen, sobald das
Konto einen Notiz-Tresor hat (``sicht.py``). Ausserhalb wuerde der Dienst jede
Anleitung beim Anlegen versiegeln, und dieses Werkzeug koennte sie nie wieder
vergleichen. Gibt es ein Buch dieses Namens, das NICHT gemeinsam ist, bricht der Lauf
ab, statt es umzustellen: das wuerde fremde Notizen darin offenlegen.

Die ASCII-Form der .txt-Dateien wird in das Markdown des Notizen-Renderers umgesetzt
(``umsetzen``): ===-Kopf zu ``#``, Abschnittskopf zwischen zwei Strichlinien zu
``##``, eingerueckte Befehls- und Tabellenzeilen zu einem Codeblock. Der Renderer
kennt keine eingerueckten Codebloecke; ohne die Umsetzung verlören die Spalten ihre
Ausrichtung.

    python3 scripts/anleitungen-in-notizen.py              # zeigen, was sich aendern wuerde
    python3 scripts/anleitungen-in-notizen.py --anwenden   # anlegen, aktualisieren, zuruecklesen
    python3 scripts/anleitungen-in-notizen.py --selbsttest # Umsetzung an erfundenen Zeilen
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
TOKEN_WERKZEUG = WURZEL / "scripts" / "dienst-token.py"
QUELLE = Path(os.environ.get("ANLEITUNGEN_DIR", Path.home() / "homelab-work" / "anleitungen"))
CONTAINER = "saganta-notizen-api"
PORT = 8000
BUCH = "Anleitungen"
PRAEFIX = "anleitung:"
#: Beschreibt den Ordner selbst, ist keine Anleitung.
AUSGENOMMEN = {"README.md"}

_KOPF = re.compile(r"^={20,}\s*\n(.*?)\n={20,}\s*\n", re.S)
_ABSCHNITT = re.compile(r"^-{20,}\s*\n\s*(.+?)\s*\n-{20,}\s*$", re.M)
#: Grundeinrueckung des Fliesstexts in den Anleitungen; tiefer heisst Befehl oder Tabelle.
_GRUND = 2
_TIEFER = 4


# ------------------------------------------------------------------ Umsetzung


def titel_von(datei: str, roh: str) -> str:
    m = _KOPF.match(roh)
    if m:
        for zeile in m.group(1).splitlines():
            if zeile.strip():
                return zeile.strip()
    for zeile in roh.splitlines():
        if zeile.startswith("# "):
            return zeile[2:].strip()
    return datei.rsplit(".", 1)[0].replace("-anleitung", "").replace("-", " ").strip()


def _einzug(zeile: str) -> int:
    return len(zeile) - len(zeile.lstrip(" "))


def _absatz(zeilen: list[str]) -> list[str]:
    """Ein Abschnittsrumpf: Grundeinzug weg, tiefer Eingerueckes als Codeblock."""
    aus: list[str] = []
    block: list[str] = []
    leer_im_block = 0

    def block_schliessen() -> None:
        nonlocal leer_im_block
        if block:
            tiefe = min(_einzug(z) for z in block if z.strip())
            aus.append("```")
            aus.extend(z[tiefe:] if z.strip() else "" for z in block)
            aus.append("```")
            block.clear()
        if leer_im_block:
            aus.append("")
        leer_im_block = 0

    for zeile in zeilen:
        zeile = zeile.rstrip()
        if not zeile.strip():
            if block:
                leer_im_block += 1
            else:
                aus.append("")
            continue
        if _einzug(zeile) >= _GRUND + _TIEFER:
            # Eine Leerzeile zwischen zwei Befehlszeilen gehoert in denselben Block.
            block.extend([""] * leer_im_block)
            leer_im_block = 0
            block.append(zeile)
            continue
        block_schliessen()
        aus.append(zeile[min(_einzug(zeile), _GRUND):])
    block_schliessen()
    return aus


def umsetzen(datei: str, roh: str) -> str:
    roh = roh.replace("\r\n", "\n")
    if datei.endswith(".md"):
        return roh.strip() + "\n"
    teile: list[str] = []
    rest = roh
    m = _KOPF.match(roh)
    if m:
        kopf = [z.strip() for z in m.group(1).splitlines() if z.strip()]
        if kopf:
            teile.append("# " + kopf[0])
            teile.extend(kopf[1:])
        rest = roh[m.end():]
    treffer = list(_ABSCHNITT.finditer(rest))
    if not treffer:
        teile.extend(_absatz(rest.splitlines()))
    else:
        teile.extend(_absatz(rest[: treffer[0].start()].splitlines()))
        for i, t in enumerate(treffer):
            ende = treffer[i + 1].start() if i + 1 < len(treffer) else len(rest)
            teile.append("")
            teile.append("## " + t.group(1).strip())
            teile.extend(_absatz(rest[t.end():ende].splitlines()))
    text = "\n".join(teile)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text + "\n"


def mit_hinweis(datei: str, text: str) -> str:
    return (
        f"> Aus interne Notiz{datei}`, abgeglichen jede Nacht. Die Datei ist "
        "die Quelle: eine Änderung hier überschreibt der nächste Abgleich, der vorige "
        "Stand bleibt unter „Stände“.\n\n" + text
    )


def soll_bestand(quelle: Path) -> dict[str, dict]:
    bestand = {}
    for pfad in sorted(quelle.iterdir()):
        if pfad.name in AUSGENOMMEN or pfad.suffix not in (".txt", ".md") or not pfad.is_file():
            continue
        roh = pfad.read_text(encoding="utf-8", errors="replace")
        bestand[PRAEFIX + pfad.name] = {
            "titel": titel_von(pfad.name, roh)[:300],
            "inhalt": mit_hinweis(pfad.name, umsetzen(pfad.name, roh)),
        }
    return bestand


# ------------------------------------------------------------------ Technik


def container_adresse(container: str) -> str:
    roh = subprocess.run(
        ["docker", "inspect", container, "--format",
         "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}"],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    if not roh:
        raise SystemExit(f"Container {container} hat keine Adresse (laeuft er?)")
    return f"http://{roh[0]}:{PORT}"


def hole_token(dienst: str) -> str:
    """Ueber dienst-token.py; das Token wird nie ausgegeben."""
    erg = subprocess.run([sys.executable, str(TOKEN_WERKZEUG), dienst, "--minuten", "15"],
                         capture_output=True, text=True)
    if erg.returncode != 0:
        raise SystemExit(f"Token fuer {dienst} fehlgeschlagen:\n{erg.stderr.strip()}")
    return erg.stdout.strip()


class Api:
    def __init__(self) -> None:
        self.basis = container_adresse(CONTAINER)
        self.token = hole_token("notizen-api")

    def ruf(self, methode: str, pfad: str, rumpf: dict | None = None):
        anfrage = urllib.request.Request(
            f"{self.basis}{pfad}",
            data=json.dumps(rumpf).encode() if rumpf is not None else None,
            method=methode,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(anfrage, timeout=30) as antwort:
                inhalt = antwort.read()
                return json.loads(inhalt) if inhalt else None
        except urllib.error.HTTPError as fehler:
            raise SystemExit(f"{methode} {pfad} -> HTTP {fehler.code}: {fehler.read().decode()[:300]}") from fehler


def buch_holen(api: Api, anwenden: bool) -> int | None:
    for buch in api.ruf("GET", "/api/notizbuecher"):
        if buch["name"] == BUCH:
            if not buch.get("gemeinsam"):
                raise SystemExit(
                    f"Das Buch „{BUCH}“ ist nicht gemeinsam. Umstellen wuerde seine Notizen "
                    "offenlegen; bitte in der App klaeren (umbenennen oder gemeinsam machen)."
                )
            return buch["id"]
    if not anwenden:
        return None
    return api.ruf("POST", "/api/notizbuecher", {"name": BUCH, "gemeinsam": True})["id"]


def lauf(anwenden: bool) -> int:
    soll = soll_bestand(QUELLE)
    api = Api()
    buch = buch_holen(api, anwenden)
    ist: dict[str, dict] = {}
    if buch is not None:
        for archivierte in (False, True):
            pfad = f"/api/notizen?notizbuch_id={buch}&limit=500&archivierte={str(archivierte).lower()}"
            for n in api.ruf("GET", pfad):
                if (n.get("herkunft") or "").startswith(PRAEFIX):
                    ist.setdefault(n["herkunft"], n)

    neu = geaendert = gleich = abgelegt = falsch = 0
    for herkunft, rumpf in soll.items():
        vorhanden = ist.get(herkunft)
        if vorhanden is None:
            neu += 1
            if anwenden:
                angelegt = api.ruf("POST", "/api/notizen", {**rumpf, "notizbuch_id": buch,
                                                           "herkunft": herkunft, "tags": ["anleitung"]})
                falsch += _zuruecklesen(api, angelegt["id"], rumpf, herkunft)
            continue
        voll = api.ruf("GET", f"/api/notizen/{vorhanden['id']}")
        if voll["titel"] == rumpf["titel"] and voll["inhalt"] == rumpf["inhalt"] and not voll.get("archiviert"):
            gleich += 1
            continue
        geaendert += 1
        print(f"  geaendert: {herkunft}")
        if anwenden:
            api.ruf("PATCH", f"/api/notizen/{vorhanden['id']}",
                    {**rumpf, "archiviert": False, "neuer_stand": True})
            falsch += _zuruecklesen(api, vorhanden["id"], rumpf, herkunft)
    for herkunft, n in ist.items():
        if herkunft not in soll and not n.get("archiviert"):
            abgelegt += 1
            print(f"  Quelle fehlt, wird archiviert: {herkunft}")
            if anwenden:
                api.ruf("PATCH", f"/api/notizen/{n['id']}", {"archiviert": True})

    verb = "" if anwenden else " (Probelauf)"
    print(f"Anleitungen{verb}: {len(soll)} Dateien, {neu} neu, {geaendert} geaendert, "
          f"{gleich} unveraendert, {abgelegt} archiviert, {falsch} mit Abweichung")
    return 1 if falsch else 0


def _zuruecklesen(api: Api, notiz_id: int, rumpf: dict, herkunft: str) -> int:
    zurueck = api.ruf("GET", f"/api/notizen/{notiz_id}")
    fehler = [f for f in ("titel", "inhalt") if zurueck.get(f) != rumpf[f]]
    if zurueck.get("herkunft") != herkunft:
        fehler.append("herkunft")
    if zurueck.get("privat"):
        fehler.append("privat (versiegelt, Buch nicht gemeinsam?)")
    if fehler:
        print(f"  ABWEICHUNG {herkunft}: {', '.join(fehler)}")
    return 1 if fehler else 0


# ------------------------------------------------------------------ Selbsttest


def selbsttest() -> int:
    roh = (
        "=" * 30 + "\n  HOMELAB BEDIENEN\n  Wer laeuft wo.\n" + "=" * 30 + "\n\n\n"
        + "-" * 30 + "\n  1.  HINGEHEN\n" + "-" * 30 + "\n\n"
        "  Die Server erreichst du direkt:\n\n"
        "      j                 auf host anmelden\n"
        "      f1                auf node1 anmelden\n\n"
        "      j docker ps\n\n"
        "  Danach weiter im Text,\n  ueber zwei Zeilen.\n"
    )
    soll = (
        "# HOMELAB BEDIENEN\nWer laeuft wo.\n\n## 1.  HINGEHEN\n\n"
        "Die Server erreichst du direkt:\n\n```\n"
        "j                 auf host anmelden\nf1                auf node1 anmelden\n\n"
        "j docker ps\n```\n\nDanach weiter im Text,\nueber zwei Zeilen.\n"
    )
    rot = 0
    ist = umsetzen("x-anleitung.txt", roh)
    if ist != soll:
        rot += 1
        print("ROT umsetzen:\n--- soll\n" + soll + "--- ist\n" + ist)
    if titel_von("x-anleitung.txt", roh) != "HOMELAB BEDIENEN":
        rot += 1
        print("ROT titel_von aus dem ===-Kopf")
    if titel_von("wireguard-handy.md", "# WireGuard am Handy\n\nText") != "WireGuard am Handy":
        rot += 1
        print("ROT titel_von aus Markdown")
    if titel_von("backup-anleitung.txt", "ohne Kopf") != "backup":
        rot += 1
        print("ROT titel_von aus dem Dateinamen")
    if umsetzen("a.md", "# A\r\n\r\nText\r\n") != "# A\n\nText\n":
        rot += 1
        print("ROT Markdown bleibt, wie es ist")
    print("Selbsttest", "gruen" if not rot else f"rot ({rot})")
    return 1 if rot else 0


def main() -> int:
    zerleger = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    gruppe = zerleger.add_mutually_exclusive_group()
    gruppe.add_argument("--pruefen", action="store_true", help="nur zeigen (Vorgabe)")
    gruppe.add_argument("--anwenden", action="store_true", help="anlegen, aktualisieren, archivieren")
    gruppe.add_argument("--selbsttest", action="store_true", help="Umsetzung an erfundenen Zeilen")
    args = zerleger.parse_args()
    if args.selbsttest:
        return selbsttest()
    return lauf(anwenden=args.anwenden)


if __name__ == "__main__":
    raise SystemExit(main())
