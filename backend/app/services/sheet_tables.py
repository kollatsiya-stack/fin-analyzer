"""Convert FortuneSheet celldata ↔ tabular records for Mapping/ETL."""

from __future__ import annotations

from typing import Any


def _cell_display(cell: dict[str, Any] | None) -> Any:
    if not cell:
        return None
    m = cell.get("m")
    if m not in (None, ""):
        return m
    return cell.get("v")


def sheet_payload_to_records(payload: dict[str, Any], *, max_rows: int = 5000, max_cols: int = 64) -> tuple[list[str], list[dict[str, Any]]]:
    """Treat first non-empty row as headers; following rows as data dicts."""
    grid: dict[tuple[int, int], Any] = {}
    max_r, max_c = 0, 0
    for item in payload.get("celldata") or []:
        r, c = int(item["r"]), int(item["c"])
        if r >= max_rows or c >= max_cols:
            continue
        grid[(r, c)] = _cell_display(item.get("v") or {})
        max_r = max(max_r, r)
        max_c = max(max_c, c)

    header_row = 0
    headers: list[str] = []
    for c in range(max_c + 1):
        val = grid.get((header_row, c))
        if val is None or str(val).strip() == "":
            headers.append(f"Col{c + 1}")
        else:
            headers.append(str(val).strip())

    # drop trailing empty header names that are ColN placeholders with no data below
    while headers and headers[-1].startswith("Col"):
        c = len(headers) - 1
        if any(grid.get((r, c)) not in (None, "") for r in range(1, max_r + 1)):
            break
        headers.pop()

    rows: list[dict[str, Any]] = []
    for r in range(1, max_r + 1):
        row: dict[str, Any] = {}
        empty = True
        for c, h in enumerate(headers):
            val = grid.get((r, c))
            if val not in (None, ""):
                empty = False
            row[h] = val
        if not empty:
            rows.append(row)
    return headers, rows


def records_to_sheet_payload(
    name: str,
    sheet_key: str,
    columns: list[str],
    rows: list[dict[str, Any]],
    *,
    order: int = 0,
) -> dict[str, Any]:
    celldata: list[dict[str, Any]] = []
    for c, h in enumerate(columns):
        celldata.append({"r": 0, "c": c, "v": {"v": h, "m": str(h), "ct": {"fa": "General", "t": "g"}, "bl": 1, "bg": "#dfece8"}})
    for r_i, row in enumerate(rows, start=1):
        for c_i, h in enumerate(columns):
            val = row.get(h)
            if val is None or val == "":
                continue
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                celldata.append({"r": r_i, "c": c_i, "v": {"v": val, "m": str(val), "ct": {"fa": "General", "t": "n"}}})
            else:
                s = str(val)
                celldata.append({"r": r_i, "c": c_i, "v": {"v": s, "m": s, "ct": {"fa": "General", "t": "g"}}})
    return {
        "name": name,
        "id": sheet_key,
        "order": order,
        "status": 0,
        "row": max(40, len(rows) + 5),
        "column": max(12, len(columns) + 2),
        "celldata": celldata,
        "config": {},
    }
