"""Mehrere Nummern, Mails und Adressen neben den alten Einzelfeldern (seit 2026-12-13).

Die Regel in einem Satz: **das Einzelfeld ist der erste Eintrag der Liste**
(bei Adressen die erste Wohnung, sonst die erste ueberhaupt). Karte, Suche,
Kalender-Umzug und aeltere Clients lesen weiter nur das Einzelfeld.

Schreibt ein Client die Liste, folgt das Einzelfeld. Schreibt ein aelterer
Client nur das Einzelfeld, wird der erste Eintrag ersetzt (oder entfernt,
wenn er leert); die weiteren Eintraege bleiben. So verliert niemand Daten,
nur weil eine alte App noch einmal speichert.

Gilt fuer den Klartext-Weg. Verschluesselte Kontakte bilden Web und App
nach derselben Regel selbst (``apps/kontakte/src/lib/mehrfach.ts``,
``feature-kontakte/.../domain/Mehrfach.kt``).
"""
from __future__ import annotations

#: Liste -> (Einzelfeld, Art fuer einen Eintrag aus dem Einzelfeld)
PAARE = {
    "telefone": ("telefon", "sonst"),
    "emails": ("email", "sonst"),
    "adressen": ("adresse", "wohnung"),
}


def erster(liste_feld: str, eintraege: list[dict] | None) -> str | None:
    """Welcher Eintrag das Einzelfeld stellt."""
    eintraege = [e for e in eintraege or [] if isinstance(e, dict) and e.get("wert")]
    if not eintraege:
        return None
    if liste_feld == "adressen":
        for e in eintraege:
            if e.get("art") == "wohnung":
                return e["wert"]
    return eintraege[0]["wert"]


def _altbestand(liste_feld: str, eintraege: list | None, einzel: str | None) -> list[dict]:
    if eintraege:
        return [dict(e) for e in eintraege]
    return [{"art": PAARE[liste_feld][1], "wert": einzel}] if einzel else []


def _index_des_ersten(liste_feld: str, eintraege: list[dict]) -> int:
    if liste_feld == "adressen":
        for i, e in enumerate(eintraege):
            if e.get("art") == "wohnung":
                return i
    return 0


def angleichen(k, gesetzt: dict) -> None:
    """Einzelfelder und Listen eines Klartext-Kontakts nach einer Aenderung abgleichen.

    ``gesetzt`` ist, was der Client geschickt hat (bereits auf ``k`` geschrieben).
    """
    for liste_feld, (einzel_feld, art) in PAARE.items():
        if liste_feld in gesetzt:
            liste = [dict(e) for e in gesetzt[liste_feld] or []]
            setattr(k, liste_feld, liste or None)
            setattr(k, einzel_feld, erster(liste_feld, liste))
        elif einzel_feld in gesetzt:
            # Aelterer Client: er kennt nur den ersten Eintrag.
            alt = _altbestand(liste_feld, getattr(k, liste_feld), None)
            neu = gesetzt[einzel_feld]
            if alt:
                i = _index_des_ersten(liste_feld, alt)
                if neu:
                    alt[i] = {**alt[i], "wert": neu}
                else:
                    del alt[i]
            elif neu:
                alt = [{"art": art, "wert": neu}]
            setattr(k, liste_feld, alt or None)
            setattr(k, einzel_feld, erster(liste_feld, alt))
