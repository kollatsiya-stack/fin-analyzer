"""Workbook change history (Google-Sheets-like) + stale dependency detection."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.models.entities import (
    SpreadsheetCrossRef,
    SpreadsheetSheet,
    SpreadsheetWorkbook,
    WorkbookVersion,
    WorkbookViewState,
)


def hash_payload(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def workbook_sheets_snapshot(wb: SpreadsheetWorkbook) -> list[dict[str, Any]]:
    return [
        {
            "sheet_key": s.sheet_key,
            "name": s.name,
            "order_index": s.order_index,
            "is_system": s.is_system,
            "status": s.status,
            "color": s.color,
            "payload_json": s.payload_json,
        }
        for s in sorted(wb.sheets, key=lambda x: x.order_index)
    ]


def current_workbook_hash(wb: SpreadsheetWorkbook) -> str:
    """Stable hash for comparison; prefer stored hash, else derive from sheets."""
    if wb.content_hash:
        return wb.content_hash
    return hash_payload(workbook_sheets_snapshot(wb))


def ensure_workbook_content_hash(db: Session, wb: SpreadsheetWorkbook, *, persist: bool = True) -> str:
    """Return a stable content hash, optionally backfilling empty stored hashes."""
    digest = current_workbook_hash(wb)
    if persist and not wb.content_hash:
        wb.content_hash = digest
        db.add(wb)
        db.flush()
    return digest


def next_version_number(db: Session, workbook_id: int) -> int:
    last = (
        db.query(WorkbookVersion)
        .filter(WorkbookVersion.workbook_id == workbook_id)
        .order_by(WorkbookVersion.version.desc())
        .first()
    )
    return (last.version + 1) if last else 1


def snapshot_workbook(
    db: Session,
    workbook_id: int,
    *,
    label: str | None = None,
    author: str = "user",
    summary: str | None = None,
) -> WorkbookVersion | None:
    wb = (
        db.query(SpreadsheetWorkbook)
        .options(joinedload(SpreadsheetWorkbook.sheets))
        .filter(SpreadsheetWorkbook.id == workbook_id)
        .one_or_none()
    )
    if not wb:
        return None
    sheets = workbook_sheets_snapshot(wb)
    content_hash = hash_payload(sheets)
    if wb.content_hash == content_hash:
        # still allow first version
        exists = db.query(WorkbookVersion).filter(WorkbookVersion.workbook_id == workbook_id).count()
        if exists:
            return None
    ver = WorkbookVersion(
        workbook_id=workbook_id,
        version=next_version_number(db, workbook_id),
        label=label,
        author=author,
        summary=summary or f"Сохранение · листов {len(sheets)}",
        sheets_json=sheets,
        content_hash=content_hash,
    )
    wb.content_hash = content_hash
    wb.updated_at = datetime.utcnow()
    db.add(ver)
    db.add(wb)
    db.commit()
    db.refresh(ver)
    return ver


def list_versions(db: Session, workbook_id: int, limit: int = 100) -> list[WorkbookVersion]:
    return (
        db.query(WorkbookVersion)
        .filter(WorkbookVersion.workbook_id == workbook_id)
        .order_by(WorkbookVersion.version.desc())
        .limit(limit)
        .all()
    )


def get_version(db: Session, workbook_id: int, version: int) -> WorkbookVersion | None:
    return (
        db.query(WorkbookVersion)
        .filter(WorkbookVersion.workbook_id == workbook_id, WorkbookVersion.version == version)
        .one_or_none()
    )


def rollback_to_version(db: Session, workbook_id: int, version: int, *, author: str = "user") -> SpreadsheetWorkbook:
    ver = get_version(db, workbook_id, version)
    if not ver:
        raise ValueError("Версия не найдена")
    wb = db.get(SpreadsheetWorkbook, workbook_id)
    if not wb:
        raise ValueError("Книга не найдена")

    # snapshot current before rollback
    snapshot_workbook(db, workbook_id, label="Перед откатом", author=author, summary=f"Автоснимок перед откатом к v{version}")

    # Detach relationship collections so mass-delete does not leave deleted
    # Sheet instances hanging off the workbook identity map.
    db.expire(wb)
    db.query(SpreadsheetSheet).filter(SpreadsheetSheet.workbook_id == workbook_id).delete()
    db.flush()
    for s in ver.sheets_json:
        db.add(
            SpreadsheetSheet(
                workbook_id=workbook_id,
                sheet_key=s["sheet_key"],
                name=s["name"],
                order_index=s.get("order_index", 0),
                is_system=bool(s.get("is_system")),
                color=s.get("color"),
                status=int(s.get("status") or 0),
                payload_json=s.get("payload_json") or {},
            )
        )
    wb = db.get(SpreadsheetWorkbook, workbook_id)
    assert wb
    wb.content_hash = ver.content_hash
    wb.updated_at = datetime.utcnow()
    db.commit()

    snapshot_workbook(
        db,
        workbook_id,
        label=f"Откат к v{version}",
        author=author,
        summary=f"Восстановлена версия {version}",
    )

    # Re-sync EXTREF index after restore
    from app.services.workbooks import get_workbook_by_id, refresh_extrefs_in_workbook, sync_cross_refs_from_sheets

    wb = get_workbook_by_id(db, workbook_id)
    assert wb
    sync_cross_refs_from_sheets(db, wb)
    refresh_extrefs_in_workbook(db, wb)
    return get_workbook_by_id(db, workbook_id)  # type: ignore[return-value]


def mark_viewed(db: Session, workbook_id: int) -> WorkbookViewState:
    wb = (
        db.query(SpreadsheetWorkbook)
        .options(joinedload(SpreadsheetWorkbook.cross_refs))
        .filter(SpreadsheetWorkbook.id == workbook_id)
        .one_or_none()
    )
    if not wb:
        raise ValueError("Книга не найдена")
    hashes: dict[str, str] = {}
    for ref in wb.cross_refs:
        src = (
            db.query(SpreadsheetWorkbook)
            .options(joinedload(SpreadsheetWorkbook.sheets))
            .filter(SpreadsheetWorkbook.id == ref.source_workbook_id)
            .one_or_none()
        )
        if src:
            hashes[str(src.id)] = ensure_workbook_content_hash(db, src, persist=True)
    state = db.query(WorkbookViewState).filter(WorkbookViewState.workbook_id == workbook_id).one_or_none()
    if not state:
        state = WorkbookViewState(workbook_id=workbook_id)
        db.add(state)
    state.last_viewed_at = datetime.utcnow()
    state.source_hashes_json = hashes
    db.commit()
    db.refresh(state)
    return state


def compute_stale_deps(db: Session, workbook_id: int) -> list[dict[str, Any]]:
    """Highlight EXTREF cells whose upstream workbook changed since last view."""
    wb = (
        db.query(SpreadsheetWorkbook)
        .options(joinedload(SpreadsheetWorkbook.cross_refs))
        .filter(SpreadsheetWorkbook.id == workbook_id)
        .one_or_none()
    )
    if not wb:
        return []
    state = db.query(WorkbookViewState).filter(WorkbookViewState.workbook_id == workbook_id).one_or_none()
    remembered = (state.source_hashes_json if state else {}) or {}
    last_viewed = state.last_viewed_at if state else None
    stale: list[dict[str, Any]] = []
    for ref in wb.cross_refs:
        src = (
            db.query(SpreadsheetWorkbook)
            .options(joinedload(SpreadsheetWorkbook.sheets))
            .filter(SpreadsheetWorkbook.id == ref.source_workbook_id)
            .one_or_none()
        )
        if not src:
            stale.append(
                {
                    "sheet_key": ref.target_sheet_key,
                    "row": ref.target_row,
                    "col": ref.target_col,
                    "source_workbook_id": ref.source_workbook_id,
                    "source_name": "?",
                    "reason": "missing_source",
                    "formula": ref.formula,
                    "severity": "critical",
                }
            )
            continue
        current_hash = current_workbook_hash(src)
        prev_hash = remembered.get(str(src.id))
        changed = False
        reason = ""
        if prev_hash is not None and prev_hash != current_hash:
            changed = True
            reason = "content_changed"
        elif last_viewed and src.updated_at and src.updated_at > last_viewed:
            changed = True
            reason = "updated_since_view"
        elif not state:
            # first open — mark deps informationally
            changed = True
            reason = "first_open"
        if changed:
            stale.append(
                {
                    "sheet_key": ref.target_sheet_key,
                    "row": ref.target_row,
                    "col": ref.target_col,
                    "a1": f"{chr(65 + ref.target_col)}{ref.target_row + 1}" if ref.target_col < 26 else f"C{ref.target_col}R{ref.target_row}",
                    "source_workbook_id": src.id,
                    "source_name": src.name,
                    "source_entity": src.entity,
                    "source_updated_at": src.updated_at.isoformat() if src.updated_at else None,
                    "reason": reason,
                    "formula": ref.formula,
                    "cached_value": ref.cached_value,
                    "severity": "warning" if reason != "first_open" else "info",
                }
            )
    return stale
