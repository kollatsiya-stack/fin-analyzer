"""Numeric/date helpers ported from TurboHub parse.js."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any


def parse_numeric(val: Any) -> float:
    if val is None or val == "":
        return 0.0
    if isinstance(val, bool):
        return float(val)
    if isinstance(val, (int, float)):
        return float(val) if val == val else 0.0  # NaN check
    s = str(val).strip().replace("\xa0", "").replace(" ", "")
    if not s:
        return 0.0
    has_comma = "," in s
    has_dot = "." in s
    if has_comma and has_dot:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif has_comma:
        s = s.replace(",", ".")
    elif has_dot and s.count(".") > 1:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return 0.0


def round_money(n: Any) -> float:
    return round(float(n) + 1e-12, 2)


def norm(value: Any) -> str:
    return str(value if value is not None else "").strip().lower()


def cell_text(row: dict[str, Any], col: str) -> str:
    return str(row.get(col) if row.get(col) is not None else "").strip()


def columns_from_data(data: list[dict[str, Any]]) -> list[str]:
    seen: set[str] = set()
    cols: list[str] = []
    for row in data:
        for key in row:
            if key not in seen:
                seen.add(key)
                cols.append(key)
    return cols


def match_condition(cell_val: Any, op: str, search_val: Any) -> bool:
    cell = norm(cell_val)
    search = norm(search_val)
    if op == "содержит":
        return search in cell
    if op == "не содержит":
        return search not in cell
    if op == "равно":
        return cell == search
    if op == "не равно":
        return cell != search
    return False


def eval_rule_group(row: dict[str, Any], rules: list[dict[str, Any]]) -> bool:
    valid = [r for r in rules if r.get("col") and str(r.get("val", "")).strip() != ""]
    if not valid:
        return False
    acc = False
    for idx, rule in enumerate(valid):
        matched = match_condition(row.get(rule["col"]), rule.get("op", "равно"), rule.get("val"))
        if idx == 0:
            acc = matched
        elif rule.get("logic") == "OR":
            acc = acc or matched
        else:
            acc = acc and matched
    return acc


def composite_key(row: dict[str, Any], fields: list[str]) -> str:
    return "|||".join(norm(row.get(f)) for f in fields)


def to_date_key(val: Any) -> str | None:
    """Normalize various date inputs to YYYY-MM-DD (UTC calendar)."""
    if val is None or val == "":
        return None
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    if isinstance(val, (int, float)):
        # Excel serial
        serial = int(val)
        if serial > 20000:
            base = date(1899, 12, 30)
            return (base + timedelta(days=serial)).isoformat()
        return None
    s = str(val).strip()
    # DD.MM.YYYY[+time]
    m = re.match(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            return None
    # ISO
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    # Excel serial as string
    if re.fullmatch(r"\d{5}", s):
        serial = int(s)
        base = date(1899, 12, 30)
        return (base + timedelta(days=serial)).isoformat()
    return None
