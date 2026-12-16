"""CRUD for operational data sources with custom_fields + business recalculation."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_db
from app.models.entities import BankStatement, ProductionPlan, SalesPlan, ServicePayment, WarehouseBalance
from app.schemas import (
    BankIn,
    BankOut,
    ProductionIn,
    ProductionOut,
    SalesIn,
    SalesOut,
    ServiceIn,
    ServiceOut,
    WarehouseIn,
    WarehouseOut,
)
from app.services.custom_fields import get_custom_map, set_custom_fields
from app.services.engine import recompute_production_raw, recompute_sales_revenue, recompute_warehouse
from app.services.reconcile import confirm_service_status, route_service

router = APIRouter(prefix="/api/sources", tags=["sources"])


def _attach(entity: str, rows: list, db: Session) -> list[dict]:
    ids = [r.id for r in rows]
    cmap = get_custom_map(db, entity, ids)
    out = []
    for r in rows:
        data = {c.name: getattr(r, c.name) for c in r.__table__.columns}
        data["custom_fields"] = cmap.get(r.id, {})
        out.append(data)
    return out


# ─── Sales ───────────────────────────────────────────────────────────────────


@router.get("/sales", response_model=list[SalesOut])
def list_sales(period: str | None = None, scenario: str | None = None, db: Session = Depends(get_db)):
    q = db.query(SalesPlan)
    if period:
        q = q.filter(SalesPlan.period == period)
    if scenario:
        q = q.filter(SalesPlan.scenario == scenario)
    rows = q.order_by(SalesPlan.period, SalesPlan.id).all()
    return _attach("sales", rows, db)


@router.post("/sales", response_model=SalesOut)
def create_sales(payload: SalesIn, db: Session = Depends(get_db)):
    data = payload.model_dump(exclude={"custom_fields"})
    row = SalesPlan(**data)
    recompute_sales_revenue(row)
    db.add(row)
    db.flush()
    set_custom_fields(db, "sales", row.id, payload.custom_fields)
    db.commit()
    db.refresh(row)
    return _attach("sales", [row], db)[0]


@router.put("/sales/{item_id}", response_model=SalesOut)
def update_sales(item_id: int, payload: SalesIn, db: Session = Depends(get_db)):
    row = db.get(SalesPlan, item_id)
    if not row:
        raise HTTPException(404)
    for k, v in payload.model_dump(exclude={"custom_fields"}).items():
        setattr(row, k, v)
    recompute_sales_revenue(row)
    set_custom_fields(db, "sales", row.id, payload.custom_fields)
    db.commit()
    db.refresh(row)
    return _attach("sales", [row], db)[0]


@router.delete("/sales/{item_id}")
def delete_sales(item_id: int, db: Session = Depends(get_db)):
    row = db.get(SalesPlan, item_id)
    if not row:
        raise HTTPException(404)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ─── Production ──────────────────────────────────────────────────────────────


@router.get("/production", response_model=list[ProductionOut])
def list_production(period: str | None = None, scenario: str | None = None, db: Session = Depends(get_db)):
    q = db.query(ProductionPlan)
    if period:
        q = q.filter(ProductionPlan.period == period)
    if scenario:
        q = q.filter(ProductionPlan.scenario == scenario)
    rows = q.order_by(ProductionPlan.period, ProductionPlan.id).all()
    return _attach("production", rows, db)


@router.post("/production", response_model=ProductionOut)
def create_production(payload: ProductionIn, db: Session = Depends(get_db)):
    row = ProductionPlan(**payload.model_dump(exclude={"custom_fields"}))
    recompute_production_raw(db, row)
    db.add(row)
    db.flush()
    set_custom_fields(db, "production", row.id, payload.custom_fields)
    db.commit()
    db.refresh(row)
    return _attach("production", [row], db)[0]


@router.put("/production/{item_id}", response_model=ProductionOut)
def update_production(item_id: int, payload: ProductionIn, db: Session = Depends(get_db)):
    row = db.get(ProductionPlan, item_id)
    if not row:
        raise HTTPException(404)
    for k, v in payload.model_dump(exclude={"custom_fields"}).items():
        setattr(row, k, v)
    recompute_production_raw(db, row)
    set_custom_fields(db, "production", row.id, payload.custom_fields)
    db.commit()
    db.refresh(row)
    return _attach("production", [row], db)[0]


@router.delete("/production/{item_id}")
def delete_production(item_id: int, db: Session = Depends(get_db)):
    row = db.get(ProductionPlan, item_id)
    if not row:
        raise HTTPException(404)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ─── Warehouse ───────────────────────────────────────────────────────────────


@router.get("/warehouse", response_model=list[WarehouseOut])
def list_warehouse(period: str | None = None, db: Session = Depends(get_db)):
    q = db.query(WarehouseBalance)
    if period:
        q = q.filter(WarehouseBalance.period == period)
    rows = q.order_by(WarehouseBalance.period, WarehouseBalance.id).all()
    return _attach("warehouse", rows, db)


@router.post("/warehouse", response_model=WarehouseOut)
def create_warehouse(payload: WarehouseIn, db: Session = Depends(get_db)):
    row = WarehouseBalance(**payload.model_dump(exclude={"custom_fields"}))
    recompute_warehouse(row)
    db.add(row)
    db.flush()
    set_custom_fields(db, "warehouse", row.id, payload.custom_fields)
    db.commit()
    db.refresh(row)
    return _attach("warehouse", [row], db)[0]


@router.put("/warehouse/{item_id}", response_model=WarehouseOut)
def update_warehouse(item_id: int, payload: WarehouseIn, db: Session = Depends(get_db)):
    row = db.get(WarehouseBalance, item_id)
    if not row:
        raise HTTPException(404)
    for k, v in payload.model_dump(exclude={"custom_fields"}).items():
        setattr(row, k, v)
    recompute_warehouse(row)
    set_custom_fields(db, "warehouse", row.id, payload.custom_fields)
    db.commit()
    db.refresh(row)
    return _attach("warehouse", [row], db)[0]


@router.delete("/warehouse/{item_id}")
def delete_warehouse(item_id: int, db: Session = Depends(get_db)):
    row = db.get(WarehouseBalance, item_id)
    if not row:
        raise HTTPException(404)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ─── Services (treasury) ─────────────────────────────────────────────────────


@router.get("/services", response_model=list[ServiceOut])
def list_services(period: str | None = None, db: Session = Depends(get_db)):
    q = db.query(ServicePayment).options(joinedload(ServicePayment.counterparty))
    if period:
        q = q.filter(ServicePayment.period == period)
    rows = q.order_by(ServicePayment.period, ServicePayment.id).all()
    return _attach("services", rows, db)


@router.post("/services", response_model=ServiceOut)
def create_service(payload: ServiceIn, db: Session = Depends(get_db)):
    row = ServicePayment(**payload.model_dump(exclude={"custom_fields"}))
    # cannot confirm service without bank
    if row.service_status_id and not row.bank_confirmed:
        raise HTTPException(400, "Статус оказания можно задать только после подтверждения банком")
    route_service(db, row)
    db.add(row)
    db.flush()
    set_custom_fields(db, "services", row.id, payload.custom_fields)
    db.commit()
    db.refresh(row)
    return _attach("services", [row], db)[0]


@router.put("/services/{item_id}", response_model=ServiceOut)
def update_service(item_id: int, payload: ServiceIn, db: Session = Depends(get_db)):
    row = db.get(ServicePayment, item_id)
    if not row:
        raise HTTPException(404)
    data = payload.model_dump(exclude={"custom_fields"})
    new_status = data.get("service_status_id")
    if new_status and new_status != row.service_status_id and not row.bank_confirmed:
        raise HTTPException(400, "Подтверждение оказания услуги запрещено до банковской оплаты")
    for k, v in data.items():
        if k == "service_status_id" and not row.bank_confirmed:
            continue
        setattr(row, k, v)
    route_service(db, row)
    set_custom_fields(db, "services", row.id, payload.custom_fields)
    db.commit()
    db.refresh(row)
    return _attach("services", [row], db)[0]


@router.post("/services/{item_id}/confirm-status", response_model=ServiceOut)
def confirm_status(item_id: int, service_status_id: int, db: Session = Depends(get_db)):
    try:
        row, _ = confirm_service_status(db, item_id, service_status_id)
        db.commit()
        db.refresh(row)
        return _attach("services", [row], db)[0]
    except PermissionError as exc:
        raise HTTPException(400, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.delete("/services/{item_id}")
def delete_service(item_id: int, db: Session = Depends(get_db)):
    row = db.get(ServicePayment, item_id)
    if not row:
        raise HTTPException(404)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ─── Bank ────────────────────────────────────────────────────────────────────


@router.get("/bank", response_model=list[BankOut])
def list_bank(db: Session = Depends(get_db)):
    rows = db.query(BankStatement).order_by(BankStatement.doc_date.desc(), BankStatement.id).all()
    return _attach("bank", rows, db)


@router.post("/bank", response_model=BankOut)
def create_bank(payload: BankIn, db: Session = Depends(get_db)):
    row = BankStatement(**payload.model_dump(exclude={"custom_fields"}))
    db.add(row)
    db.flush()
    set_custom_fields(db, "bank", row.id, payload.custom_fields)
    db.commit()
    db.refresh(row)
    return _attach("bank", [row], db)[0]


@router.put("/bank/{item_id}", response_model=BankOut)
def update_bank(item_id: int, payload: BankIn, db: Session = Depends(get_db)):
    row = db.get(BankStatement, item_id)
    if not row:
        raise HTTPException(404)
    for k, v in payload.model_dump(exclude={"custom_fields"}).items():
        setattr(row, k, v)
    set_custom_fields(db, "bank", row.id, payload.custom_fields)
    db.commit()
    db.refresh(row)
    return _attach("bank", [row], db)[0]


@router.delete("/bank/{item_id}")
def delete_bank(item_id: int, db: Session = Depends(get_db)):
    row = db.get(BankStatement, item_id)
    if not row:
        raise HTTPException(404)
    db.delete(row)
    db.commit()
    return {"ok": True}
