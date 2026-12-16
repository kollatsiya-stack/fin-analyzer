"""Mapping / Transformation: 8 ETL tools over internal workbook sheet tables."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_db
from app.models.entities import SpreadsheetSheet, SpreadsheetWorkbook, TransformRule
from app.services.etl_engine import TOOL_NAMES, run_tool
from app.services.etl_parse import columns_from_data as cols_fn
from app.services.sheet_tables import records_to_sheet_payload, sheet_payload_to_records
from app.services.versions import hash_payload, snapshot_workbook
from app.services.workbooks import ENTITY_TITLES, get_workbook_by_id

router = APIRouter(prefix="/api/etl", tags=["etl"])


class RuleIn(BaseModel):
    name: str
    tool_id: int
    enabled: bool = True
    order_index: int = 0
    config: dict[str, Any] = Field(default_factory=dict)
    bindings: dict[str, Any] = Field(default_factory=dict)


class RunRuleIn(BaseModel):
    rule_id: Optional[int] = None
    tool_id: Optional[int] = None
    config: dict[str, Any] = Field(default_factory=dict)
    bindings: dict[str, Any] = Field(default_factory=dict)
    # write result as a new sheet into this workbook (defaults to primary's workbook)
    save_to_workbook_id: Optional[int] = None
    save_sheet_name: Optional[str] = None
    set_primary: bool = False


class RunChainIn(BaseModel):
    only_enabled: bool = True
    save_to_workbook_id: Optional[int] = None
    save_sheet_name: str = "ETL результат"


def _source_id(sheet: SpreadsheetSheet) -> str:
    """Stable SourcePicker id: sheet:<db_id>."""
    return f"sheet:{sheet.id}"


def _parse_source_id(source_id: str | int | None) -> int | None:
    if source_id is None or source_id == "":
        return None
    if isinstance(source_id, int):
        return source_id
    s = str(source_id)
    if s.startswith("sheet:"):
        return int(s.split(":", 1)[1])
    return int(s)


def _sheet_out(sheet: SpreadsheetSheet, wb: SpreadsheetWorkbook, *, include_data: bool = False) -> dict[str, Any]:
    cols, data = sheet_payload_to_records(sheet.payload_json or {})
    return {
        "id": _source_id(sheet),
        "sheet_db_id": sheet.id,
        "name": f"{wb.name} · {sheet.name}",
        "type": "workbook",
        "entity": wb.entity,
        "entity_title": ENTITY_TITLES.get(wb.entity, wb.entity),
        "workbook_id": wb.id,
        "workbook_name": wb.name,
        "sheet_key": sheet.sheet_key,
        "sheet_name": sheet.name,
        "columns": cols,
        "row_count": len(data),
        "origin": f"workbook:{wb.id}:{sheet.sheet_key}",
        "meta": {"is_system_sheet": sheet.is_system},
        "content_hash": hash_payload({"columns": cols, "data": data}),
        "is_primary": False,
        "updated_at": (sheet.updated_at or wb.updated_at or datetime.utcnow()).isoformat(),
        **({"data": data} if include_data else {}),
    }


def _list_sheet_sources(db: Session) -> list[dict[str, Any]]:
    books = (
        db.query(SpreadsheetWorkbook)
        .options(joinedload(SpreadsheetWorkbook.sheets))
        .order_by(SpreadsheetWorkbook.entity, SpreadsheetWorkbook.sort_order, SpreadsheetWorkbook.id)
        .all()
    )
    out: list[dict[str, Any]] = []
    for wb in books:
        for sheet in sorted(wb.sheets, key=lambda s: s.order_index):
            out.append(_sheet_out(sheet, wb))
    # Prefer ETL demo sheet, then sales «Данные», else first sheet
    primary = next((i for i, x in enumerate(out) if x["sheet_key"] == "etl-sales-demo"), None)
    if primary is None:
        primary = next(
            (i for i, x in enumerate(out) if x["entity"] == "sales" and x["sheet_name"] == "Данные"),
            None,
        )
    if primary is None and out:
        primary = 0
    if primary is not None:
        out[primary]["is_primary"] = True
    return out


def _load_sheet_rows(db: Session, source_id: str | int | None) -> tuple[SpreadsheetSheet | None, SpreadsheetWorkbook | None, list[dict], list[str]]:
    sid = _parse_source_id(source_id)
    if sid is None:
        return None, None, [], []
    sheet = (
        db.query(SpreadsheetSheet)
        .options(joinedload(SpreadsheetSheet.workbook))
        .filter(SpreadsheetSheet.id == sid)
        .one_or_none()
    )
    if not sheet:
        return None, None, [], []
    cols, data = sheet_payload_to_records(sheet.payload_json or {})
    return sheet, sheet.workbook, data, cols


def _rule_out(r: TransformRule) -> dict[str, Any]:
    return {
        "id": r.id,
        "name": r.name,
        "tool_id": r.tool_id,
        "tool_name": TOOL_NAMES.get(r.tool_id, str(r.tool_id)),
        "enabled": r.enabled,
        "order_index": r.order_index,
        "config": r.config_json or {},
        "bindings": r.bindings_json or {},
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def _write_result_sheet(
    db: Session,
    *,
    workbook_id: int,
    sheet_name: str,
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    wb = get_workbook_by_id(db, workbook_id)
    if not wb:
        raise ValueError("Книга для записи результата не найдена")
    cols = cols_fn(rows)
    # unique key
    base_key = "etl-" + "".join(ch if ch.isalnum() else "-" for ch in sheet_name.lower())[:40].strip("-")
    key = base_key
    n = 1
    existing = {s.sheet_key for s in wb.sheets}
    while key in existing:
        n += 1
        key = f"{base_key}-{n}"
    order = max([s.order_index for s in wb.sheets], default=-1) + 1
    payload = records_to_sheet_payload(sheet_name, key, cols, rows, order=order)
    # replace same name sheet if exists
    old = next((s for s in wb.sheets if s.name == sheet_name and not s.is_system), None)
    if old:
        old.payload_json = payload
        old.sheet_key = key if old.sheet_key.startswith("etl-") else old.sheet_key
        old.updated_at = datetime.utcnow()
        db.add(old)
        sheet = old
    else:
        sheet = SpreadsheetSheet(
            workbook_id=workbook_id,
            sheet_key=key,
            name=sheet_name,
            order_index=order,
            is_system=False,
            status=0,
            payload_json=payload,
        )
        db.add(sheet)
    wb.updated_at = datetime.utcnow()
    db.add(wb)
    db.commit()
    snapshot_workbook(db, workbook_id, author="etl", summary=f"ETL → лист «{sheet_name}»")
    wb = get_workbook_by_id(db, workbook_id)
    assert wb
    sheet = next(s for s in wb.sheets if s.name == sheet_name or s.sheet_key == key)
    return _sheet_out(sheet, wb, include_data=True)


@router.get("/tools")
def tools():
    return [{"id": k, "name": v} for k, v in TOOL_NAMES.items()]


@router.get("/sources")
def list_sources(db: Session = Depends(get_db)):
    """Internal workbook tables only — no file upload on this step."""
    return _list_sheet_sources(db)


@router.get("/sources/{source_id}")
def get_source(source_id: str, db: Session = Depends(get_db)):
    sheet, wb, data, cols = _load_sheet_rows(db, source_id)
    if not sheet or not wb:
        raise HTTPException(404, "Источник (лист книги) не найден")
    out = _sheet_out(sheet, wb, include_data=True)
    out["columns"] = cols
    out["data"] = data
    out["row_count"] = len(data)
    return out


@router.get("/rules")
def list_rules(db: Session = Depends(get_db)):
    rows = db.query(TransformRule).order_by(TransformRule.order_index, TransformRule.id).all()
    return [_rule_out(r) for r in rows]


@router.post("/rules")
def create_rule(payload: RuleIn, db: Session = Depends(get_db)):
    if payload.tool_id not in TOOL_NAMES:
        raise HTTPException(400, f"Неизвестный toolId: {payload.tool_id}")
    r = TransformRule(
        name=payload.name,
        tool_id=payload.tool_id,
        enabled=payload.enabled,
        order_index=payload.order_index,
        config_json=payload.config,
        bindings_json=payload.bindings,
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    return _rule_out(r)


@router.put("/rules/{rule_id}")
def update_rule(rule_id: int, payload: RuleIn, db: Session = Depends(get_db)):
    r = db.get(TransformRule, rule_id)
    if not r:
        raise HTTPException(404, "Правило не найдено")
    r.name = payload.name
    r.tool_id = payload.tool_id
    r.enabled = payload.enabled
    r.order_index = payload.order_index
    r.config_json = payload.config
    r.bindings_json = payload.bindings
    r.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(r)
    return _rule_out(r)


@router.post("/rules/{rule_id}/toggle")
def toggle_rule(rule_id: int, db: Session = Depends(get_db)):
    r = db.get(TransformRule, rule_id)
    if not r:
        raise HTTPException(404, "Правило не найдено")
    r.enabled = not r.enabled
    r.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(r)
    return _rule_out(r)


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: int, db: Session = Depends(get_db)):
    r = db.get(TransformRule, rule_id)
    if not r:
        raise HTTPException(404, "Правило не найдено")
    db.delete(r)
    db.commit()
    return {"ok": True}


def _run_one(
    db: Session,
    *,
    tool_id: int,
    config: dict,
    bindings: dict,
    save_to_workbook_id: int | None,
    save_sheet_name: str | None,
) -> dict[str, Any]:
    primary_id = bindings.get("primarySourceId")
    lookup_id = bindings.get("lookupSourceId") or bindings.get("mapTableId") or bindings.get("rulesTableId")
    ops_id = bindings.get("opsSourceId")

    _, prim_wb, primary, primary_cols = _load_sheet_rows(db, primary_id)
    _, _, lookup, _ = _load_sheet_rows(db, lookup_id)
    _, _, ops, _ = _load_sheet_rows(db, ops_id)

    try:
        result = run_tool(
            tool_id,
            source1=primary,
            source2=lookup,
            ops_data=ops or primary,
            columns=primary_cols,
            config=config,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    saved = None
    target_wb = save_to_workbook_id or (prim_wb.id if prim_wb else None)
    if save_sheet_name and target_wb and tool_id != 7:
        try:
            saved = _write_result_sheet(db, workbook_id=target_wb, sheet_name=save_sheet_name, rows=result)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    return {
        "tool_id": tool_id,
        "tool_name": TOOL_NAMES.get(tool_id),
        "row_count": len(result),
        "columns": cols_fn(result),
        "preview": result[:50],
        "data": result,
        "saved_source": saved,
    }


@router.post("/run")
def run_rule(payload: RunRuleIn, db: Session = Depends(get_db)):
    tool_id = payload.tool_id
    config = payload.config
    bindings = payload.bindings
    if payload.rule_id:
        r = db.get(TransformRule, payload.rule_id)
        if not r:
            raise HTTPException(404, "Правило не найдено")
        tool_id = r.tool_id
        config = {**(r.config_json or {}), **config}
        bindings = {**(r.bindings_json or {}), **bindings}
    if not tool_id:
        raise HTTPException(400, "Укажите rule_id или tool_id")
    save_name = payload.save_sheet_name
    if save_name is None and (payload.save_to_workbook_id or payload.rule_id):
        save_name = f"ETL · {TOOL_NAMES.get(tool_id, tool_id)}"
    return _run_one(
        db,
        tool_id=tool_id,
        config=config,
        bindings=bindings,
        save_to_workbook_id=payload.save_to_workbook_id,
        save_sheet_name=save_name,
    )


@router.post("/run-chain")
def run_chain(payload: RunChainIn, db: Session = Depends(get_db)):
    """Run enabled rules in order; each non-7 result becomes intermediate sheet / next primary."""
    q = db.query(TransformRule).order_by(TransformRule.order_index, TransformRule.id)
    if payload.only_enabled:
        q = q.filter(TransformRule.enabled.is_(True))
    rules = q.all()
    if not rules:
        raise HTTPException(400, "Нет правил для прогона")

    sources = _list_sheet_sources(db)
    if not sources:
        raise HTTPException(400, "Нет таблиц-источников в книгах")

    first_bindings = dict(rules[0].bindings_json or {})
    start_id = first_bindings.get("primarySourceId") or next(
        (s["id"] for s in sources if s.get("is_primary")), sources[0]["id"]
    )
    _, start_wb, start_rows, start_cols = _load_sheet_rows(db, start_id)
    if not start_rows and start_wb is None:
        raise HTTPException(400, "Не удалось загрузить primary-таблицу для цепочки")

    current_id = start_id
    current_rows: list[dict] | None = None
    steps = []
    last_result: list[dict] = []
    target_wb = payload.save_to_workbook_id or (start_wb.id if start_wb else sources[0]["workbook_id"])

    for r in rules:
        bindings = dict(r.bindings_json or {})
        if current_rows is None:
            bindings.setdefault("primarySourceId", current_id)
            _, _, current_rows, cols = _load_sheet_rows(db, bindings.get("primarySourceId"))
            if current_rows is None:
                current_rows, cols = start_rows, start_cols
        else:
            cols = cols_fn(current_rows)

        lookup_id = bindings.get("lookupSourceId") or bindings.get("mapTableId")
        ops_id = bindings.get("opsSourceId")
        _, _, lookup, _ = _load_sheet_rows(db, lookup_id)
        _, _, ops, _ = _load_sheet_rows(db, ops_id)

        try:
            current_rows = run_tool(
                r.tool_id,
                source1=current_rows or [],
                source2=lookup,
                ops_data=ops or current_rows,
                columns=cols,
                config=r.config_json or {},
            )
        except ValueError as exc:
            raise HTTPException(400, f"Правило «{r.name}»: {exc}") from exc

        steps.append({"rule_id": r.id, "name": r.name, "rows": len(current_rows)})
        last_result = current_rows

    final_saved = None
    if last_result:
        final_saved = _write_result_sheet(
            db,
            workbook_id=target_wb,
            sheet_name=payload.save_sheet_name,
            rows=last_result,
        )

    return {
        "row_count": len(last_result),
        "columns": cols_fn(last_result),
        "preview": last_result[:50],
        "data": last_result,
        "steps": steps,
        "saved_source": final_saved,
    }
