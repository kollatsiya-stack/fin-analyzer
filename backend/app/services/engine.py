"""Financial model engine: scenarios, raw-from-output, plan-fact, P&L, cashflow."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.models.entities import (
    AiSignal,
    BankStatement,
    Material,
    Product,
    ProductionPlan,
    SalesPlan,
    Scenario,
    ServicePayment,
    WarehouseBalance,
)


def month_range(period_from: str, period_to: str) -> list[str]:
    y1, m1 = map(int, period_from.split("-"))
    y2, m2 = map(int, period_to.split("-"))
    out: list[str] = []
    y, m = y1, m1
    while (y, m) <= (y2, m2):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def recompute_production_raw(db: Session, row: ProductionPlan) -> None:
    product = db.get(Product, row.product_id)
    norm = product.raw_per_unit if product else 1.0
    row.raw_plan = round(row.qty_plan * norm, 4)
    row.raw_fact = round(row.qty_fact * norm, 4)


def recompute_sales_revenue(row: SalesPlan) -> None:
    row.revenue_plan = round(row.qty_plan * row.price_plan, 2)
    row.revenue_fact = round(row.qty_fact * row.price_fact, 2)


def recompute_warehouse(row: WarehouseBalance) -> None:
    row.ending_calc = round(row.opening + row.income - row.expense, 4)
    row.variance = round(row.ending_fact - row.ending_calc, 4)
    # soft anomaly threshold: absolute variance > 1% of calc or > 0.5 unit
    threshold = max(abs(row.ending_calc) * 0.01, 0.5)
    row.is_anomaly = abs(row.variance) > threshold


def build_finmodel(
    db: Session, period_from: str, period_to: str, scenario_code: str = "base"
) -> dict[str, Any]:
    periods = month_range(period_from, period_to)
    scenario = db.query(Scenario).filter(Scenario.code == scenario_code).one_or_none()
    rev_f = scenario.revenue_factor if scenario else 1.0
    cost_f = scenario.cost_factor if scenario else 1.0
    vol_f = scenario.volume_factor if scenario else 1.0

    sales = (
        db.query(SalesPlan)
        .options(joinedload(SalesPlan.product))
        .filter(SalesPlan.period.in_(periods), SalesPlan.scenario.in_([scenario_code, "base"]))
        .all()
    )
    # Prefer scenario-specific rows; fall back to base
    sales_by_key: dict[tuple, SalesPlan] = {}
    for s in sales:
        key = (s.period, s.product_id, s.counterparty_id)
        if s.scenario == scenario_code or key not in sales_by_key:
            if s.scenario == scenario_code or scenario_code == "base":
                sales_by_key[key] = s
            elif key not in sales_by_key:
                sales_by_key[key] = s
    # Better: take scenario rows first
    sales_by_key = {}
    for s in sales:
        key = (s.period, s.product_id, s.counterparty_id or 0)
        if key not in sales_by_key:
            sales_by_key[key] = s
        elif s.scenario == scenario_code:
            sales_by_key[key] = s

    production = (
        db.query(ProductionPlan)
        .options(joinedload(ProductionPlan.product))
        .filter(ProductionPlan.period.in_(periods))
        .all()
    )
    prod_by_key: dict[tuple, ProductionPlan] = {}
    for p in production:
        key = (p.period, p.product_id)
        if key not in prod_by_key or p.scenario == scenario_code:
            prod_by_key[key] = p

    warehouses = db.query(WarehouseBalance).filter(WarehouseBalance.period.in_(periods)).all()
    services = (
        db.query(ServicePayment)
        .options(joinedload(ServicePayment.counterparty))
        .filter(ServicePayment.period.in_(periods))
        .all()
    )
    banks = db.query(BankStatement).all()
    materials = {m.id: m for m in db.query(Material).all()}
    products = {p.id: p for p in db.query(Product).all()}

    pnl: list[dict[str, Any]] = []
    cashflow: list[dict[str, Any]] = []
    plan_fact: list[dict[str, Any]] = []
    raw_balance: list[dict[str, Any]] = []
    unpaid_ar: list[dict[str, Any]] = []
    warnings: list[str] = []

    for period in periods:
        # Revenue / COGS from sales + production
        rev_plan = rev_fact = cogs_plan = cogs_fact = 0.0
        for s in sales_by_key.values():
            if s.period != period:
                continue
            product = products.get(s.product_id)
            cost = (product.cost_per_unit if product else 0.0) * cost_f
            qp = s.qty_plan * vol_f
            qf = s.qty_fact * vol_f
            rp = s.price_plan * rev_f
            rf = s.price_fact * rev_f
            rev_plan += qp * rp
            rev_fact += qf * rf
            cogs_plan += qp * cost
            cogs_fact += qf * cost
            plan_fact.append(
                {
                    "period": period,
                    "metric": f"Продажи: {product.name if product else s.product_id}",
                    "plan": round(qp * rp, 2),
                    "fact": round(qf * rf, 2),
                    "variance": round(qf * rf - qp * rp, 2),
                }
            )

        svc_expense = sum(
            s.amount for s in services if s.period == period and s.routing == "expense"
        )
        svc_ar = sum(
            s.amount for s in services if s.period == period and s.routing == "supplier_ar"
        )
        svc_pending = sum(
            s.amount
            for s in services
            if s.period == period and (s.routing in (None, "pending") or not s.bank_confirmed)
        )

        opex_plan = svc_expense  # plan ≈ known service expense
        opex_fact = svc_expense
        ebit_plan = rev_plan - cogs_plan - opex_plan
        ebit_fact = rev_fact - cogs_fact - opex_fact

        pnl.append(
            {
                "period": period,
                "revenue_plan": round(rev_plan, 2),
                "revenue_fact": round(rev_fact, 2),
                "cogs_plan": round(cogs_plan, 2),
                "cogs_fact": round(cogs_fact, 2),
                "opex_plan": round(opex_plan, 2),
                "opex_fact": round(opex_fact, 2),
                "ebit_plan": round(ebit_plan, 2),
                "ebit_fact": round(ebit_fact, 2),
                "supplier_ar": round(svc_ar, 2),
            }
        )

        # Cashflow: bank movements in period + service payments
        bank_in = bank_out = 0.0
        for b in banks:
            bp = b.doc_date.strftime("%Y-%m")
            if bp != period:
                continue
            if b.direction == "in":
                bank_in += b.amount
            else:
                bank_out += b.amount

        cashflow.append(
            {
                "period": period,
                "inflow": round(bank_in + rev_fact * 0.0, 2),  # bank inflows only (cash basis)
                "outflow": round(bank_out, 2),
                "net": round(bank_in - bank_out, 2),
                "services_paid": round(
                    sum(s.amount for s in services if s.period == period and s.bank_confirmed), 2
                ),
                "services_pending_cash": round(svc_pending, 2),
            }
        )

        # Raw material balance from production (raw-from-output)
        raw_used: dict[int, float] = defaultdict(float)
        for p in prod_by_key.values():
            if p.period != period:
                continue
            product = products.get(p.product_id)
            if not product:
                continue
            raw_used[product.material_id] += p.raw_fact * vol_f

        for mid, used in raw_used.items():
            mat = materials.get(mid)
            # warehouse material rows
            wh_rows = [
                w
                for w in warehouses
                if w.period == period and w.item_kind == "material" and w.material_id == mid
            ]
            opening = sum(w.opening for w in wh_rows) if wh_rows else 0.0
            income = sum(w.income for w in wh_rows) if wh_rows else 0.0
            ending_fact = sum(w.ending_fact for w in wh_rows) if wh_rows else opening + income - used
            ending_calc = opening + income - used
            raw_balance.append(
                {
                    "period": period,
                    "material_id": mid,
                    "material": mat.name if mat else str(mid),
                    "opening": round(opening, 3),
                    "income": round(income, 3),
                    "used_from_output": round(used, 3),
                    "ending_calc": round(ending_calc, 3),
                    "ending_fact": round(ending_fact, 3),
                    "variance": round(ending_fact - ending_calc, 3),
                }
            )

        for s in services:
            if s.period != period:
                continue
            if s.routing == "supplier_ar" or (s.bank_confirmed and s.routing != "expense"):
                unpaid_ar.append(
                    {
                        "period": period,
                        "service_id": s.id,
                        "service_name": s.service_name,
                        "counterparty": s.counterparty.name if s.counterparty else "",
                        "amount": s.amount,
                        "routing": s.routing or "pending",
                        "bank_confirmed": s.bank_confirmed,
                    }
                )
            elif not s.bank_confirmed:
                unpaid_ar.append(
                    {
                        "period": period,
                        "service_id": s.id,
                        "service_name": s.service_name,
                        "counterparty": s.counterparty.name if s.counterparty else "",
                        "amount": s.amount,
                        "routing": "awaiting_bank",
                        "bank_confirmed": False,
                    }
                )

    for w in warehouses:
        if w.is_anomaly and w.period in periods:
            warnings.append(
                f"Аномалия склада {w.period}: расчёт {w.ending_calc} ≠ факт {w.ending_fact} (Δ={w.variance})"
            )

    totals = {
        "revenue_plan": round(sum(r["revenue_plan"] for r in pnl), 2),
        "revenue_fact": round(sum(r["revenue_fact"] for r in pnl), 2),
        "ebit_plan": round(sum(r["ebit_plan"] for r in pnl), 2),
        "ebit_fact": round(sum(r["ebit_fact"] for r in pnl), 2),
        "cash_net": round(sum(c["net"] for c in cashflow), 2),
        "supplier_ar_total": round(sum(x["amount"] for x in unpaid_ar if x["routing"] == "supplier_ar"), 2),
    }

    return {
        "scenario": scenario_code,
        "periods": periods,
        "pnl": pnl,
        "cashflow": cashflow,
        "raw_balance": raw_balance,
        "unpaid_service_ar": unpaid_ar,
        "plan_fact": plan_fact,
        "totals": totals,
        "warnings": warnings,
    }


def generate_heuristic_signals(db: Session) -> list[AiSignal]:
    """Create/refresh soft AI signals from current data."""
    # clear old heuristic unread duplicates by regenerating snapshot signals
    existing = db.query(AiSignal).filter(AiSignal.source == "heuristic").all()
    for e in existing:
        db.delete(e)

    signals: list[AiSignal] = []
    anomalies = db.query(WarehouseBalance).filter(WarehouseBalance.is_anomaly.is_(True)).all()
    for a in anomalies:
        signals.append(
            AiSignal(
                severity="warning",
                category="warehouse",
                title=f"Аномалия остатка {a.period}",
                message=(
                    f"Расчётный остаток {a.ending_calc} отличается от факта {a.ending_fact} "
                    f"(Δ={a.variance}). Блокировки нет — проверьте инвентаризацию."
                ),
                source="heuristic",
            )
        )

    pending_svc = db.query(ServicePayment).filter(ServicePayment.bank_confirmed.is_(False)).count()
    if pending_svc:
        signals.append(
            AiSignal(
                severity="info",
                category="treasury",
                title="Ожидают банковского подтверждения",
                message=f"Услуг без подтверждения банка: {pending_svc}. Статус оказания можно выставить только после оплаты.",
                source="heuristic",
            )
        )

    ar = (
        db.query(ServicePayment)
        .filter(ServicePayment.routing == "supplier_ar")
        .all()
    )
    if ar:
        total = sum(s.amount for s in ar)
        signals.append(
            AiSignal(
                severity="critical" if total > 500_000 else "warning",
                category="ar",
                title="ДЗ по неоказанным услугам",
                message=f"Сумма supplier AR (услуга оплачена, но не оказана): {total:,.0f} ₽",
                source="heuristic",
            )
        )

    # plan-fact revenue gap last periods
    model = build_finmodel(db, "2025-01", "2025-06", "base")
    for row in model["pnl"]:
        if row["revenue_plan"] and abs(row["revenue_fact"] - row["revenue_plan"]) / max(row["revenue_plan"], 1) > 0.15:
            signals.append(
                AiSignal(
                    severity="warning",
                    category="plan_fact",
                    title=f"Отклонение выручки {row['period']}",
                    message=(
                        f"Факт {row['revenue_fact']:,.0f} vs план {row['revenue_plan']:,.0f} "
                        f"(Δ={row['revenue_fact']-row['revenue_plan']:,.0f})"
                    ),
                    source="heuristic",
                )
            )

    for s in signals:
        db.add(s)
    db.commit()
    return signals
