"""CRUD endpoints for master data + patient detail and lot traceability."""
import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from .. import models as m
from ..auth import current_user
from ..crud import build_crud
from ..db import get_db

partners = build_crud(
    m.Partner, "partners",
    fields=dict(name=str, kind=str, country=str, city=str, contact_name=str, email=str, phone=str,
                payment_terms_days=int, lead_time_days=int, rating=float, active=bool),
    search=["name", "city", "country", "contact_name"], filters=["kind", "country", "active"],
    default_sort="name")

products = build_crud(
    m.Product, "products",
    fields=dict(sku=str, name=str, category=str, unit=str, unit_cost=float, unit_price=float,
                reorder_point=int, cold_chain=bool, prescription_only=bool, active=bool, partner_id=int),
    search=["name", "sku", "category"], filters=["category", "partner_id", "active", "cold_chain"],
    default_sort="name", options=[joinedload(m.Product.partner)],
    extra=lambda p: {"partner_name": p.partner.name,
                     "margin_pct": round((p.unit_price - p.unit_cost) / p.unit_price * 100, 1) if p.unit_price else 0})

employees = build_crud(
    m.Employee, "employees",
    fields=dict(first_name=str, last_name=str, email=str, phone=str, role=str, department=str,
                warehouse_id=int | None, hire_date=dt.date, monthly_salary=float, active=bool),
    search=["first_name", "last_name", "email", "role"], filters=["department", "role", "warehouse_id", "active"],
    default_sort="last_name", options=[joinedload(m.Employee.warehouse)],
    extra=lambda e: {"warehouse_name": e.warehouse.name if e.warehouse else None,
                     "full_name": f"{e.first_name} {e.last_name}"})

clients = build_crud(
    m.Client, "clients",
    fields=dict(name=str, kind=str, city=str, address=str, contact_name=str, phone=str, email=str,
                sales_rep_id=int | None, active=bool),
    search=["name", "city", "contact_name"], filters=["kind", "city", "active", "sales_rep_id"],
    default_sort="name", options=[joinedload(m.Client.sales_rep)],
    extra=lambda c: {"sales_rep_name": f"{c.sales_rep.first_name} {c.sales_rep.last_name}" if c.sales_rep else None})

