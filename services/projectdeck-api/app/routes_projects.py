import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from . import aufgaben_dienst, gliederung
from .routes_akte import mit_gliederung
from .routes_logbuch import vermerke, vermerken, vorher
from .auth import CurrentUser, Me
from .db import get_db
from .models import Project, SlugVergeben
from .schemas import ProjectIn, ProjectOut, ProjectPatch
from .util import slugify

router = APIRouter()


def _owned_project(db: Session, me: Me, project_id: int) -> Project:
    p = db.get(Project, project_id)
    if not p or p.owner != me.sub:
        raise HTTPException(404, "project not found")
    return p


def _unique_slug(db: Session, base: str, owner: str) -> str:
    """Ein Slug, der nie vergeben war, auch nicht an ein geloeschtes Projekt.

    Der gefundene wird sofort reserviert (``SlugVergeben``), das Loeschen des
    Projekts gibt ihn nicht frei.
    """
    slug = base
    i = 2
    while (db.query(Project).filter(Project.slug == slug).first()
           or db.get(SlugVergeben, slug) is not None):
        slug = f"{base}-{i}"
        i += 1
    db.add(SlugVergeben(slug=slug, owner=owner))
    return slug


# ---------- Projects ----------
@router.get("", response_model=list[ProjectOut])
def list_projects(
    me: Me = CurrentUser,
    type: str | None = Query(None),
    status: str | None = Query(None),
    client_id: str | None = Query(None),
    db: Session = Depends(get_db),
) -> list[ProjectOut]:
    q = db.query(Project).filter(Project.owner == me.sub)
    if type:
        q = q.filter(Project.type == type)
    if status:
        q = q.filter(Project.status == status)
    if client_id:
        q = q.filter(Project.client_id == client_id)
    projekte = q.order_by(Project.priority.asc(), Project.updated_at.desc()).all()

    # Offene Aufgaben je Projekt in EINEM Aufruf am Aufgaben-Dienst.
    # Fehlt die Antwort, bleibt der Zaehler 0. Das ist hier vertretbar:
    # er ist eine Anzeige an der Kachel, kein Urteil wie ein Befund.
    je_slug = (aufgaben_dienst.zaehlung(me) or {}) if projekte else {}
    naechste = aufgaben_dienst.naechste_je_projekt(
        me, gewaehlt={p.slug: p.naechste_aufgabe_id for p in projekte}) if projekte else {}
    gl = mit_gliederung(db, me, projekte)
    return [
        ProjectOut.model_validate(p).model_copy(update={
            **gl[p.id],
            "open_tasks": je_slug.get(p.slug, {}).get("offen", 0),
            "open_high": je_slug.get(p.slug, {}).get("hoch", 0),
            "overdue_tasks": je_slug.get(p.slug, {}).get("ueberfaellig", 0),
            "done_7d": je_slug.get(p.slug, {}).get("erledigt_7", 0),
            **naechste.get(p.slug, {}),
        })
        for p in projekte
    ]


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(
    payload: ProjectIn, me: Me = CurrentUser, db: Session = Depends(get_db)
) -> ProjectOut:
    data = payload.model_dump()
    eltern_ids = data.pop("eltern_ids")
    base_slug = slugify(data.pop("slug") or data["name"])
    p = Project(owner=me.sub, slug=_unique_slug(db, base_slug, me.sub), **data)
    db.add(p)
    db.flush()
    if eltern_ids:
        gliederung.eltern_setzen(db, p, eltern_ids)
    vermerke(db, p, "angelegt")
    db.commit()
    db.refresh(p)
    return _mit_gl(db, me, p)


def _mit_gl(db: Session, me: Me, p: Project) -> ProjectOut:
    naechste = aufgaben_dienst.naechste_je_projekt(
        me, [p.slug], {p.slug: p.naechste_aufgabe_id}).get(p.slug, {})
    return ProjectOut.model_validate(p).model_copy(
        update={**mit_gliederung(db, me, [p])[p.id], **naechste})


