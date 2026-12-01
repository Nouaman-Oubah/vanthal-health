"""Generate SYNTHETIC data for Vanthal Health, a Moroccan medical products distributor.

Every name, number and patient here is invented. Partner names are fictional and do not
refer to real companies.

Stories built into the data, for demos:
  1. Winter respiratory season: masks, nebulizer kits, thermometers and saline peak Nov-Feb.
  2. Diabetes care is the biggest category and grows steadily (+18%/yr).
  3. "Sahel Medical Imports" delivers late on ~45% of purchase orders.
  4. Tanger and Agadir clients grow fast; Oujda declines.
  5. Some cold-chain lots in the Marrakech warehouse expire within 60 days.
  6. A handful of products sit below their reorder point right now.
"""
from __future__ import annotations

import datetime as dt
import math
import random

from faker import Faker
from sqlalchemy import insert, select, func
from sqlalchemy.orm import Session

from . import models as m
from .auth import hash_password
from .db import Base, engine, SessionLocal

SEED = 7
TODAY = dt.date.today()
END = TODAY - dt.timedelta(days=1)
START = dt.date(TODAY.year - 2, TODAY.month, 1) + dt.timedelta(days=31)
START = START.replace(day=1)                       # ~23 months of history
PRICE_UPDATE = dt.date(TODAY.year - 1, TODAY.month, 1)  # +3.5% list prices from here

rnd = random.Random(SEED)
fake = Faker("fr_FR")
Faker.seed(SEED)

CITIES = {  # city: (weight, yearly growth)
    "Casablanca": (0.28, 0.06), "Rabat": (0.15, 0.05), "Marrakech": (0.11, 0.04),
    "Fès": (0.10, 0.03), "Tanger": (0.10, 0.17), "Agadir": (0.08, 0.14),
    "Meknès": (0.06, 0.02), "Oujda": (0.05, -0.08), "Kénitra": (0.04, 0.05),
    "Tétouan": (0.03, 0.06),
}
FIRST_M = ["Youssef", "Mohamed", "Ahmed", "Omar", "Hamza", "Karim", "Mehdi", "Anas", "Ayoub",
           "Rachid", "Said", "Hicham", "Amine", "Ilyas", "Othmane", "Zakaria", "Adil", "Nabil",
           "Reda", "Soufiane", "Yassine", "Abdellah", "Khalid", "Tarik", "Mustapha"]
FIRST_F = ["Fatima", "Khadija", "Salma", "Imane", "Sara", "Meryem", "Hajar", "Nadia", "Laila",
           "Zineb", "Houda", "Asmae", "Ghizlane", "Siham", "Kawtar", "Nora", "Hanane", "Amal",
           "Loubna", "Wafae", "Samira", "Ikram", "Yasmine", "Rania", "Najat"]
LAST = ["Alaoui", "Bennani", "El Idrissi", "Tazi", "Berrada", "Chraibi", "El Amrani", "Lahlou",
        "Benjelloun", "Fassi", "Ouazzani", "El Mansouri", "Bouzidi", "Haddad", "Ziani",
        "El Khattabi", "Naciri", "Sebti", "Kettani", "Benali", "Amrani", "Saidi", "Rami",
        "El Fadili", "Hajji", "Moussaoui", "Belkadi", "Cherkaoui", "Daoudi", "Filali",
        "Guerraoui", "Jabri", "Lamrani", "Mernissi", "Ouali", "Tahiri", "Zerouali", "Bakkali"]
STREETS = ["Bd Mohammed V", "Av. Hassan II", "Rue Ibn Sina", "Bd Zerktouni", "Av. des FAR",
           "Rue Allal Ben Abdellah", "Bd Abdelmoumen", "Av. Mohammed VI", "Rue de la Liberté",
           "Bd Anfa", "Av. Moulay Youssef", "Rue Ibn Batouta"]
NAME_WORDS = ["Al Amal", "Nour", "Atlas", "Ibn Sina", "Al Shifa", "Salam", "Yasmine", "Al Fath",
              "Riad", "Annour", "Al Wafa", "Assalam", "Al Andalous", "Hassania", "Menara",
              "Les Orangers", "Anfa", "Bouregreg", "Agdal", "Al Qods", "Ennakhil", "Racine",
              "Ocean", "Palmier", "Les Iris", "Al Boustane", "Zitoune", "Saada", "Al Massira"]