patients = build_crud(
    m.Patient, "patients",
    fields=dict(file_number=str, first_name=str, last_name=str, sex=str, birth_date=dt.date, city=str,
                phone=str, insurance=str, condition=str, client_id=int),
    search=["first_name", "last_name", "file_number", "city"],
    filters=["insurance", "condition", "client_id", "sex", "city"],
    default_sort="last_name", options=[joinedload(m.Patient.client)],
    extra=lambda p: {"client_name": p.client.name,
                     "age": (dt.date.today() - p.birth_date).days // 365})

warehouses = APIRouter(prefix="/api", tags=["lookups"])


@warehouses.get("/lookups")
def lookups(db: Session = Depends(get_db), _=Depends(current_user)):
    """Small option lists used by filters and forms."""
    def distinct(col):
        return [r[0] for r in db.execute(select(col).distinct().order_by(col)) if r[0] is not None]
    return {
        "warehouses": [{"id": w.id, "code": w.code, "name": w.name} for w in db.scalars(select(m.Warehouse))],
        "partners": [{"id": p.id, "name": p.name} for p in db.scalars(select(m.Partner).order_by(m.Partner.name))],
        "sales_reps": [{"id": e.id, "name": f"{e.first_name} {e.last_name}"} for e in db.scalars(
            select(m.Employee).where(m.Employee.department == "Sales").order_by(m.Employee.last_name))],
        "clients": [{"id": c.id, "name": c.name} for c in db.scalars(select(m.Client).order_by(m.Client.name))],
        "categories": distinct(m.Product.category),
        "partner_kinds": distinct(m.Partner.kind),
        "countries": distinct(m.Partner.country),
        "client_kinds": distinct(m.Client.kind),
        "cities": distinct(m.Client.city),
        "departments": distinct(m.Employee.department),
        "roles": distinct(m.Employee.role),
        "insurances": distinct(m.Patient.insurance),
        "conditions": distinct(m.Patient.condition),
    }


@warehouses.get("/patients/{patient_id}/history")
def patient_history(patient_id: int, db: Session = Depends(get_db), _=Depends(current_user)):
    if db.get(m.Patient, patient_id) is None:
        raise HTTPException(404, "Not found")
    rows = db.execute(
        select(m.Dispensation, m.Product.name, m.Product.sku)
        .join(m.Product, m.Product.id == m.Dispensation.product_id)
        .where(m.Dispensation.patient_id == patient_id).order_by(m.Dispensation.date.desc())).all()
    return [{"id": d.id, "date": d.date, "product": name, "sku": sku, "lot_number": d.lot_number,
             "quantity": d.quantity, "prescriber": d.prescriber} for d, name, sku in rows]


@warehouses.get("/trace/{lot_number}")
def trace_lot(lot_number: str, db: Session = Depends(get_db), _=Depends(current_user)):
    """Recall support: where did this lot go? Stock left, client orders and patients."""
    lot_number = lot_number.strip().upper()
    lots = db.execute(
        select(m.StockLot, m.Product, m.Warehouse)
        .join(m.Product, m.Product.id == m.StockLot.product_id)
        .join(m.Warehouse, m.Warehouse.id == m.StockLot.warehouse_id)
        .where(m.StockLot.lot_number == lot_number)).all()
    if not lots:
        raise HTTPException(404, f"No lot {lot_number}")
    product = lots[0][1]
    clients = db.execute(
        select(m.Client.id, m.Client.name, m.Client.city, m.Client.phone,
               func.count(m.SalesOrder.id.distinct()), func.sum(m.SalesOrderLine.quantity),
               func.min(m.SalesOrder.order_date), func.max(m.SalesOrder.order_date))
        .join(m.SalesOrder, m.SalesOrder.id == m.SalesOrderLine.order_id)
        .join(m.Client, m.Client.id == m.SalesOrder.client_id)
        .where(m.SalesOrderLine.lot_number == lot_number, m.SalesOrder.status != "Cancelled")
        .group_by(m.Client.id, m.Client.name, m.Client.city, m.Client.phone)
        .order_by(func.sum(m.SalesOrderLine.quantity).desc())).all()
    pats = db.execute(
        select(m.Patient.id, m.Patient.file_number, m.Patient.first_name, m.Patient.last_name,
               m.Patient.phone, m.Client.name, m.Dispensation.date, m.Dispensation.prescriber)
        .join(m.Patient, m.Patient.id == m.Dispensation.patient_id)
        .join(m.Client, m.Client.id == m.Patient.client_id)
        .where(m.Dispensation.lot_number == lot_number).order_by(m.Dispensation.date.desc())).all()
    return {
        "lot_number": lot_number,
        "product": {"id": product.id, "name": product.name, "sku": product.sku, "category": product.category},
        "stock": [{"warehouse": w.name, "quantity": s.quantity, "received_date": s.received_date,
                   "expiry_date": s.expiry_date} for s, _, w in lots],
        "clients": [{"id": r[0], "name": r[1], "city": r[2], "phone": r[3], "orders": r[4], "units": r[5],
                     "first_date": r[6], "last_date": r[7]} for r in clients],
        "patients": [{"id": r[0], "file_number": r[1], "name": f"{r[2]} {r[3]}", "phone": r[4],
                      "client": r[5], "date": r[6], "prescriber": r[7]} for r in pats],
    }


@warehouses.get("/search")
def global_search(q: str, db: Session = Depends(get_db), _=Depends(current_user)):
    like = f"%{q.lower()}%"
    out = []
    for p in db.scalars(select(m.Product).where(func.lower(m.Product.name).like(like) | func.lower(m.Product.sku).like(like)).limit(5)):
        out.append({"type": "Product", "id": p.id, "label": p.name, "sub": p.sku, "to": f"/products?open={p.id}"})
    for c in db.scalars(select(m.Client).where(func.lower(m.Client.name).like(like)).limit(5)):
        out.append({"type": "Client", "id": c.id, "label": c.name, "sub": c.city, "to": f"/clients?open={c.id}"})
    for p in db.scalars(select(m.Patient).where(
            func.lower(m.Patient.last_name + " " + m.Patient.first_name).like(like) |
            func.lower(m.Patient.first_name + " " + m.Patient.last_name).like(like) |
            func.lower(m.Patient.file_number).like(like)).limit(5)):
        out.append({"type": "Patient", "id": p.id, "label": f"{p.first_name} {p.last_name}", "sub": p.file_number,
                    "to": f"/patients/{p.id}"})
    for p in db.scalars(select(m.Partner).where(func.lower(m.Partner.name).like(like)).limit(3)):
        out.append({"type": "Partner", "id": p.id, "label": p.name, "sub": p.country, "to": f"/partners?open={p.id}"})
    for e in db.scalars(select(m.Employee).where(
            func.lower(m.Employee.first_name + " " + m.Employee.last_name).like(like)).limit(3)):
        out.append({"type": "Employee", "id": e.id, "label": f"{e.first_name} {e.last_name}", "sub": e.role,
                    "to": f"/employees?open={e.id}"})
    if q.upper().startswith("L") and db.scalar(select(m.StockLot.id).where(m.StockLot.lot_number == q.upper()).limit(1)):
        out.insert(0, {"type": "Lot", "id": 0, "label": q.upper(), "sub": "Trace this lot", "to": f"/trace?lot={q.upper()}"})
    return out


routers = [partners, products, employees, clients, patients, warehouses]
