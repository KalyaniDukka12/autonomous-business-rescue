from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.domain_models import (
    CustomerOrder, Incident, Inventory, OrderItem, Product, PurchaseOrder, Supplier, SupplierProduct, Warehouse,
)
from app.services.rules_service import load_weights


def validate_data(db: Session) -> dict:
    checks = {
        "products": db.query(Product).count() > 0,
        "suppliers": db.query(Supplier).count() > 0,
        "warehouses": db.query(Warehouse).count() > 0,
        "orders_have_items": db.query(CustomerOrder).outerjoin(OrderItem).group_by(CustomerOrder.id)
        .having(func.count(OrderItem.id) == 0).count() == 0,
        "inventory_nonnegative": db.query(Inventory).filter(
            (Inventory.quantity < 0) | (Inventory.reserved_quantity < 0) |
            (Inventory.reserved_quantity > Inventory.quantity)
        ).count() == 0,
        "purchase_orders_linked": db.query(PurchaseOrder).count() ==
        db.query(PurchaseOrder).join(Supplier).join(Product).count(),
        "incident_orders_linked": db.query(Incident).filter(Incident.order_id.isnot(None))
        .join(CustomerOrder, Incident.order_id == CustomerOrder.id).count() ==
        db.query(Incident).filter(Incident.order_id.isnot(None)).count(),
        "supplier_catalog_linked": db.query(SupplierProduct).count() ==
        db.query(SupplierProduct).join(Supplier).join(Product).count(),
        "orders_have_fulfillment_hub": db.query(CustomerOrder).filter(
            CustomerOrder.fulfillment_warehouse_id.is_(None)).count() == 0,
        "decision_weights_valid": load_weights(db)[1] == "business_rules",
    }
    return {"valid": all(checks.values()), "checks": checks}
