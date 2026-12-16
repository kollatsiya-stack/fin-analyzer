from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ─── NSI ─────────────────────────────────────────────────────────────────────


class UnitOut(ORMModel):
    id: int
    code: str
    name: str


class MaterialOut(ORMModel):
    id: int
    code: str
    name: str
    unit_id: int
    price_per_unit: float
    is_active: bool


class MaterialIn(BaseModel):
    code: str
    name: str
    unit_id: int
    price_per_unit: float = 0.0
    is_active: bool = True


class ProductOut(ORMModel):
    id: int
    code: str
    name: str
    unit_id: int
    material_id: int
    raw_per_unit: float
    price_per_unit: float
    cost_per_unit: float
    is_active: bool


class ProductIn(BaseModel):
    code: str
    name: str
    unit_id: int
    material_id: int
    raw_per_unit: float = 1.0
    price_per_unit: float = 0.0
    cost_per_unit: float = 0.0
    is_active: bool = True


class CounterpartyOut(ORMModel):
    id: int
    code: str
    name: str
    kind: str
    inn: Optional[str] = None


class CounterpartyIn(BaseModel):
    code: str
    name: str
    kind: str = "supplier"
    inn: Optional[str] = None


class WarehouseOut(ORMModel):
    id: int
    code: str
    name: str


class StatusOut(ORMModel):
    id: int
    code: str
    name: str


# ─── Custom fields ───────────────────────────────────────────────────────────


class CustomFieldDefIn(BaseModel):
    entity: str
    field_key: str
    label: str
    data_type: str = "string"
    sort_order: int = 0
    is_active: bool = True


class CustomFieldDefOut(ORMModel):
    id: int
    entity: str
    field_key: str
    label: str
    data_type: str
    sort_order: int
    is_active: bool


class CustomFieldValueIn(BaseModel):
    entity: str
    record_id: int
    field_key: str
    value: Optional[str] = None


class CustomFieldValueOut(ORMModel):
    id: int
    entity: str
    record_id: int
    field_key: str
    value: Optional[str] = None


# ─── Data sources ────────────────────────────────────────────────────────────


class SalesIn(BaseModel):
    period: str
    product_id: int
    counterparty_id: Optional[int] = None
    qty_plan: float = 0.0
    qty_fact: float = 0.0
    price_plan: float = 0.0
    price_fact: float = 0.0
    scenario: str = "base"
    notes: Optional[str] = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class SalesOut(ORMModel):
    id: int
    period: str
    product_id: int
    counterparty_id: Optional[int] = None
    qty_plan: float
    qty_fact: float
    price_plan: float
    price_fact: float
    revenue_plan: float
    revenue_fact: float
    scenario: str
    notes: Optional[str] = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class ProductionIn(BaseModel):
    period: str
    product_id: int
    warehouse_id: Optional[int] = None
    qty_plan: float = 0.0
    qty_fact: float = 0.0
    scenario: str = "base"
    notes: Optional[str] = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class ProductionOut(ORMModel):
    id: int
    period: str
    product_id: int
    warehouse_id: Optional[int] = None
    qty_plan: float
    qty_fact: float
    raw_plan: float
    raw_fact: float
    scenario: str
    notes: Optional[str] = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class WarehouseIn(BaseModel):
    period: str
    warehouse_id: int
    material_id: Optional[int] = None
    product_id: Optional[int] = None
    item_kind: str = "material"
    opening: float = 0.0
    income: float = 0.0
    expense: float = 0.0
    ending_fact: float = 0.0
    notes: Optional[str] = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class WarehouseOut(ORMModel):
    id: int
    period: str
    warehouse_id: int
    material_id: Optional[int] = None
    product_id: Optional[int] = None
    item_kind: str
    opening: float
    income: float
    expense: float
    ending_calc: float
    ending_fact: float
    variance: float
    is_anomaly: bool
    notes: Optional[str] = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class BankIn(BaseModel):
    doc_date: date
    doc_number: str
    counterparty_id: Optional[int] = None
    counterparty_name: Optional[str] = None
    amount: float
    direction: str = "out"
    purpose: Optional[str] = None
    payment_status_id: int
    matched_service_id: Optional[int] = None
    notes: Optional[str] = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class BankOut(ORMModel):
    id: int
    doc_date: date
    doc_number: str
    counterparty_id: Optional[int] = None
    counterparty_name: Optional[str] = None
    amount: float
    direction: str
    purpose: Optional[str] = None
    payment_status_id: int
    matched_service_id: Optional[int] = None
    is_confirmed: bool
    notes: Optional[str] = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class ServiceIn(BaseModel):
    period: str
    service_name: str
    counterparty_id: int
    amount: float
    payment_status_id: int
    service_status_id: Optional[int] = None
    notes: Optional[str] = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class ServiceOut(ORMModel):
    id: int
    period: str
    service_name: str
    counterparty_id: int
    amount: float
    payment_status_id: int
    service_status_id: Optional[int] = None
    bank_confirmed: bool
    routing: Optional[str] = None
    confirmed_at: Optional[datetime] = None
    notes: Optional[str] = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class ScenarioOut(ORMModel):
    id: int
    code: str
    name: str
    revenue_factor: float
    cost_factor: float
    volume_factor: float
    description: Optional[str] = None


class ScenarioIn(BaseModel):
    code: str
    name: str
    revenue_factor: float = 1.0
    cost_factor: float = 1.0
    volume_factor: float = 1.0
    description: Optional[str] = None


class AiSignalOut(ORMModel):
    id: int
    severity: str
    category: str
    title: str
    message: str
    source: str
    created_at: datetime
    is_read: bool


class ChatRequest(BaseModel):
    message: str
    context: Optional[dict[str, Any]] = None


class ChatResponse(BaseModel):
    reply: str
    source: str
    signals: list[AiSignalOut] = Field(default_factory=list)


class MappingSuggestRequest(BaseModel):
    entity: str
    columns: list[str]
    sample_rows: list[dict[str, Any]] = Field(default_factory=list)


class MappingSuggestResponse(BaseModel):
    mapping: dict[str, str]
    confidence: dict[str, float]
    source: str
    notes: str = ""


class MappingProfileIn(BaseModel):
    name: str
    entity: str
    mapping_json: dict[str, Any]


class MappingProfileOut(ORMModel):
    id: int
    name: str
    entity: str
    mapping_json: dict[str, Any]
    created_at: datetime


class ReconcileResult(BaseModel):
    matched: int
    updated_services: list[int]
    warnings: list[str]
    details: list[dict[str, Any]]


class FinmodelRequest(BaseModel):
    period_from: str = "2025-01"
    period_to: str = "2025-12"
    scenario: str = "base"


class FinmodelResponse(BaseModel):
    scenario: str
    periods: list[str]
    pnl: list[dict[str, Any]]
    cashflow: list[dict[str, Any]]
    raw_balance: list[dict[str, Any]]
    unpaid_service_ar: list[dict[str, Any]]
    plan_fact: list[dict[str, Any]]
    totals: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)


class SystemCoreMeta(BaseModel):
    entity: str
    locked_columns: list[str]
    editable_system: list[str]
    description: str
