"""Vanthal Health — Streamlit edition (for Streamlit Community Cloud).

Reuses the backend's data model, synthetic-data generator and metric queries (backend/app),
so the numbers match the FastAPI + React version. All data is synthetic.

Run locally:  streamlit run streamlit_app.py
Secrets (Streamlit Cloud > App settings > Secrets, or .streamlit/secrets.toml locally):
  APP_PASSWORD = "..."          # required: password to open the app
  DATABASE_URL = "postgresql://..."   # optional: otherwise a local SQLite file is used
"""
from __future__ import annotations

import datetime as dt
import hmac
import os
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))


def _secret(key: str) -> str | None:
    try:
        return st.secrets.get(key)
    except Exception:          # no secrets file at all
        return None


if _secret("DATABASE_URL"):
    os.environ["DATABASE_URL"] = _secret("DATABASE_URL")

from sqlalchemy import select  # noqa: E402

from app import models as m  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.routers import analytics as an  # noqa: E402
from app.routers import operations as ops  # noqa: E402
from app.routers import resources as res  # noqa: E402
from app.seed import generate, is_empty  # noqa: E402

st.set_page_config(page_title="Vanthal Health", page_icon="✚", layout="wide")

BLUE = "#2a78d6"
GRID = "rgba(137,135,129,0.25)"
st.markdown("""
<style>
  .block-container { padding-top: 2.2rem; max-width: 1400px; }
  [data-testid="stMetricValue"] { font-size: 1.7rem; }
  [data-testid="stMetric"] { background: var(--secondary-background-color); border-radius: 12px; padding: 14px 16px; }
  .vh-sub { color: #898781; font-size: .9rem; margin-top: -0.8rem; margin-bottom: 1rem; }
</style>
""", unsafe_allow_html=True)


# ----------------------------------------------------------------------------- data access
@st.cache_resource(show_spinner="Preparing the database (first start takes about 30 seconds)…")
def init_db() -> bool:
    if is_empty():
        with SessionLocal() as db:
            generate(db)
    return True


def call(fn, **kw):
    """Run one of the API's query functions directly against the database."""
    with SessionLocal() as db:
        return fn(db=db, _=None, **kw)


@st.cache_data(ttl=300, show_spinner=False)
def cached(name: str, **kw):
    fns = {"overview": an.overview, "trend": an.revenue_trend, "top": an.top_products, "cats": an.by_category,
           "cities": an.by_city, "reps": an.sales_reps, "partners": an.partner_performance,
           "clients": an.top_clients, "lookups": res.lookups}
    return call(fns[name], **kw)


def sql(query: str, **params) -> pd.DataFrame:
    from sqlalchemy import text
    with engine.connect() as c:
        return pd.read_sql(text(query), c, params=params)


def mad_short(v) -> str:
    if v is None:
        return "—"
    a = abs(v)
    if a >= 1e6:
        return f"{v / 1e6:.1f}M"
    if a >= 1e3:
        return f"{v / 1e3:.0f}K"
    return f"{v:,.0f}"


def pct(cur, prev):
    return None if not prev else f"{(cur - prev) / prev * 100:+.1f}%"


def header(title: str, sub: str):
    st.title(title)
    st.markdown(f'<div class="vh-sub">{sub}</div>', unsafe_allow_html=True)


