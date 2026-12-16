"""Seed named transform rules bound to internal workbook sheet tables."""

from __future__ import annotations

from sqlalchemy.orm import Session, joinedload

from app.models.entities import SpreadsheetSheet, SpreadsheetWorkbook, TransformRule
from app.services.sheet_tables import records_to_sheet_payload


def ensure_etl_demo(db: Session) -> None:
    if db.query(TransformRule).count() > 0:
        return

    sales_wb = (
        db.query(SpreadsheetWorkbook)
        .options(joinedload(SpreadsheetWorkbook.sheets))
        .filter(SpreadsheetWorkbook.entity == "sales", SpreadsheetWorkbook.is_system.is_(True))
        .one_or_none()
    )
    if not sales_wb:
        return

    def upsert_sheet(key: str, name: str, columns: list[str], rows: list[dict], order: int) -> SpreadsheetSheet:
        existing = next((s for s in sales_wb.sheets if s.sheet_key == key), None)
        payload = records_to_sheet_payload(name, key, columns, rows, order=order)
        if existing:
            existing.payload_json = payload
            existing.name = name
            existing.order_index = order
            db.add(existing)
            db.commit()
            db.refresh(existing)
            return existing
        sheet = SpreadsheetSheet(
            workbook_id=sales_wb.id,
            sheet_key=key,
            name=name,
            order_index=order,
            is_system=False,
            status=0,
            payload_json=payload,
        )
        db.add(sheet)
        db.commit()
        db.refresh(sheet)
        return sheet

    sales_demo = upsert_sheet(
        "etl-sales-demo",
        "ETL · Продажи",
        ["Период", "Продукт", "Регион", "Сумма", "Клиент"],
        [
            {"Период": "2025-01", "Продукт": "PIPE-110", "Регион": "Урал", "Сумма": 1197000, "Клиент": "УралПластТорг"},
            {"Период": "2025-01", "Продукт": "SHEET-PP", "Регион": "Сибирь", "Сумма": 1444000, "Клиент": "СибСтрой"},
            {"Период": "2025-02", "Продукт": "PIPE-110", "Регион": "урал", "Сумма": 1363000, "Клиент": "УралПластТорг"},
            {"Период": "2025-02", "Продукт": "COMP-PE", "Регион": "Сибирь", "Сумма": 1817000, "Клиент": "СибСтрой"},
            {"Период": "2025-03", "Продукт": "PROF-PVC", "Регион": "Урал", "Сумма": 2210000, "Клиент": "УралПластТорг"},
        ],
        order=40,
    )
    regions = upsert_sheet(
        "etl-regions",
        "Справочник регионов",
        ["Регион", "ФО", "Менеджер"],
        [
            {"Регион": "Урал", "ФО": "УрФО", "Менеджер": "Иванов"},
            {"Регион": "Сибирь", "ФО": "СФО", "Менеджер": "Петрова"},
            {"Регион": "Центр", "ФО": "ЦФО", "Менеджер": "Сидоров"},
        ],
        order=41,
    )
    drivers = upsert_sheet(
        "etl-drivers",
        "Драйвер складов",
        ["Регион", "Склад", "Доля"],
        [
            {"Регион": "Урал", "Склад": "WH-RAW", "Доля": 60},
            {"Регион": "Урал", "Склад": "WH-FG", "Доля": 40},
            {"Регион": "Сибирь", "Склад": "WH-RAW", "Доля": 55},
            {"Регион": "Сибирь", "Склад": "WH-FG", "Доля": 45},
        ],
        order=42,
    )

    primary = f"sheet:{sales_demo.id}"
    lookup = f"sheet:{regions.id}"
    driver = f"sheet:{drivers.id}"

    rules = [
        TransformRule(
            name="Нормализация региона + ФО",
            tool_id=1,
            enabled=True,
            order_index=1,
            config_json={
                "mode": "vlookup",
                "keys": [{"k1": "Регион", "k2": "Регион", "exact": False, "synonyms": [{"a": "урал", "b": "Урал"}]}],
                "pullCols": ["ФО", "Менеджер"],
                "unmatchedAction": "keep",
            },
            bindings_json={"primarySourceId": primary, "lookupSourceId": lookup},
        ),
        TransformRule(
            name="Мэппинг кодов продуктов",
            tool_id=3,
            enabled=True,
            order_index=2,
            config_json={
                "sourceCol": "Продукт",
                "rules": [
                    {"src": "PIPE-110", "target": "Труба ПЭ 110"},
                    {"src": "SHEET-PP", "target": "Лист ПП"},
                    {"src": "COMP-PE", "target": "Компаунд ПЭ"},
                    {"src": "PROF-PVC", "target": "Профиль ПВХ"},
                ],
            },
            bindings_json={"primarySourceId": primary},
        ),
        TransformRule(
            name="Сплит суммы по складам",
            tool_id=2,
            enabled=False,
            order_index=3,
            config_json={
                "keys": [{"k1": "Регион", "k2": "Регион"}],
                "sumCol": "Сумма",
                "driverCol": "Доля",
                "carryCols": ["Склад", "Доля"],
                "addFormula": True,
            },
            bindings_json={"primarySourceId": primary, "lookupSourceId": driver},
        ),
        TransformRule(
            name="Переоценка ×1.05",
            tool_id=8,
            enabled=False,
            order_index=4,
            config_json={"sumCol": "Сумма", "rate": 1.05},
            bindings_json={"primarySourceId": primary},
        ),
    ]
    for r in rules:
        db.add(r)
    db.commit()
