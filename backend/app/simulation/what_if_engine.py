from sqlalchemy.orm import Session

from app.errors import NotFoundError, ValidationFailedError
from app.models.domain_models import Product, Supplier, SupplierProduct
from app.services.rules_service import load_rules
from app.simulation.impact_calculator import sla_exposure


def compare_scenarios(db: Session, product_id: str, shortage_quantity: int,
                      supplier_id: str | None = None, warehouse_transfer_quantity: int = 0,
                      delay_days: int = 0, split_quantity: int = 0,
                      sla_penalty_per_day: float = 0) -> dict:
    """Deterministic what-if cost comparison using catalog terms and business rules."""
    product = db.get(Product, product_id)
    if product is None:
        raise NotFoundError(f"Product not found: {product_id}")
    supplier = db.get(Supplier, supplier_id) if supplier_id else None
    if supplier_id and supplier is None:
        raise NotFoundError(f"Supplier not found: {supplier_id}")
    premium, lead_days, capacity = 0.0, None, None
    if supplier:
        terms = db.query(SupplierProduct).filter_by(supplier_id=supplier.id, product_id=product.id).first()
        if terms is None:
            raise ValidationFailedError(f"{supplier.id} does not supply {product.id}")
        premium, lead_days, capacity = terms.expedite_premium_pct, terms.lead_time_days, terms.available_capacity
    transfer_qty = min(shortage_quantity, warehouse_transfer_quantity)
    supplier_qty = max(0, shortage_quantity - transfer_qty)
    capacity_ok = capacity is None or supplier_qty <= capacity
    supplier_cost = supplier_qty * product.unit_cost * (1 + premium) if supplier else 0.0
    transfer_cost = transfer_qty * load_rules(db).get("TRANSFER_COST")
    exposure = sla_exposure(sla_penalty_per_day, delay_days)
    return {
        "product_id": product_id, "shortage_quantity": shortage_quantity,
        "supplier_id": supplier_id, "supplier_lead_days": lead_days, "supplier_capacity_sufficient": capacity_ok,
        "supplier_quantity": supplier_qty if supplier else 0, "transfer_quantity": transfer_qty,
        "supplier_cost": round(supplier_cost, 2), "transfer_cost": round(transfer_cost, 2),
        "total_rescue_cost": round(supplier_cost + transfer_cost, 2),
        "sla_penalty_exposure": exposure,
        "split_quantity": min(split_quantity, shortage_quantity),
        "expedite_beats_penalty": supplier is not None and capacity_ok and supplier_cost + transfer_cost < exposure,
    }
