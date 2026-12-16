from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models.entities import CustomFieldDefinition, CustomFieldValue
from app.schemas import CustomFieldDefIn, CustomFieldDefOut, CustomFieldValueIn, CustomFieldValueOut
from app.services.custom_fields import SYSTEM_CORE, set_custom_fields
from app.schemas import SystemCoreMeta

router = APIRouter(prefix="/api/custom-fields", tags=["custom-fields"])


@router.get("/meta/system-core", response_model=list[SystemCoreMeta])
def system_core_meta():
    return [
        SystemCoreMeta(
            entity=k,
            locked_columns=v["locked"],
            editable_system=v["editable"],
            description=v["description"],
        )
        for k, v in SYSTEM_CORE.items()
    ]


@router.get("/definitions", response_model=list[CustomFieldDefOut])
def list_defs(entity: str | None = None, db: Session = Depends(get_db)):
    q = db.query(CustomFieldDefinition)
    if entity:
        q = q.filter(CustomFieldDefinition.entity == entity)
    return q.order_by(CustomFieldDefinition.sort_order, CustomFieldDefinition.id).all()


@router.post("/definitions", response_model=CustomFieldDefOut)
def create_def(payload: CustomFieldDefIn, db: Session = Depends(get_db)):
    # protect against colliding with system core names
    core = SYSTEM_CORE.get(payload.entity, {})
    locked = set(core.get("locked", []) + core.get("editable", []))
    if payload.field_key in locked:
        raise HTTPException(400, f"Поле '{payload.field_key}' занято системным ядром")
    row = CustomFieldDefinition(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.put("/definitions/{item_id}", response_model=CustomFieldDefOut)
def update_def(item_id: int, payload: CustomFieldDefIn, db: Session = Depends(get_db)):
    row = db.get(CustomFieldDefinition, item_id)
    if not row:
        raise HTTPException(404)
    for k, v in payload.model_dump().items():
        setattr(row, k, v)
    db.commit()
    db.refresh(row)
    return row


@router.delete("/definitions/{item_id}")
def delete_def(item_id: int, db: Session = Depends(get_db)):
    row = db.get(CustomFieldDefinition, item_id)
    if not row:
        raise HTTPException(404)
    db.query(CustomFieldValue).filter(
        CustomFieldValue.entity == row.entity, CustomFieldValue.field_key == row.field_key
    ).delete()
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.post("/values", response_model=CustomFieldValueOut)
def upsert_value(payload: CustomFieldValueIn, db: Session = Depends(get_db)):
    set_custom_fields(db, payload.entity, payload.record_id, {payload.field_key: payload.value})
    db.commit()
    row = (
        db.query(CustomFieldValue)
        .filter(
            CustomFieldValue.entity == payload.entity,
            CustomFieldValue.record_id == payload.record_id,
            CustomFieldValue.field_key == payload.field_key,
        )
        .one()
    )
    return row
