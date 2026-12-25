"""Phase 1 tests: Storefront API endpoints, 3NF OLTP schema, and idempotent seeding."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.database import Base, build_engine, get_db
from app.main import app
from app.models import Event, Order, Payment, Product, User
from app.seed import seed_db


@pytest.fixture()
def test_client(tmp_path: Path, monkeypatch):
    """Provide an isolated SQLite DB + FastAPI TestClient per test function."""
    db_file = tmp_path / "test_oltp.db"
    test_engine = build_engine(f"sqlite:///{db_file}")
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=test_engine)

    with TestingSessionLocal() as db:
        seed_db(db)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    import app.main as app_main

    monkeypatch.setattr(app_main, "engine", test_engine)
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, TestingSessionLocal
    app.dependency_overrides.clear()
    test_engine.dispose()


def test_health_and_catalog_browse(test_client) -> None:
    """Verify /health, /categories, /products, and product_view event logging."""
    client, SessionCls = test_client

    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "database": "connected"}

    cats = client.get("/categories").json()
    assert len(cats) == 5

    elec = client.get("/products?category=electronics").json()
    assert len(elec) == 3

    detail = client.get(f"/products/{elec[0]['id']}?user_id=1&session_id=sess-1")
    assert detail.status_code == 200

    with SessionCls() as db:
        events = db.scalars(select(Event).where(Event.event_type == "product_view")).all()
        assert len(events) == 1
        assert events[0].session_id == "sess-1"


def test_wishlist_is_idempotent_and_logs_event(test_client) -> None:
    """Adding the same product to wishlist twice should not duplicate rows."""
    client, SessionCls = test_client
    payload = {"user_id": 1, "product_id": 1, "session_id": "sess-wish"}

    r1 = client.post("/wishlist", json=payload)
    r2 = client.post("/wishlist", json=payload)
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]

    listed = client.get("/wishlist/1").json()
    assert len(listed) == 1

    with SessionCls() as db:
        wish_events = db.scalars(select(Event).where(Event.event_type == "wishlist_add")).all()
        assert len(wish_events) == 1


def test_cart_and_checkout_success(test_client) -> None:
    """Full happy-path funnel: add to cart -> checkout -> paid order + events."""
    client, SessionCls = test_client

    r1 = client.post(
        "/cart/items",
        json={"user_id": 1, "product_id": 1, "quantity": 2, "session_id": "sess-buy"},
    )
    assert r1.status_code == 200
    assert r1.json()["items"][0]["quantity"] == 2

    checkout = client.post(
        "/checkout",
        json={"user_id": 1, "payment_method": "card", "session_id": "sess-buy"},
    )
    assert checkout.status_code == 200
    body = checkout.json()
    assert body["order_status"] == "paid"
    assert body["payment_status"] == "success"
    assert body["total_cents"] == 2 * 12999

    with SessionCls() as db:
        order = db.get(Order, body["order_id"])
        assert order is not None and order.status == "paid"
        payment = db.scalar(select(Payment).where(Payment.order_id == order.id))
        assert payment is not None and payment.status == "success"
        event_types = [
            e.event_type
            for e in db.scalars(select(Event).where(Event.session_id == "sess-buy")).all()
        ]
        assert event_types == ["cart_add", "checkout_start", "payment_success"]


def test_checkout_payment_failure(test_client) -> None:
    """Simulated payment failure should mark order failed, cart abandoned, and log event."""
    client, SessionCls = test_client
    client.post("/cart/items", json={"user_id": 2, "product_id": 2, "quantity": 1})

    res = client.post(
        "/checkout",
        json={"user_id": 2, "payment_method": "upi", "simulate_failure": True},
    )
    assert res.status_code == 200
    assert res.json()["order_status"] == "failed"
    assert res.json()["payment_status"] == "failed"

    with SessionCls() as db:
        failed_events = db.scalars(select(Event).where(Event.event_type == "payment_failed")).all()
        assert len(failed_events) == 1


def test_seed_is_idempotent(test_client) -> None:
    """Running seed_db a second time should create zero duplicate records."""
    _, SessionCls = test_client
    with SessionCls() as db:
        second_run = seed_db(db)
        assert second_run == {"categories": 0, "products": 0, "users": 0}
        assert len(db.scalars(select(Product)).all()) == 10
        assert len(db.scalars(select(User)).all()) == 3