PARTNERS = [  # fictional names; kind, country, city, lead time, rating, late-delivery probability
    ("Atlas BioMed Laboratories", "Laboratory", "Morocco", "Casablanca", 6, 4.6, 0.06),
    ("Medisud Industries", "Manufacturer", "Morocco", "Tanger", 8, 4.3, 0.10),
    ("Nordheim Surgical GmbH", "Manufacturer", "Germany", "Hamburg", 21, 4.7, 0.08),
    ("Lyon Santé Diffusion", "Wholesaler", "France", "Lyon", 14, 4.1, 0.15),
    ("Sahel Medical Imports", "Importer", "Morocco", "Casablanca", 12, 2.9, 0.45),
    ("Andalus Pharma Supply", "Wholesaler", "Spain", "Sevilla", 10, 4.0, 0.12),
    ("Orion Diagnostics", "Manufacturer", "Ireland", "Cork", 18, 4.5, 0.07),
    ("Medina Care Products", "Manufacturer", "Morocco", "Fès", 7, 3.8, 0.18),
    ("BlueRiver Respiratory", "Manufacturer", "Italy", "Milano", 16, 4.2, 0.11),
    ("Kairos Orthopedics", "Manufacturer", "Turkey", "Izmir", 15, 3.9, 0.14),
    ("Helix Diabetes Care", "Laboratory", "Denmark", "Aarhus", 20, 4.8, 0.05),
    ("Sirocco Hygiene", "Manufacturer", "Morocco", "Agadir", 5, 3.6, 0.20),
]

