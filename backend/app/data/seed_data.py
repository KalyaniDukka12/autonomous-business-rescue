"""Deterministic enterprise-style synthetic data. All timestamps are anchored to "now" at
seed time so due dates, delays and history are realistic whenever a demo is run."""
import csv
import json
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.domain_models import (
    ApprovalRequest, AuditLog, BusinessRule, CustomerOrder, Delivery, ExecutionRun, Incident,
    IncidentGroup, IncidentHistory, Inventory, InventoryTransfer, OrderItem, Product,
    PurchaseOrder, StockReservation, Supplier, SupplierPerformance, SupplierProduct, Warehouse,
)
from app.services.rules_service import RULE_DEFAULTS
from app.simulation.cross_incident import group_open_incidents
from app.utils import utcnow

SCENARIOS = {
    "SCENARIO_1": {"orders": ["ORD-1024"], "supplier": "SUP-001", "po": "PO-001",
                   "incident_ids": ["INC-1001"], "severity": "CRITICAL"},
    "SCENARIO_2": {"orders": ["ORD-1025", "ORD-1028", "ORD-1031"], "supplier": "SUP-001", "po": "PO-002",
                   "incident_ids": ["INC-1002", "INC-1003", "INC-1004"], "severity": "HIGH"},
    "SCENARIO_3": {"orders": ["ORD-1035"], "supplier": "SUP-001", "po": "PO-003",
                   "incident_ids": ["INC-1043"], "severity": "HIGH"},
    "SCENARIO_4": {"orders": ["ORD-1040"], "supplier": None, "po": None,
                   "incident_ids": ["INC-1044"], "severity": "HIGH"},
    "SCENARIO_5": {"orders": ["ORD-1045"], "supplier": None, "po": None,
                   "incident_ids": ["INC-1045"], "severity": "CRITICAL"},
}

