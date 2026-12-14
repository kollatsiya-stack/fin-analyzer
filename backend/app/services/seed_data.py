"""Seed realistic demo data for chemical/polymer production finmodel."""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app.models.entities import (
    AiSignal,
    BankStatement,
    Counterparty,
    CustomFieldDefinition,
    Material,
    PaymentStatus,
    Product,
    ProductionPlan,
    SalesPlan,
    Scenario,
    ServicePayment,
    ServiceStatus,
    Unit,
    Warehouse,
    WarehouseBalance,
)
from app.services.engine import (
    generate_heuristic_signals,
    recompute_production_raw,
    recompute_sales_revenue,
    recompute_warehouse,
)
from app.services.custom_fields import set_custom_fields
from app.services.reconcile import route_service


def seed_if_empty(db: Session) -> None:
    if db.query(Unit).count() > 0:
        return
    seed_all(db)


def seed_all(db: Session) -> None:
    # Units
    kg = Unit(code="kg", name="кг")
    t = Unit(code="t", name="т")
    pcs = Unit(code="pcs", name="шт")
    db.add_all([kg, t, pcs])
    db.flush()

    # 4 key raw materials
    m_pe = Material(code="PE-HD", name="Полиэтилен высокой плотности (HDPE)", unit_id=kg.id, price_per_unit=118.0)
    m_pp = Material(code="PP-H", name="Полипропилен гомополимер", unit_id=kg.id, price_per_unit=132.0)
    m_pvc = Material(code="PVC-S", name="ПВХ суспензионный", unit_id=kg.id, price_per_unit=95.0)
    m_add = Material(code="ADD-STAB", name="Стабилизатор / добавка", unit_id=kg.id, price_per_unit=410.0)
    db.add_all([m_pe, m_pp, m_pvc, m_add])
    db.flush()

    # Products (raw_per_unit = kg raw per unit product)
    p1 = Product(
        code="PIPE-110",
        name="Труба ПЭ 110 мм",
        unit_id=pcs.id,
        material_id=m_pe.id,
        raw_per_unit=12.5,
        price_per_unit=2850,
        cost_per_unit=1680,
    )
    p2 = Product(
        code="SHEET-PP",
        name="Лист ПП 5 мм",
        unit_id=pcs.id,
        material_id=m_pp.id,
        raw_per_unit=8.0,
        price_per_unit=1920,
        cost_per_unit=1100,
    )
    p3 = Product(
        code="PROF-PVC",
        name="Профиль ПВХ оконный",
        unit_id=pcs.id,
        material_id=m_pvc.id,
        raw_per_unit=3.2,
        price_per_unit=640,
        cost_per_unit=380,
    )
    p4 = Product(
        code="COMP-PE",
        name="Компаунд ПЭ+добавка",
        unit_id=kg.id,
        material_id=m_pe.id,
        raw_per_unit=0.97,
        price_per_unit=155,
        cost_per_unit=125,
    )
    db.add_all([p1, p2, p3, p4])
    db.flush()

    # Counterparties
    c_cust1 = Counterparty(code="C-URALS", name="ООО УралПластТорг", kind="customer", inn="6670123456")
    c_cust2 = Counterparty(code="C-SIB", name="АО СибСтройКомплект", kind="customer", inn="5407123456")
    c_sup1 = Counterparty(code="S-LOGIST", name="ООО ТрансХимЛогистика", kind="supplier", inn="7705987654")
    c_sup2 = Counterparty(code="S-ENERGY", name="ПАО ЭнергоСбытРегион", kind="supplier", inn="7701122334")
    c_sup3 = Counterparty(code="S-LAB", name="ООО ЛабКонтроль", kind="supplier", inn="5003112233")
    c_raw = Counterparty(code="S-RAW", name="ООО ПолимерСнаб", kind="supplier", inn="7733556677")
    db.add_all([c_cust1, c_cust2, c_sup1, c_sup2, c_sup3, c_raw])
    db.flush()

    wh1 = Warehouse(code="WH-RAW", name="Склад сырья №1")
    wh2 = Warehouse(code="WH-FG", name="Склад ГП")
    db.add_all([wh1, wh2])
    db.flush()

    # Statuses
    ps_pending = PaymentStatus(code="pending", name="Ожидает оплаты")
    ps_paid = PaymentStatus(code="paid", name="Оплачено")
    ps_partial = PaymentStatus(code="partial", name="Частично")
    ps_rejected = PaymentStatus(code="rejected", name="Отклонён")
    ss_rendered = ServiceStatus(code="rendered", name="Оказана")
    ss_not = ServiceStatus(code="not_rendered", name="Не оказана")
    db.add_all([ps_pending, ps_paid, ps_partial, ps_rejected, ss_rendered, ss_not])
    db.flush()

    # Scenarios
    db.add_all(
        [
            Scenario(
                code="base",
                name="Базовый",
                revenue_factor=1.0,
                cost_factor=1.0,
                volume_factor=1.0,
                description="Базовый сценарий",
            ),
            Scenario(
                code="optimistic",
                name="Оптимистичный",
                revenue_factor=1.08,
                cost_factor=0.97,
                volume_factor=1.12,
                description="Рост объёма и цены, снижение себестоимости",
            ),
            Scenario(
                code="pessimistic",
                name="Пессимистичный",
                revenue_factor=0.92,
                cost_factor=1.06,
                volume_factor=0.88,
                description="Падение спроса и рост затрат на сырьё",
            ),
        ]
    )

    # Custom field definitions (free user zone)
    db.add_all(
        [
            CustomFieldDefinition(entity="sales", field_key="region", label="Регион", data_type="string", sort_order=1),
            CustomFieldDefinition(entity="sales", field_key="manager", label="Менеджер", data_type="string", sort_order=2),
            CustomFieldDefinition(
                entity="production", field_key="shift", label="Смена", data_type="string", sort_order=1
            ),
            CustomFieldDefinition(
                entity="warehouse", field_key="lot", label="Партия", data_type="string", sort_order=1
            ),
            CustomFieldDefinition(
                entity="services", field_key="contract", label="Договор", data_type="string", sort_order=1
            ),
            CustomFieldDefinition(
                entity="bank", field_key="bank_account", label="Счёт", data_type="string", sort_order=1
            ),
        ]
    )

    periods = ["2025-01", "2025-02", "2025-03", "2025-04", "2025-05", "2025-06"]
    sales_base = [
        # period, product, customer, qty_plan, qty_fact, price_plan, price_fact
        ("2025-01", p1, c_cust1, 420, 400, 2850, 2880),
        ("2025-01", p2, c_cust2, 800, 760, 1920, 1900),
        ("2025-01", p3, c_cust1, 3500, 3620, 640, 635),
        ("2025-02", p1, c_cust1, 450, 470, 2850, 2900),
        ("2025-02", p2, c_cust2, 820, 800, 1920, 1930),
        ("2025-02", p4, c_cust2, 12000, 11500, 155, 158),
        ("2025-03", p1, c_cust2, 480, 450, 2900, 2850),
        ("2025-03", p3, c_cust1, 3600, 3400, 640, 650),
        ("2025-04", p2, c_cust1, 900, 920, 1950, 1960),
        ("2025-04", p4, c_cust2, 13000, 12800, 155, 154),
        ("2025-05", p1, c_cust1, 500, 510, 2900, 2920),
        ("2025-05", p3, c_cust2, 3800, 4000, 650, 645),
        ("2025-06", p2, c_cust1, 850, 830, 1950, 1940),
        ("2025-06", p4, c_cust2, 14000, 14200, 158, 160),
    ]
    for period, prod, cust, qp, qf, pp, pf in sales_base:
        row = SalesPlan(
            period=period,
            product_id=prod.id,
            counterparty_id=cust.id,
            qty_plan=qp,
            qty_fact=qf,
            price_plan=pp,
            price_fact=pf,
            scenario="base",
        )
        recompute_sales_revenue(row)
        db.add(row)
        db.flush()
        set_custom_fields(
            db,
            "sales",
            row.id,
            {"region": "Урал" if cust == c_cust1 else "Сибирь", "manager": "Иванов" if qp > 500 else "Петрова"},
        )

    # Optimistic scenario sample overlay for Q1
    for period, prod, cust, qp, qf, pp, pf in sales_base[:3]:
        row = SalesPlan(
            period=period,
            product_id=prod.id,
            counterparty_id=cust.id,
            qty_plan=qp * 1.1,
            qty_fact=qf,
            price_plan=pp * 1.05,
            price_fact=pf,
            scenario="optimistic",
        )
        recompute_sales_revenue(row)
        db.add(row)

    # Production plans (raw calculated from output)
    prod_rows = [
        ("2025-01", p1, wh2, 450, 430),
        ("2025-01", p2, wh2, 850, 820),
        ("2025-01", p3, wh2, 3700, 3650),
        ("2025-02", p1, wh2, 480, 490),
        ("2025-02", p2, wh2, 860, 840),
        ("2025-02", p4, wh2, 12500, 12000),
        ("2025-03", p1, wh2, 500, 470),
        ("2025-03", p3, wh2, 3800, 3600),
        ("2025-04", p2, wh2, 950, 960),
        ("2025-04", p4, wh2, 13500, 13200),
        ("2025-05", p1, wh2, 520, 530),
        ("2025-05", p3, wh2, 4000, 4100),
        ("2025-06", p2, wh2, 900, 880),
        ("2025-06", p4, wh2, 14500, 14600),
    ]
    for period, prod, wh, qp, qf in prod_rows:
        row = ProductionPlan(
            period=period,
            product_id=prod.id,
            warehouse_id=wh.id,
            qty_plan=qp,
            qty_fact=qf,
            scenario="base",
        )
        recompute_production_raw(db, row)
        db.add(row)
        db.flush()
        set_custom_fields(db, "production", row.id, {"shift": "А" if qf >= qp else "Б"})

    # Warehouse balances — include one intentional anomaly
    wh_data = [
        # period, material, opening, income, expense, ending_fact
        # ending_fact == opening+income-expense except intentional anomalies
        ("2025-01", m_pe, 45000, 20000, 18000, 47000),
        ("2025-01", m_pp, 22000, 10000, 9000, 23000),
        ("2025-01", m_pvc, 15000, 8000, 7500, 15500),
        ("2025-01", m_add, 3000, 500, 400, 3100),
        ("2025-02", m_pe, 47000, 18000, 21000, 44000),
        ("2025-02", m_pp, 23000, 9000, 9500, 22500),
        ("2025-03", m_pe, 44000, 15000, 16000, 43000),
        ("2025-03", m_pvc, 15500, 7000, 7200, 14000),  # anomaly: calc=15300
        ("2025-04", m_pp, 22000, 11000, 10000, 23000),
        ("2025-04", m_add, 3100, 600, 550, 3150),
        ("2025-05", m_pe, 40000, 22000, 19000, 43000),
        ("2025-05", m_pvc, 14000, 9000, 8500, 14500),
        ("2025-06", m_pe, 43000, 20000, 21000, 42000),
        ("2025-06", m_pp, 23000, 8000, 8500, 21000),  # anomaly: calc=22500
    ]
    for period, mat, opening, income, expense, ending_fact in wh_data:
        row = WarehouseBalance(
            period=period,
            warehouse_id=wh1.id,
            material_id=mat.id,
            item_kind="material",
            opening=opening,
            income=income,
            expense=expense,
            ending_fact=ending_fact,
        )
        recompute_warehouse(row)
        db.add(row)
        db.flush()
        set_custom_fields(db, "warehouse", row.id, {"lot": f"LOT-{mat.code}-{period[5:]}"})

    # Service payments (NOT raw materials)
    services = [
        ServicePayment(
            period="2025-01",
            service_name="Автоперевозка сырья",
            counterparty_id=c_sup1.id,
            amount=285000,
            payment_status_id=ps_paid.id,
            service_status_id=ss_rendered.id,
            bank_confirmed=True,
        ),
        ServicePayment(
            period="2025-01",
            service_name="Электроэнергия цех экструзии",
            counterparty_id=c_sup2.id,
            amount=920000,
            payment_status_id=ps_paid.id,
            service_status_id=ss_rendered.id,
            bank_confirmed=True,
        ),
        ServicePayment(
            period="2025-02",
            service_name="Лабораторный контроль партий",
            counterparty_id=c_sup3.id,
            amount=145000,
            payment_status_id=ps_paid.id,
            service_status_id=ss_not.id,  # paid but not rendered → supplier AR
            bank_confirmed=True,
        ),
        ServicePayment(
            period="2025-03",
            service_name="Аренда склада временного хранения",
            counterparty_id=c_sup1.id,
            amount=310000,
            payment_status_id=ps_pending.id,
            service_status_id=None,
            bank_confirmed=False,
        ),
        ServicePayment(
            period="2025-04",
            service_name="Техническое обслуживание экструдера",
            counterparty_id=c_sup3.id,
            amount=480000,
            payment_status_id=ps_pending.id,
            bank_confirmed=False,
        ),
        ServicePayment(
            period="2025-05",
            service_name="Логистика отгрузки ГП",
            counterparty_id=c_sup1.id,
            amount=265000,
            payment_status_id=ps_paid.id,
            service_status_id=ss_rendered.id,
            bank_confirmed=True,
        ),
        ServicePayment(
            period="2025-06",
            service_name="Электроэнергия цех экструзии",
            counterparty_id=c_sup2.id,
            amount=975000,
            payment_status_id=ps_pending.id,
            bank_confirmed=False,
        ),
    ]
    for s in services:
        route_service(db, s)
        db.add(s)
    db.flush()
    for s in services:
        set_custom_fields(db, "services", s.id, {"contract": f"Д-{s.period}-{s.id}"})

    # Bank statements — some match services for reconciliation demo
    banks = [
        BankStatement(
            doc_date=date(2025, 1, 12),
            doc_number="ПП-10021",
            counterparty_id=c_sup1.id,
            counterparty_name=c_sup1.name,
            amount=285000,
            direction="out",
            purpose="Оплата по счёту логистики",
            payment_status_id=ps_paid.id,
            matched_service_id=services[0].id,
            is_confirmed=True,
        ),
        BankStatement(
            doc_date=date(2025, 1, 18),
            doc_number="ПП-10045",
            counterparty_id=c_sup2.id,
            counterparty_name=c_sup2.name,
            amount=920000,
            direction="out",
            purpose="Оплата электроэнергии январь",
            payment_status_id=ps_paid.id,
            matched_service_id=services[1].id,
            is_confirmed=True,
        ),
        BankStatement(
            doc_date=date(2025, 2, 10),
            doc_number="ПП-10102",
            counterparty_id=c_sup3.id,
            counterparty_name=c_sup3.name,
            amount=145000,
            direction="out",
            purpose="Лабораторный контроль",
            payment_status_id=ps_paid.id,
            matched_service_id=services[2].id,
            is_confirmed=True,
        ),
        BankStatement(
            doc_date=date(2025, 3, 5),
            doc_number="ПП-10188",
            counterparty_id=c_sup1.id,
            counterparty_name=c_sup1.name,
            amount=310000,
            direction="out",
            purpose="Аренда склада",
            payment_status_id=ps_pending.id,
            is_confirmed=False,  # ready to reconcile with services[3]
        ),
        BankStatement(
            doc_date=date(2025, 4, 20),
            doc_number="ПП-10255",
            counterparty_id=c_sup3.id,
            counterparty_name=c_sup3.name,
            amount=480000,
            direction="out",
            purpose="ТО экструдера",
            payment_status_id=ps_pending.id,
            is_confirmed=False,
        ),
        BankStatement(
            doc_date=date(2025, 5, 14),
            doc_number="ПП-10310",
            counterparty_id=c_sup1.id,
            counterparty_name=c_sup1.name,
            amount=265000,
            direction="out",
            purpose="Логистика ГП",
            payment_status_id=ps_paid.id,
            matched_service_id=services[5].id,
            is_confirmed=True,
        ),
        BankStatement(
            doc_date=date(2025, 2, 28),
            doc_number="ПВ-20011",
            counterparty_id=c_cust1.id,
            counterparty_name=c_cust1.name,
            amount=1_850_000,
            direction="in",
            purpose="Оплата отгрузки труб",
            payment_status_id=ps_paid.id,
            is_confirmed=True,
        ),
        BankStatement(
            doc_date=date(2025, 6, 8),
            doc_number="ПП-10401",
            counterparty_id=c_sup2.id,
            counterparty_name=c_sup2.name,
            amount=975000,
            direction="out",
            purpose="Электроэнергия июнь",
            payment_status_id=ps_pending.id,
            is_confirmed=False,
        ),
    ]
    for b in banks:
        db.add(b)
        db.flush()
        set_custom_fields(db, "bank", b.id, {"bank_account": "40702810900000012345"})

    db.commit()
    generate_heuristic_signals(db)
    from app.services.workbooks import ensure_all_workbooks

    ensure_all_workbooks(db)
    print("Seed complete: NSI, plans, warehouse, services, bank, signals, Excel workbooks.")


if __name__ == "__main__":
    from app.core.database import Base, SessionLocal, engine
    from app.models import entities  # noqa: F401

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        seed_all(session)
    finally:
        session.close()
