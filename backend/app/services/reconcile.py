"""Bank statement ↔ service payment reconciliation and routing."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import BankStatement, PaymentStatus, ServicePayment, ServiceStatus


def _status_code(db: Session, model, status_id: int | None) -> str | None:
    if not status_id:
        return None
    row = db.get(model, status_id)
    return row.code if row else None


def route_service(db: Session, service: ServicePayment) -> str | None:
    """Apply business routing after bank confirmation.

    - Оказана (rendered) → expense
    - Не оказана (not_rendered) → supplier_ar
    Service status can be set only when bank_confirmed.
    """
    if not service.bank_confirmed:
        service.routing = "pending"
        return service.routing

    code = _status_code(db, ServiceStatus, service.service_status_id)
    if code == "rendered":
        service.routing = "expense"
    elif code == "not_rendered":
        service.routing = "supplier_ar"
    else:
        service.routing = "pending"
    return service.routing


def confirm_service_status(db: Session, service_id: int, service_status_id: int) -> tuple[ServicePayment, list[str]]:
    warnings: list[str] = []
    service = db.get(ServicePayment, service_id)
    if not service:
        raise ValueError("Услуга не найдена")
    if not service.bank_confirmed:
        warnings.append("Подтверждение оказания услуги запрещено: банк ещё не подтвердил оплату.")
        raise PermissionError(warnings[0])
    service.service_status_id = service_status_id
    route_service(db, service)
    service.confirmed_at = datetime.utcnow()
    db.add(service)
    return service, warnings


def reconcile_bank_to_services(db: Session) -> dict[str, Any]:
    """Match bank outflows to unpaid service payments by amount + counterparty."""
    paid = db.query(PaymentStatus).filter(PaymentStatus.code == "paid").one()
    pending = db.query(PaymentStatus).filter(PaymentStatus.code == "pending").one()

    banks = (
        db.query(BankStatement)
        .filter(BankStatement.direction == "out", BankStatement.is_confirmed.is_(False))
        .all()
    )
    services = (
        db.query(ServicePayment)
        .filter(ServicePayment.bank_confirmed.is_(False))
        .all()
    )

    matched = 0
    updated: list[int] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []

    used_services: set[int] = set()
    for bank in banks:
        candidates = [
            s
            for s in services
            if s.id not in used_services
            and abs(s.amount - bank.amount) < 0.01
            and (
                (bank.counterparty_id and s.counterparty_id == bank.counterparty_id)
                or (
                    bank.counterparty_name
                    and s.counterparty
                    and bank.counterparty_name.lower() in s.counterparty.name.lower()
                )
            )
        ]
        if not candidates:
            # softer match: amount only
            candidates = [
                s for s in services if s.id not in used_services and abs(s.amount - bank.amount) < 0.01
            ]
            if candidates:
                warnings.append(
                    f"Выписка {bank.doc_number}: сопоставление только по сумме (контрагент не совпал)."
                )

        if not candidates:
            continue

        service = candidates[0]
        used_services.add(service.id)
        bank.matched_service_id = service.id
        bank.payment_status_id = paid.id
        bank.is_confirmed = True
        service.bank_confirmed = True
        service.payment_status_id = paid.id
        route_service(db, service)
        db.add(bank)
        db.add(service)
        matched += 1
        updated.append(service.id)
        details.append(
            {
                "bank_id": bank.id,
                "service_id": service.id,
                "amount": bank.amount,
                "routing": service.routing,
            }
        )

    # mark remaining pending banks explicitly
    for bank in banks:
        if not bank.is_confirmed and bank.payment_status_id != paid.id:
            if bank.payment_status_id is None:
                bank.payment_status_id = pending.id
                db.add(bank)

    db.commit()
    return {
        "matched": matched,
        "updated_services": updated,
        "warnings": warnings,
        "details": details,
    }
