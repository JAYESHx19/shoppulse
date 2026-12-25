"""Pydantic v2 request and response schemas for the ShopPulse storefront API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: str
    database: str


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    slug: str


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    category_id: int
    name: str
    sku: str
    price_cents: int
    currency: str
    stock_qty: int
    is_active: bool


class WishlistCreate(BaseModel):
    user_id: int
    product_id: int
    session_id: str = Field(default="web-session", max_length=64)


class WishlistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    product_id: int
    created_at: datetime


class CartItemAdd(BaseModel):
    user_id: int
    product_id: int
    quantity: int = Field(default=1, ge=1, le=50)
    session_id: str = Field(default="web-session", max_length=64)


class CartItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    quantity: int
    unit_price_cents: int


class CartOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    status: str
    items: list[CartItemOut]


class CheckoutRequest(BaseModel):
    user_id: int
    payment_method: Literal["card", "upi", "paypal", "wallet"] = "card"
    simulate_failure: bool = False
    session_id: str = Field(default="web-session", max_length=64)


class CheckoutResponse(BaseModel):
    order_id: int
    order_status: str
    payment_status: str
    total_cents: int
    currency: str
    transaction_ref: str
