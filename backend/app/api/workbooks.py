from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_db
from app.models.entities import SpreadsheetWorkbook
from app.services.workbooks import (
    ENTITY_TITLES,
    ensure_all_workbooks,
    ensure_workbook,
    save_fortune_sheets,
    workbook_to_fortune,
)

router = APIRouter(prefix="/api/workbooks", tags=["workbooks"])


class WorkbookSaveIn(BaseModel):
    sheets: list[dict[str, Any]] = Field(default_factory=list)
    name: Optional[str] = None


class RebuildIn(BaseModel):
    period_from: str = "2025-01"
    period_to: str = "2025-06"
    scenario: str = "base"
    keep_user_sheets: bool = True


@router.get("")
def list_workbooks(db: Session = Depends(get_db)):
    ensure_all_workbooks(db)
    rows = db.query(SpreadsheetWorkbook).order_by(SpreadsheetWorkbook.id).all()
    return [
        {
            "id": r.id,
            "entity": r.entity,
            "name": r.name,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            "sheet_count": len(r.sheets),
        }
        for r in rows
    ]


@router.get("/{entity}")
def get_workbook(entity: str, db: Session = Depends(get_db)):
    if entity not in ENTITY_TITLES:
        raise HTTPException(404, f"Неизвестный раздел: {entity}")
    wb = ensure_workbook(db, entity)
    wb = (
        db.query(SpreadsheetWorkbook)
        .options(joinedload(SpreadsheetWorkbook.sheets))
        .filter(SpreadsheetWorkbook.id == wb.id)
        .one()
    )
    return workbook_to_fortune(wb)


@router.put("/{entity}")
def save_workbook(entity: str, payload: WorkbookSaveIn, db: Session = Depends(get_db)):
    if entity not in ENTITY_TITLES:
        raise HTTPException(404, f"Неизвестный раздел: {entity}")
    if not payload.sheets:
        raise HTTPException(400, "Нужен массив sheets (FortuneSheet)")
    wb = save_fortune_sheets(db, entity, payload.sheets)
    if payload.name:
        wb.name = payload.name
        db.commit()
    wb = (
        db.query(SpreadsheetWorkbook)
        .options(joinedload(SpreadsheetWorkbook.sheets))
        .filter(SpreadsheetWorkbook.id == wb.id)
        .one()
    )
    return workbook_to_fortune(wb)


@router.post("/{entity}/rebuild")
def rebuild_workbook(entity: str, payload: RebuildIn | None = None, db: Session = Depends(get_db)):
    """Rebuild system sheets from operational data / finmodel engine; optionally keep user sheets."""
    if entity not in ENTITY_TITLES:
        raise HTTPException(404, f"Неизвестный раздел: {entity}")
    opts = payload or RebuildIn()
    wb = ensure_workbook(
        db,
        entity,
        force_rebuild=True,
        keep_user_sheets=opts.keep_user_sheets,
        period_from=opts.period_from,
        period_to=opts.period_to,
        scenario=opts.scenario,
    )
    wb = (
        db.query(SpreadsheetWorkbook)
        .options(joinedload(SpreadsheetWorkbook.sheets))
        .filter(SpreadsheetWorkbook.id == wb.id)
        .one()
    )
    return workbook_to_fortune(wb)
