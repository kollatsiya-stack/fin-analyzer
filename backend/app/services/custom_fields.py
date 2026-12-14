from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import CustomFieldValue

SYSTEM_CORE: dict[str, dict[str, list[str]]] = {
    "sales": {
        "locked": ["id", "revenue_plan", "revenue_fact"],
        "editable": [
            "period",
            "product_id",
            "counterparty_id",
            "qty_plan",
            "qty_fact",
            "price_plan",
            "price_fact",
            "scenario",
            "notes",
        ],
        "description": "Продажи: системное ядро (план/факт) + свободные custom_fields",
    },
    "production": {
        "locked": ["id", "raw_plan", "raw_fact"],
        "editable": ["period", "product_id", "warehouse_id", "qty_plan", "qty_fact", "scenario", "notes"],
        "description": "Производство: сырьё считается от выпуска (raw = qty × норма)",
    },
    "warehouse": {
        "locked": ["id", "ending_calc", "variance", "is_anomaly"],
        "editable": [
            "period",
            "warehouse_id",
            "material_id",
            "product_id",
            "item_kind",
            "opening",
            "income",
            "expense",
            "ending_fact",
            "notes",
        ],
        "description": "Склад: расчётный остаток vs факт, аномалии подсвечиваются",
    },
    "services": {
        "locked": ["id", "bank_confirmed", "routing", "confirmed_at"],
        "editable": [
            "period",
            "service_name",
            "counterparty_id",
            "amount",
            "payment_status_id",
            "service_status_id",
            "notes",
        ],
        "description": "Услуги: подтверждение только после банка; Оказана→расход, Не оказана→ДЗ",
    },
    "bank": {
        "locked": ["id", "is_confirmed"],
        "editable": [
            "doc_date",
            "doc_number",
            "counterparty_id",
            "counterparty_name",
            "amount",
            "direction",
            "purpose",
            "payment_status_id",
            "matched_service_id",
            "notes",
        ],
        "description": "Банковская выписка: подтверждение оплаты услуг",
    },
}


def get_custom_map(db: Session, entity: str, record_ids: list[int]) -> dict[int, dict[str, Any]]:
    if not record_ids:
        return {}
    rows = (
        db.query(CustomFieldValue)
        .filter(CustomFieldValue.entity == entity, CustomFieldValue.record_id.in_(record_ids))
        .all()
    )
    out: dict[int, dict[str, Any]] = {rid: {} for rid in record_ids}
    for r in rows:
        out.setdefault(r.record_id, {})[r.field_key] = r.value
    return out


def set_custom_fields(db: Session, entity: str, record_id: int, fields: dict[str, Any]) -> None:
    for key, val in fields.items():
        existing = (
            db.query(CustomFieldValue)
            .filter(
                CustomFieldValue.entity == entity,
                CustomFieldValue.record_id == record_id,
                CustomFieldValue.field_key == key,
            )
            .one_or_none()
        )
        text = None if val is None else str(val)
        if existing:
            existing.value = text
        else:
            db.add(CustomFieldValue(entity=entity, record_id=record_id, field_key=key, value=text))
