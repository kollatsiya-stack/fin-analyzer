"""Build / persist FortuneSheet workbooks (Excel-like sheets + formulas)."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.orm import Session, joinedload

from app.models.entities import (
    BankStatement,
    CustomFieldDefinition,
    ProductionPlan,
    SalesPlan,
    ServicePayment,
    SpreadsheetCrossRef,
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


EXTREF_RE = re.compile(
    r"""^=?\s*EXTREF\(\s*(\d+)\s*,\s*["']([^"']+)["']\s*,\s*["']([A-Za-z]+\d+)["']\s*\)\s*$""",
    re.IGNORECASE,
)
SYSTEM_SHEET_NAMES = {"Данные", "Анализ", "Правила", "P&L", "Cashflow", "Сырьё", "ДЗ услуг", "План-Факт", "KPI / Формулы"}
SYSTEM_SHEET_KEYS = {"data", "analysis", "rules", "pnl", "cashflow", "raw", "ar", "planfact", "kpi"}


def sheets_to_fortune(sheet_defs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [s["payload"] for s in sheet_defs]


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9а-яА-Я_-]+", "-", name.strip().lower())
    base = re.sub(r"-+", "-", base).strip("-") or "book"
    return base[:48]


def a1_to_rc(a1: str) -> tuple[int, int]:
    m = re.fullmatch(r"([A-Za-z]+)(\d+)", a1.strip())
    if not m:
        raise ValueError(f"Некорректная ячейка: {a1}")
    col_s, row_s = m.group(1).upper(), m.group(2)
    col = 0
    for ch in col_s:
        col = col * 26 + (ord(ch) - 64)
    return int(row_s) - 1, col - 1


def rc_to_a1(row: int, col: int) -> str:
    return f"{_col_letter(col)}{row + 1}"


def blank_sheet_defs(name: str = "Лист1") -> list[dict[str, Any]]:
    cells = [
        {"r": 0, "c": 0, "v": _cell("Новая книга", bold=True, bg="#dfece8")},
        {"r": 1, "c": 0, "v": _cell("Вводите значения и формулы; кнопка «Ссылка на книгу» вставит =EXTREF(...)")},
    ]
    return [_sheet(name, "sheet1", 0, cells, status=1, is_system=False)]


def replace_sheets(db: Session, wb: SpreadsheetWorkbook, sheet_defs: list[dict[str, Any]]) -> None:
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


def persist_system_workbook(
    db: Session, entity: str, name: str, sheet_defs: list[dict[str, Any]]
) -> SpreadsheetWorkbook:
    wb = (
        db.query(SpreadsheetWorkbook)
        .filter(SpreadsheetWorkbook.entity == entity, SpreadsheetWorkbook.is_system.is_(True))
        .one_or_none()
    )
    if not wb:
        wb = SpreadsheetWorkbook(
            entity=entity,
            slug="system",
            name=name,
            is_system=True,
            sort_order=0,
        )
        db.add(wb)
        db.flush()
    else:
        wb.name = name
        wb.updated_at = datetime.utcnow()
    replace_sheets(db, wb, sheet_defs)
    db.commit()
    db.refresh(wb)
    return wb


def workbook_to_fortune(wb: SpreadsheetWorkbook) -> dict[str, Any]:
    sheets = sorted(wb.sheets, key=lambda s: s.order_index)
    refs = [
        {
            "id": r.id,
            "target_sheet_key": r.target_sheet_key,
            "target_row": r.target_row,
            "target_col": r.target_col,
            "source_workbook_id": r.source_workbook_id,
            "source_sheet": r.source_sheet,
            "source_cell": r.source_cell,
            "formula": r.formula,
            "cached_value": r.cached_value,
        }
        for r in (wb.cross_refs or [])
    ]
    return {
        "id": wb.id,
        "entity": wb.entity,
        "slug": wb.slug,
        "name": wb.name,
        "is_system": wb.is_system,
        "sort_order": wb.sort_order,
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
        "cross_refs": refs,
    }


def list_workbooks_for_entity(db: Session, entity: str) -> list[SpreadsheetWorkbook]:
    return (
        db.query(SpreadsheetWorkbook)
        .options(joinedload(SpreadsheetWorkbook.sheets))
        .filter(SpreadsheetWorkbook.entity == entity)
        .order_by(SpreadsheetWorkbook.sort_order, SpreadsheetWorkbook.id)
        .all()
    )


def list_all_workbook_summaries(db: Session) -> list[dict[str, Any]]:
    rows = (
        db.query(SpreadsheetWorkbook)
        .options(joinedload(SpreadsheetWorkbook.sheets))
        .order_by(SpreadsheetWorkbook.entity, SpreadsheetWorkbook.sort_order, SpreadsheetWorkbook.id)
        .all()
    )
    return [
        {
            "id": r.id,
            "entity": r.entity,
            "slug": r.slug,
            "name": r.name,
            "is_system": r.is_system,
            "sort_order": r.sort_order,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            "sheet_count": len(r.sheets),
            "sheets": [{"sheet_key": s.sheet_key, "name": s.name} for s in sorted(r.sheets, key=lambda x: x.order_index)],
        }
        for r in rows
    ]


def get_workbook_by_id(db: Session, workbook_id: int) -> SpreadsheetWorkbook | None:
    return (
        db.query(SpreadsheetWorkbook)
        .options(joinedload(SpreadsheetWorkbook.sheets), joinedload(SpreadsheetWorkbook.cross_refs))
        .filter(SpreadsheetWorkbook.id == workbook_id)
        .one_or_none()
    )


def create_workbook(db: Session, entity: str, name: str, *, blank: bool = True) -> SpreadsheetWorkbook:
    if entity not in ENTITY_TITLES:
        raise ValueError(f"Неизвестный раздел: {entity}")
    existing = db.query(SpreadsheetWorkbook).filter(SpreadsheetWorkbook.entity == entity).count()
    slug_base = _slugify(name)
    slug = slug_base
    n = 1
    while (
        db.query(SpreadsheetWorkbook)
        .filter(SpreadsheetWorkbook.entity == entity, SpreadsheetWorkbook.slug == slug)
        .first()
    ):
        n += 1
        slug = f"{slug_base}-{n}"
    wb = SpreadsheetWorkbook(
        entity=entity,
        slug=slug,
        name=name.strip() or f"Книга {existing + 1}",
        is_system=False,
        sort_order=existing + 1,
    )
    db.add(wb)
    db.flush()
    defs = blank_sheet_defs() if blank else blank_sheet_defs()
    # optional demo cross-ref hint on new book pointing to system book
    system = (
        db.query(SpreadsheetWorkbook)
        .filter(SpreadsheetWorkbook.entity == entity, SpreadsheetWorkbook.is_system.is_(True))
        .one_or_none()
    )
    if system:
        hint = [
            {"r": 0, "c": 0, "v": _cell("Своя книга", bold=True, bg="#dfece8")},
            {"r": 1, "c": 0, "v": _cell("Ссылка на системную книгу (пример)")},
            {
                "r": 1,
                "c": 1,
                "v": _cell(
                    "",
                    formula=f'=EXTREF({system.id},"Данные","A1")',
                ),
            },
            {"r": 2, "c": 0, "v": _cell("Используйте «Ссылка на книгу» для выбора любой ячейки")},
        ]
        # for finmodel system first sheet is P&L
        sheet_name = "P&L" if entity == "finmodel" else "Данные"
        hint[1]["v"] = _cell(f"Ссылка на «{system.name}» / {sheet_name}!A1")
        hint[2]["v"] = _cell("", formula=f'=EXTREF({system.id},"{sheet_name}","A1")')
        defs = [_sheet("Лист1", "sheet1", 0, hint, status=1, is_system=False)]
    replace_sheets(db, wb, defs)
    db.commit()
    wb = get_workbook_by_id(db, wb.id)
    assert wb
    refresh_extrefs_in_workbook(db, wb)
    return get_workbook_by_id(db, wb.id)  # type: ignore[return-value]


def rename_workbook(db: Session, workbook_id: int, name: str) -> SpreadsheetWorkbook:
    wb = get_workbook_by_id(db, workbook_id)
    if not wb:
        raise ValueError("Книга не найдена")
    wb.name = name.strip() or wb.name
    wb.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(wb)
    return wb


def delete_workbook(db: Session, workbook_id: int) -> None:
    wb = get_workbook_by_id(db, workbook_id)
    if not wb:
        raise ValueError("Книга не найдена")
    if wb.is_system:
        raise PermissionError("Системную книгу раздела удалять нельзя")
    db.query(SpreadsheetCrossRef).filter(
        (SpreadsheetCrossRef.target_workbook_id == workbook_id)
        | (SpreadsheetCrossRef.source_workbook_id == workbook_id)
    ).delete(synchronize_session=False)
    db.delete(wb)
    db.commit()


def _is_system_sheet(name: str, key: str) -> bool:
    return name in SYSTEM_SHEET_NAMES or key in SYSTEM_SHEET_KEYS


def save_fortune_sheets_by_id(db: Session, workbook_id: int, sheets: list[dict[str, Any]], name: str | None = None) -> SpreadsheetWorkbook:
    wb = get_workbook_by_id(db, workbook_id)
    if not wb:
        raise ValueError("Книга не найдена")
    if name:
        wb.name = name
    db.query(SpreadsheetSheet).filter(SpreadsheetSheet.workbook_id == wb.id).delete()
    db.flush()
    for i, payload in enumerate(sheets):
        key = str(payload.get("id") or f"sheet-{i}")
        sname = payload.get("name") or f"Лист{i + 1}"
        normalized = dict(payload)
        normalized["id"] = key
        normalized["order"] = payload.get("order", i)
        db.add(
            SpreadsheetSheet(
                workbook_id=wb.id,
                sheet_key=key,
                name=sname,
                order_index=int(normalized.get("order") or i),
                is_system=_is_system_sheet(sname, key) and wb.is_system,
                color=normalized.get("color"),
                status=int(normalized.get("status") or 0),
                payload_json=normalized,
            )
        )
    wb.updated_at = datetime.utcnow()
    db.commit()
    wb = get_workbook_by_id(db, workbook_id)
    assert wb
    sync_cross_refs_from_sheets(db, wb)
    refresh_extrefs_in_workbook(db, wb)
    from app.services.versions import snapshot_workbook

    snapshot_workbook(db, workbook_id, author="user", summary="Сохранение книги")
    return get_workbook_by_id(db, workbook_id)  # type: ignore[return-value]


def _cell_formula(cell: dict[str, Any] | None) -> str | None:
    if not cell:
        return None
    f = cell.get("f")
    return str(f).strip() if f else None


def sync_cross_refs_from_sheets(db: Session, wb: SpreadsheetWorkbook) -> None:
    db.query(SpreadsheetCrossRef).filter(SpreadsheetCrossRef.target_workbook_id == wb.id).delete()
    db.flush()
    for sheet in wb.sheets:
        for item in sheet.payload_json.get("celldata") or []:
            cell = item.get("v") or {}
            formula = _cell_formula(cell)
            if not formula:
                continue
            m = EXTREF_RE.match(formula.replace(" ", ""))
            if not m:
                # allow spaces in original
                m = EXTREF_RE.match(formula)
            if not m:
                continue
            src_id, src_sheet, src_a1 = int(m.group(1)), m.group(2), m.group(3).upper()
            db.add(
                SpreadsheetCrossRef(
                    target_workbook_id=wb.id,
                    target_sheet_key=sheet.sheet_key,
                    target_row=int(item["r"]),
                    target_col=int(item["c"]),
                    source_workbook_id=src_id,
                    source_sheet=src_sheet,
                    source_cell=src_a1,
                    formula=formula if formula.startswith("=") else f"={formula}",
                )
            )
    db.commit()


def read_cell_value(db: Session, workbook_id: int, sheet: str, a1: str) -> Any:
    wb = get_workbook_by_id(db, workbook_id)
    if not wb:
        raise ValueError("Исходная книга не найдена")
    target = None
    for s in wb.sheets:
        if s.name == sheet or s.sheet_key == sheet:
            target = s
            break
    if not target:
        raise ValueError(f"Лист «{sheet}» не найден в книге {workbook_id}")
    row, col = a1_to_rc(a1)
    for item in target.payload_json.get("celldata") or []:
        if int(item.get("r", -1)) == row and int(item.get("c", -1)) == col:
            cell = item.get("v") or {}
            if cell.get("v") is not None and cell.get("v") != "":
                return cell.get("v")
            return cell.get("m")
    return None


def resolve_extref(db: Session, source_workbook_id: int, sheet: str, a1: str) -> dict[str, Any]:
    value = read_cell_value(db, source_workbook_id, sheet, a1.upper())
    src = get_workbook_by_id(db, source_workbook_id)
    return {
        "source_workbook_id": source_workbook_id,
        "source_workbook_name": src.name if src else None,
        "source_entity": src.entity if src else None,
        "sheet": sheet,
        "cell": a1.upper(),
        "value": value,
        "formula": f'=EXTREF({source_workbook_id},"{sheet}","{a1.upper()}")',
    }


def refresh_extrefs_in_workbook(db: Session, wb: SpreadsheetWorkbook) -> SpreadsheetWorkbook:
    """Re-resolve all =EXTREF(...) cells and update cached values in payload + cross_refs."""
    changed = False
    for sheet in wb.sheets:
        payload = dict(sheet.payload_json or {})
        celldata = list(payload.get("celldata") or [])
        new_cells = []
        for item in celldata:
            cell = dict(item.get("v") or {})
            formula = _cell_formula(cell)
            if formula:
                m = EXTREF_RE.match(formula) or EXTREF_RE.match(formula.replace(" ", ""))
                if m:
                    src_id, src_sheet, src_a1 = int(m.group(1)), m.group(2), m.group(3).upper()
                    try:
                        val = read_cell_value(db, src_id, src_sheet, src_a1)
                    except Exception:  # noqa: BLE001
                        val = "#REF!"
                    cell["f"] = f'=EXTREF({src_id},"{src_sheet}","{src_a1}")'
                    cell["v"] = val if val is not None else ""
                    cell["m"] = "" if val is None else str(val)
                    cell["bg"] = cell.get("bg") or "#e8f0fe"
                    cell["ct"] = cell.get("ct") or {"fa": "General", "t": "g"}
                    changed = True
            new_cells.append({"r": item["r"], "c": item["c"], "v": cell})
        payload["celldata"] = new_cells
        sheet.payload_json = payload
        db.add(sheet)
    if changed:
        wb.updated_at = datetime.utcnow()
    db.commit()
    sync_cross_refs_from_sheets(db, get_workbook_by_id(db, wb.id))  # type: ignore[arg-type]
    # update cached_value on refs
    wb2 = get_workbook_by_id(db, wb.id)
    assert wb2
    for ref in wb2.cross_refs:
        try:
            ref.cached_value = "" if (v := read_cell_value(db, ref.source_workbook_id, ref.source_sheet, ref.source_cell)) is None else str(v)
        except Exception:  # noqa: BLE001
            ref.cached_value = "#REF!"
        db.add(ref)
    db.commit()
    return get_workbook_by_id(db, wb.id)  # type: ignore[return-value]


def sheet_preview(db: Session, workbook_id: int, sheet: str, max_rows: int = 40, max_cols: int = 16) -> dict[str, Any]:
    wb = get_workbook_by_id(db, workbook_id)
    if not wb:
        raise ValueError("Книга не найдена")
    target = next((s for s in wb.sheets if s.name == sheet or s.sheet_key == sheet), None)
    if not target:
        raise ValueError("Лист не найден")
    grid: list[list[Any]] = [[None for _ in range(max_cols)] for _ in range(max_rows)]
    for item in target.payload_json.get("celldata") or []:
        r, c = int(item["r"]), int(item["c"])
        if r < max_rows and c < max_cols:
            cell = item.get("v") or {}
            grid[r][c] = cell.get("m") if cell.get("m") not in (None, "") else cell.get("v")
    return {
        "workbook_id": workbook_id,
        "workbook_name": wb.name,
        "sheet": target.name,
        "sheet_key": target.sheet_key,
        "rows": max_rows,
        "cols": max_cols,
        "grid": grid,
        "headers": [_col_letter(i) for i in range(max_cols)],
    }


def ensure_workbook(
    db: Session,
    entity: str,
    *,
    force_rebuild: bool = False,
    keep_user_sheets: bool = True,
    period_from: str = "2025-01",
    period_to: str = "2025-06",
    scenario: str = "base",
    workbook_id: int | None = None,
) -> SpreadsheetWorkbook:
    if workbook_id:
        wb = get_workbook_by_id(db, workbook_id)
    else:
        wb = (
            db.query(SpreadsheetWorkbook)
            .options(joinedload(SpreadsheetWorkbook.sheets))
            .filter(SpreadsheetWorkbook.entity == entity, SpreadsheetWorkbook.is_system.is_(True))
            .one_or_none()
        )
        if not wb:
            wb = (
                db.query(SpreadsheetWorkbook)
                .options(joinedload(SpreadsheetWorkbook.sheets))
                .filter(SpreadsheetWorkbook.entity == entity)
                .order_by(SpreadsheetWorkbook.id)
                .first()
            )

    if wb and not force_rebuild and wb.sheets:
        return wb

    if entity == "finmodel":
        defs = build_finmodel_workbook_sheets(db, period_from, period_to, scenario)
    else:
        defs = build_source_workbook_sheets(db, entity)

    if wb and force_rebuild and keep_user_sheets and wb.is_system:
        system_keys = {str(d["payload"].get("id")) for d in defs}
        system_names = {str(d["payload"].get("name")) for d in defs}
        user_payloads = [
            s.payload_json
            for s in wb.sheets
            if not s.is_system and s.sheet_key not in system_keys and s.name not in system_names
        ]
        user_defs = [
            {
                "meta": {"is_system": False},
                "payload": {**p, "id": str(p.get("id") or f"user-{i}"), "order": len(defs) + i, "status": 0},
            }
            for i, p in enumerate(user_payloads)
        ]
        defs = defs + user_defs

    return persist_system_workbook(db, entity, ENTITY_TITLES.get(entity, entity), defs)


def ensure_all_workbooks(db: Session) -> None:
    for entity in ("sales", "production", "warehouse", "services", "bank", "finmodel"):
        ensure_workbook(db, entity)
        # seed one extra demo user book for sales if only system exists
        books = list_workbooks_for_entity(db, entity)
        if entity == "sales" and len(books) == 1:
            create_workbook(db, entity, "Продажи — сценарий Q3", blank=True)


def reset_spreadsheet_tables(engine) -> None:
    """Drop/recreate spreadsheet tables when migrating from single-book schema."""
    from app.models.entities import WorkbookVersion, WorkbookViewState

    insp = inspect(engine)
    tables = set(insp.get_table_names())
    need = False
    if "spreadsheet_workbooks" not in tables:
        need = True
    else:
        cols = {c["name"] for c in insp.get_columns("spreadsheet_workbooks")}
        if "slug" not in cols or "is_system" not in cols or "content_hash" not in cols:
            need = True
    if "spreadsheet_cross_refs" not in tables:
        need = True
    if "workbook_versions" not in tables or "workbook_view_states" not in tables:
        need = True
    if not need:
        return
    WorkbookViewState.__table__.drop(engine, checkfirst=True)
    WorkbookVersion.__table__.drop(engine, checkfirst=True)
    SpreadsheetCrossRef.__table__.drop(engine, checkfirst=True)
    SpreadsheetSheet.__table__.drop(engine, checkfirst=True)
    SpreadsheetWorkbook.__table__.drop(engine, checkfirst=True)
    SpreadsheetWorkbook.__table__.create(engine, checkfirst=True)
    SpreadsheetSheet.__table__.create(engine, checkfirst=True)
    SpreadsheetCrossRef.__table__.create(engine, checkfirst=True)
    WorkbookVersion.__table__.create(engine, checkfirst=True)
    WorkbookViewState.__table__.create(engine, checkfirst=True)