@router.get("/by-slug/{slug}", response_model=ProjectOut)
def get_by_slug(slug: str, me: Me = CurrentUser, db: Session = Depends(get_db)) -> ProjectOut:
    p = db.query(Project).filter(Project.owner == me.sub, Project.slug == slug).one_or_none()
    if not p:
        raise HTTPException(404, "project not found")
    return _mit_gl(db, me, p)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, me: Me = CurrentUser, db: Session = Depends(get_db)) -> ProjectOut:
    return _mit_gl(db, me, _owned_project(db, me, project_id))


@router.patch("/{project_id}", response_model=ProjectOut)
def patch_project(
    project_id: int, payload: ProjectPatch, me: Me = CurrentUser, db: Session = Depends(get_db)
) -> Project:
    p = _owned_project(db, me, project_id)
    alt = vorher(p)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    vermerken(db, p, alt)
    db.commit()
    db.refresh(p)
    return p


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: int, me: Me = CurrentUser, db: Session = Depends(get_db)) -> None:
    p = _owned_project(db, me, project_id)
    # Zuerst die Aufgaben loesen, dann das Projekt loeschen: ein frei
    # gewordener Slug wird wieder vergeben, und ein neues Projekt erbte
    # sonst die Aufgaben des alten. Antwortet der Dienst nicht, bleibt das
    # Projekt stehen (503), statt Aufgaben mit einem toten Bezug zu hinterlassen.
    _durch(me, "POST", f"/api/projekte/{p.slug}/loesen")
    # Projekte von vor der Reservierung: der Slug bleibt jetzt erst recht vergeben.
    if db.get(SlugVergeben, p.slug) is None:
        db.add(SlugVergeben(slug=p.slug, owner=p.owner))
    db.delete(p)
    db.commit()


@router.post("/{project_id}/archive", response_model=ProjectOut)
def archive_project(project_id: int, me: Me = CurrentUser, db: Session = Depends(get_db)) -> Project:
    p = _owned_project(db, me, project_id)
    alt = vorher(p)
    p.status = "archived"
    vermerken(db, p, alt)
    db.commit()
    db.refresh(p)
    return p


_NICHT_DURCHREICHEN = {"projekt", "liste_id"}


def _durch(me: Me, methode: str, pfad: str, **kw):
    try:
        return aufgaben_dienst.aufruf(me, methode, pfad, **kw)
    except aufgaben_dienst.AufgabenNichtErreichbar as exc:
        raise HTTPException(503, "Aufgaben-Dienst nicht erreichbar") from exc
    except httpx.HTTPStatusError as exc:
        try:
            detail = exc.response.json().get("detail", "Aufgaben-Dienst lehnte ab")
        except ValueError:
            detail = "Aufgaben-Dienst lehnte ab"
        raise HTTPException(exc.response.status_code, detail) from exc


def _aufgabe_im_projekt(me: Me, p: Project, aufgabe_id: str) -> dict:
    """404, wenn die Aufgabe nicht zu diesem Projekt gehoert (auch fremde)."""
    aufgabe = _durch(me, "GET", f"/api/aufgaben/{aufgabe_id}")
    if aufgabe.get("projekt") != p.slug:
        raise HTTPException(404, "Aufgabe nicht gefunden")
    return aufgabe


@router.get("/{project_id}/aufgaben/alt/{alte_id}")
def aufgabe_nach_alter_kennung(
    project_id: int, alte_id: int, me: Me = CurrentUser, db: Session = Depends(get_db)
) -> dict:
    """Die Aufgabe, die beim Umzug aus ``project_tasks`` Zeile ``alte_id`` wurde.

    Fuer die App: ihre Offline-Warteschlange kann Haken aus 0.8.x mit der
    alten Zahl-Kennung halten. Statt sie zu verwerfen, loest sie die Kennung
    hier ueber ``herkunft = projectdeck:<id>`` auf (Entscheid 05.11.).
    """
    p = _owned_project(db, me, project_id)
    treffer = _durch(me, "GET", "/api/aufgaben", params={"herkunft": f"projectdeck:{alte_id}"}) or []
    treffer = [a for a in treffer if a.get("projekt") == p.slug]
    if not treffer:
        raise HTTPException(404, "Aufgabe nicht gefunden")
    return treffer[0]