# name, category, unit, cost MAD, margin, base weekly demand, cold chain, rx, partner idx, seasonality
PRODUCTS = [
    ("Glucose meter kit", "Diabetes Care", "kit", 180, 0.38, 22, False, False, 10, "flat"),
    ("Glucose test strips x50", "Diabetes Care", "box of 50", 95, 0.32, 120, False, False, 10, "flat"),
    ("Lancets x100", "Diabetes Care", "box of 100", 28, 0.45, 85, False, False, 10, "flat"),
    ("Insulin pen needles 4mm x100", "Diabetes Care", "box of 100", 110, 0.30, 70, False, True, 10, "flat"),
    ("Insulin cooling pouch", "Diabetes Care", "unit", 65, 0.50, 12, False, False, 0, "summer"),
    ("Continuous glucose sensor", "Diabetes Care", "unit", 520, 0.22, 18, True, True, 10, "flat"),
    ("HbA1c rapid test", "Diagnostics", "box of 10", 240, 0.35, 15, True, False, 6, "flat"),
    ("Pregnancy test strips x10", "Diagnostics", "box of 10", 18, 0.60, 60, False, False, 6, "flat"),
    ("Rapid antigen test (flu A/B)", "Diagnostics", "box of 20", 310, 0.33, 14, False, False, 6, "winter"),
    ("Urine test strips 10 param.", "Diagnostics", "box of 100", 150, 0.40, 16, False, False, 6, "flat"),
    ("Digital thermometer", "Diagnostics", "unit", 25, 0.70, 55, False, False, 1, "winter"),
    ("Infrared thermometer", "Diagnostics", "unit", 140, 0.45, 18, False, False, 1, "winter"),
    ("Blood pressure monitor (arm)", "Diagnostics", "unit", 290, 0.40, 16, False, False, 6, "flat"),
    ("Pulse oximeter", "Diagnostics", "unit", 95, 0.55, 24, False, False, 8, "winter"),
    ("Sterile gauze 10x10 x100", "Wound Care", "pack of 100", 32, 0.40, 140, False, False, 7, "flat"),
    ("Adhesive bandage roll 5m", "Wound Care", "unit", 12, 0.65, 160, False, False, 7, "flat"),
    ("Hydrocolloid dressing x10", "Wound Care", "box of 10", 120, 0.38, 30, False, False, 2, "flat"),
    ("Silver foam dressing x5", "Wound Care", "box of 5", 260, 0.30, 12, False, True, 2, "flat"),
    ("Antiseptic povidone 125ml", "Wound Care", "bottle", 22, 0.55, 110, False, False, 0, "flat"),
    ("Burn gel 50g", "Wound Care", "tube", 38, 0.50, 26, False, False, 0, "summer"),
    ("Nitrile gloves M x100", "Surgical Consumables", "box of 100", 48, 0.30, 260, False, False, 11, "flat"),
    ("Latex gloves sterile x50", "Surgical Consumables", "box of 50", 95, 0.30, 90, False, False, 2, "flat"),
    ("Surgical masks type IIR x50", "Surgical Consumables", "box of 50", 35, 0.45, 210, False, False, 11, "winter"),
    ("FFP2 masks x20", "Surgical Consumables", "box of 20", 60, 0.45, 75, False, False, 11, "winter"),
    ("Syringes 5ml x100", "Surgical Consumables", "box of 100", 55, 0.35, 150, False, False, 1, "flat"),
    ("IV catheter 20G x50", "Surgical Consumables", "box of 50", 210, 0.28, 40, False, False, 2, "flat"),
    ("Suture kit absorbable 3-0 x12", "Surgical Consumables", "box of 12", 330, 0.30, 20, False, True, 2, "flat"),
    ("Surgical gowns sterile x10", "Surgical Consumables", "pack of 10", 180, 0.32, 25, False, False, 4, "flat"),
    ("Scalpel blades n°22 x100", "Surgical Consumables", "box of 100", 120, 0.35, 18, False, False, 2, "flat"),
    ("Hand sanitizer gel 500ml", "Hygiene", "bottle", 24, 0.55, 190, False, False, 11, "winter"),
    ("Surface disinfectant 1L", "Hygiene", "bottle", 45, 0.45, 80, False, False, 11, "flat"),
    ("Adult diapers M x30", "Hygiene", "pack of 30", 95, 0.30, 65, False, False, 7, "flat"),
    ("Underpads 60x90 x30", "Hygiene", "pack of 30", 70, 0.35, 45, False, False, 7, "flat"),
    ("Nebulizer kit adult", "Respiratory", "kit", 75, 0.50, 22, False, False, 8, "winter"),
    ("Compressor nebulizer", "Respiratory", "unit", 420, 0.35, 9, False, False, 8, "winter"),
    ("Oxygen nasal cannula x50", "Respiratory", "box of 50", 140, 0.38, 14, False, False, 8, "winter"),
    ("Saline ampoules 5ml x30", "Respiratory", "box of 30", 26, 0.60, 130, False, False, 0, "winter"),
    ("Spacer chamber for inhaler", "Respiratory", "unit", 85, 0.45, 15, False, False, 8, "winter"),
    ("Peak flow meter", "Respiratory", "unit", 110, 0.42, 6, False, False, 8, "winter"),
    ("Knee brace adjustable", "Orthopedics", "unit", 140, 0.45, 14, False, False, 9, "flat"),
    ("Lumbar support belt", "Orthopedics", "unit", 160, 0.45, 16, False, False, 9, "flat"),
    ("Wrist splint", "Orthopedics", "unit", 90, 0.50, 18, False, False, 9, "summer"),
    ("Aluminium crutches (pair)", "Orthopedics", "pair", 210, 0.38, 8, False, False, 9, "flat"),
    ("Folding wheelchair", "Orthopedics", "unit", 1650, 0.25, 2, False, False, 3, "flat"),
    ("Cervical collar soft", "Orthopedics", "unit", 70, 0.50, 7, False, False, 9, "flat"),
    ("Paracetamol 1g IV x10", "Hospital Pharmacy", "box of 10", 85, 0.25, 50, False, True, 5, "winter"),
    ("Ringer lactate 500ml x20", "Hospital Pharmacy", "case of 20", 180, 0.22, 35, False, True, 5, "summer"),
    ("NaCl 0.9% 500ml x20", "Hospital Pharmacy", "case of 20", 150, 0.22, 60, False, True, 5, "flat"),
    ("Heparin 5000 IU x10", "Hospital Pharmacy", "box of 10", 260, 0.20, 18, True, True, 3, "flat"),
    ("Enoxaparin 40mg x10", "Hospital Pharmacy", "box of 10", 380, 0.18, 22, True, True, 3, "flat"),
    ("Vaccine cooler box 10L", "Cold Chain", "unit", 650, 0.30, 3, False, False, 4, "summer"),
    ("Temperature data logger", "Cold Chain", "unit", 320, 0.35, 5, False, False, 4, "summer"),
    ("Ice packs reusable x10", "Cold Chain", "pack of 10", 60, 0.45, 14, False, False, 4, "summer"),
    ("Sunscreen SPF50+ 200ml", "Dermatology", "tube", 85, 0.45, 40, False, False, 5, "summer"),
    ("Emollient cream 400ml", "Dermatology", "tube", 95, 0.40, 28, False, False, 5, "winter"),
]

