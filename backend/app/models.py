"""Data model for Vanthal Health, a medical products distributor.

Flow of goods:
  Partner (supplier/lab) --PurchaseOrder--> Warehouse stock (StockLot, by batch + expiry)
  StockLot --SalesOrder--> Client (pharmacy / clinic / hospital)
  Client --Dispensation--> Patient   (traceability: which lot reached which patient)

All data in this database is synthetic.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Partner(Base):
    """A supplier we buy medical products from (manufacturer, lab, importer)."""
    __tablename__ = "partners"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    kind: Mapped[str] = mapped_column(String(40))            # Manufacturer, Laboratory, Importer, Wholesaler
    country: Mapped[str] = mapped_column(String(60))
    city: Mapped[str] = mapped_column(String(60))
    contact_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(40))
    payment_terms_days: Mapped[int] = mapped_column(Integer, default=60)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=10)
    rating: Mapped[float] = mapped_column(Float, default=4.0)  # 1..5
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    products: Mapped[list[Product]] = relationship(back_populates="partner")


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(60), index=True)
    unit: Mapped[str] = mapped_column(String(30))            # box of 50, unit, pack of 10...
    unit_cost: Mapped[float] = mapped_column(Float)          # MAD, what we pay the partner
    unit_price: Mapped[float] = mapped_column(Float)         # MAD, what clients pay us
    reorder_point: Mapped[int] = mapped_column(Integer)      # total units across warehouses
    cold_chain: Mapped[bool] = mapped_column(Boolean, default=False)
    prescription_only: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"), index=True)

    partner: Mapped[Partner] = relationship(back_populates="products")


class Warehouse(Base):
    __tablename__ = "warehouses"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(60))


class StockLot(Base):
    """A batch of one product in one warehouse. Lots carry expiry and are what recalls target."""
    __tablename__ = "stock_lots"
    __table_args__ = (UniqueConstraint("lot_number", "warehouse_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    lot_number: Mapped[str] = mapped_column(String(40), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    quantity: Mapped[int] = mapped_column(Integer)           # units on hand now
    received_date: Mapped[dt.date] = mapped_column(Date)
    expiry_date: Mapped[dt.date] = mapped_column(Date, index=True)

    product: Mapped[Product] = relationship()
    warehouse: Mapped[Warehouse] = relationship()


class Employee(Base):
    __tablename__ = "employees"
    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(60))
    last_name: Mapped[str] = mapped_column(String(60))
    email: Mapped[str] = mapped_column(String(120), unique=True)
    phone: Mapped[str] = mapped_column(String(40))
    role: Mapped[str] = mapped_column(String(60))            # Sales Rep, Pharmacist, Warehouse Operator...
    department: Mapped[str] = mapped_column(String(60))
    warehouse_id: Mapped[int | None] = mapped_column(ForeignKey("warehouses.id"), nullable=True)
    hire_date: Mapped[dt.date] = mapped_column(Date)
    monthly_salary: Mapped[float] = mapped_column(Float)     # MAD
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    warehouse: Mapped[Warehouse | None] = relationship()


class Client(Base):
    """Who we sell to: pharmacies, clinics, hospitals, labs."""
    __tablename__ = "clients"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(40), index=True)   # Pharmacy, Clinic, Hospital, Medical Lab
    city: Mapped[str] = mapped_column(String(60), index=True)
    address: Mapped[str] = mapped_column(String(200))
    contact_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(40))
    email: Mapped[str] = mapped_column(String(120))
    sales_rep_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    sales_rep: Mapped[Employee | None] = relationship()


class Patient(Base):
    """A patient of one of our client clinics/pharmacies. Kept for product traceability."""
    __tablename__ = "patients"
    id: Mapped[int] = mapped_column(primary_key=True)
    file_number: Mapped[str] = mapped_column(String(30), unique=True)
    first_name: Mapped[str] = mapped_column(String(60))
    last_name: Mapped[str] = mapped_column(String(60))
    sex: Mapped[str] = mapped_column(String(1))
    birth_date: Mapped[dt.date] = mapped_column(Date)
    city: Mapped[str] = mapped_column(String(60))
    phone: Mapped[str] = mapped_column(String(40))
    insurance: Mapped[str] = mapped_column(String(40))       # CNSS, CNOPS, AMO Tadamon, Private, None
    condition: Mapped[str] = mapped_column(String(80))       # main chronic condition, if any
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)

    client: Mapped[Client] = relationship()


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(30), unique=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"), index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"))
    status: Mapped[str] = mapped_column(String(20), index=True)   # Ordered, Received, Cancelled
    order_date: Mapped[dt.date] = mapped_column(Date, index=True)
    expected_date: Mapped[dt.date] = mapped_column(Date)
    received_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)

    partner: Mapped[Partner] = relationship()
    warehouse: Mapped[Warehouse] = relationship()
    lines: Mapped[list[PurchaseOrderLine]] = relationship(back_populates="order")


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    unit_cost: Mapped[float] = mapped_column(Float)

    order: Mapped[PurchaseOrder] = relationship(back_populates="lines")
    product: Mapped[Product] = relationship()


class SalesOrder(Base):
    __tablename__ = "sales_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(30), unique=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    sales_rep_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), index=True, nullable=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"))
    status: Mapped[str] = mapped_column(String(20), index=True)   # Pending, Shipped, Delivered, Cancelled
    order_date: Mapped[dt.date] = mapped_column(Date, index=True)

    client: Mapped[Client] = relationship()
    sales_rep: Mapped[Employee | None] = relationship()
    warehouse: Mapped[Warehouse] = relationship()
    lines: Mapped[list[SalesOrderLine]] = relationship(back_populates="order")


class SalesOrderLine(Base):
    __tablename__ = "sales_order_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    lot_number: Mapped[str] = mapped_column(String(40), index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[float] = mapped_column(Float)
    unit_cost: Mapped[float] = mapped_column(Float)

    order: Mapped[SalesOrder] = relationship(back_populates="lines")
    product: Mapped[Product] = relationship()


class Dispensation(Base):
    """A product from a given lot handed to a patient by a client clinic/pharmacy."""
    __tablename__ = "dispensations"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    lot_number: Mapped[str] = mapped_column(String(40), index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    date: Mapped[dt.date] = mapped_column(Date, index=True)
    prescriber: Mapped[str] = mapped_column(String(120))

    patient: Mapped[Patient] = relationship()
    product: Mapped[Product] = relationship()


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))            # admin, manager, viewer
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())
    username: Mapped[str] = mapped_column(String(60))
    action: Mapped[str] = mapped_column(String(20))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[str] = mapped_column(Text, default="")


class AppSetting(Base):
    """Small key/value store, e.g. the token-signing key when SECRET_KEY is not set."""
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
