"""
Deterministic demo-data seed for RevenuePilot.

Run with:
    python -m app.seed.seed_database

Behavior (idempotent-by-reset, per Phase 2 spec option A):
  - Uses a FIXED merchant id. On every run, if that merchant already
    exists, it is deleted first -- every child row (customers, products,
    orders, payments, campaigns, opportunities, policies, audit logs,
    agent sessions, etc.) cascades away with it because every
    merchant-owned FK is declared ON DELETE CASCADE. The full demo
    dataset is then regenerated from scratch.
  - A fixed random seed (RANDOM_SEED) drives every random choice, so
    running this script twice produces IDENTICAL row content (not just
    matching counts) whenever it's run on the same calendar day, and
    the same *shape* of data (segment mixes, opportunity patterns) any
    day it's run -- recent-activity timestamps are naturally relative to
    "today" so the demo always looks current.

This script intentionally does NOT create any Opportunity, AgentAction,
or Campaign-execution rows that would require the detection engine
(Phase 5), policy engine (Phase 7), or agent orchestrator (Phase 6) --
only the underlying transactional data those future phases will read.
"""
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from passlib.context import CryptContext
from sqlalchemy import bindparam, delete, insert, select, update

from app.core.constants import DEMO_MERCHANT_ID, DEMO_USER_EMAIL, DEMO_USER_ID
from app.db.session import SessionLocal
from app.models.campaign import Campaign, CampaignTarget, Offer
from app.models.customer import Customer
from app.models.enums import (
    CampaignStatus,
    CampaignTargetStatus,
    CampaignType,
    CustomerSegment,
    DiscountType,
    MarginBand,
    OrderStatus,
    PaymentStatus,
    PolicyActionType,
    RelationType,
    UserRole,
)
from app.models.merchant import Merchant, User
from app.models.order import Order, OrderItem
from app.models.payment import Payment
from app.models.policy import Policy
from app.models.product import Product, ProductRelation
from app.seed.reference_data import (
    CATEGORY_PRICE_RANGES,
    CATEGORY_PRODUCT_NOUNS,
    PRODUCT_NAME_SUFFIXES,
    PRODUCTS_PER_CATEGORY,
)
from app.seed.utils import det_uuid, money

RANDOM_SEED = 20260829

# Fixed, well-known ids so the demo merchant/user are stable across reseeds
# (defined once in app.core.constants so app/core/demo_auth.py can never drift).
MERCHANT_ID = DEMO_MERCHANT_ID
DEMO_USER_PASSWORD = "RevenuePilotDemo!2026"  # demo-only credential, documented in README

TOTAL_CUSTOMERS = 5200
SEGMENT_SHARES = {
    CustomerSegment.NEW: 0.20,
    CustomerSegment.ACTIVE: 0.50,
    CustomerSegment.AT_RISK: 0.15,
    CustomerSegment.CHURNED: 0.10,
    CustomerSegment.VIP: 0.05,
}

BATCH_SIZE = 2000
NOW = datetime.now(timezone.utc)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def bulk_insert(session, model, rows: list[dict]) -> None:
    if not rows:
        return
    table = model.__table__
    for i in range(0, len(rows), BATCH_SIZE):
        session.execute(insert(table), rows[i : i + BATCH_SIZE])


def reset_demo_merchant(session) -> None:
    """Delete the fixed demo merchant (and everything cascading from it)."""
    existing = session.execute(select(Merchant.id).where(Merchant.id == MERCHANT_ID)).first()
    if existing:
        session.execute(delete(Merchant).where(Merchant.id == MERCHANT_ID))
        session.commit()
        print("Existing demo merchant found -- deleted (cascade) before reseeding.")
    else:
        print("No existing demo merchant found -- seeding fresh.")


