"""OpenAI-compatible LLM adapter with heuristic fallback."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Known Russian/English header synonyms for mapping wizard
COLUMN_SYNONYMS: dict[str, list[str]] = {
    "period": ["period", "период", "месяц", "month", "дата периода"],
    "product_id": ["product", "продукт", "номенклатура", "sku", "изделие", "product_code", "код продукции"],
    "product_code": ["код продукции", "product_code", "артикул"],
    "material_id": ["material", "сырьё", "сырье", "материал", "material_code"],
    "counterparty_id": ["контрагент", "поставщик", "клиент", "counterparty", "partner"],
    "counterparty_name": ["наименование контрагента", "плательщик", "получатель"],
    "qty_plan": ["qty_plan", "план кол-во", "количество план", "plan_qty", "план"],
    "qty_fact": ["qty_fact", "факт кол-во", "количество факт", "fact_qty", "факт"],
    "price_plan": ["price_plan", "цена план", "plan_price"],
    "price_fact": ["price_fact", "цена факт", "fact_price"],
    "amount": ["сумма", "amount", "sum", "итого"],
    "doc_date": ["дата", "date", "doc_date", "дата документа"],
    "doc_number": ["номер", "number", "doc_number", "№", "n докум"],
    "purpose": ["назначение", "purpose", "основание", "платёжное назначение"],
    "direction": ["направление", "direction", "приход/расход", "дебет/кредит"],
    "service_name": ["услуга", "service", "наименование услуги"],
    "warehouse_id": ["склад", "warehouse"],
    "opening": ["начало", "opening", "остаток на начало"],
    "income": ["приход", "income", "поступление"],
    "expense": ["расход", "expense", "списание"],
    "ending_fact": ["конец факт", "ending_fact", "остаток факт", "фактический остаток"],
    "payment_status_id": ["статус оплаты", "payment_status", "оплата"],
    "service_status_id": ["статус услуги", "service_status", "оказание"],
    "scenario": ["сценарий", "scenario"],
    "notes": ["примечание", "notes", "комментарий"],
}


ENTITY_TARGETS: dict[str, list[str]] = {
    "sales": ["period", "product_id", "counterparty_id", "qty_plan", "qty_fact", "price_plan", "price_fact", "scenario", "notes"],
    "production": ["period", "product_id", "warehouse_id", "qty_plan", "qty_fact", "scenario", "notes"],
    "warehouse": ["period", "warehouse_id", "material_id", "product_id", "item_kind", "opening", "income", "expense", "ending_fact", "notes"],
    "services": ["period", "service_name", "counterparty_id", "amount", "payment_status_id", "service_status_id", "notes"],
    "bank": ["doc_date", "doc_number", "counterparty_name", "amount", "direction", "purpose", "payment_status_id", "notes"],
}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower().replace("ё", "е"))


def heuristic_mapping(entity: str, columns: list[str]) -> tuple[dict[str, str], dict[str, float], str]:
    targets = ENTITY_TARGETS.get(entity, [])
    mapping: dict[str, str] = {}
    confidence: dict[str, float] = {}
    used: set[str] = set()

    for col in columns:
        ncol = _norm(col)
        best_t, best_score = None, 0.0
        for target in targets:
            if target in used:
                continue
            syns = COLUMN_SYNONYMS.get(target, [target])
            for syn in syns:
                nsyn = _norm(syn)
                if ncol == nsyn:
                    score = 1.0
                elif nsyn in ncol or ncol in nsyn:
                    score = 0.85
                elif any(tok and tok in ncol for tok in nsyn.split()):
                    score = 0.55
                else:
                    score = 0.0
                if score > best_score:
                    best_score, best_t = score, target
        if best_t and best_score >= 0.55:
            mapping[col] = best_t
            confidence[col] = round(best_score, 2)
            used.add(best_t)

    notes = "Эвристическое сопоставление колонок (LLM выключен или недоступен)."
    return mapping, confidence, notes


async def llm_chat(messages: list[dict[str, str]]) -> str | None:
    settings = get_settings()
    if not settings.llm_enabled:
        return None
    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                f"{settings.llm_base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json={"model": settings.llm_model, "messages": messages, "temperature": 0.2},
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
    except Exception as exc:  # noqa: BLE001
        logger.warning("LLM call failed: %s", exc)
        return None


async def suggest_mapping(
    entity: str, columns: list[str], sample_rows: list[dict[str, Any]] | None = None
) -> tuple[dict[str, str], dict[str, float], str, str]:
    heur_map, heur_conf, heur_notes = heuristic_mapping(entity, columns)
    settings = get_settings()
    if not settings.llm_enabled:
        return heur_map, heur_conf, "heuristic", heur_notes

    targets = ENTITY_TARGETS.get(entity, [])
    prompt = {
        "entity": entity,
        "columns": columns,
        "targets": targets,
        "sample_rows": (sample_rows or [])[:3],
        "instruction": "Map each source column to one target field or null. Return JSON {mapping:{col:target}, confidence:{col:0-1}}.",
    }
    content = await llm_chat(
        [
            {"role": "system", "content": "You map Excel columns to financial model fields. Reply with JSON only."},
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ]
    )
    if not content:
        return heur_map, heur_conf, "heuristic", heur_notes + " LLM недоступен."

    try:
        # extract JSON object
        start, end = content.find("{"), content.rfind("}")
        payload = json.loads(content[start : end + 1])
        mapping = {k: v for k, v in (payload.get("mapping") or {}).items() if v in targets}
        confidence = {k: float(payload.get("confidence", {}).get(k, 0.7)) for k in mapping}
        return mapping, confidence, "llm", "Сопоставление через LLM."
    except Exception:  # noqa: BLE001
        return heur_map, heur_conf, "heuristic", heur_notes + " Ответ LLM не разобран."


def heuristic_chat_reply(message: str, context: dict[str, Any] | None = None) -> str:
    msg = message.lower()
    ctx = context or {}
    if any(w in msg for w in ("аномал", "склад", "остат")):
        return (
            "Проверьте складские аномалии: расчётный остаток = начало + приход − расход. "
            "Расхождение с фактом подсвечивается красным — это мягкое предупреждение, блокировки нет. "
            f"Контекст: {json.dumps(ctx.get('warehouse_warnings', []), ensure_ascii=False)[:400]}"
        )
    if any(w in msg for w in ("услуг", "банк", "сверк", "дз")):
        return (
            "Правило казначейства: услуга подтверждается только после банковского платежа. "
            "Если услуга «Оказана» → расход; если «Не оказана» → дебиторка поставщика услуг. "
            "Сырьё по этому маршруту не проводится."
        )
    if any(w in msg for w in ("сценари", "оптимист", "пессимист", "базов")):
        return (
            "Сценарии финмодели: Базовый / Оптимистичный / Пессимистичный. "
            "Они масштабируют выручку, объём и затраты через коэффициенты. "
            "Сырьё считается от выпуска: расход = выпуск × норма на единицу."
        )
    if any(w in msg for w in ("план", "факт", "отклон")):
        return (
            "План/факт/отклонение доступны в разделе «Финмодель». "
            "Выручка план = qty_plan × price_plan; факт аналогично. "
            "Отклонение = факт − план."
        )
    return (
        "Я помогаю с финмоделью: продажи, производство (сырьё от выпуска), склад, "
        "сверка банка с услугами и сигналы отклонений. Уточните период или раздел."
    )


async def chat(message: str, context: dict[str, Any] | None = None) -> tuple[str, str]:
    settings = get_settings()
    if settings.llm_enabled:
        content = await llm_chat(
            [
                {
                    "role": "system",
                    "content": (
                        "Ты аналитик финмодели химического/полимерного производства. "
                        "Отвечай кратко по-русски. Контекст: "
                        + json.dumps(context or {}, ensure_ascii=False)[:1500]
                    ),
                },
                {"role": "user", "content": message},
            ]
        )
        if content:
            return content, "llm"
    return heuristic_chat_reply(message, context), "heuristic"
