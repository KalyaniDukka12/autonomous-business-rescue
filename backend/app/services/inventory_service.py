"""Single source of truth for stock arithmetic.

Monitoring, investigation, decision and execution all go through this module so a
shortage means the same thing everywhere:

    requirement      units still owed to the order(s)  (ordered - already fulfilled)
    local_available  unreserved units at the fulfilling hub
    transferable     unreserved units other hubs can donate under the transfer rules
    shortage         units that still must be procured after local stock and transfers

Inventory reserved for other commitments is never counted, and a unit is never counted
both as local stock and as transferable stock.
"""
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models.domain_models import CustomerOrder, Inventory, OrderItem
from app.services.rules_service import RuleSet, load_rules
from app.utils import as_utc


@dataclass(frozen=True)
class WarehouseStock:
    warehouse_id: str
    on_hand: int
    reserved: int

    @property
    def available(self) -> int:
        return max(0, self.on_hand - self.reserved)


@dataclass(frozen=True)
class InventorySnapshot:
    """Stock for one product read in a single query, then reused for the whole decision."""
    product_id: str
    stocks: dict[str, WarehouseStock]

    def available(self, warehouse_id: str) -> int:
        stock = self.stocks.get(warehouse_id)
        return stock.available if stock else 0

    @property
    def network_available(self) -> int:
        return sum(stock.available for stock in self.stocks.values())

    def to_dict(self) -> dict:
        return {"product_id": self.product_id,
                "stocks": {wh: {"on_hand": s.on_hand, "reserved": s.reserved, "available": s.available}
                           for wh, s in sorted(self.stocks.items())}}

    @classmethod
    def from_dict(cls, data: dict) -> "InventorySnapshot":
        return cls(data["product_id"], {wh: WarehouseStock(wh, v["on_hand"], v["reserved"])
                                        for wh, v in data["stocks"].items()})


def take_snapshot(db: Session, product_id: str) -> InventorySnapshot:
    rows = db.query(Inventory).filter(Inventory.product_id == product_id).all()
    return InventorySnapshot(product_id, {r.warehouse_id: WarehouseStock(r.warehouse_id, r.quantity, r.reserved_quantity)
                                          for r in rows})


@dataclass(frozen=True)
class TransferLeg:
    source: str
    destination: str
    quantity: int
    unit_cost: float
    lead_days: int

    @property
    def cost(self) -> float:
        return round(self.quantity * self.unit_cost, 2)

    def to_dict(self) -> dict:
        return {"source": self.source, "destination": self.destination, "quantity": self.quantity,
                "unit_cost": self.unit_cost, "lead_days": self.lead_days, "cost": self.cost}


@dataclass(frozen=True)
class TransferPlan:
    destination: str
    legs: tuple[TransferLeg, ...] = ()

    @property
    def quantity(self) -> int:
        return sum(leg.quantity for leg in self.legs)

    @property
    def cost(self) -> float:
        return round(sum(leg.cost for leg in self.legs), 2)

    @property
    def lead_days(self) -> int:
        return max((leg.lead_days for leg in self.legs), default=0)


def plan_transfers(snapshot: InventorySnapshot, destination: str, quantity_needed: int,
                   rules: RuleSet) -> TransferPlan:
    """Greedy plan from the hubs with the most spare stock, honouring retain/cap rules."""
    remaining = min(max(0, quantity_needed), int(rules.get("MAX_TRANSFER_UNITS")))
    retain = int(rules.get("DONOR_RETAIN_UNITS"))
    donors = sorted(((wh, max(0, stock.available - retain)) for wh, stock in snapshot.stocks.items()
                     if wh != destination), key=lambda item: (-item[1], item[0]))
    legs: list[TransferLeg] = []
    for warehouse_id, spare in donors:
        if remaining <= 0:
            break
        quantity = min(spare, remaining)
        if quantity > 0:
            legs.append(TransferLeg(warehouse_id, destination, quantity, rules.get("TRANSFER_COST"),
                                    int(rules.get("TRANSFER_LEAD_DAYS"))))
            remaining -= quantity
    return TransferPlan(destination, tuple(legs))


@dataclass(frozen=True)
class TransferFeasibility:
    feasible: bool
    plan: TransferPlan
    reason: str


