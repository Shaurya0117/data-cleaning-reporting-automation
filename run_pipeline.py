"""End-to-end automated batch CLI for Data Cleaning & Reporting."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

import pandas as pd

from src.cleaner import load_cleaning_rules, run_automated_cleaning
from src.data_generator import generate_messy_datasets
from src.reporting import export_automated_reports
from src.visualizations import generate_automation_charts


BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
FIGURES_DIR = BASE_DIR / "outputs" / "figures"
REPORTS_DIR = BASE_DIR / "outputs" / "reports"
DEFAULT_RULES = BASE_DIR / "config" / "cleaning_rules.yaml"


def run_pipeline(input_file: Optional[str] = None, rules_file: str | Path = DEFAULT_RULES, regenerate: bool = False) -> None:
    rules = load_cleaning_rules(rules_file)
    reference_df = None

    if input_file:
        in_path = Path(input_file)
        print(f"[1/4] Ingesting custom input file: {in_path}")
        if in_path.suffix.lower() in {".xlsx", ".xls"}:
            raw_df = pd.read_excel(in_path)
        elif in_path.suffix.lower() == ".json":
            raw_df = pd.DataFrame(json.loads(in_path.read_text(encoding="utf-8")))
        else:
            raw_df = pd.read_csv(in_path, dtype=str, keep_default_na=False)
    else:
        if regenerate or not (RAW_DIR / "messy_sales_orders.csv").exists():
            print("[1/4] Generating messy multi-format feeds (CSV, Excel, JSON)...")
            generate_messy_datasets(RAW_DIR)
        else:
            print("[1/4] Loading raw messy feeds from data/raw/...")
        csv_df = pd.read_csv(RAW_DIR / "messy_sales_orders.csv", dtype=str, keep_default_na=False)
        json_records = json.loads((RAW_DIR / "messy_regional_feed.json").read_text(encoding="utf-8"))
        json_df = pd.DataFrame(json_records)
        raw_df = pd.concat([csv_df, json_df], ignore_index=True)
        reference_df = pd.read_excel(RAW_DIR / "messy_product_reference.xlsx", sheet_name="product_reference")

    print("[2/4] Running automated rule-based cleaning, deduplication & validation...")
    result = run_automated_cleaning(raw_df, rules=rules, reference_df=reference_df)

    print("[3/4] Generating automated visual quality & executive charts...")
    charts = generate_automation_charts(result, FIGURES_DIR)

    print("[4/4] Exporting Cleaned CSV, Audit JSON, Styled Excel & HTML Reports...")
    reports = export_automated_reports(result, charts, PROCESSED_DIR, REPORTS_DIR)

    sc = result.scorecard
    print("\nAutomation pipeline complete!")
    print(f"  Data Health : {sc['before']['overall_health']:.2f}% -> {sc['after']['overall_health']:.2f}% (+{sc['health_gain_pts']:.2f} pts)")
    print(f"  Records     : {sc['raw_rows']:,} raw -> {sc['clean_rows']:,} clean ({sc['quarantined_rows']:,} quarantined, {sc['duplicates_removed']:,} duplicates)")
    print(f"  Reports     : {reports['excel'].name}, {reports['html'].name}, {reports['audit_json'].name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Automated Data Cleaning & Reporting CLI")
    parser.add_argument("--input", default=None, help="Optional path to custom CSV/Excel/JSON file to clean")
    parser.add_argument("--rules", default=str(DEFAULT_RULES), help="Path to YAML cleaning rules")
    parser.add_argument("--regenerate", action="store_true", help="Regenerate synthetic messy datasets")
    args = parser.parse_args()
    run_pipeline(input_file=args.input, rules_file=args.rules, regenerate=args.regenerate)


if __name__ == "__main__":
    main()
