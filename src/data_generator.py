"""Generate realistic messy CSV, Excel, and JSON datasets with deliberate data quality defects."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Tuple

import numpy as np
import pandas as pd


CATALOG = [
    ("SKU-01", "ProBook Laptop 14", "Electronics", 980.0),
    ("SKU-02", "NoiseCancel Headphones", "Electronics", 210.0),
    ("SKU-03", "ErgoDesk Bamboo", "Home & Living", 460.0),
    ("SKU-04", "Nordic Lounge Chair", "Home & Living", 320.0),
    ("SKU-05", "Urban Trench Jacket", "Fashion & Apparel", 145.0),
    ("SKU-06", "Merino Knit Sweater", "Fashion & Apparel", 88.0),
    ("SKU-07", "Smart Pen & Dock Set", "Office Supplies", 74.0),
    ("SKU-08", "Botanical Serum Kit", "Beauty & Wellness", 65.0),
]

TYPO_CATS = {
    "Electronics": ["Electronics", "ELECTRONICS", " electornics ", "Elec.", "electronic"],
    "Home & Living": ["Home & Living", "home and living", "HOME&LIVING", "  Home "],
    "Fashion & Apparel": ["Fashion & Apparel", "fashon", "FASHION", " Apparel "],
    "Office Supplies": ["Office Supplies", "office", "Offc Supplies", "OFFICE SUPPLIES"],
    "Beauty & Wellness": ["Beauty & Wellness", "beauty", "BEAUTY & WELLNESS"],
}

TYPO_REGIONS = {
    "North": ["North", "north ", "N", "North-Zone"],
    "South": ["South", "SOUTH", "S", "south-zone"],
    "East": ["East", "east", "E", "East-Zone"],
    "West": ["West", "west ", "W", "West-Zone"],
    "Central": ["Central", "central", "C"],
}

TYPO_PAYMENTS = {
    "Credit Card": ["Credit Card", "creditcard", "CC", "credit card "],
    "UPI / Instant": ["UPI / Instant", "upi", "Instant"],
    "Wire Transfer": ["Wire Transfer", "wire", "Bank Transfer"],
    "Debit Card": ["Debit Card", "debit", "DEBIT CARD"],
}


def generate_messy_datasets(raw_dir: str | Path, n_records: int = 5500, seed: int = 42) -> Tuple[Path, Path, Path]:
    """Generate messy CSV orders, Excel SKU reference, and JSON supplemental orders."""
    raw_path = Path(raw_dir)
    raw_path.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    # Excel reference catalog (with mild casing inconsistency)
    cat_df = pd.DataFrame(CATALOG, columns=["sku_id", "product_name", "canonical_category", "list_price"])
    excel_path = raw_path / "messy_product_reference.xlsx"
    cat_df.to_excel(excel_path, sheet_name="product_reference", index=False)

    dates = pd.date_range("2025-06-01", "2026-11-30", freq="D")
    rows = []

    for i in range(n_records):
        sku, prod_name, canon_cat, list_price = CATALOG[int(rng.integers(0, len(CATALOG)))]
        canon_reg = ["North", "South", "East", "West", "Central"][int(rng.integers(0, 5))]
        canon_pay = ["Credit Card", "UPI / Instant", "Wire Transfer", "Debit Card"][int(rng.integers(0, 4))]
        dt = pd.Timestamp(rng.choice(dates))

        # Mix date string formats (~25% non-ISO)
        fmt_roll = rng.random()
        if fmt_roll < 0.72:
            date_str = dt.strftime("%Y-%m-%d")
        elif fmt_roll < 0.82:
            date_str = dt.strftime("%d/%m/%Y")
        elif fmt_roll < 0.90:
            date_str = dt.strftime("%b %d, %Y")
        elif fmt_roll < 0.97:
            date_str = dt.strftime("%Y.%m.%d")
        else:
            date_str = dt.strftime("%d-%b-%Y")

        qty = int(rng.integers(1, 7))
        disc = float(rng.choice([0.0, 0.05, 0.10, 0.15]))
        unit_price = round(list_price * float(rng.uniform(0.96, 1.04)), 2)

        # Inject category/region/payment inconsistencies (~22%)
        cat_val = str(rng.choice(TYPO_CATS[canon_cat])) if rng.random() < 0.24 else canon_cat
        reg_val = str(rng.choice(TYPO_REGIONS[canon_reg])) if rng.random() < 0.24 else canon_reg
        pay_val = str(rng.choice(TYPO_PAYMENTS[canon_pay])) if rng.random() < 0.22 else canon_pay

        # Currency string formatting (~16%)
        if rng.random() < 0.10:
            price_val: object = f"${unit_price:,.2f}"
        elif rng.random() < 0.06:
            price_val = f"USD {unit_price:.2f}"
        else:
            price_val = unit_price

        total_amount = round(unit_price * qty * (1.0 - disc), 2)
        email = f"customer{1000 + (i % 950)}@enterprise.com"
        oid = f"ORD-{100001 + i}"

        # Inject missing values & defects
        defect_roll = rng.random()
        if defect_roll < 0.03:
            qty_val: object = rng.choice(["", "N/A", "null"])
        elif defect_roll < 0.038:
            qty_val = -2  # invalid negative recoverable/quarantine
        else:
            qty_val = qty

        if rng.random() < 0.032:
            price_val = rng.choice(["", "--", "N/A"])
        if rng.random() < 0.025:
            reg_val = rng.choice(["", "?", "N/A"])
        if rng.random() < 0.035:
            disc_val: object = rng.choice(["", "N/A"])
        else:
            disc_val = disc
        if rng.random() < 0.022:
            email = rng.choice(["bad_email_at_domain", "user@@mail.com", ""])

        # ~1.4% unrecoverable corrupt dates or missing order_id -> should get quarantined
        if rng.random() < 0.009:
            date_str = str(rng.choice(["2026-02-30", "INVALID_DATE", "2029-05-01", ""]))
        if rng.random() < 0.005:
            oid = ""

        rows.append(
            {
                "order_id": oid,
                "order_date": date_str,
                "sku_id": sku,
                "product_name": f" {prod_name} " if rng.random() < 0.12 else prod_name,
                "category": cat_val,
                "region": reg_val,
                "payment_method": pay_val,
                "customer_email": email,
                "quantity": qty_val,
                "unit_price": price_val,
                "discount_pct": disc_val,
                "reported_total": f"${total_amount:,.2f}" if rng.random() < 0.12 else total_amount,
            }
        )

    main_df = pd.DataFrame(rows)

    # Inject exact duplicates (~2.5%) & dirty near-duplicates with whitespace/lowercase order_ids (~1.2%)
    exact_dups = main_df.sample(n=int(n_records * 0.025), random_state=seed)
    near_dups = main_df[main_df["order_id"] != ""].sample(n=int(n_records * 0.012), random_state=seed + 1).copy()
    near_dups["order_id"] = " " + near_dups["order_id"].str.lower() + " "

    # Split 92% to messy CSV, 8% to messy JSON feed
    combined = pd.concat([main_df, exact_dups, near_dups], ignore_index=True).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    split_n = int(len(combined) * 0.92)
    csv_part = combined.iloc[:split_n]
    json_part = combined.iloc[split_n:]

    csv_path = raw_path / "messy_sales_orders.csv"
    csv_part.to_csv(csv_path, index=False)

    json_path = raw_path / "messy_regional_feed.json"
    json_records = json_part.where(pd.notna(json_part), None).to_dict(orient="records")
    json_path.write_text(json.dumps(json_records, indent=2), encoding="utf-8")

    return csv_path, excel_path, json_path
