"""Einmalige Abschrift der Tresor-Zeilen aus dem tagebuch-api.

Aufruf nur aus der Befehls-Freigabe ``saganta-tresor-umzug``:

    docker exec saganta-tagebuch-api python -c "<AUSZUG>" \\
      | docker exec -i saganta-tresor-api python -m app.abschrift

Die Zeilen kommen als JSON-Liste ueber stdin und werden nie ausgegeben. Auf dem
Bildschirm landen nur Zahlen und das Urteil.

Eine Zeile, die hier schon steht, wird nie ueberschrieben, auch nicht mit
denselben Werten. Weicht sie ab, ist das ein Befund (Exit 2), kein Fall fuers
Ersetzen: der Tresor hier koennte nach einem Passphrasenwechsel juenger sein
als die Quelle, und ein Ueberschreiben machte Notizen und Kontakte unlesbar.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime

from sqlalchemy.orm import Session

#: Die Felder, die den Tresor ausmachen. Zeitstempel zaehlen nicht zum
#: Vergleich: SQLite gibt sie ohne Zeitzone zurueck, die Quelle mit, und ein
#: Unterschied dort sagt nichts ueber die Schluessel.
SCHLUESSEL_FELDER: tuple[str, ...] = (
    "owner_sub",
    "kdf",
    "kdf_iterationen",
    "salz_passphrase",
    "wrap_passphrase",
    "wrap_passphrase_iv",
    "salz_wiederherstellung",
    "wrap_wiederherstellung",
    "wrap_wiederherstellung_iv",
)
ZEIT_FELDER: tuple[str, ...] = ("erstellt_am", "geaendert_am")

#: Der Auszug auf der Quellseite. Er laeuft im Image des tagebuch-api und
#: liest dessen Modell, damit dort nichts nachgebaut werden muss. Dieselbe
#: Zeile laeuft im Test gegen das Modell hier (gleiche Tabelle, gleiche Form).
AUSZUG = (
    "import json;"
    "from app.db import SessionLocal;"
    "from app.models import Tresor;"
    "s=SessionLocal();"
    "f=" + repr(SCHLUESSEL_FELDER + ZEIT_FELDER) + ";"
    "w=lambda v: v.isoformat() if hasattr(v,'isoformat') else v;"
    "print(json.dumps([{k:w(getattr(t,k)) for k in f} for t in s.query(Tresor).all()]))"
)


def fingerabdruck(zeile: dict) -> str:
    """sha256 ueber die Schluesselfelder einer Zeile, in fester Reihenfolge."""
    roh = json.dumps([zeile[k] for k in SCHLUESSEL_FELDER], ensure_ascii=True)
    return hashlib.sha256(roh.encode()).hexdigest()


def _als_dict(t) -> dict:
    return {k: getattr(t, k) for k in SCHLUESSEL_FELDER}


def einspielen(zeilen: list[dict], db: Session) -> dict[str, int]:
    """Legt fehlende Zeilen an und vergleicht danach alle.

    Rueckgabe: ``quelle``, ``neu``, ``schon_da``, ``gleich``, ``abweichend``.
    """
    from .models import Tresor

    for zeile in zeilen:
        fehlend = [k for k in SCHLUESSEL_FELDER if k not in zeile]
        if fehlend:
            raise ValueError(f"Zeile ohne Felder: {', '.join(fehlend)}")

    neu = schon_da = 0
    for zeile in zeilen:
        if db.get(Tresor, zeile["owner_sub"]) is not None:
            schon_da += 1
            continue
        werte = {k: zeile[k] for k in SCHLUESSEL_FELDER}
        for k in ZEIT_FELDER:
            if zeile.get(k):
                werte[k] = datetime.fromisoformat(zeile[k])
        db.add(Tresor(**werte))
        neu += 1
    db.commit()

    gleich = abweichend = 0
    for zeile in zeilen:
        t = db.get(Tresor, zeile["owner_sub"])
        if t is not None and fingerabdruck(_als_dict(t)) == fingerabdruck(zeile):
            gleich += 1
        else:
            abweichend += 1
    return {
        "quelle": len(zeilen),
        "neu": neu,
        "schon_da": schon_da,
        "gleich": gleich,
        "abweichend": abweichend,
    }


def main() -> int:
    from .db import SessionLocal, init_db

    zeilen = json.load(sys.stdin)
    if not isinstance(zeilen, list):
        print("FEHLER: Eingabe ist keine Liste", file=sys.stderr)
        return 1
    init_db()
    with SessionLocal() as db:
        ergebnis = einspielen(zeilen, db)
    print(" ".join(f"{k}={v}" for k, v in ergebnis.items()))
    if ergebnis["quelle"] == 0:
        print("FEHLER: Quelle ohne Zeilen, nichts abgeschrieben", file=sys.stderr)
        return 1
    if ergebnis["abweichend"]:
        print("FEHLER: Zeilen weichen ab, nichts ueberschrieben", file=sys.stderr)
        return 2
    print("OK: jede Zeile der Quelle steht hier mit gleichem sha256")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
