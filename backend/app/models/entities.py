"""SQLAlchemy models — Access-like referential integrity + NSI dictionaries."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    JSON,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


# ─── NSI dictionaries ───────────────────────────────────────────────────────


class Unit(Base):
    __tablename__ = "units"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)


class Material(Base):
    """Сырьё (NSI)."""

    __tablename__ = "materials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    unit_id: Mapped[int] = mapped_column(ForeignKey("units.id"), nullable=False)
    price_per_unit: Mapped[float] = mapped_column(Float, default=0.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    unit: Mapped[Unit] = relationship("Unit")


class Product(Base):
    """Готовая продукция + норма расхода сырья на единицу выпуска."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    unit_id: Mapped[int] = mapped_column(ForeignKey("units.id"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), nullable=False)
    raw_per_unit: Mapped[float] = mapped_column(Float, default=1.0)  # kg raw / unit product
    price_per_unit: Mapped[float] = mapped_column(Float, default=0.0)
    cost_per_unit: Mapped[float] = mapped_column(Float, default=0.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    unit: Mapped[Unit] = relationship("Unit")
    material: Mapped[Material] = relationship("Material")


class Counterparty(Base):
    __tablename__ = "counterparties"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), default="supplier")  # supplier|customer|bank|other
    inn: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)


class Warehouse(Base):
    __tablename__ = "warehouses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(256), nullable=False)


class PaymentStatus(Base):
    """Статусы оплаты по банку."""

    __tablename__ = "payment_statuses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)


class ServiceStatus(Base):
    """Статусы оказания услуги (Оказана / Не оказана)."""

    __tablename__ = "service_statuses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)


# ─── Custom fields (free user zone) ─────────────────────────────────────────


