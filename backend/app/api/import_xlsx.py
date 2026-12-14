from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.entities import (
    BankStatement,
    Counterparty,
    Material,
    PaymentStatus,
    Product,
    ProductionPlan,
    SalesPlan,
    ServicePayment,
    Warehouse,
    WarehouseBalance,
)
from app.services.engine import recompute_production_raw, recompute_sales_revenue, recompute_warehouse
from app.services.excel_io import apply_mapping, parse_xlsx
from app.services.llm import suggest_mapping

router = APIRouter(prefix="/api/import", tags=["import"])


@router.post("/parse")
async def parse_upload(file: UploadFile = File(...)):
    content = await file.read()
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(400, "Нужен файл .xlsx")
    parsed = parse_xlsx(content)
    return {"filename": file.filename, **parsed}


@router.post("/suggest-mapping")
async def suggest(
    entity: str = Form(...),
    file: UploadFile = File(...),
    sheet: str = Form("0"),
):
    content = await file.read()
    parsed = parse_xlsx(content)
    sheet_names = parsed["sheet_names"]
    if sheet.isdigit():
        name = sheet_names[int(sheet)]
    else:
        name = sheet if sheet in sheet_names else sheet_names[0]
    columns = parsed["sheets"][name]["columns"]
    rows = parsed["sheets"][name]["rows"][:5]
    mapping, confidence, source, notes = await suggest_mapping(entity, columns, rows)
    return {
        "sheet": name,
        "columns": columns,
        "sample_rows": rows,
        "mapping": mapping,
        "confidence": confidence,
        "source": source,
        "notes": notes,
    }


def _resolve_product(db: Session, value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, int) or (isinstance(value, str) and value.isdigit()):
        return int(value)
    row = db.query(Product).filter((Product.code == str(value)) | (Product.name == str(value))).first()
    return row.id if row else None


def _resolve_material(db: Session, value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, int) or (isinstance(value, str) and str(value).isdigit()):
        return int(value)
    row = db.query(Material).filter((Material.code == str(value)) | (Material.name == str(value))).first()
    return row.id if row else None


def _resolve_counterparty(db: Session, value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, int) or (isinstance(value, str) and str(value).isdigit()):
        return int(value)
    row = (
        db.query(Counterparty)
        .filter((Counterparty.code == str(value)) | (Counterparty.name == str(value)))
        .first()
    )
    return row.id if row else None


def _resolve_warehouse(db: Session, value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, int) or (isinstance(value, str) and str(value).isdigit()):
        return int(value)
    row = db.query(Warehouse).filter((Warehouse.code == str(value)) | (Warehouse.name == str(value))).first()
    return row.id if row else None


def _resolve_payment_status(db: Session, value: Any) -> int:
    pending = db.query(PaymentStatus).filter(PaymentStatus.code == "pending").one()
    if value is None:
        return pending.id
    if isinstance(value, int) or (isinstance(value, str) and str(value).isdigit()):
        return int(value)
    row = (
        db.query(PaymentStatus)
        .filter((PaymentStatus.code == str(value)) | (PaymentStatus.name == str(value)))
        .first()
    )
    return row.id if row else pending.id


@router.post("/commit")
async def commit_import(
    entity: str = Form(...),
    mapping_json: str = Form(...),
    file: UploadFile = File(...),
    sheet: str = Form("0"),
    db: Session = Depends(get_db),
):
    import json

    mapping = json.loads(mapping_json)
    content = await file.read()
    parsed = parse_xlsx(content)
    sheet_names = parsed["sheet_names"]
    name = sheet_names[int(sheet)] if sheet.isdigit() else (sheet if sheet in sheet_names else sheet_names[0])
    rows = apply_mapping(parsed["sheets"][name]["rows"], mapping)

    created = 0
    errors: list[str] = []

    for i, row in enumerate(rows):
        try:
            if entity == "sales":
                pid = _resolve_product(db, row.get("product_id") or row.get("product_code"))
                if not pid:
                    raise ValueError("product not found")
                obj = SalesPlan(
                    period=str(row.get("period", "2025-01"))[:7],
                    product_id=pid,
                    counterparty_id=_resolve_counterparty(db, row.get("counterparty_id")),
                    qty_plan=float(row.get("qty_plan") or 0),
                    qty_fact=float(row.get("qty_fact") or 0),
                    price_plan=float(row.get("price_plan") or 0),
                    price_fact=float(row.get("price_fact") or 0),
                    scenario=str(row.get("scenario") or "base"),
                    notes=row.get("notes"),
                )
                recompute_sales_revenue(obj)
                db.add(obj)
            elif entity == "production":
                pid = _resolve_product(db, row.get("product_id") or row.get("product_code"))
                if not pid:
                    raise ValueError("product not found")
                obj = ProductionPlan(
                    period=str(row.get("period", "2025-01"))[:7],
                    product_id=pid,
                    warehouse_id=_resolve_warehouse(db, row.get("warehouse_id")),
                    qty_plan=float(row.get("qty_plan") or 0),
                    qty_fact=float(row.get("qty_fact") or 0),
                    scenario=str(row.get("scenario") or "base"),
                    notes=row.get("notes"),
                )
                recompute_production_raw(db, obj)
                db.add(obj)
            elif entity == "warehouse":
                wid = _resolve_warehouse(db, row.get("warehouse_id")) or 1
                obj = WarehouseBalance(
                    period=str(row.get("period", "2025-01"))[:7],
                    warehouse_id=wid,
                    material_id=_resolve_material(db, row.get("material_id")),
                    product_id=_resolve_product(db, row.get("product_id")),
                    item_kind=str(row.get("item_kind") or "material"),
                    opening=float(row.get("opening") or 0),
                    income=float(row.get("income") or 0),
                    expense=float(row.get("expense") or 0),
                    ending_fact=float(row.get("ending_fact") or 0),
                    notes=row.get("notes"),
                )
                recompute_warehouse(obj)
                db.add(obj)
            elif entity == "services":
                cid = _resolve_counterparty(db, row.get("counterparty_id"))
                if not cid:
                    raise ValueError("counterparty not found")
                obj = ServicePayment(
                    period=str(row.get("period", "2025-01"))[:7],
                    service_name=str(row.get("service_name") or "Услуга"),
                    counterparty_id=cid,
                    amount=float(row.get("amount") or 0),
                    payment_status_id=_resolve_payment_status(db, row.get("payment_status_id")),
                    notes=row.get("notes"),
                )
                db.add(obj)
            elif entity == "bank":
                raw_date = row.get("doc_date") or datetime.utcnow().date().isoformat()
                if isinstance(raw_date, str):
                    doc_date = datetime.fromisoformat(raw_date[:10]).date()
                else:
                    doc_date = raw_date
                obj = BankStatement(
                    doc_date=doc_date,
                    doc_number=str(row.get("doc_number") or f"IMP-{i+1}"),
                    counterparty_id=_resolve_counterparty(db, row.get("counterparty_id")),
                    counterparty_name=row.get("counterparty_name"),
                    amount=float(row.get("amount") or 0),
                    direction=str(row.get("direction") or "out"),
                    purpose=row.get("purpose"),
                    payment_status_id=_resolve_payment_status(db, row.get("payment_status_id")),
                    notes=row.get("notes"),
                )
                db.add(obj)
            else:
                raise ValueError(f"Unknown entity {entity}")
            created += 1
        except Exception as exc:  # noqa: BLE001
            errors.append(f"row {i+1}: {exc}")

    db.commit()
    return {"created": created, "errors": errors}
