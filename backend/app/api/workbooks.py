from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.services.versions import (
    compute_stale_deps,
    get_version,
    list_versions,
    mark_viewed,
    rollback_to_version,
    snapshot_workbook,
)
from app.services.workbooks import (
    ENTITY_TITLES,
    create_workbook,
    delete_workbook,
    ensure_all_workbooks,
    ensure_workbook,
    get_workbook_by_id,
    list_all_workbook_summaries,
    list_workbooks_for_entity,
    rename_workbook,
    resolve_extref,
    refresh_extrefs_in_workbook,
    save_fortune_sheets_by_id,
    sheet_preview,
    workbook_to_fortune,
)

router = APIRouter(prefix="/api/workbooks", tags=["workbooks"])


class WorkbookSaveIn(BaseModel):
    sheets: list[dict[str, Any]] = Field(default_factory=list)
    name: Optional[str] = None


class WorkbookCreateIn(BaseModel):
    entity: str
    name: str = "Новая книга"


class WorkbookRenameIn(BaseModel):
    name: str


class RebuildIn(BaseModel):
    period_from: str = "2025-01"
    period_to: str = "2025-06"
    scenario: str = "base"
    keep_user_sheets: bool = True


class ResolveRefIn(BaseModel):
    source_workbook_id: int
    sheet: str
    cell: str


@router.get("")
def list_workbooks(entity: str | None = None, db: Session = Depends(get_db)):
    ensure_all_workbooks(db)
    if entity:
        if entity not in ENTITY_TITLES:
            raise HTTPException(404, f"Неизвестный раздел: {entity}")
        rows = list_workbooks_for_entity(db, entity)
        return [
            {
                "id": r.id,
                "entity": r.entity,
                "slug": r.slug,
                "name": r.name,
                "is_system": r.is_system,
                "sort_order": r.sort_order,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                "sheet_count": len(r.sheets),
                "sheets": [{"sheet_key": s.sheet_key, "name": s.name} for s in r.sheets],
            }
            for r in rows
        ]
    return list_all_workbook_summaries(db)


@router.get("/catalog")
def catalog(db: Session = Depends(get_db)):
    """All workbooks across sections — for the cross-workbook data picker."""
    ensure_all_workbooks(db)
    return {"entities": ENTITY_TITLES, "workbooks": list_all_workbook_summaries(db)}


@router.post("")
def create(payload: WorkbookCreateIn, db: Session = Depends(get_db)):
    if payload.entity not in ENTITY_TITLES:
        raise HTTPException(404, f"Неизвестный раздел: {payload.entity}")
    try:
        wb = create_workbook(db, payload.entity, payload.name)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return workbook_to_fortune(wb)


@router.get("/id/{workbook_id}")
def get_by_id(workbook_id: int, mark: bool = False, db: Session = Depends(get_db)):
    wb = get_workbook_by_id(db, workbook_id)
    if not wb:
        raise HTTPException(404, "Книга не найдена")
    payload = workbook_to_fortune(wb)
    payload["stale_deps"] = compute_stale_deps(db, workbook_id)
    if mark:
        mark_viewed(db, workbook_id)
        payload["stale_deps"] = compute_stale_deps(db, workbook_id)
    return payload


@router.put("/id/{workbook_id}")
def save_by_id(workbook_id: int, payload: WorkbookSaveIn, db: Session = Depends(get_db)):
    if not payload.sheets:
        raise HTTPException(400, "Нужен массив sheets (FortuneSheet)")
    try:
        wb = save_fortune_sheets_by_id(db, workbook_id, payload.sheets, payload.name)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    out = workbook_to_fortune(wb)
    out["stale_deps"] = compute_stale_deps(db, workbook_id)
    return out


@router.patch("/id/{workbook_id}")
def rename(workbook_id: int, payload: WorkbookRenameIn, db: Session = Depends(get_db)):
    try:
        wb = rename_workbook(db, workbook_id, payload.name)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return workbook_to_fortune(wb)


@router.delete("/id/{workbook_id}")
def remove(workbook_id: int, db: Session = Depends(get_db)):
    try:
        delete_workbook(db, workbook_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True}


