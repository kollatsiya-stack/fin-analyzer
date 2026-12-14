"""Build / persist FortuneSheet workbooks (Excel-like sheets + formulas)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.models.entities import (
    BankStatement,
    CustomFieldDefinition,
    ProductionPlan,
    SalesPlan,
    ServicePayment,
    SpreadsheetSheet,
    SpreadsheetWorkbook,
    WarehouseBalance,
)
from app.services.custom_fields import SYSTEM_CORE, get_custom_map
from app.services.engine import build_finmodel

ENTITY_TITLES = {
    "sales": "Продажи",
    "production": "Производство",
    "warehouse": "Склад",
    "services": "Казначейство / Услуги",
    "bank": "Банковские выписки",
    "finmodel": "Финансовая модель",
}

SOURCE_COLUMNS: dict[str, list[tuple[str, str, bool]]] = {
    # (field, header_ru, locked)
    "sales": [
        ("id", "id", True),
        ("period", "Период", False),
        ("product_id", "Продукт ID", False),
        ("counterparty_id", "Контрагент ID", False),
        ("qty_plan", "Кол-во план", False),
        ("qty_fact", "Кол-во факт", False),
        ("price_plan", "Цена план", False),
        ("price_fact", "Цена факт", False),
        ("revenue_plan", "Выручка план", True),
        ("revenue_fact", "Выручка факт", True),
        ("scenario", "Сценарий", False),
        ("notes", "Примечание", False),
    ],
    "production": [
        ("id", "id", True),
        ("period", "Период", False),
        ("product_id", "Продукт ID", False),
        ("warehouse_id", "Склад ID", False),
        ("qty_plan", "Выпуск план", False),
        ("qty_fact", "Выпуск факт", False),
        ("raw_plan", "Сырьё план", True),
        ("raw_fact", "Сырьё факт", True),
        ("scenario", "Сценарий", False),
        ("notes", "Примечание", False),
    ],
    "warehouse": [
        ("id", "id", True),
        ("period", "Период", False),
        ("warehouse_id", "Склад ID", False),
        ("material_id", "Сырьё ID", False),
        ("item_kind", "Тип", False),
        ("opening", "Начало", False),
        ("income", "Приход", False),
        ("expense", "Расход", False),
        ("ending_calc", "Конец расчёт", True),
        ("ending_fact", "Конец факт", False),
        ("variance", "Отклонение", True),
        ("is_anomaly", "Аномалия", True),
        ("notes", "Примечание", False),
    ],
    "services": [
        ("id", "id", True),
        ("period", "Период", False),
        ("service_name", "Услуга", False),
        ("counterparty_id", "Контрагент ID", False),
        ("amount", "Сумма", False),
        ("payment_status_id", "Статус оплаты", False),
        ("service_status_id", "Статус оказания", False),
        ("bank_confirmed", "Банк OK", True),
        ("routing", "Маршрут", True),
        ("notes", "Примечание", False),
    ],
    "bank": [
        ("id", "id", True),
        ("doc_date", "Дата", False),
        ("doc_number", "Номер", False),
        ("counterparty_id", "Контрагент ID", False),
        ("counterparty_name", "Контрагент", False),
        ("amount", "Сумма", False),
        ("direction", "Направление", False),
        ("purpose", "Назначение", False),
        ("payment_status_id", "Статус оплаты", False),
        ("matched_service_id", "Услуга ID", False),
        ("is_confirmed", "Подтверждено", True),
        ("notes", "Примечание", False),
    ],
}


def _cell(value: Any, *, formula: str | None = None, locked: bool = False, bg: str | None = None, bold: bool = False) -> dict[str, Any]:
    if value is None:
        value = ""
    # FortuneSheet requires `m` (display) to be a string; numeric `m` renders blank.
    if isinstance(value, bool):
        raw: Any = value
        display = "TRUE" if value else "FALSE"
        ctype = {"fa": "General", "t": "b"}
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        raw = float(value) if not isinstance(value, int) else value
        if isinstance(raw, float) and raw.is_integer():
            raw = int(raw)
            display = str(raw)
        elif isinstance(raw, float):
            display = f"{raw:.6f}".rstrip("0").rstrip(".")
        else:
            display = str(raw)
        ctype = {"fa": "General", "t": "n"}
    else:
        raw = str(value)
        display = str(value)
        ctype = {"fa": "General", "t": "g"}
    cell: dict[str, Any] = {"v": raw, "m": display, "ct": ctype}
    if formula:
        cell["f"] = formula if formula.startswith("=") else f"={formula}"
    if locked:
        cell["lo"] = 1
        cell["bg"] = bg or "#efe8da"
    elif bg:
        cell["bg"] = bg
    if bold:
        cell["bl"] = 1
    return cell


def _sheet(
    name: str,
    sheet_key: str,
    order: int,
    celldata: list[dict[str, Any]],
    *,
    col_readonly: dict[str, int] | None = None,
    status: int = 0,
    color: str | None = None,
    rows: int = 60,
    cols: int = 26,
    is_system: bool = False,
) -> dict[str, Any]:
    config: dict[str, Any] = {}
    if col_readonly:
        config["colReadOnly"] = col_readonly
    payload = {
        "name": name,
        "id": sheet_key,
        "order": order,
        "status": status,
        "row": rows,
        "column": cols,
        "celldata": celldata,
        "config": config,
        "scrollTop": 0,
        "scrollLeft": 0,
    }
    if color:
        payload["color"] = color
    return {"meta": {"is_system": is_system}, "payload": payload}


def _col_letter(idx: int) -> str:
    s = ""
    n = idx
    while True:
        s = chr(65 + (n % 26)) + s
        n = n // 26 - 1
        if n < 0:
            break
    return s


def _load_source_rows(db: Session, entity: str) -> list[dict[str, Any]]:
    model_map = {
        "sales": SalesPlan,
        "production": ProductionPlan,
        "warehouse": WarehouseBalance,
        "services": ServicePayment,
        "bank": BankStatement,
    }
    model = model_map[entity]
    rows = db.query(model).order_by(model.id).all()
    ids = [r.id for r in rows]
    cmap = get_custom_map(db, entity, ids)
    out: list[dict[str, Any]] = []
    for r in rows:
        data = {c.name: getattr(r, c.name) for c in r.__table__.columns}
        for k, v in data.items():
            if hasattr(v, "isoformat"):
                data[k] = v.isoformat()[:10]
        data["custom_fields"] = cmap.get(r.id, {})
        out.append(data)
    return out


def build_source_workbook_sheets(db: Session, entity: str) -> list[dict[str, Any]]:
    cols_meta = SOURCE_COLUMNS[entity]
    custom_defs = (
        db.query(CustomFieldDefinition)
        .filter(CustomFieldDefinition.entity == entity, CustomFieldDefinition.is_active.is_(True))
        .order_by(CustomFieldDefinition.sort_order, CustomFieldDefinition.id)
        .all()
    )
    headers = [(h, locked) for _, h, locked in cols_meta] + [(d.label, False) for d in custom_defs]
    fields = [f for f, _, _ in cols_meta] + [f"cf:{d.field_key}" for d in custom_defs]
    locked_idx = {i: 1 for i, (_, locked) in enumerate(headers) if locked}

    rows = _load_source_rows(db, entity)
    celldata: list[dict[str, Any]] = []
    # header
    for c, (header, locked) in enumerate(headers):
        celldata.append({"r": 0, "c": c, "v": _cell(header, locked=True, bold=True, bg="#dfece8")})

    for r_i, row in enumerate(rows, start=1):
        for c_i, field in enumerate(fields):
            locked = bool(locked_idx.get(c_i))
            if field.startswith("cf:"):
                val = (row.get("custom_fields") or {}).get(field[3:])
            else:
                val = row.get(field)
            bg = None
            if entity == "warehouse" and field == "is_anomaly" and val:
                bg = "#f8d7d4"
            if entity == "warehouse" and field == "variance" and row.get("is_anomaly"):
                bg = "#f8d7d4"
            celldata.append({"r": r_i, "c": c_i, "v": _cell(val, locked=locked, bg=bg)})

    # formula helper sheet
    n = len(rows)
    qty_plan_c = next((i for i, f in enumerate(fields) if f in ("qty_plan", "amount")), None)
    analysis: list[dict[str, Any]] = [
        {"r": 0, "c": 0, "v": _cell("Показатель", locked=True, bold=True, bg="#dfece8")},
        {"r": 0, "c": 1, "v": _cell("Формула / значение", locked=True, bold=True, bg="#dfece8")},
        {"r": 1, "c": 0, "v": _cell("Строк данных")},
        {"r": 1, "c": 1, "v": _cell(n, formula=f"=COUNTA(Данные!A2:A{max(n + 1, 2)})")},
    ]
    if qty_plan_c is not None:
        letter = _col_letter(qty_plan_c)
        analysis.extend(
            [
                {"r": 2, "c": 0, "v": _cell("Сумма (план/сумма)")},
                {
                    "r": 2,
                    "c": 1,
                    "v": _cell(0, formula=f"=SUM(Данные!{letter}2:{letter}{max(n + 1, 2)})"),
                },
                {"r": 3, "c": 0, "v": _cell("Среднее")},
                {
                    "r": 3,
                    "c": 1,
                    "v": _cell(0, formula=f"=IFERROR(AVERAGE(Данные!{letter}2:{letter}{max(n + 1, 2)}),0)"),
                },
            ]
        )
    analysis.extend(
        [
            {"r": 5, "c": 0, "v": _cell("Подсказка", bold=True)},
            {
                "r": 5,
                "c": 1,
                "v": _cell("Добавляйте листы (+), формулы (=A1*B1). Системные колонки защищены."),
            },
        ]
    )

    core = SYSTEM_CORE.get(entity, {})
    legend = [
        {"r": 0, "c": 0, "v": _cell("Зона", locked=True, bold=True, bg="#dfece8")},
        {"r": 0, "c": 1, "v": _cell("Описание", locked=True, bold=True, bg="#dfece8")},
        {"r": 1, "c": 0, "v": _cell("Системное ядро", bg="#efe8da")},
        {"r": 1, "c": 1, "v": _cell(", ".join(core.get("locked", [])) or "—")},
        {"r": 2, "c": 0, "v": _cell("Редактируемые системные", bg="#eef7f4")},
        {"r": 2, "c": 1, "v": _cell(", ".join(core.get("editable", [])) or "—")},
        {"r": 3, "c": 0, "v": _cell("Свободная зона")},
        {"r": 3, "c": 1, "v": _cell("custom_fields + любые новые колонки/листы/формулы пользователя")},
        {"r": 5, "c": 0, "v": _cell(core.get("description", ""))},
    ]

    return [
        _sheet(
            "Данные",
            "data",
            0,
            celldata,
            col_readonly={str(k): 1 for k in locked_idx},
            status=1,
            is_system=True,
            color="#0f7a6c",
            rows=max(80, len(rows) + 20),
            cols=max(26, len(headers) + 4),
        ),
        _sheet("Анализ", "analysis", 1, analysis, status=0, is_system=True, color="#c46b2b"),
        _sheet("Правила", "rules", 2, legend, status=0, is_system=True),
    ]


def build_finmodel_workbook_sheets(
    db: Session, period_from: str = "2025-01", period_to: str = "2025-06", scenario: str = "base"
) -> list[dict[str, Any]]:
    data = build_finmodel(db, period_from, period_to, scenario)

    def table_sheet(name: str, key: str, order: int, headers: list[str], rows: list[dict[str, Any]], status: int = 0) -> dict[str, Any]:
        celldata: list[dict[str, Any]] = []
        for c, h in enumerate(headers):
            celldata.append({"r": 0, "c": c, "v": _cell(h, locked=True, bold=True, bg="#dfece8")})
        for r_i, row in enumerate(rows, start=1):
            for c_i, h in enumerate(headers):
                celldata.append({"r": r_i, "c": c_i, "v": _cell(row.get(h), locked=True)})
        # totals with formulas for numeric columns (precompute v so UI shows value before calc)
        if rows:
            total_r = len(rows) + 1
            celldata.append({"r": total_r, "c": 0, "v": _cell("ИТОГО", bold=True, locked=True, bg="#efe8da")})
            for c_i, h in enumerate(headers[1:], start=1):
                sample = rows[0].get(h)
                if isinstance(sample, (int, float)) and not isinstance(sample, bool):
                    letter = _col_letter(c_i)
                    total = sum(
                        float(r.get(h) or 0)
                        for r in rows
                        if isinstance(r.get(h), (int, float)) and not isinstance(r.get(h), bool)
                    )
                    celldata.append(
                        {
                            "r": total_r,
                            "c": c_i,
                            "v": _cell(
                                total,
                                formula=f"=SUM({letter}2:{letter}{len(rows) + 1})",
                                locked=True,
                                bold=True,
                                bg="#efe8da",
                            ),
                        }
                    )
        return _sheet(name, key, order, celldata, status=status, is_system=True, rows=max(40, len(rows) + 10), cols=max(16, len(headers) + 2))

    pnl_headers = [
        "period",
        "revenue_plan",
        "revenue_fact",
        "cogs_plan",
        "cogs_fact",
        "opex_plan",
        "opex_fact",
        "ebit_plan",
        "ebit_fact",
        "supplier_ar",
    ]
    cf_headers = ["period", "inflow", "outflow", "net", "services_paid", "services_pending_cash"]
    raw_headers = [
        "period",
        "material",
        "opening",
        "income",
        "used_from_output",
        "ending_calc",
        "ending_fact",
        "variance",
    ]
    ar_headers = ["period", "service_name", "counterparty", "amount", "routing", "bank_confirmed"]
    pf_headers = ["period", "metric", "plan", "fact", "variance"]

    calc_cells = [
        {"r": 0, "c": 0, "v": _cell("Сценарий", bold=True, bg="#dfece8", locked=True)},
        {"r": 0, "c": 1, "v": _cell(scenario)},
        {"r": 1, "c": 0, "v": _cell("Период с", locked=True, bg="#dfece8")},
        {"r": 1, "c": 1, "v": _cell(period_from)},
        {"r": 2, "c": 0, "v": _cell("Период по", locked=True, bg="#dfece8")},
        {"r": 2, "c": 1, "v": _cell(period_to)},
        {"r": 4, "c": 0, "v": _cell("Выручка факт (из P&L)", locked=True)},
        {"r": 4, "c": 1, "v": _cell(data["totals"].get("revenue_fact", 0), formula="=SUM('P&L'!C2:C100)")},
        {"r": 5, "c": 0, "v": _cell("EBIT факт", locked=True)},
        {"r": 5, "c": 1, "v": _cell(data["totals"].get("ebit_fact", 0), formula="=SUM('P&L'!I2:I100)")},
        {"r": 6, "c": 0, "v": _cell("Маржа %", locked=True)},
        {"r": 6, "c": 1, "v": _cell(0, formula="=IFERROR(B6/B5,0)")},
        {"r": 8, "c": 0, "v": _cell("Свободный лист формул — считайте свои KPI", bold=True)},
    ]

    return [
        table_sheet("P&L", "pnl", 0, pnl_headers, data["pnl"], status=1),
        table_sheet("Cashflow", "cashflow", 1, cf_headers, data["cashflow"]),
        table_sheet("Сырьё", "raw", 2, raw_headers, data["raw_balance"]),
        table_sheet("ДЗ услуг", "ar", 3, ar_headers, data["unpaid_service_ar"]),
        table_sheet("План-Факт", "planfact", 4, pf_headers, data["plan_fact"]),
        _sheet("KPI / Формулы", "kpi", 5, calc_cells, status=0, is_system=True, color="#c46b2b"),
    ]


def sheets_to_fortune(sheet_defs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [s["payload"] for s in sheet_defs]


def persist_workbook(db: Session, entity: str, name: str, sheet_defs: list[dict[str, Any]]) -> SpreadsheetWorkbook:
    wb = db.query(SpreadsheetWorkbook).filter(SpreadsheetWorkbook.entity == entity).one_or_none()
    if not wb:
        wb = SpreadsheetWorkbook(entity=entity, name=name)
        db.add(wb)
        db.flush()
    else:
        wb.name = name
        wb.updated_at = datetime.utcnow()
        # Hard-clear existing sheets (SQLite unique constraints need deletes committed/flushed)
    db.query(SpreadsheetSheet).filter(SpreadsheetSheet.workbook_id == wb.id).delete()
    db.flush()

    for sd in sheet_defs:
        payload = sd["payload"]
        db.add(
            SpreadsheetSheet(
                workbook_id=wb.id,
                sheet_key=str(payload.get("id") or uuid.uuid4()),
                name=payload["name"],
                order_index=int(payload.get("order") or 0),
                is_system=bool(sd.get("meta", {}).get("is_system")),
                color=payload.get("color"),
                status=int(payload.get("status") or 0),
                payload_json=payload,
            )
        )
    db.commit()
    db.refresh(wb)
    return wb


def workbook_to_fortune(wb: SpreadsheetWorkbook) -> dict[str, Any]:
    sheets = sorted(wb.sheets, key=lambda s: s.order_index)
    return {
        "id": wb.id,
        "entity": wb.entity,
        "name": wb.name,
        "locale": wb.locale,
        "updated_at": wb.updated_at.isoformat() if wb.updated_at else None,
        "sheets": [s.payload_json for s in sheets],
        "sheet_meta": [
            {
                "sheet_key": s.sheet_key,
                "name": s.name,
                "order_index": s.order_index,
                "is_system": s.is_system,
                "status": s.status,
            }
            for s in sheets
        ],
    }


def save_fortune_sheets(db: Session, entity: str, sheets: list[dict[str, Any]]) -> SpreadsheetWorkbook:
    wb = db.query(SpreadsheetWorkbook).filter(SpreadsheetWorkbook.entity == entity).one_or_none()
    if not wb:
        wb = SpreadsheetWorkbook(entity=entity, name=ENTITY_TITLES.get(entity, entity))
        db.add(wb)
        db.flush()
    else:
        db.query(SpreadsheetSheet).filter(SpreadsheetSheet.workbook_id == wb.id).delete()
        db.flush()

    # preserve is_system flags by sheet name heuristics / previous keys
    for i, payload in enumerate(sheets):
        key = str(payload.get("id") or f"sheet-{i}")
        name = payload.get("name") or f"Лист{i + 1}"
        system_names = {"Данные", "Анализ", "Правила", "P&L", "Cashflow", "Сырьё", "ДЗ услуг", "План-Факт"}
        is_system = name in system_names or key in {"data", "analysis", "rules", "pnl", "cashflow", "raw", "ar", "planfact"}
        normalized = dict(payload)
        normalized["id"] = key
        normalized["order"] = payload.get("order", i)
        # Prefer celldata for compact storage; drop heavy runtime `data` matrix if both present
        if normalized.get("celldata") and normalized.get("data"):
            # keep both if needed by FortuneSheet; strip data to reduce size when celldata exists
            # FortuneSheet onChange often returns `data` matrix — convert is handled client-side
            pass
        db.add(
            SpreadsheetSheet(
                workbook_id=wb.id,
                sheet_key=key,
                name=name,
                order_index=int(normalized.get("order") or i),
                is_system=is_system,
                color=normalized.get("color"),
                status=int(normalized.get("status") or 0),
                payload_json=normalized,
            )
        )
    wb.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(wb)
    return wb


def ensure_workbook(
    db: Session,
    entity: str,
    *,
    force_rebuild: bool = False,
    keep_user_sheets: bool = True,
    period_from: str = "2025-01",
    period_to: str = "2025-06",
    scenario: str = "base",
) -> SpreadsheetWorkbook:
    wb = (
        db.query(SpreadsheetWorkbook)
        .options(joinedload(SpreadsheetWorkbook.sheets))
        .filter(SpreadsheetWorkbook.entity == entity)
        .one_or_none()
    )
    if wb and not force_rebuild and wb.sheets:
        return wb

    if entity == "finmodel":
        defs = build_finmodel_workbook_sheets(db, period_from, period_to, scenario)
    else:
        defs = build_source_workbook_sheets(db, entity)

    if wb and force_rebuild and keep_user_sheets:
        system_keys = {str(d["payload"].get("id")) for d in defs}
        system_names = {str(d["payload"].get("name")) for d in defs}
        user_payloads = [
            s.payload_json
            for s in wb.sheets
            if not s.is_system
            and s.sheet_key not in system_keys
            and s.name not in system_names
        ]
        user_defs = [
            {
                "meta": {"is_system": False},
                "payload": {**p, "id": str(p.get("id") or f"user-{i}"), "order": len(defs) + i, "status": 0},
            }
            for i, p in enumerate(user_payloads)
        ]
        defs = defs + user_defs

    return persist_workbook(db, entity, ENTITY_TITLES.get(entity, entity), defs)


def ensure_all_workbooks(db: Session) -> None:
    for entity in ("sales", "production", "warehouse", "services", "bank", "finmodel"):
        ensure_workbook(db, entity)
