"""Config-driven automated data cleaning, quality scoring, deduplication, and quarantine engine."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import yaml


EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


@dataclass
class CleaningResult:
    raw_df: pd.DataFrame
    cleaned_df: pd.DataFrame
    quarantine_df: pd.DataFrame
    audit_log_df: pd.DataFrame
    column_profile_df: pd.DataFrame
    scorecard: Dict[str, Any]


def load_cleaning_rules(rules_path: str | Path) -> Dict[str, Any]:
    with open(rules_path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _normalize_null_tokens(df: pd.DataFrame, null_tokens: List[str]) -> Tuple[pd.DataFrame, int]:
    """Replace string placeholders like 'N/A', 'null', '--', '?' with np.nan."""
    out = df.copy()
    tokens_lower = {str(t).strip().lower() for t in null_tokens}
    replaced_count = 0

    for col in out.columns:
        if out[col].dtype == object or str(out[col].dtype) == "str":
            s = out[col].astype(str)
            mask = out[col].notna() & s.str.strip().str.lower().isin(tokens_lower)
            replaced_count += int(mask.sum())
            out.loc[mask, col] = np.nan
    return out, replaced_count


def _parse_currency_number(series: pd.Series) -> pd.Series:
    cleaned = (
        series.astype(str)
        .str.replace(r"[^0-9.\-]", "", regex=True)
        .replace({"": np.nan, "-": np.nan, ".": np.nan})
    )
    return pd.to_numeric(cleaned, errors="coerce")


def _parse_mixed_dates(series: pd.Series, formats: List[str]) -> pd.Series:
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    remaining = series.notna()
    for fmt in formats:
        if not remaining.any():
            break
        attempt = pd.to_datetime(series[remaining].astype(str).str.strip(), format=fmt, errors="coerce")
        hit = attempt.notna()
        parsed.loc[attempt.index[hit]] = attempt[hit]
        remaining = parsed.isna() & series.notna()
    if remaining.any():
        fallback = pd.to_datetime(series[remaining], format="mixed", errors="coerce")
        parsed.loc[fallback.index] = fallback
    return parsed


def _compute_quality_scorecard(
    df: pd.DataFrame,
    rules: Dict[str, Any],
    is_raw: bool = True,
) -> Dict[str, float]:
    """Evaluate 4-pillar Data Quality Scorecard (Completeness, Uniqueness, Validity, Consistency)."""
    if df.empty:
        return {"completeness": 0.0, "uniqueness": 0.0, "validity": 0.0, "consistency": 0.0, "overall_health": 0.0}

    # 1. Completeness
    completeness = float((1.0 - df.isna().mean().mean()) * 100.0)

    # 2. Uniqueness (normalized order_id or full row)
    if "order_id" in df.columns:
        norm_ids = df["order_id"].dropna().astype(str).str.strip().str.upper()
        dup_rate = float(norm_ids.duplicated().sum() / max(1, len(df)))
    else:
        dup_rate = float(df.duplicated().mean())
    uniqueness = max(0.0, (1.0 - dup_rate) * 100.0)

    # 3. Validity (parseable dates inside window + valid positive quantity/price)
    validity_checks: List[pd.Series] = []
    min_dt = pd.Timestamp(rules["pipeline"]["min_valid_date"])
    max_dt = pd.Timestamp(rules["pipeline"]["max_valid_date"])
    if "order_date" in df.columns:
        dt_series = df["order_date"] if not is_raw else _parse_mixed_dates(df["order_date"], rules["pipeline"]["date_formats"])
        validity_checks.append(dt_series.notna() & (dt_series >= min_dt) & (dt_series <= max_dt))
    if "quantity" in df.columns:
        qty_num = df["quantity"] if not is_raw else _parse_currency_number(df["quantity"])
        validity_checks.append(qty_num.notna() & (qty_num > 0))
    if "unit_price" in df.columns:
        pr_num = df["unit_price"] if not is_raw else _parse_currency_number(df["unit_price"])
        validity_checks.append(pr_num.notna() & (pr_num > 0))
    if "customer_email" in df.columns:
        em = df["customer_email"].fillna("").astype(str).str.strip()
        validity_checks.append(em.str.match(EMAIL_REGEX))

    validity = float(np.mean([c.mean() for c in validity_checks]) * 100.0) if validity_checks else 100.0

    # 4. Consistency (values matching canonical category / region / payment vocabularies)
    canon_maps = rules.get("canonical_mappings", {})
    cons_checks: List[pd.Series] = []
    for col, mapping in canon_maps.items():
        if col in df.columns:
            canonical_targets = set(mapping.values())
            cons_checks.append(df[col].isin(canonical_targets))
    consistency = float(np.mean([c.mean() for c in cons_checks]) * 100.0) if cons_checks else 100.0

    overall = 0.25 * completeness + 0.25 * uniqueness + 0.30 * validity + 0.20 * consistency
    return {
        "completeness": round(completeness, 2),
        "uniqueness": round(uniqueness, 2),
        "validity": round(validity, 2),
        "consistency": round(consistency, 2),
        "overall_health": round(overall, 2),
    }


def run_automated_cleaning(
    raw_df: pd.DataFrame,
    rules: Dict[str, Any],
    reference_df: Optional[pd.DataFrame] = None,
    enable_dedup: bool = True,
    enable_typo_fix: bool = True,
    numeric_impute_strategy: Optional[str] = None,
    outlier_iqr_mult: Optional[float] = None,
) -> CleaningResult:
    """Execute end-to-end automated cleaning, deduplication, imputation, quarantine & profiling."""
    raw_copy = raw_df.copy()
    audit_steps: List[Dict[str, Any]] = []
    null_tokens = rules["pipeline"]["null_tokens"]

    # Normalize null tokens on a snapshot for fair raw completeness calculation
    raw_eval_df, null_tokens_found = _normalize_null_tokens(raw_copy, null_tokens)
    before_scores = _compute_quality_scorecard(raw_eval_df, rules, is_raw=True)
    audit_steps.append(
        {
            "step_order": 1,
            "stage": "Null Token Normalization",
            "records_affected": null_tokens_found,
            "rule_applied": f"Converted tokens {null_tokens[:5]}... to standard NaN",
        }
    )

    work = raw_eval_df.copy()

    # Step 2: Standardize whitespace across text fields
    ws_trimmed = 0
    for col in work.columns:
        if work[col].dtype == object or str(work[col].dtype) == "str":
            non_null = work[col].notna()
            before_vals = work.loc[non_null, col].astype(str)
            after_vals = before_vals.str.strip().str.replace(r"\s+", " ", regex=True)
            ws_trimmed += int((before_vals != after_vals).sum())
            work.loc[non_null, col] = after_vals
    audit_steps.append(
        {
            "step_order": 2,
            "stage": "Whitespace & Casing Trim",
            "records_affected": ws_trimmed,
            "rule_applied": "Stripped leading/trailing spaces and collapsed repeated whitespace",
        }
    )

    # Step 3: Canonicalize categorical typos & aliases
    typo_fixed = 0
    if enable_typo_fix:
        for col, mapping in rules.get("canonical_mappings", {}).items():
            if col in work.columns:
                non_null = work[col].notna()
                lower_lookup = {k.lower(): v for k, v in mapping.items()}
                before_s = work.loc[non_null, col].astype(str)
                mapped_s = before_s.str.lower().map(lower_lookup)
                new_vals = mapped_s.fillna(before_s.str.title())
                typo_fixed += int((before_s != new_vals).sum())
                work.loc[non_null, col] = new_vals
    audit_steps.append(
        {
            "step_order": 3,
            "stage": "Categorical Canonicalization",
            "records_affected": typo_fixed,
            "rule_applied": "Mapped typos, abbreviations, and casing variants to canonical labels",
        }
    )

    # Step 4: Parse currency strings & numeric columns
    num_parsed = 0
    for col in ["quantity", "unit_price", "discount_pct", "reported_total"]:
        if col in work.columns:
            orig_non_num = int(pd.to_numeric(work[col], errors="coerce").isna().sum() - work[col].isna().sum())
            work[col] = _parse_currency_number(work[col])
            num_parsed += max(0, orig_non_num)
    audit_steps.append(
        {
            "step_order": 4,
            "stage": "Currency & Numeric Parsing",
            "records_affected": num_parsed,
            "rule_applied": "Stripped currency symbols/commas ($, USD) and cast to float64",
        }
    )

    # Step 5: Parse mixed date formats
    date_parsed_count = 0
    if "order_date" in work.columns:
        raw_dt = work["order_date"].copy()
        work["order_date"] = _parse_mixed_dates(work["order_date"], rules["pipeline"]["date_formats"])
        date_parsed_count = int(work["order_date"].notna().sum())
        audit_steps.append(
            {
                "step_order": 5,
                "stage": "Multi-Format Date Standardization",
                "records_affected": date_parsed_count,
                "rule_applied": "Standardized ISO, DD/MM/YYYY, Mon DD YYYY, and YYYY.MM.DD formats",
            }
        )
        _ = raw_dt

    # Step 6: Deduplicate exact & fuzzy order_id duplicates
    dups_removed = 0
    if enable_dedup:
        if "order_id" in work.columns:
            work["_norm_oid"] = work["order_id"].fillna("").astype(str).str.upper().str.strip()
            has_id = work["_norm_oid"] != ""
            dup_mask = has_id & work.duplicated(subset=["_norm_oid"], keep="first")
            dups_removed = int(dup_mask.sum())
            work = work[~dup_mask].copy()
            work["order_id"] = work["order_id"].where(~has_id[~dup_mask], work["_norm_oid"])
            work = work.drop(columns=["_norm_oid"])
        else:
            dups_removed = int(work.duplicated().sum())
            work = work.drop_duplicates(keep="first").copy()
    audit_steps.append(
        {
            "step_order": 6,
            "stage": "Deduplication",
            "records_affected": dups_removed,
            "rule_applied": "Removed exact & normalized-ID duplicate records (keep='first')",
        }
    )

    # Step 7: Quarantine unrecoverable corrupt rows (missing ID, invalid/out-of-range dates)
    quarantine_parts: List[pd.DataFrame] = []
    min_dt = pd.Timestamp(rules["pipeline"]["min_valid_date"])
    max_dt = pd.Timestamp(rules["pipeline"]["max_valid_date"])

    if "order_id" in work.columns:
        missing_id_mask = work["order_id"].isna() | (work["order_id"].astype(str).str.strip() == "")
        if missing_id_mask.any():
            q_part = work[missing_id_mask].copy()
            q_part["quarantine_reason"] = "MISSING_ORDER_ID"
            quarantine_parts.append(q_part)
            work = work[~missing_id_mask].copy()

    if "order_date" in work.columns:
        bad_dt_mask = work["order_date"].isna() | (work["order_date"] < min_dt) | (work["order_date"] > max_dt)
        if bad_dt_mask.any():
            q_part = work[bad_dt_mask].copy()
            q_part["quarantine_reason"] = "INVALID_OR_OUT_OF_RANGE_DATE"
            quarantine_parts.append(q_part)
            work = work[~bad_dt_mask].copy()

    quarantine_df = pd.concat(quarantine_parts, ignore_index=True) if quarantine_parts else pd.DataFrame(columns=list(work.columns) + ["quarantine_reason"])
    audit_steps.append(
        {
            "step_order": 7,
            "stage": "Validation Gate & Quarantine",
            "records_affected": len(quarantine_df),
            "rule_applied": "Isolated rows with missing Order ID or corrupt/out-of-range dates",
        }
    )

    # Step 8: Recoverable Missing Value & Negative Value Imputation + Reference Lookup
    imputed_count = 0
    strategy = numeric_impute_strategy or rules["pipeline"].get("numeric_imputation", "median")

    # Lookup unit_price & canonical_category from Excel reference if available
    if reference_df is not None and not reference_df.empty and "sku_id" in work.columns:
        ref_map_price = reference_df.set_index("sku_id")["list_price"].to_dict()
        if "unit_price" in work.columns:
            bad_price = work["unit_price"].isna() | (work["unit_price"] <= 0)
            imputed_count += int(bad_price.sum())
            work.loc[bad_price, "unit_price"] = work.loc[bad_price, "sku_id"].map(ref_map_price)

    if "quantity" in work.columns:
        bad_qty = work["quantity"].isna() | (work["quantity"] <= 0)
        imputed_count += int(bad_qty.sum())
        valid_qty = work.loc[~bad_qty, "quantity"]
        fill_qty = float(valid_qty.median()) if strategy == "median" else (float(valid_qty.mean()) if strategy == "mean" else 1.0)
        work.loc[bad_qty, "quantity"] = max(1, round(fill_qty))
        work["quantity"] = work["quantity"].astype(int)

    if "unit_price" in work.columns:
        bad_p = work["unit_price"].isna() | (work["unit_price"] <= 0)
        if bad_p.any():
            imputed_count += int(bad_p.sum())
            valid_p = work.loc[~bad_p, "unit_price"]
            fill_p = float(valid_p.median()) if strategy == "median" else float(valid_p.mean())
            work.loc[bad_p, "unit_price"] = round(fill_p, 2)

    if "discount_pct" in work.columns:
        bad_d = work["discount_pct"].isna() | (work["discount_pct"] < 0) | (work["discount_pct"] > 0.8)
        imputed_count += int(bad_d.sum())
        work.loc[bad_d, "discount_pct"] = 0.0

    for cat_col in ["region", "category", "payment_method"]:
        if cat_col in work.columns:
            miss_c = work[cat_col].isna()
            if miss_c.any():
                imputed_count += int(miss_c.sum())
                mode_val = work[cat_col].mode().iloc[0] if not work[cat_col].mode().empty else "Unknown"
                work.loc[miss_c, cat_col] = mode_val

    if "customer_email" in work.columns:
        em = work["customer_email"].fillna("").astype(str).str.strip()
        bad_em = ~em.str.match(EMAIL_REGEX)
        imputed_count += int(bad_em.sum())
        work["email_valid"] = ~bad_em
        if "order_id" in work.columns:
            work.loc[bad_em, "customer_email"] = "placeholder+" + work.loc[bad_em, "order_id"].astype(str).str.lower() + "@invalid.local"

    # Generic fallback imputation for any arbitrary uploaded CSV numeric/string columns
    for col in work.columns:
        if col in {"order_id", "order_date", "quantity", "unit_price", "discount_pct", "region", "category", "payment_method", "customer_email", "email_valid"}:
            continue
        if work[col].isna().any():
            miss_n = int(work[col].isna().sum())
            imputed_count += miss_n
            if pd.api.types.is_numeric_dtype(work[col]):
                fill_v = float(work[col].median()) if strategy == "median" else (float(work[col].mean()) if strategy == "mean" else 0.0)
                work[col] = work[col].fillna(0.0 if np.isnan(fill_v) else fill_v)
            else:
                mode_v = work[col].mode().iloc[0] if not work[col].mode().empty else "Unknown"
                work[col] = work[col].fillna(mode_v)

    audit_steps.append(
        {
            "step_order": 8,
            "stage": "Missing & Invalid Value Imputation",
            "records_affected": imputed_count,
            "rule_applied": f"Applied reference SKU lookup, {strategy} numeric imputation & mode fill",
        }
    )

    # Step 9: Outlier IQR Winsorization & Recompute Verified Total
    iqr_mult = outlier_iqr_mult if outlier_iqr_mult is not None else float(rules["pipeline"].get("outlier_iqr_multiplier", 3.0))
    outliers_capped = 0
    if "unit_price" in work.columns and len(work) > 10:
        q1, q3 = work["unit_price"].quantile([0.25, 0.75])
        iqr = max(1e-6, q3 - q1)
        upper = q3 + iqr_mult * iqr
        out_mask = work["unit_price"] > upper
        outliers_capped = int(out_mask.sum())
        if outliers_capped:
            work.loc[out_mask, "unit_price"] = round(float(upper), 2)

    if {"quantity", "unit_price", "discount_pct"}.issubset(work.columns):
        work["clean_net_total"] = np.round(work["quantity"] * work["unit_price"] * (1.0 - work["discount_pct"]), 2)
    elif "reported_total" in work.columns:
        work["clean_net_total"] = work["reported_total"]

    audit_steps.append(
        {
            "step_order": 9,
            "stage": "Outlier Control & Metric Reconciliation",
            "records_affected": outliers_capped,
            "rule_applied": f"Capped unit_price > Q3 + {iqr_mult}*IQR and recomputed clean_net_total",
        }
    )

    after_scores = _compute_quality_scorecard(work, rules, is_raw=False)

    # Column-level Before vs After Profile
    prof_rows = []
    for col in raw_eval_df.columns:
        raw_miss = float(raw_eval_df[col].isna().mean() * 100.0)
        clean_miss = float(work[col].isna().mean() * 100.0) if col in work.columns else 0.0
        prof_rows.append(
            {
                "column": col,
                "raw_missing_count": int(raw_eval_df[col].isna().sum()),
                "raw_missing_pct": round(raw_miss, 2),
                "clean_missing_count": int(work[col].isna().sum()) if col in work.columns else 0,
                "clean_missing_pct": round(clean_miss, 2),
                "raw_unique": int(raw_eval_df[col].nunique(dropna=True)),
                "clean_unique": int(work[col].nunique(dropna=True)) if col in work.columns else 0,
            }
        )

    scorecard = {
        "raw_rows": len(raw_copy),
        "clean_rows": len(work),
        "quarantined_rows": len(quarantine_df),
        "duplicates_removed": dups_removed,
        "before": before_scores,
        "after": after_scores,
        "health_gain_pts": round(after_scores["overall_health"] - before_scores["overall_health"], 2),
    }

    return CleaningResult(
        raw_df=raw_copy,
        cleaned_df=work.reset_index(drop=True),
        quarantine_df=quarantine_df.reset_index(drop=True),
        audit_log_df=pd.DataFrame(audit_steps),
        column_profile_df=pd.DataFrame(prof_rows),
        scorecard=scorecard,
    )
