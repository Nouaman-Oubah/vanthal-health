"""Dashboard metrics. Every endpoint takes an optional date range (defaults: last 12 months)."""
import datetime as dt

from fastapi import APIRouter, Depends
from sqlalchemy import String, case, cast, func, select
from sqlalchemy.orm import Session

from .. import models as m
from ..auth import current_user
from ..db import get_db

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

L, O, P = m.SalesOrderLine, m.SalesOrder, m.Product
REVENUE = func.sum(L.quantity * L.unit_price)
COST = func.sum(L.quantity * L.unit_cost)
MONTH = func.substr(cast(O.order_date, String), 1, 7)   # 'YYYY-MM' on SQLite and PostgreSQL


def _range(date_from: dt.date | None, date_to: dt.date | None):
    last = date_to or dt.date.today() - dt.timedelta(days=1)
    first = date_from or (last.replace(day=1) - dt.timedelta(days=335)).replace(day=1)
    return first, last


def _sales(stmt, first, last, category: str = ""):
    stmt = stmt.select_from(L).join(O, O.id == L.order_id).join(P, P.id == L.product_id).where(
        O.status != "Cancelled", O.order_date >= first, O.order_date <= last)
    if category:
        stmt = stmt.where(P.category == category)
    return stmt


def _kpis(db, first, last, category):
    rev, cost, units = db.execute(_sales(select(REVENUE, COST, func.sum(L.quantity)), first, last, category)).one()
    orders, clients = db.execute(_sales(select(func.count(O.id.distinct()), func.count(O.client_id.distinct())),
                                        first, last, category)).one()
    rev, cost = rev or 0, cost or 0
    return {"revenue": round(rev, 2), "gross_margin": round(rev - cost, 2),
            "margin_pct": round((rev - cost) / rev * 100, 1) if rev else 0, "units": units or 0,
            "orders": orders, "active_clients": clients,
            "avg_order_value": round(rev / orders, 2) if orders else 0}


@router.get("/overview")
def overview(db: Session = Depends(get_db), _=Depends(current_user), date_from: dt.date | None = None,
             date_to: dt.date | None = None, category: str = ""):
    first, last = _range(date_from, date_to)
    span = (last - first).days + 1
    prev_last = first - dt.timedelta(days=1)
    prev_first = prev_last - dt.timedelta(days=span - 1)
    cur, prev = _kpis(db, first, last, category), _kpis(db, prev_first, prev_last, category)

    today = dt.date.today()
    stock_value = db.scalar(select(func.sum(m.StockLot.quantity * P.unit_cost)).join(P)) or 0
    stock_by_product = (select(P.id, P.reorder_point, func.coalesce(func.sum(m.StockLot.quantity), 0).label("q"))
                        .outerjoin(m.StockLot, m.StockLot.product_id == P.id).where(P.active.is_(True))
                        .group_by(P.id, P.reorder_point).subquery())
    low = db.scalar(select(func.count()).select_from(stock_by_product)
                    .where(stock_by_product.c.q < stock_by_product.c.reorder_point)) or 0
    expiring = db.execute(select(func.count(), func.sum(m.StockLot.quantity * P.unit_cost)).join(P).where(
        m.StockLot.quantity > 0, m.StockLot.expiry_date <= today + dt.timedelta(days=60))).one()
    open_pos = db.scalar(select(func.count()).where(m.PurchaseOrder.status == "Ordered")) or 0
    late_pos = db.scalar(select(func.count()).where(m.PurchaseOrder.status == "Ordered",
                                                    m.PurchaseOrder.expected_date < today)) or 0
    return {"range": {"from": first, "to": last, "prev_from": prev_first, "prev_to": prev_last},
            "current": cur, "previous": prev,
            "inventory": {"stock_value": round(stock_value, 2), "low_stock_products": low,
                          "expiring_lots_60d": expiring[0], "expiring_value_60d": round(expiring[1] or 0, 2),
                          "open_purchase_orders": open_pos, "late_purchase_orders": late_pos}}


@router.get("/revenue-trend")
def revenue_trend(db: Session = Depends(get_db), _=Depends(current_user), date_from: dt.date | None = None,
                  date_to: dt.date | None = None, category: str = ""):
    first, last = _range(date_from, date_to)
    rows = db.execute(_sales(select(MONTH.label("month"), REVENUE, COST, func.count(O.id.distinct())),
                             first, last, category).group_by(MONTH).order_by(MONTH)).all()
    return [{"month": mo, "revenue": round(r, 2), "margin": round(r - c, 2), "orders": n} for mo, r, c, n in rows]


@router.get("/top-products")
def top_products(db: Session = Depends(get_db), _=Depends(current_user), date_from: dt.date | None = None,
                 date_to: dt.date | None = None, category: str = "", by: str = "revenue", limit: int = 10):
    first, last = _range(date_from, date_to)
    order = REVENUE if by == "revenue" else func.sum(L.quantity)
    rows = db.execute(_sales(select(P.id, P.name, P.sku, P.category, REVENUE, func.sum(L.quantity), COST),
                             first, last, category)
                      .group_by(P.id, P.name, P.sku, P.category).order_by(order.desc()).limit(limit)).all()
    return [{"id": i, "name": n, "sku": s, "category": c, "revenue": round(r, 2), "units": u,
             "margin_pct": round((r - k) / r * 100, 1) if r else 0} for i, n, s, c, r, u, k in rows]


