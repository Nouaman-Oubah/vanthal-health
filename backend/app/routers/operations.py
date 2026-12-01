"""Inventory, sales orders and purchase orders."""
import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from .. import models as m
from ..auth import current_user, require_editor
from ..db import get_db

router = APIRouter(prefix="/api", tags=["operations"])


# ----------------------------------------------------------------------------- inventory
@router.get("/inventory")
def inventory(db: Session = Depends(get_db), _=Depends(current_user), q: str = "", category: str = "",
              warehouse_id: int | None = None, status: str = ""):
    """One row per product: stock on hand by warehouse, status vs reorder point, nearest expiry."""
    today = dt.date.today()
    lot_filter = [m.StockLot.quantity > 0]
    if warehouse_id:
        lot_filter.append(m.StockLot.warehouse_id == warehouse_id)
    stock = (select(m.StockLot.product_id.label("pid"),
                    func.sum(m.StockLot.quantity).label("qty"),
                    func.min(m.StockLot.expiry_date).label("next_expiry"),
                    func.count(m.StockLot.id).label("lots"))
             .where(*lot_filter).group_by(m.StockLot.product_id).subquery())
    by_wh = db.execute(select(m.StockLot.product_id, m.Warehouse.code, func.sum(m.StockLot.quantity))
                       .join(m.Warehouse).where(m.StockLot.quantity > 0)
                       .group_by(m.StockLot.product_id, m.Warehouse.code)).all()
    wh_map: dict[int, dict[str, int]] = {}
    for pid, code, qty in by_wh:
        wh_map.setdefault(pid, {})[code] = qty
    # average daily units sold over the last 90 days -> days of cover
    since = today - dt.timedelta(days=90)
    velocity = dict(db.execute(
        select(m.SalesOrderLine.product_id, func.sum(m.SalesOrderLine.quantity))
        .join(m.SalesOrder).where(m.SalesOrder.order_date >= since, m.SalesOrder.status != "Cancelled")
        .group_by(m.SalesOrderLine.product_id)).all())

    stmt = (select(m.Product, stock.c.qty, stock.c.next_expiry, stock.c.lots)
            .outerjoin(stock, stock.c.pid == m.Product.id).options(joinedload(m.Product.partner))
            .where(m.Product.active.is_(True)))
    if q:
        stmt = stmt.where(or_(func.lower(m.Product.name).like(f"%{q.lower()}%"),
                              func.lower(m.Product.sku).like(f"%{q.lower()}%")))
    if category:
        stmt = stmt.where(m.Product.category == category)
    items = []
    for p, qty, nexp, lots in db.execute(stmt).all():
        qty = qty or 0
        daily = (velocity.get(p.id) or 0) / 90
        st = "out" if qty == 0 else "low" if qty < p.reorder_point else "ok"
        expiring = nexp is not None and (nexp - today).days <= 60
        row = {"id": p.id, "sku": p.sku, "name": p.name, "category": p.category, "partner": p.partner.name,
               "quantity": qty, "reorder_point": p.reorder_point, "status": st,
               "stock_value": round(qty * p.unit_cost, 2), "next_expiry": nexp,
               "expiring_soon": expiring, "lots": lots or 0, "by_warehouse": wh_map.get(p.id, {}),
               "days_of_cover": round(qty / daily) if daily else None, "cold_chain": p.cold_chain}
        if status == "low" and st == "ok":
            continue
        if status == "expiring" and not expiring:
            continue
        items.append(row)
    items.sort(key=lambda r: ({"out": 0, "low": 1, "ok": 2}[r["status"]], r["name"]))
    return items


@router.get("/inventory/lots")
def lots(db: Session = Depends(get_db), _=Depends(current_user), product_id: int | None = None,
         warehouse_id: int | None = None, expiring_within: int | None = None, include_empty: bool = False):
    stmt = (select(m.StockLot).options(joinedload(m.StockLot.product), joinedload(m.StockLot.warehouse))
            .order_by(m.StockLot.expiry_date))
    if not include_empty:
        stmt = stmt.where(m.StockLot.quantity > 0)
    if product_id:
        stmt = stmt.where(m.StockLot.product_id == product_id)
    if warehouse_id:
        stmt = stmt.where(m.StockLot.warehouse_id == warehouse_id)
    if expiring_within is not None:
        stmt = stmt.where(m.StockLot.expiry_date <= dt.date.today() + dt.timedelta(days=expiring_within))
    today = dt.date.today()
    return [{"id": s.id, "lot_number": s.lot_number, "product_id": s.product_id, "product": s.product.name,
             "sku": s.product.sku, "warehouse": s.warehouse.name, "warehouse_code": s.warehouse.code,
             "quantity": s.quantity, "received_date": s.received_date, "expiry_date": s.expiry_date,
             "days_to_expiry": (s.expiry_date - today).days,
             "value": round(s.quantity * s.product.unit_cost, 2)} for s in db.scalars(stmt.limit(1000))]


