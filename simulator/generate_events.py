"""Realistic e-commerce traffic & funnel event simulator using Faker.

Generates users, sessions, wishlists, carts (including abandoned carts), orders,
payments, and clickstream events across a historical window, including traffic
bursts and intentional 1-2% dirty data (duplicates, null user_ids, late events).
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from faker import Faker
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.models import (
    Cart,
    CartItem,
    Event,
    Order,
    OrderItem,
    Payment,
    Product,
    User,
    Wishlist,
)
from app.seed import seed_db

logger = logging.getLogger("shoppulse.simulator")

COUNTRIES = ["US", "IN", "GB", "DE", "CA", "BR", "AU"]
PAYMENT_METHODS = ["card", "upi", "paypal", "wallet"]


@dataclass
class SimulationSummary:
    """Counts produced by a simulation run for observability and testing."""

    users_created: int = 0
    sessions: int = 0
    wishlists: int = 0
    carts: int = 0
    orders: int = 0
    payments: int = 0
    events: int = 0
    dirty_duplicates: int = 0
    dirty_null_users: int = 0
    dirty_late_events: int = 0


def _ensure_users(db: Session, fake: Faker, target_users: int, rng: random.Random) -> list[User]:
    """Ensure at least `target_users` exist in the OLTP database."""
    existing = list(db.scalars(select(User)).all())
    needed = max(0, target_users - len(existing))
    for _ in range(needed):
        email = f"{fake.user_name()}.{uuid.uuid4().hex[:6]}@example.com"
        user = User(
            email=email,
            full_name=fake.name(),
            country=rng.choice(COUNTRIES),
        )
        db.add(user)
        existing.append(user)
    if needed:
        db.flush()
    return existing


def _simulate_session(
    db: Session,
    *,
    user: User,
    products: list[Product],
    session_time: datetime,
    rng: random.Random,
    summary: SimulationSummary,
    emitted_events: list[Event],
) -> None:
    """Simulate a single user browsing session with realistic funnel drop-offs."""
    session_id = f"sim-{uuid.uuid4().hex[:12]}"
    viewed_products = rng.sample(products, k=min(len(products), rng.randint(1, 4)))
    t = session_time

    for prod in viewed_products:
        ev = Event(
            event_uuid=str(uuid.uuid4()),
            user_id=user.id,
            session_id=session_id,
            event_type="product_view",
            product_id=prod.id,
            occurred_at=t,
            created_at=t,
            updated_at=t,
        )
        db.add(ev)
        emitted_events.append(ev)
        summary.events += 1
        t += timedelta(seconds=rng.randint(15, 120))

    # ~25% of sessions add a viewed product to wishlist
    if rng.random() < 0.25:
        wish_prod = rng.choice(viewed_products)
        already = db.scalar(
            select(Wishlist).where(Wishlist.user_id == user.id, Wishlist.product_id == wish_prod.id)
        )
        if not already:
            db.add(Wishlist(user_id=user.id, product_id=wish_prod.id, created_at=t, updated_at=t))
            summary.wishlists += 1
            ev = Event(
                event_uuid=str(uuid.uuid4()),
                user_id=user.id,
                session_id=session_id,
                event_type="wishlist_add",
                product_id=wish_prod.id,
                occurred_at=t,
                created_at=t,
                updated_at=t,
            )
            db.add(ev)
            emitted_events.append(ev)
            summary.events += 1
            t += timedelta(seconds=rng.randint(10, 60))

    # ~40% of sessions add 1-2 items to cart
    if rng.random() >= 0.40:
        return

    cart_products = rng.sample(viewed_products, k=min(len(viewed_products), rng.randint(1, 2)))
    will_checkout = rng.random() < 0.50  # 50% cart abandonment
    payment_ok = will_checkout and (rng.random() < 0.85)  # 15% payment failure

    cart_status = "abandoned"
    if will_checkout:
        cart_status = "converted" if payment_ok else "abandoned"

    cart = Cart(user_id=user.id, status=cart_status, created_at=t, updated_at=t)
    db.add(cart)
    db.flush()
    summary.carts += 1

    total_cents = 0
    cart_quantities: list[tuple[Product, int]] = []
    for prod in cart_products:
        qty = rng.randint(1, 3)
        total_cents += qty * prod.price_cents
        cart_quantities.append((prod, qty))
        db.add(
            CartItem(
                cart_id=cart.id,
                product_id=prod.id,
                quantity=qty,
                unit_price_cents=prod.price_cents,
                created_at=t,
                updated_at=t,
            )
        )
        ev = Event(
            event_uuid=str(uuid.uuid4()),
            user_id=user.id,
            session_id=session_id,
            event_type="cart_add",
            product_id=prod.id,
            metadata_json=json.dumps({"quantity": qty}),
            occurred_at=t,
            created_at=t,
            updated_at=t,
        )
        db.add(ev)
        emitted_events.append(ev)
        summary.events += 1
        t += timedelta(seconds=rng.randint(15, 90))

    if not will_checkout:
        return

    order = Order(
        user_id=user.id,
        cart_id=cart.id,
        status="paid" if payment_ok else "failed",
        total_cents=total_cents,
        currency="USD",
        created_at=t,
        updated_at=t,
    )
    db.add(order)
    db.flush()
    summary.orders += 1

    for prod, qty in cart_quantities:
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=prod.id,
                quantity=qty,
                unit_price_cents=prod.price_cents,
                created_at=t,
                updated_at=t,
            )
        )

    ev_checkout = Event(
        event_uuid=str(uuid.uuid4()),
        user_id=user.id,
        session_id=session_id,
        event_type="checkout_start",
        order_id=order.id,
        metadata_json=json.dumps({"total_cents": total_cents}),
        occurred_at=t,
        created_at=t,
        updated_at=t,
    )
    db.add(ev_checkout)
    emitted_events.append(ev_checkout)
    summary.events += 1

    t += timedelta(seconds=rng.randint(10, 45))
    method = rng.choice(PAYMENT_METHODS)
    pay_status = "success" if payment_ok else "failed"
    db.add(
        Payment(
            order_id=order.id,
            payment_method=method,
            amount_cents=total_cents,
            currency="USD",
            status=pay_status,
            created_at=t,
            updated_at=t,
        )
    )
    summary.payments += 1

    ev_pay = Event(
        event_uuid=str(uuid.uuid4()),
        user_id=user.id,
        session_id=session_id,
        event_type=f"payment_{pay_status}",
        order_id=order.id,
        metadata_json=json.dumps({"payment_method": method, "amount_cents": total_cents}),
        occurred_at=t,
        created_at=t,
        updated_at=t,
    )
    db.add(ev_pay)
    emitted_events.append(ev_pay)
    summary.events += 1


def _inject_dirty_events(
    db: Session,
    *,
    emitted_events: list[Event],
    products: list[Product],
    dirty_rate: float,
    rng: random.Random,
    summary: SimulationSummary,
) -> None:
    """Intentionally inject 1-2% bad data (duplicates, null user_ids, late-arriving events)."""
    if not emitted_events or dirty_rate <= 0:
        return

    total_dirty = max(3, int(round(len(emitted_events) * dirty_rate)))
    now = datetime.now(timezone.utc)

    for i in range(total_dirty):
        kind = i % 3
        if kind == 0:
            # Duplicate event_uuid to test Silver-layer deduplication
            src = rng.choice(emitted_events)
            db.add(
                Event(
                    event_uuid=src.event_uuid,
                    user_id=src.user_id,
                    session_id=src.session_id,
                    event_type=src.event_type,
                    product_id=src.product_id,
                    order_id=src.order_id,
                    metadata_json=src.metadata_json,
                    occurred_at=src.occurred_at,
                    created_at=now,
                    updated_at=now,
                )
            )
            summary.dirty_duplicates += 1
        elif kind == 1:
            # Null user_id to test Silver null-handling
            prod = rng.choice(products)
            db.add(
                Event(
                    event_uuid=str(uuid.uuid4()),
                    user_id=None,
                    session_id=f"anon-{uuid.uuid4().hex[:8]}",
                    event_type="product_view",
                    product_id=prod.id,
                    occurred_at=now - timedelta(hours=rng.randint(1, 24)),
                    created_at=now,
                    updated_at=now,
                )
            )
            summary.dirty_null_users += 1
        else:
            # Late-arriving event: occurred 3-10 days before it was ingested/created
            src = rng.choice(emitted_events)
            late_occurred = now - timedelta(days=rng.randint(3, 10))
            db.add(
                Event(
                    event_uuid=str(uuid.uuid4()),
                    user_id=src.user_id,
                    session_id=src.session_id,
                    event_type="product_view",
                    product_id=rng.choice(products).id,
                    occurred_at=late_occurred,
                    created_at=now,
                    updated_at=now,
                )
            )
            summary.dirty_late_events += 1
        summary.events += 1


def run_simulation(
    db: Session,
    *,
    users: int = 50,
    days: int = 14,
    rate: int = 40,
    dirty_rate: float = 0.015,
    seed: int | None = None,
) -> SimulationSummary:
    """Run full synthetic traffic generation against the given SQLAlchemy Session."""
    rng = random.Random(seed)
    fake = Faker()
    if seed is not None:
        Faker.seed(seed)

    seed_db(db)
    before_user_count = len(db.scalars(select(User)).all())
    all_users = _ensure_users(db, fake, users, rng)
    products = list(db.scalars(select(Product).where(Product.is_active.is_(True))).all())

    summary = SimulationSummary(users_created=max(0, len(all_users) - before_user_count))
    emitted_events: list[Event] = []
    now = datetime.now(timezone.utc)

    # Pick ~20% of days as "burst" days (e.g., promo/weekend spikes with 2.5x traffic)
    burst_days = set(rng.sample(range(days), k=max(1, days // 5))) if days > 0 else set()

    for day_offset in range(days):
        day_start = (now - timedelta(days=days - 1 - day_offset)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        multiplier = 2.5 if day_offset in burst_days else rng.uniform(0.7, 1.3)
        sessions_today = max(1, int(round(rate * multiplier)))

        for _ in range(sessions_today):
            session_time = day_start + timedelta(seconds=rng.randint(0, 82800))
            if session_time > now:
                session_time = now - timedelta(minutes=rng.randint(5, 60))
            user = rng.choice(all_users)
            _simulate_session(
                db,
                user=user,
                products=products,
                session_time=session_time,
                rng=rng,
                summary=summary,
                emitted_events=emitted_events,
            )
            summary.sessions += 1

    _inject_dirty_events(
        db,
        emitted_events=emitted_events,
        products=products,
        dirty_rate=dirty_rate,
        rng=rng,
        summary=summary,
    )

    db.commit()
    return summary


def build_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser for the event simulator."""
    parser = argparse.ArgumentParser(description="ShopPulse Faker traffic & event simulator")
    parser.add_argument(
        "--users", type=int, default=50, help="Target number of users (default: 50)"
    )
    parser.add_argument(
        "--days", type=int, default=14, help="Historical days to simulate (default: 14)"
    )
    parser.add_argument(
        "--rate", type=int, default=40, help="Average sessions per day (default: 40)"
    )
    parser.add_argument(
        "--dirty-rate",
        type=float,
        default=0.015,
        help="Fraction of intentional dirty events, e.g. 0.015 = 1.5%% (default: 0.015)",
    )
    parser.add_argument("--seed", type=int, default=None, help="Optional RNG seed")
    return parser


def main(argv: list[str] | None = None) -> SimulationSummary:
    """CLI entrypoint for generating synthetic ShopPulse traffic."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
    args = build_parser().parse_args(argv)

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        summary = run_simulation(
            db,
            users=args.users,
            days=args.days,
            rate=args.rate,
            dirty_rate=args.dirty_rate,
            seed=args.seed,
        )
    logger.info("Simulation complete: %s", summary)
    return summary


if __name__ == "__main__":
    main()
