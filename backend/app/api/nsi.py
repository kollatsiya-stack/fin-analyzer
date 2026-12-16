from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.entities import (
    Counterparty,
    Material,
    PaymentStatus,
    Product,
    ServiceStatus,
    Unit,
    Warehouse,
)
from app.schemas import (
    CounterpartyIn,
    CounterpartyOut,
    MaterialIn,
    MaterialOut,
    ProductIn,
    ProductOut,
    StatusOut,
    UnitOut,
    WarehouseOut,
)

router = APIRouter(prefix="/api/nsi", tags=["nsi"])


@router.get("/units", response_model=list[UnitOut])
def list_units(db: Session = Depends(get_db)):
    return db.query(Unit).order_by(Unit.id).all()


@router.get("/materials", response_model=list[MaterialOut])
def list_materials(db: Session = Depends(get_db)):
    return db.query(Material).order_by(Material.id).all()


@router.post("/materials", response_model=MaterialOut)
def create_material(payload: MaterialIn, db: Session = Depends(get_db)):
    row = Material(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/materials/{item_id}", response_model=MaterialOut)
def update_material(item_id: int, payload: MaterialIn, db: Session = Depends(get_db)):
    row = db.get(Material, item_id)
    if not row:
        raise HTTPException(404, "Не найдено")
    for k, v in payload.model_dump().items():
        setattr(row, k, v)
    db.commit()
    db.refresh(row)
    return row


@router.get("/products", response_model=list[ProductOut])
def list_products(db: Session = Depends(get_db)):
    return db.query(Product).order_by(Product.id).all()


@router.post("/products", response_model=ProductOut)
def create_product(payload: ProductIn, db: Session = Depends(get_db)):
    row = Product(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/products/{item_id}", response_model=ProductOut)
def update_product(item_id: int, payload: ProductIn, db: Session = Depends(get_db)):
    row = db.get(Product, item_id)
    if not row:
        raise HTTPException(404, "Не найдено")
    for k, v in payload.model_dump().items():
        setattr(row, k, v)
    db.commit()
    db.refresh(row)
    return row


@router.get("/counterparties", response_model=list[CounterpartyOut])
def list_counterparties(db: Session = Depends(get_db)):
    return db.query(Counterparty).order_by(Counterparty.id).all()


@router.post("/counterparties", response_model=CounterpartyOut)
def create_counterparty(payload: CounterpartyIn, db: Session = Depends(get_db)):
    row = Counterparty(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.get("/warehouses", response_model=list[WarehouseOut])
def list_warehouses(db: Session = Depends(get_db)):
    return db.query(Warehouse).order_by(Warehouse.id).all()


@router.get("/payment-statuses", response_model=list[StatusOut])
def list_payment_statuses(db: Session = Depends(get_db)):
    return db.query(PaymentStatus).order_by(PaymentStatus.id).all()


@router.get("/service-statuses", response_model=list[StatusOut])
def list_service_statuses(db: Session = Depends(get_db)):
    return db.query(ServiceStatus).order_by(ServiceStatus.id).all()