def style(fig: go.Figure, height: int = 320) -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=0, r=8, t=8, b=0), showlegend=False,
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      hoverlabel=dict(bgcolor="white", font_size=12), bargap=0.25)
    fig.update_xaxes(showgrid=False, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def hbar(df: pd.DataFrame, label: str, value: str, fmt, hover: str) -> go.Figure:
    df = df.iloc[::-1]
    fig = go.Figure(go.Bar(x=df[value], y=df[label], orientation="h", marker_color=BLUE,
                           text=[fmt(v) for v in df[value]], textposition="outside", cliponaxis=False,
                           customdata=df.to_dict("records"), hovertemplate=hover + "<extra></extra>"))
    style(fig, max(220, 30 * len(df) + 20))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(gridcolor="rgba(0,0,0,0)", automargin=True)
    fig.update_layout(margin=dict(l=4, r=48, t=8, b=0))
    return fig


# ----------------------------------------------------------------------------- login
def gate() -> None:
    password = _secret("APP_PASSWORD")
    if not password:
        st.error("This app is locked: set `APP_PASSWORD` in the app's Secrets "
                 "(Streamlit Cloud → your app → Settings → Secrets).")
        st.stop()
    if st.session_state.get("authed"):
        return
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        st.markdown("### ✚ Vanthal Health")
        st.caption("Medical distribution platform · all records are synthetic demo data")
        with st.form("login"):
            pw = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in", type="primary", width="stretch"):
                if hmac.compare_digest(pw.encode(), password.encode()):
                    st.session_state.authed = True
                    st.rerun()
                st.error("Wrong password")
    st.stop()


# ----------------------------------------------------------------------------- pages
PERIODS = {"30 days": 30, "90 days": 90, "Year to date": "ytd", "12 months": 365}


def period_range(label: str):
    to = dt.date.today() - dt.timedelta(days=1)
    p = PERIODS[label]
    if p == "ytd":
        frm = to.replace(month=1, day=1)
    elif p == 365:
        frm = (to.replace(day=1) - dt.timedelta(days=335)).replace(day=1)
    else:
        frm = to - dt.timedelta(days=p - 1)
    return frm, to


def page_dashboard():
    header("Dashboard", "Sales, stock and supplier performance at a glance")
    lk = cached("lookups")
    c1, c2 = st.columns([3, 1])
    with c1:
        period = st.segmented_control("Period", list(PERIODS), default="12 months", label_visibility="collapsed") or "12 months"
    with c2:
        category = st.selectbox("Category", ["All categories"] + lk["categories"], label_visibility="collapsed")
    category = "" if category == "All categories" else category
    frm, to = period_range(period)
    kw = dict(date_from=frm, date_to=to, category=category)

    ov = cached("overview", **kw)
    cur, prev, inv = ov["current"], ov["previous"], ov["inventory"]
    k = st.columns(4)
    k[0].metric("Revenue", f"{mad_short(cur['revenue'])} MAD", pct(cur["revenue"], prev["revenue"]))
    k[1].metric("Margin", f"{mad_short(cur['gross_margin'])} MAD", pct(cur["gross_margin"], prev["gross_margin"]),
                help=f"{cur['margin_pct']}% of revenue")
    k[2].metric("Orders", f"{cur['orders']:,}", pct(cur["orders"], prev["orders"]))
    k[3].metric("Avg order", f"{cur['avg_order_value']:,.0f} MAD", pct(cur["avg_order_value"], prev["avg_order_value"]))
    st.caption(f"Compared with {ov['range']['prev_from']} → {ov['range']['prev_to']}")
    k = st.columns(4)
    k[0].metric("Stock value", f"{mad_short(inv['stock_value'])} MAD")
    k[1].metric("⚠️ Low stock", inv["low_stock_products"], help="Products below their reorder point")
    k[2].metric("⛔ Expiring lots", inv["expiring_lots_60d"], help=f"Lots expiring within 60 days · {mad_short(inv['expiring_value_60d'])} MAD at risk")
    k[3].metric("🚚 Late POs", inv["late_purchase_orders"], help=f"Late purchase orders, of {inv['open_purchase_orders']} open")

    left, right = st.columns([3, 2])
    with left, st.container(border=True):
        st.markdown("**Monthly revenue** · MAD, excluding cancelled orders")
        tr = pd.DataFrame(cached("trend", date_from=frm if period in ("Year to date", "12 months") else period_range("12 months")[0],
                                 date_to=to, category=category))
        if not tr.empty:
            tr["label"] = pd.to_datetime(tr["month"] + "-01").dt.strftime("%b %y")
            fig = go.Figure(go.Bar(x=tr["label"], y=tr["revenue"], marker_color=BLUE,
                                   customdata=tr[["margin", "orders"]],
                                   hovertemplate="<b>%{x}</b><br>Revenue %{y:,.0f} MAD<br>Gross margin %{customdata[0]:,.0f} MAD"
                                                 "<br>Orders %{customdata[1]:,}<extra></extra>"))
            st.plotly_chart(style(fig), width="stretch")
    with right, st.container(border=True):
        st.markdown("**Revenue by category**")
        cats = pd.DataFrame(cached("cats", date_from=frm, date_to=to))
        st.plotly_chart(hbar(cats, "category", "revenue", mad_short,
                             "<b>%{customdata.category}</b><br>Revenue %{x:,.0f} MAD<br>Margin %{customdata.margin:,.0f} MAD"),
                        width="stretch")

    left, right = st.columns([3, 2])
    with left, st.container(border=True):
        a, b = st.columns([2, 1])
        a.markdown("**Best-selling products** · top 10")
        by = b.segmented_control("Rank by", ["Revenue", "Units"], default="Revenue", label_visibility="collapsed") or "Revenue"
        top = pd.DataFrame(cached("top", by=by.lower(), limit=10, **kw))
        if not top.empty:
            st.plotly_chart(hbar(top, "name", by.lower(), mad_short if by == "Revenue" else (lambda v: f"{v:,}"),
                                 "<b>%{customdata.name}</b><br>Revenue %{customdata.revenue:,.0f} MAD<br>"
                                 "Units %{customdata.units:,}<br>Margin %{customdata.margin_pct}%"),
                            width="stretch")
    with right, st.container(border=True):
        st.markdown("**Revenue by city** · growth vs previous period")
        cities = pd.DataFrame(cached("cities", **kw))
        if not cities.empty:
            st.dataframe(cities, hide_index=True, width="stretch", column_config={
                "city": "City",
                "revenue": st.column_config.ProgressColumn("Revenue (MAD)", format="%.0f", min_value=0,
                                                           max_value=float(cities["revenue"].max())),
                "growth_pct": st.column_config.NumberColumn("Growth", format="%+.1f%%"),
            })

    left, right = st.columns(2)
    with left, st.container(border=True):
        st.markdown("**Sales team leaderboard**")
        reps = pd.DataFrame(cached("reps", **kw)).head(10)
        st.dataframe(reps[["name", "clients", "orders", "revenue"]], hide_index=True, width="stretch",
                     column_config={"name": "Rep", "clients": "Clients", "orders": "Orders",
                                    "revenue": st.column_config.NumberColumn("Revenue (MAD)", format="%.0f")})
    with right, st.container(border=True):
        st.markdown("**Top clients**")
        cl = pd.DataFrame(cached("clients", limit=10, **kw))
        st.dataframe(cl[["name", "kind", "city", "orders", "revenue"]], hide_index=True, width="stretch",
                     column_config={"name": "Client", "kind": "Type", "city": "City", "orders": "Orders",
                                    "revenue": st.column_config.NumberColumn("Revenue (MAD)", format="%.0f")})

    with st.container(border=True):
        st.markdown("**Partner performance** · on time = received on or before the promised date")
        pp = pd.DataFrame(cached("partners", date_from=frm, date_to=to))
        if not pp.empty:
            pp["status"] = pp["on_time_pct"].map(lambda v: "✅ Good" if v >= 85 else "⚠️ Watch" if v >= 70 else "⛔ Poor")
            st.dataframe(pp[["name", "country", "orders", "spend", "avg_delay_days", "on_time_pct", "status"]],
                         hide_index=True, width="stretch", column_config={
                             "name": "Partner", "country": "Country", "orders": "Orders",
                             "spend": st.column_config.NumberColumn("Spend (MAD)", format="%.0f"),
                             "avg_delay_days": st.column_config.NumberColumn("Avg delay when late", format="%.1f d"),
                             "on_time_pct": st.column_config.NumberColumn("On time", format="%.1f%%"),
                             "status": "Status"})


def page_inventory():
    header("Inventory", "Stock on hand by product, warehouse and lot")
    lk = cached("lookups")
    a, b, c, d = st.columns([2, 1.2, 1.2, 1.4])
    q = a.text_input("Search", placeholder="Product or SKU", label_visibility="collapsed")
    cat = b.selectbox("Category", ["All categories"] + lk["categories"], label_visibility="collapsed")
    whs = {w["name"]: w["id"] for w in lk["warehouses"]}
    wh = c.selectbox("Warehouse", ["All warehouses"] + list(whs), label_visibility="collapsed")
    status = d.segmented_control("Show", ["All", "Low stock", "Expiring"], default="All", label_visibility="collapsed") or "All"
    rows = call(ops.inventory, q=q, category="" if cat.startswith("All") else cat,
                warehouse_id=whs.get(wh), status={"Low stock": "low", "Expiring": "expiring"}.get(status, ""))
    df = pd.DataFrame(rows)
    if df.empty:
        st.info("Nothing matches.")
        return
    k = st.columns(3)
    k[0].metric("Value of listed stock", f"{mad_short(df['stock_value'].sum())} MAD")
    k[1].metric("⚠️ Low or out of stock", int((df["status"] != "ok").sum()))
    k[2].metric("⛔ Expiring within 60 days", int(df["expiring_soon"].sum()))
    for w in lk["warehouses"]:
        df[w["code"]] = df["by_warehouse"].map(lambda d, c=w["code"]: d.get(c, 0))
    df["Status"] = df["status"].map({"out": "⛔ Out of stock", "low": "⚠️ Low", "ok": "✅ OK"})
    df["Expiry"] = df.apply(lambda r: f"⛔ {r['next_expiry']}" if r["expiring_soon"] else str(r["next_expiry"] or "—"), axis=1)
    df["name"] = df.apply(lambda r: ("❄️ " if r["cold_chain"] else "") + r["name"], axis=1)
    cols = ["sku", "name", "category"] + [w["code"] for w in lk["warehouses"]] + \
           ["quantity", "reorder_point", "days_of_cover", "Expiry", "Status"]
    st.dataframe(df[cols], hide_index=True, width="stretch", height=520, column_config={
        "sku": "SKU", "name": "Product", "category": "Category", "quantity": "On hand",
        "reorder_point": "Reorder at", "days_of_cover": st.column_config.NumberColumn("Days of cover", format="%d d")})
    st.download_button("Export CSV", df[cols].to_csv(index=False), "inventory.csv", "text/csv")

    st.subheader("Lots")
    product = st.selectbox("Show lots for", df["name"].tolist(), index=None, placeholder="Pick a product")
    if product:
        pid = int(df.loc[df["name"] == product, "id"].iloc[0])
        lots = pd.DataFrame(call(ops.lots, product_id=pid, warehouse_id=None, expiring_within=None, include_empty=False))
        st.dataframe(lots[["lot_number", "warehouse", "quantity", "received_date", "expiry_date", "days_to_expiry"]],
                     hide_index=True, width="stretch",
                     column_config={"lot_number": "Lot", "warehouse": "Warehouse", "quantity": "Qty",
                                    "received_date": "Received", "expiry_date": "Expiry", "days_to_expiry": "Days left"})
        st.caption("Copy a lot number into **Lot traceability** to see who received it.")


LINE_COLS = {"product": "Product", "sku": "SKU", "lot_number": "Lot", "quantity": "Qty",
             "unit_price": st.column_config.NumberColumn("Unit price", format="%.2f"),
             "unit_cost": st.column_config.NumberColumn("Unit cost", format="%.2f"),
             "amount": st.column_config.NumberColumn("Amount (MAD)", format="%.2f")}


def _orders_filters(statuses: list[str], key: str):
    a, b = st.columns([2, 3])
    q = a.text_input("Search", placeholder="Order number or name", label_visibility="collapsed", key=f"{key}_q")
    s = b.segmented_control("Status", ["All"] + statuses, default="All", label_visibility="collapsed", key=f"{key}_s") or "All"
    return q.lower(), s


def page_sales():
    header("Sales orders", "Orders from pharmacies, clinics and hospitals")
    q, s = _orders_filters(["Pending", "Shipped", "Delivered", "Cancelled"], "so")
    df = sql("""
        SELECT o.id, o.number, o.order_date, c.name AS client, c.city, e.first_name || ' ' || e.last_name AS sales_rep,
               o.status, COUNT(l.id) AS lines, ROUND(CAST(SUM(l.quantity * l.unit_price) AS NUMERIC), 2) AS amount
        FROM sales_orders o JOIN clients c ON c.id = o.client_id
        LEFT JOIN employees e ON e.id = o.sales_rep_id JOIN sales_order_lines l ON l.order_id = o.id
        WHERE (:s = 'All' OR o.status = :s) AND (LOWER(o.number) LIKE :q OR LOWER(c.name) LIKE :q)
        GROUP BY o.id, o.number, o.order_date, c.name, c.city, e.first_name, e.last_name, o.status
        ORDER BY o.order_date DESC, o.id DESC LIMIT 500""", s=s, q=f"%{q}%")
    st.caption(f"Showing the {len(df)} most recent matching orders. Select a row to see its lines.")
    ev = st.dataframe(df.drop(columns="id"), hide_index=True, width="stretch", height=420,
                      on_select="rerun", selection_mode="single-row",
                      column_config={"number": "Order", "order_date": "Date", "client": "Client", "city": "City",
                                     "sales_rep": "Sales rep", "status": "Status", "lines": "Lines",
                                     "amount": st.column_config.NumberColumn("Amount (MAD)", format="%.2f")})
    if ev.selection.rows:
        o = df.iloc[ev.selection.rows[0]]
        d = call(ops.sales_order, order_id=int(o["id"]))
        with st.container(border=True):
            st.markdown(f"**{d['number']}** · {d['client']['name']} · {d['order_date']} · ships from {d['warehouse']}")
            st.dataframe(pd.DataFrame(d["lines"]), hide_index=True, width="stretch", column_config=LINE_COLS)
            new = st.selectbox("Change status", ["Pending", "Shipped", "Delivered", "Cancelled"],
                               index=["Pending", "Shipped", "Delivered", "Cancelled"].index(d["status"]))
            if new != d["status"] and st.button("Save status", type="primary"):
                with SessionLocal() as db:
                    db.get(m.SalesOrder, d["id"]).status = new
                    db.add(m.AuditLog(username="streamlit", action="status", entity="sales_order", entity_id=d["id"], detail=new))
                    db.commit()
                st.cache_data.clear()
                st.toast(f"{d['number']} marked {new}")
                st.rerun()


def page_purchases():
    header("Purchase orders", "What we buy from partners, and whether it arrives on time")
    q, s = _orders_filters(["Ordered", "Received", "Cancelled"], "po")
    late = st.toggle("Late only")
    today = dt.date.today()
    df = sql("""
        SELECT o.id, o.number, p.name AS partner, w.name AS warehouse, o.status, o.order_date, o.expected_date,
               o.received_date, ROUND(CAST(SUM(l.quantity * l.unit_cost) AS NUMERIC), 2) AS amount
        FROM purchase_orders o JOIN partners p ON p.id = o.partner_id JOIN warehouses w ON w.id = o.warehouse_id
        JOIN purchase_order_lines l ON l.order_id = o.id
        WHERE (:s = 'All' OR o.status = :s) AND (LOWER(o.number) LIKE :q OR LOWER(p.name) LIKE :q)
        GROUP BY o.id, o.number, p.name, w.name, o.status, o.order_date, o.expected_date, o.received_date
        ORDER BY o.order_date DESC, o.id DESC""", s=s, q=f"%{q}%")
    for c in ("order_date", "expected_date", "received_date"):
        df[c] = pd.to_datetime(df[c]).dt.date
    df["delay_days"] = df.apply(lambda r: (r["received_date"] - r["expected_date"]).days if pd.notna(r["received_date"])
                                else max(0, (today - r["expected_date"]).days) if r["status"] == "Ordered" else None, axis=1)
    if late:
        df = df[df["delay_days"].fillna(0) > 0]
    df["late"] = df["delay_days"].map(lambda d: f"⚠️ {int(d)} d late" if pd.notna(d) and d > 0 else "")
    ev = st.dataframe(df.drop(columns=["id", "delay_days"]), hide_index=True, width="stretch", height=420,
                      on_select="rerun", selection_mode="single-row",
                      column_config={"number": "PO", "partner": "Partner", "warehouse": "To", "status": "Status",
                                     "order_date": "Ordered", "expected_date": "Promised", "received_date": "Received",
                                     "amount": st.column_config.NumberColumn("Amount (MAD)", format="%.2f"), "late": "Delay"})
    if ev.selection.rows:
        o = df.iloc[ev.selection.rows[0]]
        d = call(ops.purchase_order, order_id=int(o["id"]))
        with st.container(border=True):
            st.markdown(f"**{d['number']}** · {d['partner']['name']} → {d['warehouse']} · promised {d['expected_date']}")
            st.dataframe(pd.DataFrame(d["lines"]), hide_index=True, width="stretch", column_config=LINE_COLS)
            if d["status"] == "Ordered" and st.button("Receive into stock", type="primary"):
                with SessionLocal() as db:
                    ops.receive_po(order_id=d["id"], db=db, user=type("U", (), {"username": "streamlit"})())
                st.cache_data.clear()
                st.toast("Received into stock")
                st.rerun()


def page_trace():
    header("Lot traceability", "For recalls: find every client and patient who received a given lot")
    lot = st.text_input("Lot number", value=st.query_params.get("lot", ""), placeholder="e.g. L26Q2-0481").strip().upper()
    if not lot:
        st.info("Enter a lot number. You can find lot numbers on the Inventory page and in patient records.")
        return
    try:
        d = call(res.trace_lot, lot_number=lot)
    except Exception:
        st.warning(f"No lot {lot}.")
        return
    k = st.columns(4)
    k[0].metric("Product", d["product"]["sku"], help=d["product"]["name"])
    k[1].metric("Units still in our warehouses", sum(s["quantity"] for s in d["stock"]))
    k[2].metric("⚠️ Clients who received it", len(d["clients"]))
    k[3].metric("⛔ Patients who received it", len(d["patients"]))
    st.markdown(f"**{d['product']['name']}**")
    st.subheader("Clients to contact")
    st.dataframe(pd.DataFrame(d["clients"]).drop(columns=["id"], errors="ignore"), hide_index=True, width="stretch",
                 column_config={"name": "Client", "city": "City", "phone": "Phone", "orders": "Orders",
                                "units": "Units", "first_date": "First delivery", "last_date": "Last delivery"})
    st.subheader("Patients who received this lot")
    st.dataframe(pd.DataFrame(d["patients"]).drop(columns=["id"], errors="ignore"), hide_index=True, width="stretch",
                 column_config={"file_number": "File #", "name": "Patient", "phone": "Phone", "client": "Treated at",
                                "date": "Date", "prescriber": "Prescriber"})


# ----------------------------------------------------------------------------- editable directories
def directory(model, title: str, sub: str, columns: dict[str, str], search: list[str], filters: dict[str, list] | None = None,
              selects: dict[str, list] | None = None, dates: tuple = (), bools: tuple = (), detail=None):
    header(title, sub)
    filters = filters or {}
    cols = st.columns([2] + [1] * len(filters))
    q = cols[0].text_input("Search", placeholder="Search…", label_visibility="collapsed", key=f"{title}_q").lower()
    chosen = {}
    for (field, options), col in zip(filters.items(), cols[1:]):
        v = col.selectbox(field, ["All"] + options, key=f"{title}_{field}", label_visibility="collapsed",
                          format_func=lambda x, f=field: f"{f.replace('_', ' ').title()}: {x}" if x == "All" else x)
        if v != "All":
            chosen[field] = v
    table = model.__tablename__
    df = pd.read_sql(select(model).order_by(model.id), engine)
    df = df[["id"] + list(columns)]
    for f in dates:
        df[f] = pd.to_datetime(df[f]).dt.date
    for f in bools:
        df[f] = df[f].astype(bool)
    if q:
        mask = pd.Series(False, index=df.index)
        for f in search:
            mask |= df[f].astype(str).str.lower().str.contains(q, regex=False)
        df = df[mask]
    for f, v in chosen.items():
        df = df[df[f] == v]
    st.caption(f"{len(df):,} records. Edit cells directly, add rows at the bottom, then press **Save changes**.")
    cfg = {"id": None}
    for f, label in columns.items():
        if selects and f in selects:
            cfg[f] = st.column_config.SelectboxColumn(label, options=selects[f])
        elif f in dates:
            cfg[f] = st.column_config.DateColumn(label)
        elif f in bools:
            cfg[f] = st.column_config.CheckboxColumn(label)
        else:
            cfg[f] = label
    edited = st.data_editor(df, hide_index=True, width="stretch", height=520, num_rows="dynamic",
                            column_config=cfg, key=f"{table}_editor")
    a, b, _ = st.columns([1, 1, 4])
    if a.button("Save changes", type="primary", key=f"{table}_save"):
        state = st.session_state[f"{table}_editor"]
        try:
            with SessionLocal() as db:
                for idx, changes in state["edited_rows"].items():
                    obj = db.get(model, int(df.iloc[idx]["id"]))
                    for k, v in changes.items():
                        if k in dates and isinstance(v, str):
                            v = dt.date.fromisoformat(v[:10])
                        setattr(obj, k, v)
                for row in state["added_rows"]:
                    row = {k: (dt.date.fromisoformat(v[:10]) if k in dates and isinstance(v, str) else v)
                           for k, v in row.items() if k in columns}
                    for f in bools:
                        row.setdefault(f, True if f == "active" else False)
                    db.add(model(**row))
                for idx in state["deleted_rows"]:
                    db.delete(db.get(model, int(df.iloc[idx]["id"])))
                db.add(m.AuditLog(username="streamlit", action="edit", entity=table,
                                  detail=f"{len(state['edited_rows'])} edited, {len(state['added_rows'])} added, "
                                         f"{len(state['deleted_rows'])} deleted"))
                db.commit()
            st.cache_data.clear()
            st.toast("Saved")
            st.rerun()
        except Exception as e:  # missing required fields, or a record still used by orders
            st.error(f"Not saved: {str(e).splitlines()[0][:300]}. Fill every column for new rows; "
                     "records used by orders cannot be deleted (untick Active instead).")
    b.download_button("Export CSV", edited.drop(columns="id").to_csv(index=False), f"{table}.csv", "text/csv",
                      key=f"{table}_csv")
    if detail:
        detail(df)


def page_products():
    lk = cached("lookups")
    partners = {p["name"]: p["id"] for p in lk["partners"]}
    directory(m.Product, "Products", "Catalogue of medical products we distribute",
              {"sku": "SKU", "name": "Product", "category": "Category", "unit": "Unit", "unit_cost": "Cost (MAD)",
               "unit_price": "Price (MAD)", "reorder_point": "Reorder at", "partner_id": "Supplier id",
               "cold_chain": "Cold chain", "prescription_only": "Rx only", "active": "Active"},
              search=["name", "sku", "category"], filters={"category": lk["categories"]},
              selects={"category": lk["categories"], "partner_id": list(partners.values())},
              bools=("cold_chain", "prescription_only", "active"))
    with st.expander("Supplier ids"):
        st.dataframe(pd.DataFrame(lk["partners"]), hide_index=True)


def page_partners():
    lk = cached("lookups")
    directory(m.Partner, "Partners", "Suppliers we buy medical products from",
              {"name": "Partner", "kind": "Type", "country": "Country", "city": "City", "contact_name": "Contact",
               "email": "Email", "phone": "Phone", "lead_time_days": "Lead time (d)", "payment_terms_days": "Terms (d)",
               "rating": "Rating", "active": "Active"},
              search=["name", "city", "country", "contact_name"], filters={"kind": lk["partner_kinds"]},
              selects={"kind": ["Manufacturer", "Laboratory", "Importer", "Wholesaler"]}, bools=("active",))


def page_clients():
    lk = cached("lookups")
    directory(m.Client, "Clients", "Pharmacies, clinics, hospitals and labs we supply",
              {"name": "Client", "kind": "Type", "city": "City", "address": "Address", "contact_name": "Contact",
               "phone": "Phone", "email": "Email", "sales_rep_id": "Sales rep id", "active": "Active"},
              search=["name", "city", "contact_name"], filters={"kind": lk["client_kinds"], "city": lk["cities"]},
              selects={"kind": ["Pharmacy", "Clinic", "Hospital", "Medical Lab", "Home Care Provider"]}, bools=("active",))


def page_patients():
    lk = cached("lookups")

    def history(df):
        st.subheader("Patient record")
        if df.empty:
            return
        labels = (df["last_name"] + ", " + df["first_name"] + " · " + df["file_number"]).tolist()
        pick = st.selectbox("Open a patient", labels, index=None, placeholder="Pick a patient to see products received")
        if pick:
            pid = int(df.iloc[labels.index(pick)]["id"])
            h = pd.DataFrame(call(res.patient_history, patient_id=pid))
            if h.empty:
                st.info("No products recorded for this patient yet.")
            else:
                st.dataframe(h.drop(columns="id"), hide_index=True, width="stretch",
                             column_config={"date": "Date", "product": "Product", "sku": "SKU", "quantity": "Qty",
                                            "prescriber": "Prescriber", "lot_number": "Lot (use in Lot traceability)"})

    directory(m.Patient, "Patients", "Patients of our client clinics, kept for product traceability",
              {"file_number": "File #", "last_name": "Last name", "first_name": "First name", "sex": "Sex",
               "birth_date": "Born", "city": "City", "phone": "Phone", "insurance": "Insurance",
               "condition": "Condition", "client_id": "Client id"},
              search=["first_name", "last_name", "file_number", "city"],
              filters={"condition": lk["conditions"], "insurance": lk["insurances"]},
              selects={"sex": ["F", "M"], "insurance": lk["insurances"], "condition": lk["conditions"]},
              dates=("birth_date",), detail=history)


def page_employees():
    lk = cached("lookups")
    directory(m.Employee, "Employees", "Staff across sales, logistics, quality and support",
              {"first_name": "First name", "last_name": "Last name", "role": "Role", "department": "Department",
               "email": "Email", "phone": "Phone", "hire_date": "Hired", "monthly_salary": "Salary (MAD)",
               "active": "Active"},
              search=["first_name", "last_name", "email", "role"], filters={"department": lk["departments"]},
              selects={"role": lk["roles"], "department": lk["departments"]}, dates=("hire_date",), bools=("active",))


# ----------------------------------------------------------------------------- app
gate()
init_db()
nav = st.navigation({
    "Insights": [st.Page(page_dashboard, title="Dashboard", icon="📊", url_path="dashboard", default=True)],
    "Operations": [st.Page(page_inventory, title="Inventory", icon="📦", url_path="inventory"),
                   st.Page(page_sales, title="Sales orders", icon="🧾", url_path="sales-orders"),
                   st.Page(page_purchases, title="Purchase orders", icon="🚚", url_path="purchase-orders"),
                   st.Page(page_trace, title="Lot traceability", icon="🔎", url_path="trace")],
    "Directory": [st.Page(page_products, title="Products", icon="💊", url_path="products"),
                  st.Page(page_partners, title="Partners", icon="🏭", url_path="partners"),
                  st.Page(page_clients, title="Clients", icon="🏥", url_path="clients"),
                  st.Page(page_patients, title="Patients", icon="🩺", url_path="patients"),
                  st.Page(page_employees, title="Employees", icon="👥", url_path="employees")],
})
with st.sidebar:
    st.markdown("### ✚ Vanthal Health")
    st.caption("All patient, client and partner records are **synthetic demo data**.")
    if st.button("Sign out"):
        st.session_state.authed = False
        st.rerun()
nav.run()