def create_merchant_and_user(session) -> None:
    now = datetime.now(timezone.utc)
    session.execute(
        insert(Merchant.__table__),
        [{
            "id": MERCHANT_ID,
            "business_name": "Aarambh Lifestyle",
            "industry": "E-commerce / D2C Retail",
            "created_at": now,
            "updated_at": now,
        }],
    )
    session.execute(
        insert(User.__table__),
        [{
            "id": DEMO_USER_ID,
            "merchant_id": MERCHANT_ID,
            "email": DEMO_USER_EMAIL,
            "password_hash": pwd_context.hash(DEMO_USER_PASSWORD),
            "role": UserRole.MERCHANT_ADMIN,
            "created_at": now,
            "updated_at": now,
        }],
    )
    session.commit()
    print(f"Created merchant 'Aarambh Lifestyle' and demo user {DEMO_USER_EMAIL}.")


def build_products(rng: random.Random) -> list[dict]:
    """
    Returns a list of product dicts. Each dict carries an extra
    in-memory-only "_tag" key (strong/stable/declining/underperforming)
    used later to bias order timing/frequency -- it is stripped before
    the row is inserted since there is no such DB column.
    """
    tag_weights = {"strong": 0.25, "stable": 0.45, "declining": 0.20, "underperforming": 0.10}
    tags = list(tag_weights.keys())
    tag_probs = list(tag_weights.values())
    margin_weights = [MarginBand.LOW, MarginBand.MEDIUM, MarginBand.HIGH]
    margin_probs = [0.30, 0.50, 0.20]

    products: list[dict] = []
    now = datetime.now(timezone.utc)

    for category, nouns in CATEGORY_PRODUCT_NOUNS.items():
        combos = [f"{noun}{suffix}" for noun in nouns for suffix in PRODUCT_NAME_SUFFIXES]
        rng.shuffle(combos)
        names = combos[:PRODUCTS_PER_CATEGORY]
        lo, hi = CATEGORY_PRICE_RANGES[category]

        for name in names:
            price = money(rng.uniform(lo, hi))
            products.append({
                "id": det_uuid(rng),
                "merchant_id": MERCHANT_ID,
                "name": name,
                "category": category,
                "price": price,
                "inventory": 0 if rng.random() < 0.05 else rng.randint(5, 500),
                "margin_band": rng.choices(margin_weights, weights=margin_probs, k=1)[0],
                "is_active": True,
                "created_at": now,
                "updated_at": now,
                "_tag": rng.choices(tags, weights=tag_probs, k=1)[0],
            })
    return products


def build_product_relations(rng: random.Random, products: list[dict]) -> list[dict]:
    by_category: dict[str, list[dict]] = {}
    for p in products:
        by_category.setdefault(p["category"], []).append(p)

    seen_edges: set[tuple] = set()
    relations: list[dict] = []
    now = datetime.now(timezone.utc)

    def add_relation(product_id, related_id, relation_type, strength):
        key = (product_id, related_id, relation_type)
        if key in seen_edges or product_id == related_id:
            return
        seen_edges.add(key)
        relations.append({
            "id": det_uuid(rng),
            "product_id": product_id,
            "related_product_id": related_id,
            "relation_type": relation_type,
            "strength_score": Decimal(str(strength)).quantize(Decimal("0.001")),
            "created_at": now,
            "updated_at": now,
        })

    # Cross-sell + bundle: frequently-bought-together pairs within a category.
    for category, items in by_category.items():
        for product in items:
            if rng.random() < 0.35:
                candidates = [p for p in items if p["id"] != product["id"]]
                rng.shuffle(candidates)
                for other in candidates[: rng.randint(1, 3)]:
                    add_relation(product["id"], other["id"], RelationType.CROSS_SELL, rng.uniform(0.55, 0.95))

        # Bundle: a handful of extra pairings per category.
        if len(items) >= 2:
            for _ in range(3):
                a, b = rng.sample(items, 2)
                add_relation(a["id"], b["id"], RelationType.BUNDLE, rng.uniform(0.4, 0.7))

    # Upsell: cheaper product -> pricier product in the same category (>=1.4x price).
    for category, items in by_category.items():
        sorted_items = sorted(items, key=lambda p: p["price"])
        midpoint = len(sorted_items) // 2
        cheaper_half = sorted_items[:midpoint]
        pricier_half = sorted_items[midpoint:]
        for cheap in cheaper_half:
            if rng.random() < 0.30:
                upgrade_candidates = [p for p in pricier_half if p["price"] >= cheap["price"] * Decimal("1.4")]
                if upgrade_candidates:
                    target = rng.choice(upgrade_candidates)
                    add_relation(cheap["id"], target["id"], RelationType.UPSELL, rng.uniform(0.4, 0.85))

    return relations