@router.get("/{project_id}/aufgaben")
def aufgaben_liste(
    project_id: int,
    erledigte: bool = Query(False),
    me: Me = CurrentUser,
    db: Session = Depends(get_db),
) -> list[dict]:
    p = _owned_project(db, me, project_id)
    return _durch(me, "GET", "/api/aufgaben", params={"projekt": p.slug, "erledigte": erledigte})


@router.post("/{project_id}/aufgaben", status_code=201)
def aufgabe_anlegen(
    project_id: int,
    rumpf: dict = Body(...),
    me: Me = CurrentUser,
    db: Session = Depends(get_db),
) -> dict:
    p = _owned_project(db, me, project_id)
    daten = {k: v for k, v in rumpf.items() if k not in _NICHT_DURCHREICHEN}
    return _durch(me, "POST", "/api/aufgaben", json={**daten, "projekt": p.slug})


@router.put("/{project_id}/aufgaben/{aufgabe_id}")
def aufgabe_aendern(
    project_id: int,
    aufgabe_id: str,
    rumpf: dict = Body(...),
    me: Me = CurrentUser,
    db: Session = Depends(get_db),
) -> dict:
    p = _owned_project(db, me, project_id)
    _aufgabe_im_projekt(me, p, aufgabe_id)
    daten = {k: v for k, v in rumpf.items() if k not in _NICHT_DURCHREICHEN}
    return _durch(me, "PUT", f"/api/aufgaben/{aufgabe_id}", json=daten)


@router.post("/{project_id}/aufgaben/{aufgabe_id}/umhaengen")
def aufgabe_umhaengen(
    project_id: int,
    aufgabe_id: str,
    rumpf: dict = Body(...),
    me: Me = CurrentUser,
    db: Session = Depends(get_db),
) -> dict:
    """In ein anderes eigenes Projekt umhaengen; die Kennung bleibt.

    PUT reicht ``projekt`` weiter nicht durch: dort ginge jeder Slug, auch
    einer, der dem Konto nicht gehoert. Hier prueft das Deck vorher Quelle und
    Ziel. Anlass 27.12.: Owner-Griffe lagen in Produktprojekten und sollten
    ganz nach homelab-owner, ohne dass Wartebezuege auf ihre Kennung abreissen.
    """
    p = _owned_project(db, me, project_id)
    _aufgabe_im_projekt(me, p, aufgabe_id)
    slug = (rumpf or {}).get("nach")
    ziel = db.query(Project).filter(Project.slug == slug, Project.owner == me.sub).first() if slug else None
    if ziel is None:
        raise HTTPException(404, "Zielprojekt nicht gefunden")
    if ziel.id == p.id:
        raise HTTPException(422, "Aufgabe steht schon in diesem Projekt")
    return _durch(me, "PUT", f"/api/aufgaben/{aufgabe_id}", json={"projekt": ziel.slug})


@router.post("/{project_id}/aufgaben/{aufgabe_id}/erledigt")
def aufgabe_abhaken(
    project_id: int, aufgabe_id: str, me: Me = CurrentUser, db: Session = Depends(get_db)
) -> dict:
    p = _owned_project(db, me, project_id)
    _aufgabe_im_projekt(me, p, aufgabe_id)
    return _durch(me, "POST", f"/api/aufgaben/{aufgabe_id}/erledigt")


@router.post("/{project_id}/aufgaben/{aufgabe_id}/offen")
def aufgabe_aufmachen(
    project_id: int, aufgabe_id: str, me: Me = CurrentUser, db: Session = Depends(get_db)
) -> dict:
    p = _owned_project(db, me, project_id)
    _aufgabe_im_projekt(me, p, aufgabe_id)
    return _durch(me, "POST", f"/api/aufgaben/{aufgabe_id}/offen")


@router.delete("/{project_id}/aufgaben/{aufgabe_id}", status_code=204)
def aufgabe_loeschen(
    project_id: int, aufgabe_id: str, me: Me = CurrentUser, db: Session = Depends(get_db)
) -> Response:
    p = _owned_project(db, me, project_id)
    _aufgabe_im_projekt(me, p, aufgabe_id)
    _durch(me, "DELETE", f"/api/aufgaben/{aufgabe_id}")
    return Response(status_code=204)