PRODUCTS = [
    ("PROD-101", "ProBook X1 Enterprise Laptop (SKU-ENT-LTP-X1)", 1800, "Computing"),
    ("PROD-102", "UltraSharp 4K Enterprise Monitor (SKU-ENT-MON-4K)", 620, "Displays"),
    ("PROD-108", "42U Server Cabinet (SKU-ENT-SRV-C42)", 1450, "Infrastructure"),
    ("PROD-112", "Industrial Barcode Scanner (SKU-ENT-SCN-I7)", 480, "Operations"),
    ("PROD-115", "AI Tensor Accelerator (SKU-ENT-GPU-T9)", 9200, "Computing"),
]
SUPPLIERS = [
    ("SUP-001", "Pacific Rim Components Ltd", 0.68, 0.0, 4),
    ("SUP-002", "Midwest Domestic Supply Co", 0.93, 0.15, 2),
    ("SUP-003", "RapidTech Express Logistics", 0.88, 0.28, 1),
    ("SUP-004", "Ironclad Server Systems", 0.90, 0.45, 1),
]
# (supplier, product, lead_days, premium, capacity)
SUPPLIER_CATALOG = [
    ("SUP-002", "PROD-101", 2, 0.15, 600), ("SUP-003", "PROD-101", 1, 0.28, 300),
    ("SUP-002", "PROD-102", 2, 0.15, 600), ("SUP-003", "PROD-102", 1, 0.28, 300),
    ("SUP-004", "PROD-108", 1, 0.45, 200), ("SUP-002", "PROD-112", 2, 0.15, 400),
    ("SUP-003", "PROD-115", 1, 0.28, 0),
]
WAREHOUSES = [
    ("WH-001", "Chicago Central Hub", "Midwest"),
    ("WH-002", "Newark East Coast FC", "Northeast"),
    ("WH-003", "Dallas Southwest Distribution", "Southwest"),
]
INVENTORY = {  # product -> quantity at WH-001, WH-002, WH-003
    "PROD-101": [300, 100, 0], "PROD-102": [0, 0, 0], "PROD-108": [20, 0, 0],
    "PROD-112": [40, 0, 150], "PROD-115": [5, 0, 0],
}
# (order, customer, product, qty, SLA penalty/day, hours until due)
ORDERS = [
    ("ORD-1024", "GlobalFin Bank Corp", "PROD-101", 500, 4500, 24),
    ("ORD-1025", "CloudScale Data Centers", "PROD-102", 80, 1200, 48),
    ("ORD-1028", "Apex Health Network", "PROD-102", 60, 1800, 48),
    ("ORD-1031", "GlobalFin Bank Corp", "PROD-102", 60, 1500, 48),
    ("ORD-1035", "CloudScale Data Centers", "PROD-108", 70, 3500, 48),
    ("ORD-1040", "Apex Health Network", "PROD-112", 120, 900, 48),
    ("ORD-1045", "GlobalFin Bank Corp", "PROD-115", 40, 8000, 48),
]
# weekly on-time rates, oldest first; SUP-001 has deteriorated sharply in the latest week
PERFORMANCE_HISTORY = {
    "SUP-001": [0.91, 0.89, 0.92, 0.90, 0.88, 0.91, 0.90, 0.89, 0.92, 0.90, 0.91, 0.68],
    "SUP-002": [0.94, 0.93, 0.95, 0.94, 0.92, 0.94, 0.93, 0.95, 0.94, 0.93, 0.94, 0.93],
    "SUP-003": [0.87, 0.89, 0.88, 0.86, 0.90, 0.88, 0.87, 0.89, 0.88, 0.87, 0.89, 0.88],
    "SUP-004": [0.91, 0.90, 0.90],  # too few samples for statistics
}
# (id, days ago, supplier, product, summary, strategy, estimated, actual, hours, outcome, resolution)
PAST_INCIDENTS = [
    ("HIST-0901", 210, "SUP-001", "PROD-101", "Port customs hold delayed laptop shipment from SUP-001; VIP bank order at risk",
     "HYBRID_TRANSFER_SUPPLIER", 196000, 201500, 19.5, {"delay_days": 4, "on_time": False}, "Hybrid transfer plus backup supplier; order delivered one day late"),
    ("HIST-0902", 160, "SUP-001", "PROD-102", "Supplier SUP-001 delayed 4K monitor purchase order; three customer orders starved of stock",
     "ALT_SUPPLIER", 148000, 148000, 30.0, {"delay_days": 3, "on_time": False}, "Consolidated backup supplier purchase for all affected orders"),
    ("HIST-0903", 120, "SUP-002", "PROD-112", "Barcode scanner stockout at Chicago hub while Dallas held surplus",
     "WAREHOUSE_TRANSFER", 1700, 1700, 6.0, {"delay_days": 0, "on_time": True}, "Inter-warehouse transfer from Dallas resolved the shortage"),
    ("HIST-0904", 95, "SUP-001", "PROD-108", "Server cabinet shipment from SUP-001 held at port customs; expedite versus SLA penalty trade-off",
     "WAIT_PRIMARY", 10500, 10500, 72.0, {"delay_days": 3, "on_time": False}, "Absorbed SLA penalty; expedite premium cost more than the penalty"),
    ("HIST-0905", 70, "SUP-003", "PROD-115", "AI accelerator global stockout with no supplier capacity",
     "ESCALATED", None, None, 48.0, {"delay_days": 0, "on_time": False}, "Escalated to executives; customer received SLA credit"),
    ("HIST-0906", 45, "SUP-001", "PROD-101", "Customs clearance delay on SUP-001 laptop shipment recurring from prior quarter",
     "SPLIT_SHIPMENT", 88000, 90500, 28.0, {"delay_days": 3, "on_time": False}, "Partial shipment from stock, remainder delivered after backup supplier lead time"),
    ("HIST-0907", 30, "SUP-002", "PROD-101", "Backup supplier SUP-002 shipped laptops one day late during peak season",
     "ALT_SUPPLIER", 120000, 124000, 22.0, {"delay_days": 1, "on_time": False}, "Backup supplier purchase; minor SLA exposure"),
    ("HIST-0908", 14, "SUP-001", "PROD-102", "SUP-001 monitor purchase order delayed again by customs inspection",
     "HYBRID_TRANSFER_SUPPLIER", 64000, 64000, 20.0, {"delay_days": 3, "on_time": True}, "Warehouse transfer plus backup supplier avoided penalties"),
]


def _mirror_directory() -> Path:
    configured = Path(get_settings().synthetic_data_dir)
    return configured if configured.is_absolute() else (Path(__file__).resolve().parents[2] / configured).resolve()


MIRROR_TABLES = (
    Product, Supplier, SupplierProduct, Warehouse, Inventory, CustomerOrder, OrderItem, PurchaseOrder,
    SupplierPerformance, Delivery, IncidentHistory, BusinessRule, IncidentGroup, Incident,
    ApprovalRequest, ExecutionRun, InventoryTransfer, StockReservation, AuditLog,
)