@router.post("/id/{workbook_id}/rebuild")
def rebuild(workbook_id: int, payload: RebuildIn | None = None, db: Session = Depends(get_db)):
    wb = get_workbook_by_id(db, workbook_id)
    if not wb:
        raise HTTPException(404, "Книга не найдена")
    if not wb.is_system:
        raise HTTPException(400, "Пересборка из БД доступна только для системной книги раздела")
    opts = payload or RebuildIn()
    wb = ensure_workbook(
        db,
        wb.entity,
        force_rebuild=True,
        keep_user_sheets=opts.keep_user_sheets,
        period_from=opts.period_from,
        period_to=opts.period_to,
        scenario=opts.scenario,
        workbook_id=workbook_id,
    )
    wb = get_workbook_by_id(db, wb.id)
    return workbook_to_fortune(wb)  # type: ignore[arg-type]


@router.post("/id/{workbook_id}/refresh-refs")
def refresh_refs(workbook_id: int, db: Session = Depends(get_db)):
    wb = get_workbook_by_id(db, workbook_id)
    if not wb:
        raise HTTPException(404, "Книга не найдена")
    wb = refresh_extrefs_in_workbook(db, wb)
    return workbook_to_fortune(wb)


@router.post("/resolve-ref")
def resolve_ref(payload: ResolveRefIn, db: Session = Depends(get_db)):
    try:
        return resolve_extref(db, payload.source_workbook_id, payload.sheet, payload.cell)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/id/{workbook_id}/preview")
def preview(workbook_id: int, sheet: str, db: Session = Depends(get_db)):
    try:
        return sheet_preview(db, workbook_id, sheet)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc




@router.post("/id/{workbook_id}/viewed")
def viewed(workbook_id: int, db: Session = Depends(get_db)):
    try:
        state = mark_viewed(db, workbook_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {
        "workbook_id": workbook_id,
        "last_viewed_at": state.last_viewed_at.isoformat(),
        "stale_deps": compute_stale_deps(db, workbook_id),
    }


@router.get("/id/{workbook_id}/deps")
def deps(workbook_id: int, db: Session = Depends(get_db)):
    if not get_workbook_by_id(db, workbook_id):
        raise HTTPException(404, "Книга не найдена")
    return {"workbook_id": workbook_id, "stale_deps": compute_stale_deps(db, workbook_id)}


@router.get("/id/{workbook_id}/versions")
def versions(workbook_id: int, db: Session = Depends(get_db)):
    rows = list_versions(db, workbook_id)
    return [
        {
            "id": v.id,
            "workbook_id": v.workbook_id,
            "version": v.version,
            "label": v.label,
            "author": v.author,
            "summary": v.summary,
            "content_hash": v.content_hash,
            "created_at": v.created_at.isoformat(),
            "sheet_count": len(v.sheets_json or []),
        }
        for v in rows
    ]


@router.get("/id/{workbook_id}/versions/{version}")
def version_detail(workbook_id: int, version: int, db: Session = Depends(get_db)):
    v = get_version(db, workbook_id, version)
    if not v:
        raise HTTPException(404, "Версия не найдена")
    return {
        "id": v.id,
        "version": v.version,
        "label": v.label,
        "summary": v.summary,
        "created_at": v.created_at.isoformat(),
        "sheets": v.sheets_json,
    }


@router.post("/id/{workbook_id}/versions/{version}/rollback")
def version_rollback(workbook_id: int, version: int, db: Session = Depends(get_db)):
    try:
        wb = rollback_to_version(db, workbook_id, version)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    out = workbook_to_fortune(wb)
    out["stale_deps"] = compute_stale_deps(db, workbook_id)
    return out


@router.post("/id/{workbook_id}/versions/snapshot")
def version_snapshot(workbook_id: int, label: str | None = None, db: Session = Depends(get_db)):
    ver = snapshot_workbook(db, workbook_id, label=label or "Ручной снимок", author="user")
    if not ver:
        return {"ok": True, "skipped": True, "reason": "no_changes"}
    return {"ok": True, "version": ver.version, "id": ver.id}


# ─── Backward-compatible section shortcuts (system book) ─────────────────────


@router.get("/{entity}")
def get_section_default(entity: str, db: Session = Depends(get_db)):
    if entity in {"catalog", "id"} or entity.isdigit():
        raise HTTPException(404)
    if entity not in ENTITY_TITLES:
        raise HTTPException(404, f"Неизвестный раздел: {entity}")
    wb = ensure_workbook(db, entity)
    wb = get_workbook_by_id(db, wb.id)
    payload = workbook_to_fortune(wb)  # type: ignore[arg-type]
    payload["stale_deps"] = compute_stale_deps(db, wb.id)  # type: ignore[union-attr]
    return payload