def assign_customer_segments(rng: random.Random) -> list[CustomerSegment]:
    segments: list[CustomerSegment] = []
    for segment, share in SEGMENT_SHARES.items():
        segments.extend([segment] * round(TOTAL_CUSTOMERS * share))
    while len(segments) < TOTAL_CUSTOMERS:
        segments.append(CustomerSegment.ACTIVE)
    segments = segments[:TOTAL_CUSTOMERS]
    rng.shuffle(segments)
    return segments


FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Ayaan",
    "Krishna", "Ishaan", "Ananya", "Diya", "Saanvi", "Aadhya", "Kiara", "Myra",
    "Anika", "Navya", "Riya", "Prisha", "Rohan", "Karan", "Neha", "Priya",
    "Sanjay", "Meera", "Rahul", "Pooja", "Vikram", "Sneha",
]
LAST_NAMES = [
    "Sharma", "Verma", "Gupta", "Iyer", "Nair", "Reddy", "Rao", "Patel",
    "Mehta", "Joshi", "Kapoor", "Malhotra", "Chatterjee", "Bose", "Pillai",
    "Menon", "Agarwal", "Bhat", "Desai", "Kulkarni",
]
PREFERRED_CATEGORIES = list(CATEGORY_PRODUCT_NOUNS.keys())


def build_customers(rng: random.Random) -> list[dict]:
    segments = assign_customer_segments(rng)
    customers: list[dict] = []
    now = datetime.now(timezone.utc)
    used_emails: set[str] = set()

    for i, segment in enumerate(segments):
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        base_email = f"{first.lower()}.{last.lower()}{i}@example.com"
        while base_email in used_emails:
            base_email = f"{first.lower()}.{last.lower()}{i}.{rng.randint(1000,9999)}@example.com"
        used_emails.add(base_email)

        customers.append({
            "id": det_uuid(rng),
            "merchant_id": MERCHANT_ID,
            "name": f"{first} {last}",
            "email": base_email,
            "phone": f"+91{rng.randint(6000000000, 9999999999)}",
            "first_order_at": None,
            "last_order_at": None,
            "lifetime_value": Decimal("0.00"),
            "segment": segment,
            "created_at": now,
            "updated_at": now,
            "_preferred_category": rng.choice(PREFERRED_CATEGORIES),
        })
    return customers


SEGMENT_ORDER_COUNT_RANGE = {
    CustomerSegment.VIP: (6, 18),
    CustomerSegment.ACTIVE: (1, 4),
    CustomerSegment.AT_RISK: (2, 6),
    CustomerSegment.CHURNED: (1, 2),
    CustomerSegment.NEW: (0, 1),
}
# (min_days_ago, max_days_ago) window each segment's orders fall within.
SEGMENT_DAYS_AGO_RANGE = {
    CustomerSegment.VIP: (0, 365),
    CustomerSegment.ACTIVE: (0, 120),
    CustomerSegment.NEW: (0, 30),
    CustomerSegment.AT_RISK: (100, 380),
    CustomerSegment.CHURNED: (300, 500),
}
GST_RATE = Decimal("0.05")
FREE_SHIPPING_THRESHOLD = Decimal("999.00")
STANDARD_SHIPPING = Decimal("49.00")


def _pick_status(rng: random.Random, segment: CustomerSegment) -> OrderStatus:
    if segment in (CustomerSegment.AT_RISK, CustomerSegment.CHURNED):
        return OrderStatus.REFUNDED if rng.random() < 0.05 else OrderStatus.PAID
    return rng.choices(
        [OrderStatus.PAID, OrderStatus.CART_ABANDONED, OrderStatus.FAILED, OrderStatus.REFUNDED],
        weights=[75, 15, 7, 3],
        k=1,
    )[0]