def export_mirrors(db: Session) -> None:
    if not get_settings().export_mirrors:
        return
    output_dir = _mirror_directory()
    output_dir.mkdir(parents=True, exist_ok=True)
    for model in MIRROR_TABLES:
        columns = [column.name for column in model.__table__.columns]
        rows = [{name: getattr(record, name) for name in columns} for record in db.query(model).all()]
        table = model.__tablename__
        (output_dir / f"{table}.json").write_text(json.dumps(rows, default=str, indent=2), encoding="utf-8")
        with (output_dir / f"{table}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)


def reset_and_seed(db: Session) -> None:
    for model in (AuditLog, StockReservation, InventoryTransfer, ExecutionRun, ApprovalRequest, Incident,
                  IncidentGroup, IncidentHistory, Delivery, SupplierPerformance, PurchaseOrder, OrderItem,
                  CustomerOrder, Inventory, SupplierProduct, BusinessRule, Warehouse, Supplier, Product):
        db.execute(delete(model))
    now = utcnow()
    db.add_all([Product(id=i, name=n, unit_cost=c, category=g) for i, n, c, g in PRODUCTS])
    db.add_all([Supplier(id=i, name=n, reliability_score=r, expedite_premium_pct=p, lead_time_days=lead)
                for i, n, r, p, lead in SUPPLIERS])
    db.add_all([Warehouse(id=i, name=n, region=r) for i, n, r in WAREHOUSES])
    db.flush()
    db.add_all([SupplierProduct(supplier_id=s, product_id=p, lead_time_days=lead, expedite_premium_pct=prem,
                                available_capacity=cap) for s, p, lead, prem, cap in SUPPLIER_CATALOG])
    warehouse_ids = [w[0] for w in WAREHOUSES]
    db.add_all([Inventory(product_id=product, warehouse_id=wh, quantity=qty, reserved_quantity=0)
                for product, quantities in INVENTORY.items() for wh, qty in zip(warehouse_ids, quantities)])
    for order_id, customer, product, quantity, penalty, due_hours in ORDERS:
        db.add(CustomerOrder(id=order_id, customer_name=customer, order_date=now - timedelta(days=1),
                             expected_delivery_date=now + timedelta(hours=due_hours), status="OPEN",
                             sla_penalty_per_day=penalty, fulfillment_warehouse_id="WH-001"))
        db.add(OrderItem(order_id=order_id, product_id=product, quantity=quantity, fulfilled_quantity=0))
        db.add(Delivery(id=f"DLV-{order_id[-4:]}", order_id=order_id, carrier_tracking="1Z999AA10123456784",
                        status="IN_TRANSIT", last_updated=now))
    db.add_all([
        PurchaseOrder(id="PO-001", supplier_id="SUP-001", product_id="PROD-101", quantity=200,
                      order_date=now - timedelta(days=5), expected_delivery_date=now + timedelta(days=3),
                      status="DELAYED", delay_days=3),
        PurchaseOrder(id="PO-002", supplier_id="SUP-001", product_id="PROD-102", quantity=200,
                      order_date=now - timedelta(days=4), expected_delivery_date=now + timedelta(days=3),
                      status="DELAYED", delay_days=3),
        PurchaseOrder(id="PO-003", supplier_id="SUP-001", product_id="PROD-108", quantity=50,
                      order_date=now - timedelta(days=6), expected_delivery_date=now + timedelta(days=5),
                      status="DELAYED", delay_days=3),
    ])
    for supplier_id, rates in PERFORMANCE_HISTORY.items():
        for index, rate in enumerate(rates):
            weeks_ago = len(rates) - 1 - index
            db.add(SupplierPerformance(supplier_id=supplier_id, on_time_rate=rate,
                                       average_delay_days=round((1 - rate) * 10, 2),
                                       observed_at=now - timedelta(weeks=weeks_ago, minutes=index)))
    db.add_all([BusinessRule(id=rule_id, name=name, value=value, description=description)
                for rule_id, (name, value, description) in RULE_DEFAULTS.items()])
    for hid, days_ago, supplier, product, summary, strategy, estimated, actual, hours, outcome, resolution in PAST_INCIDENTS:
        db.add(IncidentHistory(id=hid, incident_id=None, supplier_id=supplier, product_id=product,
                               summary=summary, resolution=resolution, selected_strategy=strategy,
                               estimated_cost=estimated, actual_cost=actual, resolution_hours=hours,
                               supplier_outcome=outcome, resolved_at=now - timedelta(days=days_ago)))
    db.commit()
    export_mirrors(db)


def trigger_scenario(db: Session, scenario_id: str) -> list[Incident]:
    if scenario_id not in SCENARIOS:
        raise ValueError(f"Unknown scenario: {scenario_id}")
    spec = SCENARIOS[scenario_id]
    existing = db.query(Incident).filter(Incident.scenario_id == scenario_id).order_by(Incident.id).all()
    if existing:
        return existing
    now = utcnow()
    incidents = []
    for incident_id, order_id in zip(spec["incident_ids"], spec["orders"]):
        item = db.query(OrderItem).filter(OrderItem.order_id == order_id).first()
        incidents.append(Incident(
            id=incident_id, scenario_id=scenario_id, order_id=order_id, supplier_id=spec["supplier"],
            product_id=item.product_id, purchase_order_id=spec["po"],
            root_cause_id=spec["po"] or f"ROOT-{scenario_id}",
            title=f"Supply disruption affecting {order_id}", status="DETECTED",
            severity=spec["severity"], created_at=now))
    db.add_all(incidents)
    db.flush()
    db.add(AuditLog(incident_id=incidents[0].id, agent="data", action="SCENARIO_TRIGGERED",
                    details={"scenario_id": scenario_id, "incident_ids": [i.id for i in incidents]},
                    created_at=now))
    db.commit()
    group_open_incidents(db)
    export_mirrors(db)
    return db.query(Incident).filter(Incident.scenario_id == scenario_id).order_by(Incident.id).all()
