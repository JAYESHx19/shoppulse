"""FastAPI storefront API for ShopPulse (Layer 1: Operational App)."""

import json
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app.database import Base, engine, get_db
from app.models import (
    Cart,
    CartItem,
    Category,
    Event,
    Order,
    OrderItem,
    Payment,
    Product,
    User,
    Wishlist,
)
from app.schemas import (
    CartItemAdd,
    CartOut,
    CategoryOut,
    CheckoutRequest,
    CheckoutResponse,
    HealthResponse,
    ProductOut,
    WishlistCreate,
    WishlistOut,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("shoppulse.api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Ensure schema exists on startup for zero-friction local & Render runs."""
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="ShopPulse Storefront API",
    version="0.1.0",
    description="Operational e-commerce API generating OLTP records and funnel events.",
    lifespan=lifespan,
)


def _log_event(
    db: Session,
    *,
    event_type: str,
    user_id: int | None,
    session_id: str,
    product_id: int | None = None,
    order_id: int | None = None,
    metadata: dict | None = None,
) -> None:
    """Persist an operational clickstream event in the same transaction."""
    db.add(
        Event(
            user_id=user_id,
            session_id=session_id,
            event_type=event_type,
            product_id=product_id,
            order_id=order_id,
            metadata_json=json.dumps(metadata) if metadata else None,
        )
    )


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify API and database connectivity."""
    db.execute(text("SELECT 1"))
    return HealthResponse(status="ok", database="connected")


@app.get("/categories", response_model=list[CategoryOut], tags=["catalog"])
def list_categories(db: Session = Depends(get_db)) -> list[Category]:
    """List all product categories."""
    return list(db.scalars(select(Category).order_by(Category.name)).all())


@app.get("/products", response_model=list[ProductOut], tags=["catalog"])
def list_products(
    category: str | None = Query(default=None, description="Category slug filter"),
    search: str | None = Query(default=None, description="Case-insensitive name substring"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[Product]:
    """Browse active products with optional category and search filters."""
    stmt = select(Product).where(Product.is_active.is_(True))
    if category:
        stmt = stmt.join(Category).where(Category.slug == category)
    if search:
        stmt = stmt.where(Product.name.ilike(f"%{search}%"))
    stmt = stmt.order_by(Product.id).offset(offset).limit(limit)
    return list(db.scalars(stmt).all())


@app.get("/products/{product_id}", response_model=ProductOut, tags=["catalog"])
def get_product(
    product_id: int,
    user_id: int | None = Query(default=None),
    session_id: str = Query(default="web-session"),
    db: Session = Depends(get_db),
) -> Product:
    """Fetch product detail and emit a `product_view` event."""
    product = db.get(Product, product_id)
    if not product or not product.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    _log_event(
        db,
        event_type="product_view",
        user_id=user_id,
        session_id=session_id,
        product_id=product.id,
    )
    db.commit()
    return product


@app.post(
    "/wishlist",
    response_model=WishlistOut,
    status_code=status.HTTP_201_CREATED,
    tags=["wishlist"],
)
def add_to_wishlist(payload: WishlistCreate, db: Session = Depends(get_db)) -> Wishlist:
    """Save a product to a user's wishlist (idempotent) and emit `wishlist_add`."""
    user = db.get(User, payload.user_id)
    product = db.get(Product, payload.product_id)
    if not user or not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User or product missing")

    existing = db.scalar(
        select(Wishlist).where(
            Wishlist.user_id == payload.user_id,
            Wishlist.product_id == payload.product_id,
        )
    )
    if existing:
        return existing

    item = Wishlist(user_id=payload.user_id, product_id=payload.product_id)
    db.add(item)
    _log_event(
        db,
        event_type="wishlist_add",
        user_id=payload.user_id,
        session_id=payload.session_id,
        product_id=payload.product_id,
    )
    db.commit()
    db.refresh(item)
    return item


@app.get("/wishlist/{user_id}", response_model=list[WishlistOut], tags=["wishlist"])
def get_wishlist(user_id: int, db: Session = Depends(get_db)) -> list[Wishlist]:
    """List wishlist items for a user."""
    return list(
        db.scalars(
            select(Wishlist).where(Wishlist.user_id == user_id).order_by(Wishlist.created_at.desc())
        ).all()
    )


@app.post("/cart/items", response_model=CartOut, tags=["cart"])
def add_to_cart(payload: CartItemAdd, db: Session = Depends(get_db)) -> Cart:
    """Add or increment a product in the user's active cart and emit `cart_add`."""
    user = db.get(User, payload.user_id)
    product = db.get(Product, payload.product_id)
    if not user or not product or not product.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User or product missing")

    cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items))
        .where(Cart.user_id == payload.user_id, Cart.status == "active")
    )
    if not cart:
        cart = Cart(user_id=payload.user_id, status="active")
        db.add(cart)
        db.flush()

    cart_item = db.scalar(
        select(CartItem).where(
            CartItem.cart_id == cart.id, CartItem.product_id == payload.product_id
        )
    )
    if cart_item:
        cart_item.quantity += payload.quantity
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                product_id=payload.product_id,
                quantity=payload.quantity,
                unit_price_cents=product.price_cents,
            )
        )

    _log_event(
        db,
        event_type="cart_add",
        user_id=payload.user_id,
        session_id=payload.session_id,
        product_id=payload.product_id,
        metadata={"quantity": payload.quantity},
    )
    db.commit()
    db.refresh(cart)
    return db.scalar(select(Cart).options(selectinload(Cart.items)).where(Cart.id == cart.id))


