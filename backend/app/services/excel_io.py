"""Excel upload/parse and finmodel export."""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy.orm import Session

from app.services.engine import build_finmodel


def parse_xlsx(content: bytes) -> dict[str, Any]:
    bio = io.BytesIO(content)
    xl = pd.ExcelFile(bio)
    sheets: dict[str, Any] = {}
    for name in xl.sheet_names:
        df = xl.parse(name)
        df = df.where(pd.notnull(df), None)
        columns = [str(c) for c in df.columns.tolist()]
        rows = df.to_dict(orient="records")
        # stringify dates
        for row in rows:
            for k, v in list(row.items()):
                if hasattr(v, "isoformat"):
                    row[k] = v.isoformat()[:10]
        sheets[name] = {"columns": columns, "rows": rows, "row_count": len(rows)}
    return {"sheets": sheets, "sheet_names": list(sheets.keys())}


def apply_mapping(rows: list[dict[str, Any]], mapping: dict[str, str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        mapped: dict[str, Any] = {}
        for src, dst in mapping.items():
            if src in row:
                mapped[dst] = row[src]
        out.append(mapped)
    return out


def export_finmodel_xlsx(
    db: Session, period_from: str, period_to: str, scenario: str = "base"
) -> bytes:
    data = build_finmodel(db, period_from, period_to, scenario)
    wb = Workbook()

    # P&L
    ws = wb.active
    ws.title = "PnL"
    _write_table(
        ws,
        [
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
        ],
        data["pnl"],
    )

    ws2 = wb.create_sheet("Cashflow")
    _write_table(
        ws2,
        ["period", "inflow", "outflow", "net", "services_paid", "services_pending_cash"],
        data["cashflow"],
    )

    ws3 = wb.create_sheet("RawBalance")
    _write_table(
        ws3,
        [
            "period",
            "material",
            "opening",
            "income",
            "used_from_output",
            "ending_calc",
            "ending_fact",
            "variance",
        ],
        data["raw_balance"],
    )

    ws4 = wb.create_sheet("ServiceAR")
    _write_table(
        ws4,
        ["period", "service_name", "counterparty", "amount", "routing", "bank_confirmed"],
        data["unpaid_service_ar"],
    )

    ws5 = wb.create_sheet("PlanFact")
    _write_table(ws5, ["period", "metric", "plan", "fact", "variance"], data["plan_fact"])

    ws6 = wb.create_sheet("Totals")
    ws6.append(["metric", "value"])
    for k, v in data["totals"].items():
        ws6.append([k, v])
    ws6.append(["scenario", scenario])
    ws6.append(["exported_at", datetime.utcnow().isoformat()])

    if data["warnings"]:
        ws7 = wb.create_sheet("Warnings")
        ws7.append(["warning"])
        for w in data["warnings"]:
            ws7.append([w])
            ws7.cell(ws7.max_row, 1).fill = PatternFill("solid", fgColor="FFCCCC")

    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def _write_table(ws, headers: list[str], rows: list[dict[str, Any]]) -> None:
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append([row.get(h) for h in headers])
