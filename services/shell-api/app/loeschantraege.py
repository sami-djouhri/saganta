"""Betreiberweg fuer den Timer auf dem Wirt: faellige Antraege nennen, Fehler vermerken.

    docker exec -w /app saganta-shell-api python -m app.loeschantraege --faellig
    docker exec -w /app saganta-shell-api python -m app.loeschantraege --fehler <sub> <text>

Kein Netzweg: der Timer (interne Notiz) braucht ohnehin
Docker-Zugriff fuer `konto-loeschen.py`, und eine Route, die faellige Kennungen
nennt, waere eine Liste zu loeschender Konten fuer jeden mit Backend-Token.
Ausgabe ist JSON, damit der Timer nichts aus Freitext lesen muss.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

from sqlalchemy import select


def faellige(db, jetzt: datetime | None = None) -> list[dict]:
    from .models import Loeschantrag

    jetzt = jetzt or datetime.now(timezone.utc)
    zeilen = db.scalars(select(Loeschantrag).order_by(Loeschantrag.faellig_am)).all()
    aus = []
    for a in zeilen:
        faellig = a.faellig_am if a.faellig_am.tzinfo else a.faellig_am.replace(tzinfo=timezone.utc)
        aus.append({
            "sub": a.sub,
            "faellig_am": faellig.isoformat(),
            "faellig": faellig <= jetzt,
            "versuche": a.versuche,
        })
    return aus


def fehler_vermerken(db, sub: str, text: str) -> bool:
    from .models import Loeschantrag

    a = db.get(Loeschantrag, sub)
    if a is None:
        return False
    a.versuche = (a.versuche or 0) + 1
    a.letzter_fehler = text[:500]
    db.commit()
    return True


def main() -> int:
    zerleger = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    gruppe = zerleger.add_mutually_exclusive_group(required=True)
    gruppe.add_argument("--faellig", action="store_true", help="alle Antraege als JSON, mit Feld faellig")
    gruppe.add_argument("--fehler", nargs=2, metavar=("SUB", "TEXT"), help="Fehlversuch vermerken")
    args = zerleger.parse_args()

    from . import models  # noqa: F401
    from .db import Base, SessionLocal, engine

    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if args.faellig:
            print(json.dumps(faellige(db)))
            return 0
        return 0 if fehler_vermerken(db, *args.fehler) else 1


if __name__ == "__main__":
    raise SystemExit(main())