def transfer_feasibility(snapshot: InventorySnapshot, destination: str, quantity: int,
                         rules: RuleSet) -> TransferFeasibility:
    plan = plan_transfers(snapshot, destination, quantity, rules)
    if quantity <= 0:
        return TransferFeasibility(True, plan, "No transfer required")
    if plan.quantity >= quantity:
        return TransferFeasibility(True, plan, f"{plan.quantity} units available across {len(plan.legs)} hub(s)")
    return TransferFeasibility(False, plan, f"Only {plan.quantity} of {quantity} units can be transferred under current rules")


@dataclass(frozen=True)
class ShortageAssessment:
    product_id: str
    destination: str
    requirement: int
    local_available: int
    transfer_plan: TransferPlan
    network_available: int
    snapshot: InventorySnapshot = field(repr=False)

    @property
    def local_gap(self) -> int:
        return max(0, self.requirement - self.local_available)

    @property
    def transferable(self) -> int:
        return self.transfer_plan.quantity

    @property
    def shortage(self) -> int:
        return max(0, self.local_gap - self.transferable)

    def to_dict(self) -> dict:
        return {"product_id": self.product_id, "destination": self.destination,
                "requirement": self.requirement, "local_available": self.local_available,
                "local_gap": self.local_gap, "transferable": self.transferable,
                "network_available": self.network_available, "shortage": self.shortage,
                "transfer_legs": [leg.to_dict() for leg in self.transfer_plan.legs],
                "snapshot": self.snapshot.to_dict()}


def assess_shortage(snapshot: InventorySnapshot, destination: str, requirement: int,
                    rules: RuleSet) -> ShortageAssessment:
    requirement = max(0, requirement)
    local = snapshot.available(destination)
    plan = plan_transfers(snapshot, destination, max(0, requirement - local), rules)
    return ShortageAssessment(snapshot.product_id, destination, requirement, local, plan,
                              snapshot.network_available, snapshot)


@dataclass(frozen=True)
class DemandMember:
    order_id: str
    requirement: int
    sla_penalty_per_day: float
    due: object  # datetime (UTC)


def order_requirement(db: Session, order_id: str, product_id: str) -> int:
    items = db.query(OrderItem).filter(OrderItem.order_id == order_id, OrderItem.product_id == product_id).all()
    return sum(max(0, item.quantity - item.fulfilled_quantity) for item in items)


def demand_members(db: Session, order_ids: list[str], product_id: str) -> list[DemandMember]:
    """Orders sorted by priority: highest SLA penalty first, then earliest due date."""
    members = []
    for order_id in dict.fromkeys(order_ids):
        order = db.get(CustomerOrder, order_id)
        if order is None:
            continue
        members.append(DemandMember(order.id, order_requirement(db, order.id, product_id),
                                    order.sla_penalty_per_day, as_utc(order.expected_delivery_date)))
    return sorted(members, key=lambda m: (-m.sla_penalty_per_day, m.due, m.order_id))


def assess_demand(db: Session, product_id: str, destination: str, order_ids: list[str],
                  snapshot: InventorySnapshot | None = None, rules: RuleSet | None = None
                  ) -> tuple[ShortageAssessment, list[DemandMember]]:
    """Consolidated shortage for one or more orders of the same product (no double counting)."""
    rules = rules or load_rules(db)
    snapshot = snapshot or take_snapshot(db, product_id)
    members = demand_members(db, order_ids, product_id)
    return assess_shortage(snapshot, destination, sum(m.requirement for m in members), rules), members


def allocate_by_priority(members: list[DemandMember], available: int) -> dict[str, int]:
    """Split available units across orders, highest priority first."""
    allocation, remaining = {}, max(0, available)
    for member in members:
        take = min(member.requirement, remaining)
        allocation[member.order_id] = take
        remaining -= take
    return allocation


def validate_reservation(snapshot: InventorySnapshot, warehouse_id: str, quantity: int) -> tuple[bool, str]:
    if quantity < 0:
        return False, "Reservation quantity must not be negative"
    available = snapshot.available(warehouse_id)
    if quantity > available:
        return False, f"{warehouse_id} has {available} unreserved units but {quantity} are required"
    return True, "ok"