@app.get("/cart/{user_id}", response_model=CartOut, tags=["cart"])
def get_active_cart(user_id: int, db: Session = Depends(get_db)) -> Cart:
    """Return the user's active cart and its items."""
    cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items))
        .where(Cart.user_id == user_id, Cart.status == "active")
    )
    if not cart:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active cart")
    return cart


@app.post("/checkout", response_model=CheckoutResponse, tags=["checkout"])
def checkout(payload: CheckoutRequest, db: Session = Depends(get_db)) -> CheckoutResponse:
    """Convert active cart into an Order + mock Payment, emitting checkout & payment events."""
    cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items))
        .where(Cart.user_id == payload.user_id, Cart.status == "active")
    )
    if not cart or not cart.items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Active cart is empty")

    total_cents = sum(item.quantity * item.unit_price_cents for item in cart.items)
    order = Order(
        user_id=payload.user_id,
        cart_id=cart.id,
        status="pending",
        total_cents=total_cents,
        currency="USD",
    )
    db.add(order)
    db.flush()

    _log_event(
        db,
        event_type="checkout_start",
        user_id=payload.user_id,
        session_id=payload.session_id,
        order_id=order.id,
        metadata={"total_cents": total_cents},
    )

    for item in cart.items:
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=item.product_id,
                quantity=item.quantity,
                unit_price_cents=item.unit_price_cents,
            )
        )

    payment_status = "failed" if payload.simulate_failure else "success"
    order.status = "failed" if payload.simulate_failure else "paid"
    cart.status = "abandoned" if payload.simulate_failure else "converted"

    payment = Payment(
        order_id=order.id,
        payment_method=payload.payment_method,
        amount_cents=total_cents,
        currency="USD",
        status=payment_status,
    )
    db.add(payment)
    db.flush()

    _log_event(
        db,
        event_type=f"payment_{payment_status}",
        user_id=payload.user_id,
        session_id=payload.session_id,
        order_id=order.id,
        metadata={"payment_method": payload.payment_method, "amount_cents": total_cents},
    )

    db.commit()
    logger.info("Checkout order=%s status=%s total_cents=%s", order.id, order.status, total_cents)
    return CheckoutResponse(
        order_id=order.id,
        order_status=order.status,
        payment_status=payment.status,
        total_cents=order.total_cents,
        currency=order.currency,
        transaction_ref=payment.transaction_ref,
    )
