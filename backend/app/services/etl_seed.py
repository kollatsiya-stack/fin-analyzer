"""Demo sources + transform rules for Mapping/ETL section."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.entities import DataSource, TransformRule
from app.services.versions import hash_payload


def ensure_etl_demo(db: Session) -> None:
    if db.query(DataSource).count() > 0:
        return

    sales = [
        {"Период": "2025-01", "Продукт": "PIPE-110", "Регион": "Урал", "Сумма": 1197000, "Клиент": "УралПластТорг"},
        {"Период": "2025-01", "Продукт": "SHEET-PP", "Регион": "Сибирь", "Сумма": 1444000, "Клиент": "СибСтрой"},
        {"Период": "2025-02", "Продукт": "PIPE-110", "Регион": "урал", "Сумма": 1363000, "Клиент": "УралПластТорг"},
        {"Период": "2025-02", "Продукт": "COMP-PE", "Регион": "Сибирь", "Сумма": 1817000, "Клиент": "СибСтрой"},
        {"Период": "2025-03", "Продукт": "PROF-PVC", "Регион": "Урал", "Сумма": 2210000, "Клиент": "УралПластТорг"},
    ]
    regions = [
        {"Регион": "Урал", "ФО": "УрФО", "Менеджер": "Иванов"},
        {"Регион": "Сибирь", "ФО": "СФО", "Менеджер": "Петрова"},
    ]
    drivers = [
        {"Регион": "Урал", "Склад": "WH-RAW", "Доля": 60},
        {"Регион": "Урал", "Склад": "WH-FG", "Доля": 40},
        {"Регион": "Сибирь", "Склад": "WH-RAW", "Доля": 55},
        {"Регион": "Сибирь", "Склад": "WH-FG", "Доля": 45},
    ]
    postings = [
        {"Дата": "15.01.2025", "Операция": "Отгрузка", "Сумма": 100000, "Субконто Дт": "Клиент А", "Субконто Кт": "Выручка"},
        {"Дата": "20.01.2025", "Операция": "Оплата", "Сумма": 100000, "Субконто Дт": "Банк", "Субконто Кт": "Клиент А"},
        {"Дата": "44927", "Операция": "Отгрузка", "Сумма": 50000, "Субконто Дт": "Клиент Б", "Субконто Кт": "Выручка"},
    ]

    def add(name: str, type_: str, data: list, primary: bool = False, origin: str = "seed") -> DataSource:
        cols = list(data[0].keys()) if data else []
        row = DataSource(
            name=name,
            type=type_,
            columns_json=cols,
            data_json=data,
            origin=origin,
            meta_json={},
            content_hash=hash_payload({"columns": cols, "data": data}),
            is_primary=primary,
        )
        db.add(row)
        db.flush()
        return row

    s_sales = add("Продажи demo", "excel", sales, primary=True)
    s_reg = add("Справочник регионов", "excel", regions)
    s_drv = add("Драйвер складов", "excel", drivers)
    s_ops = add("Операции (проводки)", "excel", postings)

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
            bindings_json={"primarySourceId": s_sales.id, "lookupSourceId": s_reg.id},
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
            bindings_json={"primarySourceId": s_sales.id},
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
            bindings_json={"primarySourceId": s_sales.id, "lookupSourceId": s_drv.id},
        ),
        TransformRule(
            name="Проводки Дт/Кт по операции",
            tool_id=7,
            enabled=False,
            order_index=4,
            config_json={
                "opsCol": "Операция",
                "virtRules": [
                    {"opName": "Отгрузка", "dt": "62", "ct": "90.01"},
                    {"opName": "Оплата", "dt": "51", "ct": "62"},
                ],
            },
            bindings_json={"opsSourceId": s_ops.id, "primarySourceId": s_ops.id},
        ),
        TransformRule(
            name="Переоценка ×1.05",
            tool_id=8,
            enabled=False,
            order_index=5,
            config_json={"sumCol": "Сумма", "rate": 1.05},
            bindings_json={"primarySourceId": s_sales.id},
        ),
    ]
    for r in rules:
        db.add(r)
    db.commit()