class Adjustment(BaseModel):
    quantity: int
    reason: str


@router.post("/inventory/lots/{lot_id}/adjust")
def adjust_lot(lot_id: int, body: Adjustment, db: Session = Depends(get_db), user=Depends(require_editor)):
    lot = db.get(m.StockLot, lot_id)
    if lot is None:
        raise HTTPException(404, "Not found")
    if body.quantity < 0:
        raise HTTPException(422, "Quantity cannot be negative")
    before = lot.quantity
    lot.quantity = body.quantity
    db.add(m.AuditLog(username=user.username, action="adjust", entity="stock_lot", entity_id=lot_id,
                      detail=f"{before} -> {body.quantity}: {body.reason}"))
    db.commit()
    return {"id": lot.id, "quantity": lot.quantity}


# ----------------------------------------------------------------------------- orders
def _order_totals(line_model, order_ids):
    """Amount and line count per order. Sales lines are valued at price, purchase lines at cost."""
    unit = line_model.unit_price if line_model is m.SalesOrderLine else line_model.unit_cost
    return (select(line_model.order_id, func.sum(line_model.quantity * unit), func.count(line_model.id))
            .where(line_model.order_id.in_(order_ids)).group_by(line_model.order_id))


@router.get("/sales-orders")
def sales_orders(db: Session = Depends(get_db), _=Depends(current_user), q: str = "", status: str = "",
                 client_id: int | None = None, sales_rep_id: int | None = None,
                 date_from: dt.date | None = None, date_to: dt.date | None = None,
                 page: int = Query(1, ge=1), page_size: int = Query(25, le=200)):
    stmt = select(m.SalesOrder).join(m.Client)
    if q:
        stmt = stmt.where(or_(func.lower(m.SalesOrder.number).like(f"%{q.lower()}%"),
                              func.lower(m.Client.name).like(f"%{q.lower()}%")))
    if status:
        stmt = stmt.where(m.SalesOrder.status == status)
    if client_id:
        stmt = stmt.where(m.SalesOrder.client_id == client_id)
    if sales_rep_id:
        stmt = stmt.where(m.SalesOrder.sales_rep_id == sales_rep_id)
    if date_from:
        stmt = stmt.where(m.SalesOrder.order_date >= date_from)
    if date_to:
        stmt = stmt.where(m.SalesOrder.order_date <= date_to)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.options(joinedload(m.SalesOrder.client), joinedload(m.SalesOrder.sales_rep))
                      .order_by(m.SalesOrder.order_date.desc(), m.SalesOrder.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    totals = {oid: (amt, n) for oid, amt, n in db.execute(_order_totals(m.SalesOrderLine, [r.id for r in rows]))}
    return {"total": total, "page": page, "page_size": page_size, "items": [
        {"id": o.id, "number": o.number, "order_date": o.order_date, "status": o.status,
         "client_id": o.client_id, "client": o.client.name, "city": o.client.city,
         "sales_rep": f"{o.sales_rep.first_name} {o.sales_rep.last_name}" if o.sales_rep else None,
         "amount": round(totals.get(o.id, (0, 0))[0] or 0, 2), "lines": totals.get(o.id, (0, 0))[1]}
        for o in rows]}


@router.get("/sales-orders/{order_id}")
def sales_order(order_id: int, db: Session = Depends(get_db), _=Depends(current_user)):
    o = db.scalar(select(m.SalesOrder).where(m.SalesOrder.id == order_id).options(
        selectinload(m.SalesOrder.lines).joinedload(m.SalesOrderLine.product),
        joinedload(m.SalesOrder.client), joinedload(m.SalesOrder.warehouse), joinedload(m.SalesOrder.sales_rep)))
    if o is None:
        raise HTTPException(404, "Not found")
    return {"id": o.id, "number": o.number, "order_date": o.order_date, "status": o.status,
            "client": {"id": o.client.id, "name": o.client.name, "city": o.client.city},
            "warehouse": o.warehouse.name,
            "sales_rep": f"{o.sales_rep.first_name} {o.sales_rep.last_name}" if o.sales_rep else None,
            "lines": [{"product": l.product.name, "sku": l.product.sku, "lot_number": l.lot_number,
                       "quantity": l.quantity, "unit_price": l.unit_price,
                       "amount": round(l.quantity * l.unit_price, 2)} for l in o.lines]}


class StatusChange(BaseModel):
    status: str


@router.patch("/sales-orders/{order_id}/status")
def set_sales_status(order_id: int, body: StatusChange, db: Session = Depends(get_db), user=Depends(require_editor)):
    if body.status not in ("Pending", "Shipped", "Delivered", "Cancelled"):
        raise HTTPException(422, "Unknown status")
    o = db.get(m.SalesOrder, order_id)
    if o is None:
        raise HTTPException(404, "Not found")
    o.status = body.status
    db.add(m.AuditLog(username=user.username, action="status", entity="sales_order", entity_id=order_id,
                      detail=body.status))
    db.commit()
    return {"id": o.id, "status": o.status}


@router.get("/purchase-orders")
def purchase_orders(db: Session = Depends(get_db), _=Depends(current_user), q: str = "", status: str = "",
                    partner_id: int | None = None, late_only: bool = False,
                    page: int = Query(1, ge=1), page_size: int = Query(25, le=200)):
    stmt = select(m.PurchaseOrder).join(m.Partner)
    if q:
        stmt = stmt.where(or_(func.lower(m.PurchaseOrder.number).like(f"%{q.lower()}%"),
                              func.lower(m.Partner.name).like(f"%{q.lower()}%")))
    if status:
        stmt = stmt.where(m.PurchaseOrder.status == status)
    if partner_id:
        stmt = stmt.where(m.PurchaseOrder.partner_id == partner_id)
    if late_only:
        today = dt.date.today()
        stmt = stmt.where(or_(m.PurchaseOrder.received_date > m.PurchaseOrder.expected_date,
                              and_(m.PurchaseOrder.status == "Ordered", m.PurchaseOrder.expected_date < today)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.options(joinedload(m.PurchaseOrder.partner), joinedload(m.PurchaseOrder.warehouse))
                      .order_by(m.PurchaseOrder.order_date.desc(), m.PurchaseOrder.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    totals = {oid: (amt, n) for oid, amt, n in db.execute(_order_totals(m.PurchaseOrderLine, [r.id for r in rows]))}
    today = dt.date.today()
    out = []
    for o in rows:
        delay = None
        if o.received_date:
            delay = (o.received_date - o.expected_date).days
        elif o.status == "Ordered":
            delay = max(0, (today - o.expected_date).days) or None
        out.append({"id": o.id, "number": o.number, "partner_id": o.partner_id, "partner": o.partner.name,
                    "warehouse": o.warehouse.name, "status": o.status, "order_date": o.order_date,
                    "expected_date": o.expected_date, "received_date": o.received_date,
                    "delay_days": delay, "amount": round(totals.get(o.id, (0, 0))[0] or 0, 2),
                    "lines": totals.get(o.id, (0, 0))[1]})
    return {"total": total, "page": page, "page_size": page_size, "items": out}


@router.get("/purchase-orders/{order_id}")
def purchase_order(order_id: int, db: Session = Depends(get_db), _=Depends(current_user)):
    o = db.scalar(select(m.PurchaseOrder).where(m.PurchaseOrder.id == order_id).options(
        selectinload(m.PurchaseOrder.lines).joinedload(m.PurchaseOrderLine.product),
        joinedload(m.PurchaseOrder.partner), joinedload(m.PurchaseOrder.warehouse)))
    if o is None:
        raise HTTPException(404, "Not found")
    return {"id": o.id, "number": o.number, "status": o.status, "order_date": o.order_date,
            "expected_date": o.expected_date, "received_date": o.received_date,
            "partner": {"id": o.partner.id, "name": o.partner.name}, "warehouse": o.warehouse.name,
            "lines": [{"product": l.product.name, "sku": l.product.sku, "quantity": l.quantity,
                       "unit_cost": l.unit_cost, "amount": round(l.quantity * l.unit_cost, 2)} for l in o.lines]}


@router.post("/purchase-orders/{order_id}/receive")
def receive_po(order_id: int, db: Session = Depends(get_db), user=Depends(require_editor)):
    """Mark a PO received and put its quantities into stock as new lots."""
    o = db.scalar(select(m.PurchaseOrder).where(m.PurchaseOrder.id == order_id)
                  .options(selectinload(m.PurchaseOrder.lines).joinedload(m.PurchaseOrderLine.product)))
    if o is None:
        raise HTTPException(404, "Not found")
    if o.status != "Ordered":
        raise HTTPException(409, f"Order is already {o.status}")
    today = dt.date.today()
    for l in o.lines:
        lot_no = f"R{today:%y%m%d}-{l.product_id:03d}{o.warehouse_id}"
        lot = db.scalar(select(m.StockLot).where(m.StockLot.lot_number == lot_no,
                                                 m.StockLot.warehouse_id == o.warehouse_id))
        if lot:
            lot.quantity += l.quantity
        else:
            shelf = 540 if l.product.cold_chain else 1095
            db.add(m.StockLot(lot_number=lot_no, product_id=l.product_id, warehouse_id=o.warehouse_id,
                              quantity=l.quantity, received_date=today,
                              expiry_date=today + dt.timedelta(days=shelf)))
    o.status, o.received_date = "Received", today
    db.add(m.AuditLog(username=user.username, action="receive", entity="purchase_order", entity_id=o.id))
    db.commit()
    return {"id": o.id, "status": o.status}
