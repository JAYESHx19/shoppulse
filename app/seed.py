"""Idempotent seed script to populate categories, products, and starter users."""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.models import Category, Product, User

logger = logging.getLogger(__name__)

SEED_CATEGORIES = [
    {"name": "Electronics", "slug": "electronics"},
    {"name": "Home & Kitchen", "slug": "home-kitchen"},
    {"name": "Apparel", "slug": "apparel"},
    {"name": "Books", "slug": "books"},
    {"name": "Fitness", "slug": "fitness"},
]

SEED_PRODUCTS = [
    ("electronics", "Wireless Noise-Cancelling Headphones", "SKU-ELEC-001", 12999, 50),
    ("electronics", "USB-C 65W GaN Fast Charger", "SKU-ELEC-002", 3499, 120),
    ("electronics", "Mechanical Keyboard 75%", "SKU-ELEC-003", 8999, 40),
    ("home-kitchen", "Stainless Pour-Over Kettle", "SKU-HOME-001", 4599, 75),
    ("home-kitchen", "Ceramic Matcha Bowl Set", "SKU-HOME-002", 2999, 60),
    ("apparel", "Merino Wool Everyday Hoodie", "SKU-APRL-001", 7999, 80),
    ("apparel", "Organic Cotton Crewneck Tee", "SKU-APRL-002", 2499, 150),
    ("books", "Designing Data-Intensive Applications", "SKU-BOOK-001", 4299, 90),
    ("books", "The Data Warehouse Toolkit", "SKU-BOOK-002", 4999, 65),
    ("fitness", "Insulated Stainless Water Bottle 1L", "SKU-FIT-001", 2799, 110),
]

SEED_USERS = [
    ("alice@example.com", "Alice Johnson", "US"),
    ("bob@example.com", "Bob Patel", "IN"),
    ("carol@example.com", "Carol Silva", "BR"),
]


def seed_db(db: Session) -> dict[str, int]:
    """Insert starter categories, products, and users if they do not already exist."""
    created_counts = {"categories": 0, "products": 0, "users": 0}

    slug_to_cat: dict[str, Category] = {}
    for cat_data in SEED_CATEGORIES:
        cat = db.scalar(select(Category).where(Category.slug == cat_data["slug"]))
        if not cat:
            cat = Category(**cat_data)
            db.add(cat)
            db.flush()
            created_counts["categories"] += 1
        slug_to_cat[cat.slug] = cat

    for cat_slug, name, sku, price_cents, stock_qty in SEED_PRODUCTS:
        exists = db.scalar(select(Product).where(Product.sku == sku))
        if not exists:
            db.add(
                Product(
                    category_id=slug_to_cat[cat_slug].id,
                    name=name,
                    sku=sku,
                    price_cents=price_cents,
                    stock_qty=stock_qty,
                )
            )
            created_counts["products"] += 1

    for email, full_name, country in SEED_USERS:
        exists = db.scalar(select(User).where(User.email == email))
        if not exists:
            db.add(User(email=email, full_name=full_name, country=country))
            created_counts["users"] += 1

    db.commit()
    return created_counts


def main() -> None:
    """Create tables if needed and run idempotent seed."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        counts = seed_db(db)
        logger.info("Seed complete (newly created): %s", counts)


if __name__ == "__main__":
    main()
