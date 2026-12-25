"""Phase 2 tests: Faker event simulator, funnel drop-offs, and dirty data injection."""

from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.database import Base, build_engine
from app.models import Event, Order, Payment
from simulator.generate_events import build_parser, run_simulation


def test_simulator_creates_funnel_and_dirty_data(tmp_path: Path) -> None:
    """Verify realistic funnel drop-offs and intentional 1-2% dirty events."""
    db_file = tmp_path / "sim_test.db"
    test_engine = build_engine(f"sqlite:///{db_file}")
    SessionCls = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=test_engine)

    with SessionCls() as db:
        summary = run_simulation(db, users=20, days=7, rate=25, dirty_rate=0.02, seed=42)

        assert summary.users_created > 0
        assert summary.sessions >= 100
        assert summary.orders > 0
        assert summary.payments == summary.orders
        assert summary.dirty_duplicates >= 1
        assert summary.dirty_null_users >= 1
        assert summary.dirty_late_events >= 1

        # Funnel drop-off check: views > cart_adds > checkouts
        views = db.scalar(select(func.count(Event.id)).where(Event.event_type == "product_view"))
        carts = db.scalar(select(func.count(Event.id)).where(Event.event_type == "cart_add"))
        checkouts = db.scalar(
            select(func.count(Event.id)).where(Event.event_type == "checkout_start")
        )
        assert views > carts > checkouts > 0

        # Verify at least one duplicate event_uuid exists
        dup_uuids = db.scalars(
            select(Event.event_uuid).group_by(Event.event_uuid).having(func.count(Event.id) > 1)
        ).all()
        assert len(dup_uuids) >= 1

        # Verify at least one null user_id event exists
        null_user_events = db.scalar(select(func.count(Event.id)).where(Event.user_id.is_(None)))
        assert null_user_events >= 1

        # Verify at least one late-arriving event exists (occurred_at > 2 days before created_at)
        events = db.scalars(select(Event)).all()
        late_events = [e for e in events if (e.created_at - e.occurred_at) > timedelta(days=2)]
        assert len(late_events) >= 1

        # Verify both paid and failed orders/payments can be represented
        assert db.scalar(select(func.count(Order.id))) == summary.orders
        assert db.scalar(select(func.count(Payment.id))) == summary.payments

    test_engine.dispose()


def test_simulator_cli_parser_flags() -> None:
    """Verify --users, --days, and --rate CLI flags parse as expected."""
    args = build_parser().parse_args(
        ["--users", "15", "--days", "5", "--rate", "12", "--seed", "7"]
    )
    assert args.users == 15
    assert args.days == 5
    assert args.rate == 12
    assert args.seed == 7
