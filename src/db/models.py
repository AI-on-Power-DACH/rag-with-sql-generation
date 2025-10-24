import uuid

from decimal import Decimal

from sqlmodel import Field
from sqlmodel import Relationship
from sqlmodel import SQLModel


class Customer(SQLModel, table=True):
    id: uuid.UUID | None = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str
    address: str | None = None

    orders: list["Orders"] = Relationship(back_populates="customer")


class ProductOrderLink(SQLModel, table=True):
    product_id: int | None = Field(default=None, foreign_key="product.id", primary_key=True)  # set by database
    order_id: uuid.UUID | None = Field(default=None, foreign_key="orders.id", primary_key=True)  # set by database


class Product(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)  # set when writing to DB
    name: str
    price: Decimal = Field(max_digits=6, decimal_places=2)  # max. price: 9999.99

    orders: list["Orders"] = Relationship(back_populates="products", link_model=ProductOrderLink)


class Orders(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    customer_id: uuid.UUID = Field(foreign_key="customer.id")
    products: list[Product] = Relationship(back_populates="orders", link_model=ProductOrderLink)

    customer: Customer = Relationship(back_populates="orders")
