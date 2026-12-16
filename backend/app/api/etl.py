"""Sources registry + named ETL transform rules API (TurboHub TZ)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.entities import DataSource, TransformRule
from app.services.etl_engine import TOOL_NAMES, expand_subconto_simple, run_tool
from app.services.etl_parse import columns_from_data as cols_fn
from app.services.excel_io import parse_xlsx
from app.services.versions import hash_payload

router = APIRouter(prefix="/api/etl", tags=["etl"])


class SourceOut(BaseModel):
    id: int
    name: str
    type: str
    columns: list[str]
    row_count: int
    origin: Optional[str] = None
    meta: dict[str, Any] = Field(default_factory=dict)
    content_hash: str
    is_primary: bool
    created_at: datetime
    updated_at: datetime


class SourceCreate(BaseModel):
    name: str
    type: str = "derived"
    columns: list[str] = Field(default_factory=list)
    data: list[dict[str, Any]] = Field(default_factory=list)
    origin: Optional[str] = None
    meta: dict[str, Any] = Field(default_factory=dict)
    is_primary: bool = False


class RuleIn(BaseModel):
    name: str
    tool_id: int
    enabled: bool = True
    order_index: int = 0
    config: dict[str, Any] = Field(default_factory=dict)
    bindings: dict[str, Any] = Field(default_factory=dict)


class RuleOut(BaseModel):
    id: int
    name: str
    tool_id: int
    tool_name: str
    enabled: bool
    order_index: int
    config: dict[str, Any]
    bindings: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class RunRuleIn(BaseModel):
    rule_id: Optional[int] = None
    tool_id: Optional[int] = None
    config: dict[str, Any] = Field(default_factory=dict)
    bindings: dict[str, Any] = Field(default_factory=dict)
    save_as: Optional[str] = None
    set_primary: bool = False


class RunChainIn(BaseModel):
    only_enabled: bool = True
    save_prefix: str = "ETL"


def _source_out(s: DataSource) -> dict[str, Any]:
    return {
        "id": s.id,
        "name": s.name,
        "type": s.type,
        "columns": s.columns_json or [],
        "row_count": len(s.data_json or []),
        "origin": s.origin,
        "meta": s.meta_json or {},
        "content_hash": s.content_hash,
        "is_primary": s.is_primary,
        "created_at": s.created_at,
        "updated_at": s.updated_at,
        "data": s.data_json or [],
    }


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
        "created_at": r.created_at,
        "updated_at": r.updated_at,
    }


def _upsert_source(
    db: Session,
    *,
    name: str,
    type_: str,
    data: list[dict],
    origin: str | None = None,
    meta: dict | None = None,
    is_primary: bool = False,
) -> DataSource:
    cols = cols_fn(data)
    h = hash_payload({"columns": cols, "data": data})
    if is_primary:
        db.query(DataSource).update({DataSource.is_primary: False})
    row = DataSource(
        name=name,
        type=type_,
        columns_json=cols,
        data_json=data,
        origin=origin,
        meta_json=meta or {},
        content_hash=h,
        is_primary=is_primary,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.get("/tools")
def list_tools():
    return [{"id": k, "name": v} for k, v in TOOL_NAMES.items()]


@router.get("/sources")
def list_sources(db: Session = Depends(get_db)):
    rows = db.query(DataSource).order_by(DataSource.id.desc()).all()
    return [_source_out(s) for s in rows]


@router.get("/sources/{source_id}")
def get_source(source_id: int, db: Session = Depends(get_db)):
    s = db.get(DataSource, source_id)
    if not s:
        raise HTTPException(404, "Источник не найден")
    return _source_out(s)


@router.post("/sources")
def create_source(payload: SourceCreate, db: Session = Depends(get_db)):
    data = payload.data
    cols = payload.columns or cols_fn(data)
    row = _upsert_source(
        db,
        name=payload.name,
        type_=payload.type,
        data=data,
        origin=payload.origin,
        meta={**(payload.meta or {}), "columns": cols},
        is_primary=payload.is_primary,
    )
    return _source_out(row)


@router.post("/sources/upload")
async def upload_source(
    file: UploadFile = File(...),
    name: str | None = Form(None),
    set_primary: bool = Form(False),
    db: Session = Depends(get_db),
):
    content = await file.read()
    fname = file.filename or "upload.xlsx"
    if not fname.lower().endswith((".xlsx", ".xlsm", ".csv")):
        raise HTTPException(400, "Нужен .xlsx или .csv")
    created = []
    if fname.lower().endswith(".csv"):
        import csv
        import io

        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        rows = [dict(r) for r in reader]
        src = _upsert_source(
            db,
            name=name or fname,
            type_="csv",
            data=rows,
            origin=fname,
            is_primary=set_primary,
        )
        created.append(_source_out(src))
    else:
        parsed = parse_xlsx(content)
        for i, sheet_name in enumerate(parsed["sheet_names"]):
            sheet = parsed["sheets"][sheet_name]
            src = _upsert_source(
                db,
                name=f"{name or fname} · {sheet_name}",
                type_="excel",
                data=sheet["rows"],
                origin=f"{fname}#{sheet_name}",
                meta={"sheet": sheet_name},
                is_primary=set_primary and i == 0,
            )
            created.append(_source_out(src))
    return {"created": created}


@router.post("/sources/{source_id}/primary")
def set_primary(source_id: int, db: Session = Depends(get_db)):
    s = db.get(DataSource, source_id)
    if not s:
        raise HTTPException(404)
    db.query(DataSource).update({DataSource.is_primary: False})
    s.is_primary = True
    db.commit()
    return _source_out(s)


@router.delete("/sources/{source_id}")
def delete_source(source_id: int, db: Session = Depends(get_db)):
    s = db.get(DataSource, source_id)
    if not s:
        raise HTTPException(404)
    db.delete(s)
    db.commit()
    return {"ok": True}


@router.get("/rules")
def list_rules(db: Session = Depends(get_db)):
    rows = db.query(TransformRule).order_by(TransformRule.order_index, TransformRule.id).all()
    return [_rule_out(r) for r in rows]


@router.post("/rules")
def create_rule(payload: RuleIn, db: Session = Depends(get_db)):
    if payload.tool_id not in TOOL_NAMES:
        raise HTTPException(400, "tool_id должен быть 1..8")
    row = TransformRule(
        name=payload.name,
        tool_id=payload.tool_id,
        enabled=payload.enabled,
        order_index=payload.order_index,
        config_json=payload.config,
        bindings_json=payload.bindings,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _rule_out(row)


@router.put("/rules/{rule_id}")
def update_rule(rule_id: int, payload: RuleIn, db: Session = Depends(get_db)):
    row = db.get(TransformRule, rule_id)
    if not row:
        raise HTTPException(404)
    row.name = payload.name
    row.tool_id = payload.tool_id
    row.enabled = payload.enabled
    row.order_index = payload.order_index
    row.config_json = payload.config
    row.bindings_json = payload.bindings
    row.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return _rule_out(row)


@router.post("/rules/{rule_id}/toggle")
def toggle_rule(rule_id: int, db: Session = Depends(get_db)):
    row = db.get(TransformRule, rule_id)
    if not row:
        raise HTTPException(404)
    row.enabled = not row.enabled
    row.updated_at = datetime.utcnow()
    db.commit()
    return _rule_out(row)


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: int, db: Session = Depends(get_db)):
    row = db.get(TransformRule, rule_id)
    if not row:
        raise HTTPException(404)
    db.delete(row)
    db.commit()
    return {"ok": True}


def _load_bound(db: Session, bindings: dict, key: str) -> list[dict]:
    sid = bindings.get(key)
    if not sid:
        return []
    s = db.get(DataSource, int(sid))
    return list(s.data_json or []) if s else []


@router.post("/run")
def run_one(payload: RunRuleIn, db: Session = Depends(get_db)):
    tool_id = payload.tool_id
    config = payload.config
    bindings = payload.bindings
    if payload.rule_id:
        rule = db.get(TransformRule, payload.rule_id)
        if not rule:
            raise HTTPException(404, "Правило не найдено")
        tool_id = rule.tool_id
        config = {**(rule.config_json or {}), **(payload.config or {})}
        bindings = {**(rule.bindings_json or {}), **(payload.bindings or {})}
    if not tool_id:
        raise HTTPException(400, "Нужен tool_id или rule_id")

    primary = _load_bound(db, bindings, "primarySourceId")
    if not primary:
        prim = db.query(DataSource).filter(DataSource.is_primary.is_(True)).first()
        primary = list(prim.data_json or []) if prim else []
    lookup = _load_bound(db, bindings, "lookupSourceId")
    ops = _load_bound(db, bindings, "opsSourceId") or primary

    try:
        result = run_tool(
            int(tool_id),
            source1=primary,
            source2=lookup,
            ops_data=ops,
            columns=cols_fn(primary),
            config=config,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    saved = None
    if payload.save_as:
        saved = _upsert_source(
            db,
            name=payload.save_as,
            type_="derived",
            data=result,
            origin=f"etl:tool:{tool_id}",
            meta={"tool_id": tool_id, "bindings": bindings},
            is_primary=payload.set_primary,
        )
    return {
        "tool_id": tool_id,
        "tool_name": TOOL_NAMES.get(int(tool_id)),
        "row_count": len(result),
        "columns": cols_fn(result),
        "preview": result[:50],
        "data": result,
        "saved_source": _source_out(saved) if saved else None,
    }


@router.post("/run-chain")
def run_chain(payload: RunChainIn, db: Session = Depends(get_db)):
    q = db.query(TransformRule).order_by(TransformRule.order_index, TransformRule.id)
    rules = [r for r in q.all() if (r.enabled or not payload.only_enabled)]
    steps = []
    current: list[dict] = []
    prim = db.query(DataSource).filter(DataSource.is_primary.is_(True)).first()
    if prim:
        current = list(prim.data_json or [])
    for rule in rules:
        bindings = dict(rule.bindings_json or {})
        # feed previous output as primary when present
        lookup = _load_bound(db, bindings, "lookupSourceId")
        ops = _load_bound(db, bindings, "opsSourceId") or current
        try:
            current = run_tool(
                rule.tool_id,
                source1=current,
                source2=lookup,
                ops_data=ops,
                columns=cols_fn(current),
                config=rule.config_json or {},
            )
        except ValueError as exc:
            raise HTTPException(400, f"Правило «{rule.name}»: {exc}") from exc
        steps.append({"rule_id": rule.id, "name": rule.name, "rows": len(current)})
    saved = _upsert_source(
        db,
        name=f"{payload.save_prefix} · цепочка {datetime.utcnow().strftime('%H:%M:%S')}",
        type_="derived",
        data=current,
        origin="etl:chain",
        meta={"steps": steps},
        is_primary=False,
    )
    return {"steps": steps, "row_count": len(current), "columns": cols_fn(current), "saved_source": _source_out(saved), "preview": current[:50]}


@router.post("/subconto/expand")
def subconto_expand(
    source_id: int,
    dt_col: str = "Субконто Дт",
    ct_col: str = "Субконто Кт",
    type_name: str = "Контрагент",
    save_as: str | None = None,
    db: Session = Depends(get_db),
):
    s = db.get(DataSource, source_id)
    if not s:
        raise HTTPException(404)
    result = expand_subconto_simple(list(s.data_json or []), dt_col=dt_col, ct_col=ct_col, type_name=type_name)
    saved = None
    if save_as:
        saved = _upsert_source(db, name=save_as, type_="derived", data=result, origin=f"subconto:{source_id}")
    return {"row_count": len(result), "columns": cols_fn(result), "preview": result[:40], "saved_source": _source_out(saved) if saved else None}