class CustomFieldDefinition(Base):
    __tablename__ = "custom_field_definitions"
    __table_args__ = (UniqueConstraint("entity", "field_key", name="uq_custom_field"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity: Mapped[str] = mapped_column(String(64), nullable=False)  # sales|production|warehouse|services|bank
    field_key: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    data_type: Mapped[str] = mapped_column(String(32), default="string")  # string|number|date|bool
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class CustomFieldValue(Base):
    __tablename__ = "custom_field_values"
    __table_args__ = (UniqueConstraint("entity", "record_id", "field_key", name="uq_cf_value"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity: Mapped[str] = mapped_column(String(64), nullable=False)
    record_id: Mapped[int] = mapped_column(Integer, nullable=False)
    field_key: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


# ─── Operational data sources ───────────────────────────────────────────────


class SalesPlan(Base):
    """План/факт продаж."""

    __tablename__ = "sales_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    counterparty_id: Mapped[Optional[int]] = mapped_column(ForeignKey("counterparties.id"), nullable=True)
    qty_plan: Mapped[float] = mapped_column(Float, default=0.0)
    qty_fact: Mapped[float] = mapped_column(Float, default=0.0)
    price_plan: Mapped[float] = mapped_column(Float, default=0.0)
    price_fact: Mapped[float] = mapped_column(Float, default=0.0)
    revenue_plan: Mapped[float] = mapped_column(Float, default=0.0)
    revenue_fact: Mapped[float] = mapped_column(Float, default=0.0)
    scenario: Mapped[str] = mapped_column(String(32), default="base")  # base|optimistic|pessimistic
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    product: Mapped[Product] = relationship("Product")
    counterparty: Mapped[Optional[Counterparty]] = relationship("Counterparty")


class ProductionPlan(Base):
    """План/факт производства. Сырьё считается от выпуска: raw = qty * product.raw_per_unit."""

    __tablename__ = "production_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    warehouse_id: Mapped[Optional[int]] = mapped_column(ForeignKey("warehouses.id"), nullable=True)
    qty_plan: Mapped[float] = mapped_column(Float, default=0.0)
    qty_fact: Mapped[float] = mapped_column(Float, default=0.0)
    raw_plan: Mapped[float] = mapped_column(Float, default=0.0)  # calculated
    raw_fact: Mapped[float] = mapped_column(Float, default=0.0)  # calculated
    scenario: Mapped[str] = mapped_column(String(32), default="base")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    product: Mapped[Product] = relationship("Product")
    warehouse: Mapped[Optional[Warehouse]] = relationship("Warehouse")


class WarehouseBalance(Base):
    """Остатки склада: расчётный vs фактический конец периода."""

    __tablename__ = "warehouse_balances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False)
    material_id: Mapped[Optional[int]] = mapped_column(ForeignKey("materials.id"), nullable=True)
    product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id"), nullable=True)
    item_kind: Mapped[str] = mapped_column(String(32), default="material")  # material|product
    opening: Mapped[float] = mapped_column(Float, default=0.0)
    income: Mapped[float] = mapped_column(Float, default=0.0)
    expense: Mapped[float] = mapped_column(Float, default=0.0)
    ending_calc: Mapped[float] = mapped_column(Float, default=0.0)
    ending_fact: Mapped[float] = mapped_column(Float, default=0.0)
    variance: Mapped[float] = mapped_column(Float, default=0.0)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    warehouse: Mapped[Warehouse] = relationship("Warehouse")
    material: Mapped[Optional[Material]] = relationship("Material")
    product: Mapped[Optional[Product]] = relationship("Product")


class BankStatement(Base):
    """Банковская выписка."""

    __tablename__ = "bank_statements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    doc_date: Mapped[date] = mapped_column(Date, nullable=False)
    doc_number: Mapped[str] = mapped_column(String(64), nullable=False)
    counterparty_id: Mapped[Optional[int]] = mapped_column(ForeignKey("counterparties.id"), nullable=True)
    counterparty_name: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    direction: Mapped[str] = mapped_column(String(16), default="out")  # in|out
    purpose: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    payment_status_id: Mapped[int] = mapped_column(ForeignKey("payment_statuses.id"), nullable=False)
    matched_service_id: Mapped[Optional[int]] = mapped_column(ForeignKey("service_payments.id"), nullable=True)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    counterparty: Mapped[Optional[Counterparty]] = relationship("Counterparty")
    payment_status: Mapped[PaymentStatus] = relationship("PaymentStatus")


class ServicePayment(Base):
    """Казначейство / услуги. НЕ сырьё.

    Routing after bank confirmation:
      - service_status = rendered (Оказана) → expense
      - service_status = not_rendered (Не оказана) → supplier AR (ДЗ поставщика услуг)
    Service confirmation allowed ONLY when bank payment is confirmed.
    """

    __tablename__ = "service_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False)
    service_name: Mapped[str] = mapped_column(String(256), nullable=False)
    counterparty_id: Mapped[int] = mapped_column(ForeignKey("counterparties.id"), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    payment_status_id: Mapped[int] = mapped_column(ForeignKey("payment_statuses.id"), nullable=False)
    service_status_id: Mapped[Optional[int]] = mapped_column(ForeignKey("service_statuses.id"), nullable=True)
    bank_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    routing: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)  # expense|supplier_ar|pending
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    counterparty: Mapped[Counterparty] = relationship("Counterparty")
    payment_status: Mapped[PaymentStatus] = relationship("PaymentStatus")
    service_status: Mapped[Optional[ServiceStatus]] = relationship("ServiceStatus")


# ─── Scenarios / AI / Mapping ───────────────────────────────────────────────


class Scenario(Base):
    __tablename__ = "scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    revenue_factor: Mapped[float] = mapped_column(Float, default=1.0)
    cost_factor: Mapped[float] = mapped_column(Float, default=1.0)
    volume_factor: Mapped[float] = mapped_column(Float, default=1.0)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class MappingProfile(Base):
    """AI / manual column mapping for Excel import."""

    __tablename__ = "mapping_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    entity: Mapped[str] = mapped_column(String(64), nullable=False)
    mapping_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AiSignal(Base):
    __tablename__ = "ai_signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    severity: Mapped[str] = mapped_column(String(16), default="info")  # info|warning|critical
    category: Mapped[str] = mapped_column(String(64), default="general")
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="heuristic")  # heuristic|llm
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)


# ─── Excel-like workbooks (FortuneSheet payload) ─────────────────────────────


class SpreadsheetWorkbook(Base):
    """Unlimited workbooks per section (entity).

    One book per section may be flagged is_system (seeded/rebuildable from engines).
    Users can add any number of additional books in the same section.
    """

    __tablename__ = "spreadsheet_workbooks"
    __table_args__ = (UniqueConstraint("entity", "slug", name="uq_workbook_entity_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(64), nullable=False, default="main")
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    locale: Mapped[str] = mapped_column(String(16), default="ru")
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    sheets: Mapped[list["SpreadsheetSheet"]] = relationship(
        "SpreadsheetSheet",
        back_populates="workbook",
        cascade="all, delete-orphan",
        order_by="SpreadsheetSheet.order_index",
    )
    cross_refs: Mapped[list["SpreadsheetCrossRef"]] = relationship(
        "SpreadsheetCrossRef",
        back_populates="target_workbook",
        cascade="all, delete-orphan",
        foreign_keys="SpreadsheetCrossRef.target_workbook_id",
    )


class SpreadsheetSheet(Base):
    __tablename__ = "spreadsheet_sheets"
    __table_args__ = (UniqueConstraint("workbook_id", "sheet_key", name="uq_sheet_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workbook_id: Mapped[int] = mapped_column(ForeignKey("spreadsheet_workbooks.id", ondelete="CASCADE"), nullable=False)
    sheet_key: Mapped[str] = mapped_column(String(64), nullable=False)  # FortuneSheet sheet id
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)  # rebuilt from operational data
    color: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    status: Mapped[int] = mapped_column(Integer, default=0)  # 1 = active tab
    # Full FortuneSheet sheet JSON: celldata[{r,c,v:{v,m,f,...}}], config, calcChain, row, column…
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    workbook: Mapped[SpreadsheetWorkbook] = relationship("SpreadsheetWorkbook", back_populates="sheets")


class SpreadsheetCrossRef(Base):
    """Cell in target workbook that references a cell in a source workbook.

    Formula form stored in cell: =EXTREF(source_workbook_id,"SheetName","A1")
    """

    __tablename__ = "spreadsheet_cross_refs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    target_workbook_id: Mapped[int] = mapped_column(
        ForeignKey("spreadsheet_workbooks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_sheet_key: Mapped[str] = mapped_column(String(64), nullable=False)
    target_row: Mapped[int] = mapped_column(Integer, nullable=False)
    target_col: Mapped[int] = mapped_column(Integer, nullable=False)
    source_workbook_id: Mapped[int] = mapped_column(
        ForeignKey("spreadsheet_workbooks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_sheet: Mapped[str] = mapped_column(String(128), nullable=False)  # name or key
    source_cell: Mapped[str] = mapped_column(String(32), nullable=False)  # A1
    formula: Mapped[str] = mapped_column(String(512), nullable=False)
    cached_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    target_workbook: Mapped[SpreadsheetWorkbook] = relationship(
        "SpreadsheetWorkbook",
        back_populates="cross_refs",
        foreign_keys=[target_workbook_id],
    )


# ─── ETL registry (TurboHub port) ────────────────────────────────────────────


class DataSource(Base):
    """Unified source registry — excel/csv/gsheet/derived tables."""

    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    type: Mapped[str] = mapped_column(String(32), default="excel")  # excel|csv|gsheet|derived|workbook
    columns_json: Mapped[list[Any]] = mapped_column(JSON, default=list)
    data_json: Mapped[list[Any]] = mapped_column(JSON, default=list)
    origin: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    meta_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class TransformRule(Base):
    """Named ETL transformation rule (toolId 1..8)."""

    __tablename__ = "transform_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    tool_id: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    bindings_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class WorkbookVersion(Base):
    """Google-Sheets-like change history snapshot for a workbook."""

    __tablename__ = "workbook_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workbook_id: Mapped[int] = mapped_column(ForeignKey("spreadsheet_workbooks.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    author: Mapped[str] = mapped_column(String(128), default="system")
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sheets_json: Mapped[list[Any]] = mapped_column(JSON, default=list)
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class WorkbookViewState(Base):
    """Last-open bookmark used to detect stale upstream dependencies."""

    __tablename__ = "workbook_view_states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workbook_id: Mapped[int] = mapped_column(
        ForeignKey("spreadsheet_workbooks.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    last_viewed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    source_hashes_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