def _pick_days_ago(rng: random.Random, segment: CustomerSegment, product_tag: str) -> int:
    lo, hi = SEGMENT_DAYS_AGO_RANGE[segment]
    days_ago = rng.randint(lo, hi)
    if segment in (CustomerSegment.AT_RISK, CustomerSegment.CHURNED):
        return days_ago  # always old, no tag-based recency nudging
    if product_tag == "strong":
        days_ago = int(days_ago * rng.uniform(0.2, 0.6))
    elif product_tag == "declining":
        days_ago = min(hi, int(days_ago + (hi - days_ago) * rng.uniform(0.3, 0.7)))
    return days_ago


def build_orders_items_payments(
    rng: random.Random, customers: list[dict], products: list[dict], relations: list[dict],
):
    """
    Generates orders, order_items, and payments in one pass, and mutates
    `customers` in place with computed first_order_at/last_order_at/
    lifetime_value (derived only from real PAID orders -- never fabricated
    independently of the transactional data).
    """
    products_by_id = {p["id"]: p for p in products}
    by_category: dict[str, list[dict]] = {}
    for p in products:
        by_category.setdefault(p["category"], []).append(p)

    relations_by_product: dict = {}
    for r in relations:
        relations_by_product.setdefault(r["product_id"], []).append(r["related_product_id"])

    tag_weight_map = {"strong": 8, "stable": 5, "declining": 4, "underperforming": 0.5}

    orders: list[dict] = []
    order_items: list[dict] = []
    payments: list[dict] = []
    customer_paid_orders: dict = {}  # customer_id -> list[(created_at, total)]

    for customer in customers:
        segment = customer["segment"]
        min_count, max_count = SEGMENT_ORDER_COUNT_RANGE[segment]
        order_count = rng.randint(min_count, max_count)
        preferred_pool = by_category[customer["_preferred_category"]]

        for _ in range(order_count):
            status = _pick_status(rng, segment)
            high_intent = status == OrderStatus.CART_ABANDONED

            # Pick a primary product (weighted by popularity tag), mostly
            # from the customer's preferred category.
            pool = preferred_pool if rng.random() < 0.70 else products
            weights = [tag_weight_map[p["_tag"]] for p in pool]
            primary = rng.choices(pool, weights=weights, k=1)[0]

            days_ago = _pick_days_ago(rng, segment, primary["_tag"])
            created_at = NOW - timedelta(days=days_ago, hours=rng.randint(0, 23), minutes=rng.randint(0, 59))

            if high_intent:
                item_count = rng.randint(2, 4)
            else:
                item_count = rng.choices([1, 2, 3, 4, 5], weights=[35, 30, 20, 10, 5], k=1)[0]

            chosen_products = [primary]
            related_ids = relations_by_product.get(primary["id"], [])
            if related_ids and rng.random() < 0.40:
                for rid in rng.sample(related_ids, k=min(len(related_ids), item_count - 1)):
                    if rid in products_by_id:
                        chosen_products.append(products_by_id[rid])

            while len(chosen_products) < item_count:
                candidates = preferred_pool if high_intent else pool
                if high_intent:
                    median_price = sorted(p["price"] for p in candidates)[len(candidates) // 2]
                    candidates = [p for p in candidates if p["price"] >= median_price] or candidates
                chosen_products.append(rng.choice(candidates))

            order_id = det_uuid(rng)
            items_for_order = []
            subtotal = Decimal("0.00")
            for product in chosen_products[:item_count]:
                quantity = rng.randint(1, 3) if not high_intent else rng.randint(1, 2)
                unit_price = product["price"]
                line_total = money(unit_price * quantity)
                subtotal += line_total
                items_for_order.append({
                    "id": det_uuid(rng),
                    "order_id": order_id,
                    "product_id": product["id"],
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "line_total": line_total,
                    "created_at": created_at,
                    "updated_at": created_at,
                })

            discount_amount = Decimal("0.00")
            if not high_intent and rng.random() < 0.20:
                discount_amount = money(subtotal * Decimal(str(rng.choice([0.05, 0.08, 0.10]))))
            shipping_amount = Decimal("0.00") if subtotal >= FREE_SHIPPING_THRESHOLD else STANDARD_SHIPPING
            tax_amount = money(subtotal * GST_RATE)
            total = subtotal - discount_amount + shipping_amount + tax_amount

            completed_at = None
            if status != OrderStatus.CART_ABANDONED:
                completed_at = created_at + timedelta(minutes=rng.randint(5, 120))

            orders.append({
                "id": order_id,
                "merchant_id": MERCHANT_ID,
                "customer_id": customer["id"],
                "status": status,
                "subtotal": subtotal,
                "discount_amount": discount_amount,
                "shipping_amount": shipping_amount,
                "tax_amount": tax_amount,
                "total": total,
                "currency": "INR",
                "completed_at": completed_at,
                "created_at": created_at,
                "updated_at": completed_at or created_at,
            })
            order_items.extend(items_for_order)

            if status != OrderStatus.CART_ABANDONED:
                payment_status = {
                    OrderStatus.PAID: PaymentStatus.CAPTURED,
                    OrderStatus.FAILED: PaymentStatus.FAILED,
                    OrderStatus.REFUNDED: PaymentStatus.REFUNDED,
                }[status]
                payments.append({
                    "id": det_uuid(rng),
                    "order_id": order_id,
                    "merchant_id": MERCHANT_ID,
                    "razorpay_order_id": None,
                    "razorpay_payment_id": None,
                    "razorpay_payment_link_id": None,
                    "status": payment_status,
                    "amount": total,
                    "idempotency_key": f"seed-payment-{order_id}",
                    "raw_webhook_ref": None,
                    "created_at": completed_at,
                    "updated_at": completed_at,
                })

            if status == OrderStatus.PAID:
                customer_paid_orders.setdefault(customer["id"], []).append((created_at, total))

    # Roll up real order data into customer aggregates.
    for customer in customers:
        paid = customer_paid_orders.get(customer["id"], [])
        if paid:
            paid.sort(key=lambda t: t[0])
            customer["first_order_at"] = paid[0][0]
            customer["last_order_at"] = paid[-1][0]
            customer["lifetime_value"] = money(sum((t for _, t in paid), Decimal("0.00")))

    return orders, order_items, payments


def build_policy(rng: random.Random) -> dict:
    """
    `allowed_actions` empty means "no allowlist restriction" (every
    `PolicyActionType` is permitted by default) -- symmetric with
    `allowed_segments`. `blocked_actions` carries one entry
    (`win_back_outreach`) purely as a live demonstration that the
    Phase 7 policy engine's action-type exception list actually works,
    matching the example called out in `app/models/policy.py`'s
    docstring: a merchant can blanket-block a specific action type
    regardless of how conservative its numeric guardrails are.
    """
    now = datetime.now(timezone.utc)
    return {
        "id": det_uuid(rng),
        "merchant_id": MERCHANT_ID,
        "max_discount_percent": Decimal("10.00"),
        "max_campaign_budget": Decimal("20000.00"),
        "max_transaction_amount": Decimal("50000.00"),
        "approval_required": True,
        "allowed_actions": [],
        "blocked_actions": [PolicyActionType.WIN_BACK_OUTREACH.value],
        "created_at": now,
        "updated_at": now,
        # --- Phase 7 guardrail defaults ---
        "max_discount_amount": Decimal("2000.00"),
        "min_margin_percent": Decimal("15.00"),
        "daily_budget": Decimal("5000.00"),
        "monthly_budget": Decimal("50000.00"),
        "allowed_segments": [],
        "cooldown_hours": 48,
        "max_outreach_attempts": 3,
    }


CAMPAIGN_TEMPLATES = [
    ("Abandoned Cart Winback - Free Shipping", CampaignType.ABANDONED_CART_RECOVERY),
    ("Weekend Abandoned Cart Nudge", CampaignType.ABANDONED_CART_RECOVERY),
    ("We Miss You - 10% Back", CampaignType.REACTIVATION),
    ("Quarterly Reactivation Push", CampaignType.REACTIVATION),
    ("Frequently Bought Together", CampaignType.CROSS_SELL),
    ("Complete the Set", CampaignType.CROSS_SELL),
    ("Upgrade to Pro", CampaignType.UPSELL),
    ("Festive Bundle Push", CampaignType.BUNDLE),
    ("New Season Launch", CampaignType.GENERIC),
    ("Loyalty Appreciation Week", CampaignType.GENERIC),
]


# (min_days_ago, max_days_ago) a campaign in this status was created --
# e.g. a COMPLETED campaign must have been created well in the past,
# never "just now", so its lifecycle timestamps are actually realistic
# rather than every campaign/target appearing to spring into existence
# at seed-run time.
CAMPAIGN_STATUS_DAYS_AGO_RANGE = {
    CampaignStatus.COMPLETED: (45, 210),
    CampaignStatus.ACTIVE: (5, 40),
    CampaignStatus.CANCELLED: (15, 90),
    CampaignStatus.DRAFT: (0, 10),
}


def build_campaigns_targets_offers(rng: random.Random, customers: list[dict], orders: list[dict]):
    now = datetime.now(timezone.utc)
    orders_by_customer: dict = {}
    for o in orders:
        orders_by_customer.setdefault(o["customer_id"], []).append(o)

    abandoned_customers = [
        c for c in customers
        if any(o["status"] == OrderStatus.CART_ABANDONED for o in orders_by_customer.get(c["id"], []))
    ]
    inactive_customers = [c for c in customers if c["segment"] in (CustomerSegment.AT_RISK, CustomerSegment.CHURNED)]
    engaged_customers = [c for c in customers if c["segment"] in (CustomerSegment.ACTIVE, CustomerSegment.VIP)]

    campaigns: list[dict] = []
    targets: list[dict] = []
    status_weights = [CampaignStatus.COMPLETED, CampaignStatus.ACTIVE, CampaignStatus.DRAFT, CampaignStatus.CANCELLED]
    status_probs = [50, 20, 20, 10]

    for name, ctype in CAMPAIGN_TEMPLATES:
        campaign_id = det_uuid(rng)
        status = rng.choices(status_weights, weights=status_probs, k=1)[0]
        budget = money(rng.uniform(2000, 18000))
        discount_percent = money(rng.uniform(3, 10)) if ctype != CampaignType.BUNDLE else None

        days_ago_lo, days_ago_hi = CAMPAIGN_STATUS_DAYS_AGO_RANGE[status]
        campaign_created_at = now - timedelta(days=rng.randint(days_ago_lo, days_ago_hi), hours=rng.randint(0, 23))
        if status == CampaignStatus.DRAFT:
            campaign_updated_at = campaign_created_at
        else:
            # Terminal/active campaigns were touched again (activated,
            # completed, or cancelled) sometime after creation, never
            # before it and never in the future.
            campaign_updated_at = min(
                now, campaign_created_at + timedelta(days=rng.randint(1, max(1, days_ago_hi - days_ago_lo)))
            )

        campaigns.append({
            "id": campaign_id,
            "merchant_id": MERCHANT_ID,
            "opportunity_id": None,
            "name": name,
            "type": ctype,
            "budget": budget,
            "discount_percent": discount_percent,
            "status": status,
            "created_at": campaign_created_at,
            "updated_at": campaign_updated_at,
        })

        if ctype == CampaignType.ABANDONED_CART_RECOVERY:
            pool = abandoned_customers
        elif ctype == CampaignType.REACTIVATION:
            pool = inactive_customers
        elif ctype in (CampaignType.CROSS_SELL, CampaignType.UPSELL, CampaignType.BUNDLE):
            pool = engaged_customers
        else:
            pool = customers

        if not pool:
            continue
        sample_size = min(len(pool), rng.randint(20, 60))
        for customer in rng.sample(pool, sample_size):
            target_status = rng.choices(
                [CampaignTargetStatus.PENDING, CampaignTargetStatus.SENT,
                 CampaignTargetStatus.CONVERTED, CampaignTargetStatus.EXPIRED],
                weights=[30, 40, 20, 10], k=1,
            )[0]
            converted_order_id = None
            if target_status == CampaignTargetStatus.CONVERTED:
                paid = [o for o in orders_by_customer.get(customer["id"], []) if o["status"] == OrderStatus.PAID]
                if paid:
                    converted_order_id = rng.choice(paid)["id"]
                else:
                    target_status = CampaignTargetStatus.SENT

            # A target is added to a campaign sometime after the campaign
            # itself was created, and (for non-pending targets) touched
            # again afterward -- never before creation, never after "now".
            target_created_at = min(now, campaign_created_at + timedelta(hours=rng.randint(1, 96)))
            if target_status == CampaignTargetStatus.PENDING:
                target_updated_at = target_created_at
            else:
                target_updated_at = min(now, target_created_at + timedelta(hours=rng.randint(1, 168)))

            targets.append({
                "id": det_uuid(rng),
                "campaign_id": campaign_id,
                "customer_id": customer["id"],
                "status": target_status,
                "converted_order_id": converted_order_id,
                "created_at": target_created_at,
                "updated_at": target_updated_at,
            })

    offers: list[dict] = []
    discount_type_weights = [DiscountType.PERCENTAGE, DiscountType.FIXED_AMOUNT, DiscountType.FREE_SHIPPING]
    for i in range(15):
        dtype = rng.choices(discount_type_weights, weights=[60, 25, 15], k=1)[0]
        if dtype == DiscountType.PERCENTAGE:
            value = money(rng.uniform(5, 10))
        elif dtype == DiscountType.FIXED_AMOUNT:
            value = money(rng.uniform(50, 500))
        else:
            value = Decimal("0.00")
        max_uses = rng.choice([None, 50, 100, 200, 500])
        linked_campaign = rng.choice(campaigns) if campaigns and rng.random() < 0.6 else None
        # An offer created alongside a campaign inherits a realistic
        # creation time from that campaign rather than always appearing
        # to have been created at the moment the seed script ran.
        offer_created_at = linked_campaign["created_at"] if linked_campaign else now - timedelta(
            days=rng.randint(0, 60)
        )
        offers.append({
            "id": det_uuid(rng),
            "merchant_id": MERCHANT_ID,
            "campaign_id": linked_campaign["id"] if linked_campaign else None,
            "code": f"SAVE{i:02d}-{rng.randint(1000,9999)}",
            "discount_type": dtype,
            "discount_value": value,
            "max_uses": max_uses,
            "times_used": rng.randint(0, max_uses) if max_uses else rng.randint(0, 300),
            "expires_at": now + timedelta(days=rng.randint(10, 120)),
            "created_at": offer_created_at,
            "updated_at": offer_created_at,
        })

    return campaigns, targets, offers


def print_demo_scenarios(session, rng: random.Random) -> None:
    """
    Prints deterministic pointers into the seeded data for the four
    demo scenarios required by Phase 2 Section 8. These are read-only
    observations over the data just seeded -- no opportunity/agent rows
    are created here (that's Phase 5/6/7's job).
    """
    print("\n=== DEMO SCENARIOS (for the future judge-demo flow) ===")

    top_abandoned = session.execute(
        select(Order.id, Order.customer_id, Order.total)
        .where(Order.merchant_id == MERCHANT_ID, Order.status == OrderStatus.CART_ABANDONED)
        .order_by(Order.total.desc())
        .limit(5)
    ).all()
    total_abandoned_value = session.execute(
        select(Order.total).where(Order.merchant_id == MERCHANT_ID, Order.status == OrderStatus.CART_ABANDONED)
    ).all()
    abandoned_sum = sum((row[0] for row in total_abandoned_value), Decimal("0.00"))
    print(f"1. Abandoned cart recovery -- {len(total_abandoned_value)} abandoned carts, "
          f"total value INR {abandoned_sum:,.2f}. Top 5 order ids: {[str(r[0]) for r in top_abandoned]}")

    at_risk_high_value = session.execute(
        select(Customer.id, Customer.name, Customer.lifetime_value)
        .where(Customer.merchant_id == MERCHANT_ID, Customer.segment == CustomerSegment.AT_RISK)
        .order_by(Customer.lifetime_value.desc())
        .limit(5)
    ).all()
    print(f"2. At-risk/high-value reactivation -- top candidates: "
          f"{[(r[1], f'INR {r[2]:,.2f}') for r in at_risk_high_value]}")

    top_cross_sell = session.execute(
        select(ProductRelation.product_id, ProductRelation.related_product_id, ProductRelation.strength_score)
        .where(ProductRelation.relation_type == RelationType.CROSS_SELL)
        .order_by(ProductRelation.strength_score.desc())
        .limit(3)
    ).all()
    print(f"3. Cross-sell opportunity -- top scored product relations: {len(top_cross_sell)} shown "
          f"(strength scores: {[float(r[2]) for r in top_cross_sell]})")

    print("4. Unsafe discount scenario -- merchant policy caps max_discount_percent at 10%. "
          "Any future agent recommendation above that (e.g. a 25% blanket discount) must be "
          "blocked by the Phase 7 policy engine before execution -- no such row is created yet.")


def run() -> None:
    start = time.time()
    rng = random.Random(RANDOM_SEED)

    session = SessionLocal()
    try:
        reset_demo_merchant(session)
        create_merchant_and_user(session)

        print("Building products...")
        products = build_products(rng)
        bulk_insert(session, Product, [{k: v for k, v in p.items() if not k.startswith("_")} for p in products])
        session.commit()
        print(f"  Inserted {len(products)} products.")

        print("Building product relations...")
        relations = build_product_relations(rng, products)
        bulk_insert(session, ProductRelation, relations)
        session.commit()
        print(f"  Inserted {len(relations)} product relations.")

        print("Building customers...")
        customers = build_customers(rng)
        bulk_insert(
            session, Customer,
            [{k: v for k, v in c.items() if not k.startswith("_")} for c in customers],
        )
        session.commit()
        print(f"  Inserted {len(customers)} customers.")

        print("Building orders, order items, and payments (this is the slow part)...")
        orders, order_items, payments = build_orders_items_payments(rng, customers, products, relations)
        bulk_insert(session, Order, orders)
        session.commit()
        bulk_insert(session, OrderItem, order_items)
        session.commit()
        bulk_insert(session, Payment, payments)
        session.commit()
        print(f"  Inserted {len(orders)} orders, {len(order_items)} order items, {len(payments)} payments.")

        # Now that orders exist, push the computed lifetime_value/
        # first_order_at/last_order_at aggregates back onto the
        # already-inserted customer rows.
        update_stmt = (
            update(Customer.__table__)
            .where(Customer.__table__.c.id == bindparam("_id"))
            .values(
                first_order_at=bindparam("first_order_at"),
                last_order_at=bindparam("last_order_at"),
                lifetime_value=bindparam("lifetime_value"),
            )
        )
        update_rows = [
            {
                "_id": c["id"],
                "first_order_at": c["first_order_at"],
                "last_order_at": c["last_order_at"],
                "lifetime_value": c["lifetime_value"],
            }
            for c in customers
        ]
        for i in range(0, len(update_rows), BATCH_SIZE):
            session.execute(update_stmt, update_rows[i : i + BATCH_SIZE])
        session.commit()
        print(f"  Updated {len(update_rows)} customers with computed lifetime_value/first/last order.")

        print("Building policy...")
        bulk_insert(session, Policy, [build_policy(rng)])
        session.commit()

        print("Building campaigns, campaign targets, and offers...")
        campaigns, targets, offers = build_campaigns_targets_offers(rng, customers, orders)
        bulk_insert(session, Campaign, campaigns)
        session.commit()
        bulk_insert(session, CampaignTarget, targets)
        session.commit()
        bulk_insert(session, Offer, offers)
        session.commit()
        print(f"  Inserted {len(campaigns)} campaigns, {len(targets)} campaign targets, {len(offers)} offers.")

        print_demo_scenarios(session, rng)

        elapsed = time.time() - start
        print(f"\nSeed completed in {elapsed:.1f}s.")
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    run()