WAREHOUSES = [("CAS", "Casablanca Central Hub", "Casablanca"),
              ("TNG", "Northern Depot", "Tanger"),
              ("MRK", "Southern Depot", "Marrakech")]
CITY_WAREHOUSE = {"Casablanca": "CAS", "Rabat": "CAS", "Kénitra": "CAS", "Fès": "TNG",
                  "Meknès": "TNG", "Tanger": "TNG", "Tétouan": "TNG", "Oujda": "TNG",
                  "Marrakech": "MRK", "Agadir": "MRK"}

CLIENT_KINDS = [  # kind, share, size multiplier, orders per month, categories they favour
    ("Pharmacy", 0.58, 1.0, 3.2, None),
    ("Clinic", 0.22, 2.6, 2.6, None),
    ("Hospital", 0.08, 7.5, 3.5, None),
    ("Medical Lab", 0.07, 1.4, 1.8, {"Diagnostics", "Surgical Consumables", "Cold Chain", "Hygiene"}),
    ("Home Care Provider", 0.05, 1.8, 2.2, {"Respiratory", "Hygiene", "Wound Care", "Orthopedics", "Diabetes Care"}),
]
CONDITIONS = ["Type 2 diabetes", "Type 1 diabetes", "Hypertension", "Asthma", "COPD",
              "Chronic wound", "Post-operative care", "Osteoarthritis", "Heart failure",
              "Pregnancy follow-up", "None"]
CONDITION_CATS = {
    "Type 2 diabetes": {"Diabetes Care"}, "Type 1 diabetes": {"Diabetes Care"},
    "Hypertension": {"Diagnostics"}, "Asthma": {"Respiratory"}, "COPD": {"Respiratory"},
    "Chronic wound": {"Wound Care"}, "Post-operative care": {"Wound Care", "Hospital Pharmacy"},
    "Osteoarthritis": {"Orthopedics"}, "Heart failure": {"Hospital Pharmacy", "Diagnostics"},
    "Pregnancy follow-up": {"Diagnostics"}, "None": {"Diagnostics", "Wound Care", "Orthopedics"},
}
INSURANCE = [("CNSS", 0.38), ("CNOPS", 0.22), ("AMO Tadamon", 0.20), ("Private", 0.10), ("None", 0.10)]
ROLES = [  # role, department, count, salary range
    ("General Manager", "Management", 1, (38000, 45000)),
    ("Finance Officer", "Finance", 3, (11000, 16000)),
    ("HR Officer", "Human Resources", 2, (9000, 13000)),
    ("Sales Rep", "Sales", 14, (8000, 14000)),
    ("Key Account Manager", "Sales", 3, (16000, 22000)),
    ("Purchasing Officer", "Purchasing", 3, (10000, 15000)),
    ("Pharmacist (Quality)", "Quality & Regulatory", 3, (15000, 21000)),
    ("Warehouse Operator", "Logistics", 15, (4500, 6500)),
    ("Warehouse Supervisor", "Logistics", 3, (9000, 12000)),
    ("Delivery Driver", "Logistics", 10, (4200, 6000)),
    ("Customer Service Agent", "Customer Service", 4, (5500, 8000)),
    ("IT Administrator", "IT", 2, (12000, 18000)),
]


def _wchoice(pairs):
    items, weights = zip(*pairs)
    return rnd.choices(items, weights=weights, k=1)[0]


def _phone() -> str:
    return f"+212 6{rnd.randint(10, 99)} {rnd.randint(10, 99)} {rnd.randint(10, 99)} {rnd.randint(10, 99)}"


def _slug(s: str) -> str:
    return "".join(c for c in s.lower().replace(" ", ".") if c.isalnum() or c == ".")


