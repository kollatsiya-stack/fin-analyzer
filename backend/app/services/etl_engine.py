"""TurboHub ETL tools 1..8 — Python port for on-prem MVP."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.services.etl_parse import (
    cell_text,
    columns_from_data,
    composite_key,
    eval_rule_group,
    match_condition,
    norm,
    parse_numeric,
    round_money,
)

TOOL_NAMES = {
    1: "Обогащение/объединение",
    2: "Сплитование",
    3: "Мэппинг",
    4: "Элиминация",
    5: "Агрегация",
    6: "Временные сдвиги",
    7: "Проводки",
    8: "Переоценка",
}


def _build_criteria(keys: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for k in keys:
        exact = k.get("exact", True) is not False
        syn_map: dict[str, set[str]] = {}
        if not exact:
            for pair in k.get("synonyms") or []:
                a, b = norm(pair.get("a")), norm(pair.get("b"))
                if a and b:
                    syn_map.setdefault(a, set()).add(b)
        out.append(
            {
                "k1": k["k1"],
                "k2": k["k2"],
                "exact": exact,
                "logic": "OR" if k.get("logic") == "OR" else "AND",
                "syn_map": syn_map,
            }
        )
    return out


def _pair_matches(r1: dict, r2: dict, criteria: list[dict]) -> bool:
    acc = False
    for idx, c in enumerate(criteria):
        a, b = norm(r1.get(c["k1"])), norm(r2.get(c["k2"]))
        matched = a == b if c["exact"] else (a == b or b in c["syn_map"].get(a, set()))
        if idx == 0:
            acc = matched
        elif c["logic"] == "OR":
            acc = acc or matched
        else:
            acc = acc and matched
    return acc


def merge_sources(
    source_data: list[dict],
    lookup_data: list[dict],
    keys: list[dict],
    pull_cols: list[str] | None = None,
    source_col: str | None = None,
    target_col: str | None = None,
    unmatched_action: str = "keep",
    resolutions: dict | None = None,
) -> dict[str, Any]:
    if not lookup_data:
        raise ValueError("Загрузите источник для объединения (Источник 2)")
    valid_keys = [k for k in (keys or []) if k.get("k1") and k.get("k2")]
    if not valid_keys:
        raise ValueError("Задайте критерии связи")
    clean_pulls = [c for c in (pull_cols or []) if c]
    legacy = not clean_pulls and source_col
    pulls = [source_col] if legacy else clean_pulls
    if not pulls:
        raise ValueError("Выберите хотя бы одну колонку для добавления из Источника 2")

    existing = set(source_data[0].keys()) if source_data else set()
    out_names = []
    for col in pulls:
        if legacy and target_col:
            out_names.append(target_col)
        else:
            out_names.append(f"{col} (Источник 2)" if col in existing else col)

    criteria = _build_criteria(valid_keys)
    exclude = unmatched_action == "exclude"
    all_exact_and = all(c["exact"] and (i == 0 or c["logic"] == "AND") for i, c in enumerate(criteria))

    if all_exact_and:
        k2 = [c["k2"] for c in criteria]
        k1 = [c["k1"] for c in criteria]
        index: dict[str, list] = {}
        for row in lookup_data:
            key = composite_key(row, k2)
            index.setdefault(key, []).append(row)

        def matches_of(r1: dict) -> list:
            return index.get(composite_key(r1, k1), [])
    else:

        def matches_of(r1: dict) -> list:
            return [r2 for r2 in lookup_data if _pair_matches(r1, r2, criteria)]

    data: list[dict] = []
    conflicts: list[dict] = []
    for i, r1 in enumerate(source_data):
        matches = matches_of(r1)
        if not matches:
            if not exclude:
                data.append(dict(r1))
            continue
        out = dict(r1)
        for col, out_name in zip(pulls, out_names):
            values = [m.get(col) for m in matches]
            uniq = {norm(v): v for v in values}
            if len(uniq) > 1:
                res_key = f"{i}:{out_name}"
                chosen = (resolutions or {}).get(res_key, values[0])
                out[out_name] = chosen
                conflicts.append({"row": i, "column": out_name, "candidates": list(uniq.values())})
            else:
                out[out_name] = values[0]
        data.append(out)
    return {"data": data, "conflicts": conflicts}


def apply_enrichment(source_data: list[dict], lookup_data: list[dict] | None, config: dict) -> list[dict]:
    mode = config.get("mode", "rules")
    if mode == "vlookup":
        return merge_sources(
            source_data,
            lookup_data or [],
            config.get("keys") or [],
            pull_cols=config.get("pullCols"),
            source_col=config.get("sourceCol"),
            target_col=config.get("targetCol"),
            unmatched_action=config.get("unmatchedAction", "keep"),
            resolutions=config.get("resolutions"),
        )["data"]
    target_col = config.get("targetCol")
    rules = config.get("rules") or []
    if not target_col:
        raise ValueError("Укажите имя новой колонки")
    if not rules:
        raise ValueError("Добавьте хотя бы одно правило в список")
    out = []
    for row in source_data:
        new_tag = None
        for rule in rules:
            if not rule.get("col") or not rule.get("val"):
                continue
            if match_condition(row.get(rule["col"]), rule.get("op", "содержит"), rule["val"]):
                new_tag = rule.get("tag")
                break
        nr = dict(row)
        nr[target_col] = new_tag if new_tag is not None else row.get(target_col)
        out.append(nr)
    return out


def apply_allocation(source_data: list[dict], driver_data: list[dict], config: dict) -> list[dict]:
    if not driver_data:
        raise ValueError("Загрузите базу распределения (Источник 2)")
    sum_col, driver_col = config.get("sumCol"), config.get("driverCol")
    if not sum_col or not driver_col:
        raise ValueError("Укажите колонку суммы и драйвера")
    valid_keys = [k for k in (config.get("keys") or []) if k.get("k1") and k.get("k2")]
    if not valid_keys:
        raise ValueError("Задайте хотя бы один критерий связи")
    add_formula = config.get("addFormula", True)
    carry_cols = config.get("carryCols")
    carry_all = carry_cols is None
    carry = None if carry_all else [c for c in (carry_cols or []) if c]
    formula_col = "_Формула_Расчета"

    k1 = [k["k1"] for k in valid_keys]
    k2 = [k["k2"] for k in valid_keys]
    working = source_data
    if config.get("aggregateSource"):
        groups: dict[str, dict] = {}
        for row in source_data:
            key = composite_key(row, k1)
            if key not in groups:
                seed = {f: row.get(f) for f in k1}
                seed[sum_col] = 0
                groups[key] = seed
            groups[key][sum_col] = round_money(parse_numeric(groups[key][sum_col]) + parse_numeric(row.get(sum_col)))
        working = list(groups.values())

    buckets: dict[str, list] = {}
    for row in driver_data:
        key = composite_key(row, k2)
        buckets.setdefault(key, []).append(row)

    final: list[dict] = []
    for r1 in working:
        matches = buckets.get(composite_key(r1, k1), [])
        if not matches:
            row = dict(r1)
            if add_formula:
                row[formula_col] = "База не найдена"
            final.append(row)
            continue
        orig = parse_numeric(r1.get(sum_col))
        total_driver = sum(parse_numeric(m.get(driver_col)) for m in matches)
        if total_driver == 0:
            row = dict(r1)
            if add_formula:
                row[formula_col] = "Сумма драйверов равна 0"
            final.append(row)
            continue
        allocated = 0.0
        for idx, m in enumerate(matches):
            driver = parse_numeric(m.get(driver_col))
            fraction = round_money(orig * (driver / total_driver))
            if idx == len(matches) - 1:
                fraction = round_money(orig - allocated)
            allocated = round_money(allocated + fraction)
            merged = dict(r1)
            fields = list(m.keys()) if carry_all else carry
            for k in fields or []:
                if k == sum_col:
                    continue
                v = m.get(k)
                if k in merged and str(merged[k]) != str(v):
                    merged[f"{k}_база"] = v
                else:
                    merged[k] = v
            merged[sum_col] = fraction
            if add_formula:
                merged[formula_col] = f"{orig} × ({driver} ÷ {total_driver}) = {fraction}"
            final.append(merged)
    return final


def apply_mapping(source_data: list[dict], config: dict) -> list[dict]:
    source_col = config.get("sourceCol")
    if not source_col:
        raise ValueError("Укажите исходную колонку для замены")
    valid = [r for r in (config.get("rules") or []) if r.get("src") and r.get("target")]
    if not valid:
        raise ValueError("Добавьте правила мэппинга")
    mapping = {norm(r["src"]): r["target"] for r in valid}
    out = []
    for row in source_data:
        nr = dict(row)
        val = norm(row.get(source_col))
        if val in mapping:
            nr[source_col] = mapping[val]
            nr["_Статус_Мэппинга"] = "Заменено"
        else:
            nr["_Статус_Мэппинга"] = "Без изменений"
        out.append(nr)
    return out


def apply_elimination(source_data: list[dict], config: dict) -> list[dict]:
    rules = [r for r in (config.get("rules") or []) if r.get("col") and str(r.get("val", "")) != ""]
    if not rules:
        raise ValueError("Добавьте условия фильтрации")
    action = config.get("action", "hard")
    final = []
    for row in source_data:
        matched = eval_rule_group(row, rules)
        if matched:
            if action == "soft":
                nr = dict(row)
                nr["_Статус_Элиминации"] = "Исключено"
                final.append(nr)
        else:
            final.append(dict(row))
    return final


def apply_aggregation(source_data: list[dict], config: dict) -> list[dict]:
    item_col, sum_col = config.get("itemCol"), config.get("sumCol")
    groups = config.get("groups") or []
    if not item_col or not sum_col:
        raise ValueError("Укажите колонки элементов и суммы")
    if not groups:
        raise ValueError("Создайте хотя бы одну группу")
    groups_map: dict[str, str] = {}
    items_to_replace: set[str] = set()
    for g in groups:
        for item in g.get("items") or []:
            key = norm(item)
            groups_map[key] = g["name"]
            items_to_replace.add(key)
    dim_buckets: dict[str, dict] = {}
    pass_through: list[dict] = []
    group_cols = config.get("groupCols") or []
    for row in source_data:
        item_val = norm(row.get(item_col))
        if item_val not in items_to_replace:
            pass_through.append(dict(row))
            continue
        dim_key = "|||".join(str(row.get(c) or "") for c in group_cols)
        group_name = groups_map[item_val]
        super_key = f"{group_name}###{dim_key}"
        if super_key not in dim_buckets:
            base = dict(row)
            base[item_col] = group_name
            dim_buckets[super_key] = {"base": base, "sum": 0.0, "count": 0}
        dim_buckets[super_key]["sum"] = round_money(
            dim_buckets[super_key]["sum"] + parse_numeric(row.get(sum_col))
        )
        dim_buckets[super_key]["count"] += 1
    aggregated = []
    for bucket in dim_buckets.values():
        row = bucket["base"]
        row[sum_col] = bucket["sum"]
        row["_Статус_Свертки"] = f"Свернуто из {bucket['count']} эл."
        aggregated.append(row)
    return pass_through + aggregated


def apply_accrual(source_data: list[dict], columns: list[str] | None, config: dict) -> list[dict]:
    rules = [r for r in (config.get("rules") or []) if r.get("col") and str(r.get("val", "")) != ""]
    if not rules:
        raise ValueError("Задайте условия фильтрации")
    action = config.get("action", "shift")
    months = max(1, int(config.get("months") or 1))
    date_col, date_val, sum_col = config.get("dateCol"), config.get("dateVal"), config.get("sumCol")
    resolved_sum = sum_col or next(
        (c for c in (columns or []) if "сумма" in str(c).lower() or "sum" in str(c).lower()),
        None,
    )
    final: list[dict] = []
    for row in source_data:
        if not eval_rule_group(row, rules):
            final.append(dict(row))
            continue
        if action == "split":
            if not resolved_sum:
                nr = dict(row)
                nr["_Статус_Начисления"] = "Колонка суммы не найдена"
                final.append(nr)
                continue
            orig = parse_numeric(row.get(resolved_sum))
            allocated = 0.0
            for i in range(months):
                part = round_money(orig / months)
                if i == months - 1:
                    part = round_money(orig - allocated)
                allocated = round_money(allocated + part)
                nr = dict(row)
                nr[resolved_sum] = part
                nr["_Статус_Начисления"] = f"Месяц {i + 1} из {months}"
                final.append(nr)
        elif date_col and date_val:
            nr = dict(row)
            nr[date_col] = date_val
            nr["_Статус_Начисления"] = "Дата сдвинута"
            final.append(nr)
        else:
            final.append(dict(row))
    return final


def apply_postings(ops_data: list[dict], config: dict) -> list[dict]:
    if not ops_data:
        raise ValueError("Загрузите файл с операциями")
    ops_col = config.get("opsCol")
    if not ops_col:
        raise ValueError("Выберите колонку с операциями")
    mapping = {r["opName"]: r for r in (config.get("virtRules") or []) if r.get("opName")}
    out = []
    for row in ops_data:
        nr = dict(row)
        rule = mapping.get(cell_text(row, ops_col))
        if rule:
            nr["Дебет"] = rule.get("dt")
            nr["Кредит"] = rule.get("ct")
        out.append(nr)
    return out


def apply_revaluation(source_data: list[dict], config: dict) -> list[dict]:
    sum_col, rate = config.get("sumCol"), config.get("rate")
    if not sum_col or rate is None or rate == "":
        raise ValueError("Укажите колонку с суммой и коэффициент")
    rate_num = parse_numeric(rate)
    out = []
    for row in source_data:
        nr = dict(row)
        nr[sum_col] = round_money(parse_numeric(row.get(sum_col)) * rate_num)
        nr["_Статус_Переоценки"] = f"Умножено на {rate_num}"
        out.append(nr)
    return out


def run_tool(
    tool_id: int,
    *,
    source1: list[dict] | None = None,
    source2: list[dict] | None = None,
    ops_data: list[dict] | None = None,
    columns: list[str] | None = None,
    config: dict | None = None,
) -> list[dict]:
    cfg = config or {}
    s1 = source1 or []
    if tool_id == 1:
        return apply_enrichment(s1, source2, cfg)
    if tool_id == 2:
        return apply_allocation(s1, source2 or [], cfg)
    if tool_id == 3:
        return apply_mapping(s1, cfg)
    if tool_id == 4:
        return apply_elimination(s1, cfg)
    if tool_id == 5:
        return apply_aggregation(s1, cfg)
    if tool_id == 6:
        return apply_accrual(s1, columns or columns_from_data(s1), cfg)
    if tool_id == 7:
        return apply_postings(ops_data or s1, cfg)
    if tool_id == 8:
        return apply_revaluation(s1, cfg)
    raise ValueError(f"Неизвестный toolId: {tool_id}")


def expand_subconto_simple(
    postings: list[dict],
    *,
    dt_col: str = "Субконто Дт",
    ct_col: str = "Субконто Кт",
    type_name: str = "Контрагент",
) -> list[dict]:
    """Minimal subconto expand: copy slot values into named Дт:/Кт: columns."""
    out = []
    for row in postings:
        nr = dict(row)
        if dt_col in row:
            nr[f"Дт: {type_name}"] = row.get(dt_col)
        if ct_col in row:
            nr[f"Кт: {type_name}"] = row.get(ct_col)
        out.append(nr)
    return out
