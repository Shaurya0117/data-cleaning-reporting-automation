"""Unit and integration tests for Data Cleaning & Reporting Automation."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.cleaner import load_cleaning_rules, run_automated_cleaning
from src.data_generator import generate_messy_datasets
from src.reporting import export_automated_reports
from src.visualizations import generate_automation_charts


class TestDataCleaningAutomation(unittest.TestCase):
    def test_automated_cleaning_and_reporting(self) -> None:
        rules_path = Path(__file__).resolve().parent.parent / "config" / "cleaning_rules.yaml"
        rules = load_cleaning_rules(rules_path)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_dir = root / "raw"
            proc_dir = root / "processed"
            fig_dir = root / "figures"
            rep_dir = root / "reports"

            csv_p, xlsx_p, json_p = generate_messy_datasets(raw_dir, n_records=900, seed=31)
            csv_df = pd.read_csv(csv_p, dtype=str, keep_default_na=False)
            json_df = pd.DataFrame(json.loads(json_p.read_text(encoding="utf-8")))
            raw_df = pd.concat([csv_df, json_df], ignore_index=True)
            ref_df = pd.read_excel(xlsx_p, sheet_name="product_reference")

            res = run_automated_cleaning(raw_df, rules=rules, reference_df=ref_df)
            sc = res.scorecard

            self.assertGreater(sc["after"]["overall_health"], sc["before"]["overall_health"])
            self.assertGreater(sc["duplicates_removed"], 0)
            self.assertGreater(sc["quarantined_rows"], 0)
            self.assertEqual(int(res.cleaned_df["quantity"].isna().sum()), 0)
            self.assertEqual(int(res.cleaned_df["unit_price"].isna().sum()), 0)
            self.assertEqual(int(res.cleaned_df["order_date"].isna().sum()), 0)
            self.assertTrue((res.cleaned_df["quantity"] > 0).all())
            self.assertTrue((res.cleaned_df["unit_price"] > 0).all())

            charts = generate_automation_charts(res, fig_dir)
            self.assertEqual(len(charts), 4)
            for c in charts:
                self.assertTrue(c.exists())

            reports = export_automated_reports(res, charts, proc_dir, rep_dir)
            for key, path in reports.items():
                self.assertTrue(path.exists(), msg=f"Missing output: {key}")


if __name__ == "__main__":
    unittest.main()