def _season(kind: str, d: dt.date) -> float:
    # month-of-year shape; winter peaks in January, summer in July
    phase = math.cos(2 * math.pi * (d.month - 1) / 12)
    if kind == "winter":
        return 1 + 0.55 * phase
    if kind == "summer":
        return 1 - 0.45 * phase
    return 1.0


def generate(db: Session) -> dict:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    # ---- warehouses
    db.execute(insert(m.Warehouse), [{"code": c, "name": n, "city": city} for c, n, city in WAREHOUSES])
    wh_id = {w.code: w.id for w in db.scalars(select(m.Warehouse))}

    # ---- partners
    partner_rows = []
    for name, kind, country, city, lead, rating, _late in PARTNERS:
        first, last = rnd.choice(FIRST_M + FIRST_F), rnd.choice(LAST)
        partner_rows.append(dict(
            name=name, kind=kind, country=country, city=city, contact_name=f"{first} {last}",
            email=f"orders@{_slug(name.split()[0])}-example.com", phone=_phone(),
            payment_terms_days=rnd.choice([30, 45, 60, 90]), lead_time_days=lead, rating=rating,
            active=True))
    db.execute(insert(m.Partner), partner_rows)
    partner_ids = [p.id for p in db.scalars(select(m.Partner).order_by(m.Partner.id))]

    # ---- products
    cat_codes = {}
    product_rows = []
    for i, (name, cat, unit, cost, margin, demand, cold, rx, pidx, season) in enumerate(PRODUCTS):
        code = cat_codes.setdefault(cat, "".join(w[0] for w in cat.split()).upper()[:3])
        product_rows.append(dict(
            sku=f"{code}-{1000 + i}", name=name, category=cat, unit=unit, unit_cost=float(cost),
            unit_price=round(cost * (1 + margin), 2), reorder_point=int(demand * 2.5),
            cold_chain=cold, prescription_only=rx, active=True, partner_id=partner_ids[pidx]))
    db.execute(insert(m.Product), product_rows)
    products = list(db.scalars(select(m.Product).order_by(m.Product.id)))
    pinfo = {p.id: PRODUCTS[i] for i, p in enumerate(products)}

    # ---- employees
    emp_rows = []
    used_emails = set()
    for role, dept, count, (lo, hi) in ROLES:
        for _ in range(count):
            female = rnd.random() < 0.45
            first = rnd.choice(FIRST_F if female else FIRST_M)
            last = rnd.choice(LAST)
            email = f"{_slug(first)}.{_slug(last)}@vanthal-health.example"
            n = 2
            while email in used_emails:
                email = f"{_slug(first)}.{_slug(last)}{n}@vanthal-health.example"
                n += 1
            used_emails.add(email)
            wh = rnd.choice(WAREHOUSES)[0] if dept in ("Logistics", "Sales") else "CAS"
            emp_rows.append(dict(
                first_name=first, last_name=last, email=email, phone=_phone(), role=role,
                department=dept, warehouse_id=wh_id[wh],
                hire_date=START - dt.timedelta(days=rnd.randint(30, 3600)),
                monthly_salary=float(rnd.randrange(lo, hi, 100)), active=rnd.random() > 0.05))
    db.execute(insert(m.Employee), emp_rows)
    reps = list(db.scalars(select(m.Employee).where(m.Employee.role.in_(["Sales Rep", "Key Account Manager"]))))
    reps_by_wh: dict[int, list[m.Employee]] = {}
    for r in reps:
        reps_by_wh.setdefault(r.warehouse_id, []).append(r)

    # ---- clients
    client_rows, client_meta = [], []
    for i in range(140):
        kind, _, size, freq, favour = _wchoice([(k, k[1]) for k in CLIENT_KINDS])
        city = _wchoice([(c, w[0]) for c, w in CITIES.items()])
        word = rnd.choice(NAME_WORDS)
        name = {"Pharmacy": f"Pharmacie {word}", "Clinic": f"Clinique {word}",
                "Hospital": f"Hôpital {word}" if rnd.random() < .5 else f"Centre Hospitalier {word}",
                "Medical Lab": f"Laboratoire d'Analyses {word}",
                "Home Care Provider": f"{word} Soins à Domicile"}[kind] + f" {city}"
        wid = wh_id[CITY_WAREHOUSE[city]]
        rep = rnd.choice(reps_by_wh.get(wid) or reps)
        first, last = rnd.choice(FIRST_M + FIRST_F), rnd.choice(LAST)
        client_rows.append(dict(
            name=name, kind=kind, city=city, address=f"{rnd.randint(1, 240)} {rnd.choice(STREETS)}, {city}",
            contact_name=f"Dr. {first} {last}" if kind != "Home Care Provider" else f"{first} {last}",
            phone=_phone(), email=f"contact@{_slug(word)}-{i}.example", sales_rep_id=rep.id,
            active=True))
        churn_at = None
        if rnd.random() < 0.07:
            churn_at = START + dt.timedelta(days=rnd.randint(200, 650))
        client_meta.append((size * rnd.lognormvariate(0, 0.45), freq, favour, CITIES[city][1], churn_at,
                            rnd.randint(0, 300) if rnd.random() < 0.25 else 0))
    db.execute(insert(m.Client), client_rows)
    clients = list(db.scalars(select(m.Client).order_by(m.Client.id)))
    for c, meta in zip(clients, client_meta):
        if meta[4]:
            c.active = False

    # ---- patients (belong to client clinics/pharmacies/hospitals/home care)
    patient_rows = []
    patient_clients = [c for c in clients if c.kind != "Medical Lab"]
    for i in range(1800):
        cl = rnd.choice(patient_clients)
        sex = "F" if rnd.random() < 0.52 else "M"
        cond = _wchoice([(c, w) for c, w in zip(CONDITIONS, [18, 4, 14, 8, 6, 7, 8, 9, 5, 6, 15])])
        age = rnd.randint(18, 90) if cond != "Pregnancy follow-up" else rnd.randint(19, 42)
        if cond == "Pregnancy follow-up":
            sex = "F"
        patient_rows.append(dict(
            file_number=f"PT-{100000 + i}",
            first_name=rnd.choice(FIRST_F if sex == "F" else FIRST_M), last_name=rnd.choice(LAST),
            sex=sex, birth_date=TODAY - dt.timedelta(days=age * 365 + rnd.randint(0, 364)),
            city=cl.city, phone=_phone(), insurance=_wchoice(INSURANCE), condition=cond,
            client_id=cl.id))
    db.execute(insert(m.Patient), patient_rows)
    patients_by_client: dict[int, list[tuple[int, str]]] = {}
    for pid, cid, cond in db.execute(select(m.Patient.id, m.Patient.client_id, m.Patient.condition)):
        patients_by_client.setdefault(cid, []).append((pid, cond))

    # ---- lots: one lot per product per warehouse per quarter
    def lot_for(product_id: int, wid: int, d: dt.date) -> str:
        q = (d.month - 1) // 3 + 1
        return f"L{d.year % 100:02d}Q{q}-{product_id:03d}{wid}"

    # ---- sales orders
    product_weight = {p.id: pinfo[p.id][5] for p in products}
    so_rows, sol_rows, disp_rows = [], [], []
    sold_qty: dict[tuple[int, int, str], int] = {}   # (product, warehouse, lot) -> qty sold
    so_num = 0
    d = START
    while d <= END:
        years = (d - START).days / 365
        for ci, (c, (size, freq, favour, growth, churn_at, _)) in enumerate(zip(clients, client_meta)):
            if churn_at and d >= churn_at:
                continue
            p_order = freq / 30 * (1 + growth) ** years
            if d.weekday() == 6:
                continue
            if rnd.random() > p_order * 7 / 6:
                continue
            so_num += 1
            status = "Delivered" if (END - d).days > 5 else rnd.choice(["Pending", "Shipped", "Delivered"])
            if rnd.random() < 0.025:
                status = "Cancelled"
            so_rows.append(dict(number=f"SO-{d.year}-{so_num:06d}", client_id=c.id,
                                sales_rep_id=c.sales_rep_id, warehouse_id=wh_id[CITY_WAREHOUSE[c.city]],
                                status=status, order_date=d))
            order_idx = len(so_rows)
            pool = [p for p in products if favour is None or p.category in favour]
            weights = []
            for p in pool:
                w = product_weight[p.id] * _season(pinfo[p.id][9], d)
                if p.category == "Diabetes Care":
                    w *= 1.18 ** years
                if p.category == "Hospital Pharmacy" and c.kind not in ("Hospital", "Clinic"):
                    w *= 0.05
                weights.append(w)
            n_lines = min(len(pool), max(1, int(rnd.gauss(3.5, 1.6))))
            chosen = set()
            for _ in range(n_lines):
                chosen.add(rnd.choices(pool, weights=weights, k=1)[0].id)
            wid = wh_id[CITY_WAREHOUSE[c.city]]
            for pid in chosen:
                p = products[pid - 1]
                base = pinfo[pid][5] / 25
                qty = max(1, int(round(base * size * rnd.lognormvariate(0, 0.5))))
                lot = lot_for(pid, wid, d - dt.timedelta(days=20))
                price = p.unit_price * (1.035 if d >= PRICE_UPDATE else 1.0)
                discount = {"Hospital": 0.07, "Clinic": 0.03}.get(c.kind, 0.0)
                sol_rows.append(dict(order_idx=order_idx, product_id=pid, lot_number=lot, quantity=qty,
                                     unit_price=round(price * (1 - discount), 2), unit_cost=p.unit_cost))
                if status != "Cancelled":
                    sold_qty[(pid, wid, lot)] = sold_qty.get((pid, wid, lot), 0) + qty
                # traceability: some units reach the client's patients
                pats = patients_by_client.get(c.id)
                if pats and status == "Delivered" and rnd.random() < 0.35:
                    matching = [pt for pt in pats if p.category in CONDITION_CATS[pt[1]]]
                    for _ in range(min(qty, rnd.randint(1, 3)) if matching else 0):
                        pt = rnd.choice(matching)
                        disp_rows.append(dict(
                            patient_id=pt[0], product_id=pid, lot_number=lot, quantity=1,
                            date=min(END, d + dt.timedelta(days=rnd.randint(1, 25))),
                            prescriber=f"Dr. {rnd.choice(FIRST_M + FIRST_F)} {rnd.choice(LAST)}"))
        d += dt.timedelta(days=1)

    db.execute(insert(m.SalesOrder), so_rows)
    so_ids = [r[0] for r in db.execute(select(m.SalesOrder.id).order_by(m.SalesOrder.id))]
    for r in sol_rows:
        r["order_id"] = so_ids[r.pop("order_idx") - 1]
    for i in range(0, len(sol_rows), 5000):
        db.execute(insert(m.SalesOrderLine), sol_rows[i:i + 5000])
    for i in range(0, len(disp_rows), 5000):
        db.execute(insert(m.Dispensation), disp_rows[i:i + 5000])

    # ---- stock lots: what was received per lot = sold + a buffer; current-quarter lots hold stock
    lot_rows = []
    cur_q_start = dt.date(TODAY.year, ((TODAY.month - 1) // 3) * 3 + 1, 1)
    recent = {}
    for (pid, wid, lot), qty in sold_qty.items():
        recent.setdefault((pid, wid), []).append(lot)
    low_stock_products = set(rnd.sample([p.id for p in products], 6))
    for p in products:
        cold = p.cold_chain
        shelf = 540 if cold else rnd.choice([730, 1095, 1460])
        for code, wid in wh_id.items():
            share = {"CAS": 0.5, "TNG": 0.28, "MRK": 0.22}[code]
            lots = sorted(set(recent.get((p.id, wid), [])))
            for lot in lots:
                yy, q = int(lot[1:3]), int(lot[4])
                received = dt.date(2000 + yy, (q - 1) * 3 + 1, 1)
                lot_rows.append(dict(lot_number=lot, product_id=p.id, warehouse_id=wid, quantity=0,
                                     received_date=received,
                                     expiry_date=received + dt.timedelta(days=shelf)))
            # the lot currently on the shelf
            on_hand = int(pinfo[p.id][5] * share * rnd.uniform(2.2, 5.0))
            if p.id in low_stock_products:
                on_hand = int(p.reorder_point * share * rnd.uniform(0.15, 0.55))
            lot = lot_for(p.id, wid, TODAY + dt.timedelta(days=5))
            expiry = TODAY + dt.timedelta(days=shelf - rnd.randint(30, 120))
            if code == "MRK" and cold:
                expiry = TODAY + dt.timedelta(days=rnd.randint(12, 55))
            existing = next((r for r in lot_rows if r["lot_number"] == lot and r["warehouse_id"] == wid), None)
            if existing:
                existing["quantity"] = on_hand
                existing["expiry_date"] = expiry
            else:
                lot_rows.append(dict(lot_number=lot, product_id=p.id, warehouse_id=wid, quantity=on_hand,
                                     received_date=cur_q_start, expiry_date=expiry))
            # an older lot still partly on hand for some products
            if rnd.random() < 0.3:
                old_lot = f"L{(TODAY.year - 1) % 100:02d}Q4-{p.id:03d}{wid}"
                old = next((r for r in lot_rows if r["lot_number"] == old_lot and r["warehouse_id"] == wid), None)
                if old:
                    old["quantity"] = int(on_hand * rnd.uniform(0.1, 0.4))
                    old["expiry_date"] = TODAY + dt.timedelta(days=rnd.randint(20, 200))
    for i in range(0, len(lot_rows), 5000):
        db.execute(insert(m.StockLot), lot_rows[i:i + 5000])

    # ---- purchase orders: monthly replenishment per partner per warehouse
    po_rows, pol_rows = [], []
    po_num = 0
    month = START
    while month <= TODAY:   # includes the current month, whose orders are still in transit
        for pidx, (name, _, _, _, lead, _, late_p) in enumerate(PARTNERS):
            partner_products = [p for p in products if p.partner_id == partner_ids[pidx]]
            if not partner_products:
                continue
            for code, wid in wh_id.items():
                share = {"CAS": 0.5, "TNG": 0.28, "MRK": 0.22}[code]
                po_num += 1
                order_date = min(END, month + dt.timedelta(days=rnd.randint(0, 6)))
                expected = order_date + dt.timedelta(days=lead)
                late = rnd.random() < late_p
                received = expected + dt.timedelta(days=rnd.randint(2, 20) if late else rnd.randint(-3, 0))
                status = "Received"
                if received > END:
                    status, received = "Ordered", None
                if rnd.random() < 0.02:
                    status, received = "Cancelled", None
                po_rows.append(dict(number=f"PO-{order_date.year}-{po_num:05d}", partner_id=partner_ids[pidx],
                                    warehouse_id=wid, status=status, order_date=order_date,
                                    expected_date=expected, received_date=received))
                idx = len(po_rows)
                for p in partner_products:
                    qty = int(pinfo[p.id][5] * 4.3 * share * _season(pinfo[p.id][9], month)
                              * rnd.uniform(0.8, 1.25) * (1.18 ** ((month - START).days / 365)
                                                          if p.category == "Diabetes Care" else 1))
                    if qty > 0:
                        pol_rows.append(dict(order_idx=idx, product_id=p.id, quantity=qty,
                                             unit_cost=round(p.unit_cost * rnd.uniform(0.97, 1.03), 2)))
        month = (month.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    db.execute(insert(m.PurchaseOrder), po_rows)
    po_ids = [r[0] for r in db.execute(select(m.PurchaseOrder.id).order_by(m.PurchaseOrder.id))]
    for r in pol_rows:
        r["order_id"] = po_ids[r.pop("order_idx") - 1]
    for i in range(0, len(pol_rows), 5000):
        db.execute(insert(m.PurchaseOrderLine), pol_rows[i:i + 5000])

    db.commit()
    return {"products": len(products), "partners": len(partner_ids), "clients": len(clients),
            "patients": len(patient_rows), "employees": len(emp_rows), "sales_orders": len(so_rows),
            "sales_lines": len(sol_rows), "dispensations": len(disp_rows), "lots": len(lot_rows),
            "purchase_orders": len(po_rows)}


def ensure_admin(db: Session, username: str, password: str) -> None:
    user = db.scalar(select(m.User).where(m.User.username == username))
    if user is None:
        db.add(m.User(username=username, full_name="Administrator", role="admin",
                      password_hash=hash_password(password)))
    else:
        user.password_hash = hash_password(password)
    db.commit()


def is_empty() -> bool:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        return (db.scalar(select(func.count()).select_from(m.Product)) or 0) == 0


if __name__ == "__main__":
    import time
    t = time.time()
    with SessionLocal() as s:
        print(generate(s))
    print(f"done in {time.time() - t:.1f}s")