@router.get("/by-category")
def by_category(db: Session = Depends(get_db), _=Depends(current_user), date_from: dt.date | None = None,
                date_to: dt.date | None = None):
    first, last = _range(date_from, date_to)
    rows = db.execute(_sales(select(P.category, REVENUE, COST), first, last)
                      .group_by(P.category).order_by(REVENUE.desc())).all()
    return [{"category": c, "revenue": round(r, 2), "margin": round(r - k, 2)} for c, r, k in rows]


@router.get("/top-clients")
def top_clients(db: Session = Depends(get_db), _=Depends(current_user), date_from: dt.date | None = None,
                date_to: dt.date | None = None, category: str = "", limit: int = 10):
    first, last = _range(date_from, date_to)
    rows = db.execute(_sales(select(m.Client.id, m.Client.name, m.Client.kind, m.Client.city, REVENUE,
                                    func.count(O.id.distinct())), first, last, category)
                      .join(m.Client, m.Client.id == O.client_id)
                      .group_by(m.Client.id, m.Client.name, m.Client.kind, m.Client.city)
                      .order_by(REVENUE.desc()).limit(limit)).all()
    return [{"id": i, "name": n, "kind": k, "city": c, "revenue": round(r, 2), "orders": o}
            for i, n, k, c, r, o in rows]


@router.get("/by-city")
def by_city(db: Session = Depends(get_db), _=Depends(current_user), date_from: dt.date | None = None,
            date_to: dt.date | None = None, category: str = ""):
    first, last = _range(date_from, date_to)
    span = (last - first).days + 1
    prev_last = first - dt.timedelta(days=1)
    prev_first = prev_last - dt.timedelta(days=span - 1)

    def q(a, b):
        return dict(db.execute(_sales(select(m.Client.city, REVENUE), a, b, category)
                               .join(m.Client, m.Client.id == O.client_id).group_by(m.Client.city)).all())
    cur, prev = q(first, last), q(prev_first, prev_last)
    out = [{"city": c, "revenue": round(r, 2),
            "growth_pct": round((r - prev[c]) / prev[c] * 100, 1) if prev.get(c) else None}
           for c, r in cur.items()]
    return sorted(out, key=lambda r: -r["revenue"])


@router.get("/sales-reps")
def sales_reps(db: Session = Depends(get_db), _=Depends(current_user), date_from: dt.date | None = None,
               date_to: dt.date | None = None, category: str = ""):
    first, last = _range(date_from, date_to)
    E = m.Employee
    rows = db.execute(_sales(select(E.id, E.first_name, E.last_name, E.role, REVENUE, COST,
                                    func.count(O.id.distinct()), func.count(O.client_id.distinct())),
                             first, last, category)
                      .join(E, E.id == O.sales_rep_id).group_by(E.id, E.first_name, E.last_name, E.role)
                      .order_by(REVENUE.desc())).all()
    return [{"id": i, "name": f"{f} {l}", "role": ro, "revenue": round(r, 2), "margin": round(r - c, 2),
             "orders": o, "clients": cl} for i, f, l, ro, r, c, o, cl in rows]


@router.get("/partners")
def partner_performance(db: Session = Depends(get_db), _=Depends(current_user),
                        date_from: dt.date | None = None, date_to: dt.date | None = None):
    first, last = _range(date_from, date_to)
    PO, PL = m.PurchaseOrder, m.PurchaseOrderLine
    received = PO.status == "Received"
    on_time = func.sum(case((received & (PO.received_date <= PO.expected_date), 1), else_=0))
    n_received = func.sum(case((received, 1), else_=0))
    spend = (select(PL.order_id, func.sum(PL.quantity * PL.unit_cost).label("amt"))
             .group_by(PL.order_id).subquery())
    rows = db.execute(
        select(m.Partner.id, m.Partner.name, m.Partner.country, m.Partner.rating, m.Partner.lead_time_days,
               func.count(PO.id), n_received, on_time, func.sum(spend.c.amt))
        .join(PO, PO.partner_id == m.Partner.id).join(spend, spend.c.order_id == PO.id)
        .where(PO.order_date >= first, PO.order_date <= last, PO.status != "Cancelled")
        .group_by(m.Partner.id, m.Partner.name, m.Partner.country, m.Partner.rating, m.Partner.lead_time_days)
        .order_by(func.sum(spend.c.amt).desc())).all()
    # average delay on late receipts, computed in python for portability across databases
    delays: dict[int, list[int]] = {}
    for pid, exp, rec in db.execute(select(PO.partner_id, PO.expected_date, PO.received_date).where(
            received, PO.order_date >= first, PO.order_date <= last)):
        delays.setdefault(pid, []).append((rec - exp).days)
    out = []
    for pid, name, country, rating, lead, n, nr, ot, amt in rows:
        late = [d for d in delays.get(pid, []) if d > 0]
        out.append({"id": pid, "name": name, "country": country, "rating": rating, "lead_time_days": lead,
                    "orders": n, "spend": round(amt or 0, 2),
                    "on_time_pct": round(ot / nr * 100, 1) if nr else None,
                    "avg_delay_days": round(sum(late) / len(late), 1) if late else 0})
    return out


@router.get("/patients")
def patient_stats(db: Session = Depends(get_db), _=Depends(current_user)):
    Pt = m.Patient
    by_condition = db.execute(select(Pt.condition, func.count()).group_by(Pt.condition)
                              .order_by(func.count().desc())).all()
    by_insurance = db.execute(select(Pt.insurance, func.count()).group_by(Pt.insurance)
                              .order_by(func.count().desc())).all()
    return {"total": db.scalar(select(func.count()).select_from(Pt)),
            "by_condition": [{"label": c, "count": n} for c, n in by_condition],
            "by_insurance": [{"label": c, "count": n} for c, n in by_insurance]}
