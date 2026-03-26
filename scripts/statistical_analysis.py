#!/usr/bin/env python3
"""
Ordinal statistical analysis of LLM metagenomics evaluation scores.

Performs nonparametric tests appropriate for ordinal scoring data:
  1. Between-model family comparison (Kruskal-Wallis + Mann-Whitney U post-hoc)
  2. Per-dimension family comparison
  3. Step difficulty ranking (Friedman test)
  4. Longitudinal improvement test (Jonckheere-Terpstra trend)
  5. Benjamini-Hochberg FDR correction across all p-values
  6. Summary statistics tables

Usage:
    python scripts/statistical_analysis.py
    python scripts/statistical_analysis.py --markdown
    python scripts/statistical_analysis.py --csv
    python scripts/statistical_analysis.py --markdown --csv
"""

import argparse
import itertools
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy import stats

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SCORE_MAP: Dict[str, Dict[str, float]] = {
    "tool_selection": {"C": 1.0, "A": 0.5, "I": 0.0},
    "parameter_accuracy": {"C": 1.0, "P": 0.5, "I": 0.0},
    "output_compatibility": {"P": 1.0, "F": 0.0},
    "scientific_validity": {"S": 1.0, "Q": 0.5, "I": 0.0},
    "executability": {"R": 1.0, "M": 0.5, "N": 0.0},
}

DIMENSIONS: List[str] = list(SCORE_MAP.keys())

MAIN_FAMILIES: List[str] = ["openai", "claude", "gemini"]

# Versions ordered by release date within each family.
VERSION_ORDER: Dict[str, List[str]] = {
    "openai": [
        "gpt4o", "o1_preview", "o1_mini", "o1", "o1_pro",
        "o3_mini", "o3_high", "o4_mini", "gpt5",
    ],
    "claude": [
        "sonnet_3.5", "sonnet_4", "sonnet_4.5", "haiku_4.5",
        "opus_4.5", "opus_4.6",
    ],
    "gemini": [
        "2.0_flash", "2.5_pro_preview", "2.5_flash", "2.5_pro_stable",
        "3_pro", "3_flash",
    ],
}

ALPHA: float = 0.05

# ---------------------------------------------------------------------------
# Data loading and scoring
# ---------------------------------------------------------------------------


def load_scores(csv_path: str) -> pd.DataFrame:
    """Load the scoring matrix CSV and convert ordinal codes to numeric values."""
    df = pd.read_csv(csv_path)
    for dim in DIMENSIONS:
        df[dim] = df[dim].astype(str).str.strip().str.upper()
    return df


def numeric_score(row: pd.Series, dimension: str) -> Optional[float]:
    """Map a single ordinal code to its numeric value."""
    val = row[dimension]
    return SCORE_MAP[dimension].get(val)


def compute_numeric_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add numeric score columns and a composite score column."""
    df = df.copy()
    for dim in DIMENSIONS:
        col = f"{dim}_num"
        df[col] = df[dim].map(SCORE_MAP[dim])
    num_cols = [f"{dim}_num" for dim in DIMENSIONS]
    df["composite"] = df[num_cols].mean(axis=1)
    return df


# ---------------------------------------------------------------------------
# Effect size: Vargha-Delaney A
# ---------------------------------------------------------------------------


def vargha_delaney_a(group_a: np.ndarray, group_b: np.ndarray) -> float:
    """
    Compute the Vargha-Delaney A effect size.

    A = P(X_a > X_b) + 0.5 * P(X_a == X_b)

    A value of 0.5 indicates no effect; >0.5 means group_a tends to be
    larger; <0.5 means group_b tends to be larger.
    """
    m, n = len(group_a), len(group_b)
    if m == 0 or n == 0:
        return np.nan
    more = 0.0
    equal = 0.0
    for a_val in group_a:
        for b_val in group_b:
            if a_val > b_val:
                more += 1.0
            elif a_val == b_val:
                equal += 1.0
    return (more + 0.5 * equal) / (m * n)


def interpret_vd_a(a_value: float) -> str:
    """Return a qualitative label for the Vargha-Delaney A effect size."""
    if np.isnan(a_value):
        return "n/a"
    diff = abs(a_value - 0.5)
    if diff < 0.06:
        return "negligible"
    elif diff < 0.14:
        return "small"
    elif diff < 0.21:
        return "medium"
    else:
        return "large"


# ---------------------------------------------------------------------------
# Jonckheere-Terpstra trend test
# ---------------------------------------------------------------------------


def jonckheere_terpstra_test(
    ordered_groups: List[np.ndarray],
) -> Tuple[float, float]:
    """
    Manual implementation of the Jonckheere-Terpstra test for ordered
    alternatives.

    H0: all group distributions are equal.
    H1: there is a monotonic trend (theta_1 <= theta_2 <= ... <= theta_k,
        with at least one strict inequality).

    The test statistic J is the sum of Mann-Whitney U counts for all
    pairs (i, j) where i < j, counting how many observations in group j
    exceed those in group i.

    Returns (J_statistic, p_value) using the normal approximation.
    """
    k = len(ordered_groups)
    if k < 2:
        return np.nan, np.nan

    # Compute J: sum of U_{ij} for all i < j
    j_stat = 0.0
    for i in range(k):
        for j in range(i + 1, k):
            for x_i in ordered_groups[i]:
                for x_j in ordered_groups[j]:
                    if x_j > x_i:
                        j_stat += 1.0
                    elif x_j == x_i:
                        j_stat += 0.5

    # Sample sizes
    ns = [len(g) for g in ordered_groups]
    n_total = sum(ns)

    if n_total < 3:
        return j_stat, np.nan

    # Expected value under H0
    n_total_sq = n_total * n_total
    sum_ni_sq = sum(ni * ni for ni in ns)
    e_j = (n_total_sq - sum_ni_sq) / 4.0

    # Variance under H0 (no-ties formula)
    sum_ni_cu = sum(ni ** 3 for ni in ns)
    var_j = (
        (n_total_sq * (2 * n_total + 3) - sum(ni * ni * (2 * ni + 3) for ni in ns))
        / 72.0
    )

    if var_j <= 0:
        return j_stat, np.nan

    z = (j_stat - e_j) / np.sqrt(var_j)
    # One-sided test for increasing trend
    p_value = 1.0 - stats.norm.cdf(z)

    return j_stat, p_value


# ---------------------------------------------------------------------------
# Multiple comparisons corrections
# ---------------------------------------------------------------------------


def holm_bonferroni_correction(
    p_values: List[float],
) -> List[float]:
    """Apply the Holm-Bonferroni step-down correction to a list of p-values."""
    n = len(p_values)
    if n == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    adjusted = [0.0] * n
    cumulative_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        corrected = p * (n - rank)
        corrected = min(corrected, 1.0)
        cumulative_max = max(cumulative_max, corrected)
        adjusted[orig_idx] = cumulative_max
    return adjusted


def benjamini_hochberg_correction(
    p_values: List[float],
) -> List[float]:
    """Apply the Benjamini-Hochberg FDR correction to a list of p-values."""
    n = len(p_values)
    if n == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda x: x[1], reverse=True)
    adjusted = [0.0] * n
    cumulative_min = 1.0
    for rank_from_end, (orig_idx, p) in enumerate(indexed):
        bh_rank = n - rank_from_end  # rank in ascending order (1-based)
        corrected = p * n / bh_rank
        corrected = min(corrected, 1.0)
        cumulative_min = min(cumulative_min, corrected)
        adjusted[orig_idx] = cumulative_min
    return adjusted


# ---------------------------------------------------------------------------
# Analysis routines
# ---------------------------------------------------------------------------


def analysis_between_family_composite(
    df: pd.DataFrame,
) -> Dict:
    """
    Kruskal-Wallis test on composite scores across the 3 main families.
    If significant, pairwise Mann-Whitney U with Holm-Bonferroni + VD-A.
    """
    family_data: Dict[str, np.ndarray] = {}
    for fam in MAIN_FAMILIES:
        vals = df.loc[df["model_family"] == fam, "composite"].dropna().values
        family_data[fam] = vals

    groups = [family_data[f] for f in MAIN_FAMILIES]
    if any(len(g) == 0 for g in groups):
        return {"error": "One or more families have no data."}

    kw_stat, kw_p = stats.kruskal(*groups)

    result: Dict = {
        "test": "Kruskal-Wallis",
        "statistic": kw_stat,
        "p_value": kw_p,
        "significant": kw_p < ALPHA,
        "posthoc": [],
    }

    if kw_p < ALPHA:
        pairs = list(itertools.combinations(MAIN_FAMILIES, 2))
        raw_p_values = []
        pair_results = []
        for fam_a, fam_b in pairs:
            u_stat, u_p = stats.mannwhitneyu(
                family_data[fam_a], family_data[fam_b], alternative="two-sided"
            )
            vd_a = vargha_delaney_a(family_data[fam_a], family_data[fam_b])
            raw_p_values.append(u_p)
            pair_results.append({
                "pair": (fam_a, fam_b),
                "U_statistic": u_stat,
                "p_value_raw": u_p,
                "vd_a": vd_a,
                "vd_interpretation": interpret_vd_a(vd_a),
            })
        adjusted = holm_bonferroni_correction(raw_p_values)
        for i, pr in enumerate(pair_results):
            pr["p_value_holm"] = adjusted[i]
            pr["significant_holm"] = adjusted[i] < ALPHA
        result["posthoc"] = pair_results

    return result


def analysis_per_dimension_family(
    df: pd.DataFrame,
) -> Dict[str, Dict]:
    """Same as between-family but for each of the 5 scoring dimensions."""
    results: Dict[str, Dict] = {}
    for dim in DIMENSIONS:
        col = f"{dim}_num"
        family_data: Dict[str, np.ndarray] = {}
        for fam in MAIN_FAMILIES:
            vals = df.loc[df["model_family"] == fam, col].dropna().values
            family_data[fam] = vals

        groups = [family_data[f] for f in MAIN_FAMILIES]
        if any(len(g) == 0 for g in groups):
            results[dim] = {"error": "Missing data for one or more families."}
            continue

        kw_stat, kw_p = stats.kruskal(*groups)
        dim_result: Dict = {
            "test": "Kruskal-Wallis",
            "statistic": kw_stat,
            "p_value": kw_p,
            "significant": kw_p < ALPHA,
            "posthoc": [],
        }

        if kw_p < ALPHA:
            pairs = list(itertools.combinations(MAIN_FAMILIES, 2))
            raw_p_values = []
            pair_results = []
            for fam_a, fam_b in pairs:
                u_stat, u_p = stats.mannwhitneyu(
                    family_data[fam_a], family_data[fam_b], alternative="two-sided"
                )
                vd_a = vargha_delaney_a(family_data[fam_a], family_data[fam_b])
                raw_p_values.append(u_p)
                pair_results.append({
                    "pair": (fam_a, fam_b),
                    "U_statistic": u_stat,
                    "p_value_raw": u_p,
                    "vd_a": vd_a,
                    "vd_interpretation": interpret_vd_a(vd_a),
                })
            adjusted = holm_bonferroni_correction(raw_p_values)
            for i, pr in enumerate(pair_results):
                pr["p_value_holm"] = adjusted[i]
                pr["significant_holm"] = adjusted[i] < ALPHA
            dim_result["posthoc"] = pair_results

        results[dim] = dim_result

    return results


def analysis_step_difficulty(
    df: pd.DataFrame,
) -> Dict:
    """
    Friedman test for step difficulty across models (repeated measures).

    Each model is treated as a subject with 7 repeated measures (steps).
    Only models with scores for all 7 steps are included.
    """
    # Build a matrix: rows = models, columns = steps
    models = df.groupby(["model_family", "model_version"]).filter(
        lambda g: g["step_number"].nunique() == 7
    )
    model_ids = (
        models.groupby(["model_family", "model_version"])
        .ngroups
    )

    pivot = models.pivot_table(
        index=["model_family", "model_version"],
        columns="step_number",
        values="composite",
        aggfunc="first",
    ).dropna()

    step_numbers = sorted(pivot.columns)
    step_names_map = dict(
        zip(df["step_number"], df["step_name"])
    )

    if len(pivot) < 3:
        return {
            "error": f"Only {len(pivot)} complete models; need >= 3 for Friedman test."
        }

    groups = [pivot[s].values for s in step_numbers]
    fr_stat, fr_p = stats.friedmanchisquare(*groups)

    step_means = {s: pivot[s].mean() for s in step_numbers}
    ranked_steps = sorted(step_means.items(), key=lambda x: x[1])

    return {
        "test": "Friedman",
        "statistic": fr_stat,
        "p_value": fr_p,
        "significant": fr_p < ALPHA,
        "n_models": len(pivot),
        "step_rankings": [
            {
                "step_number": s,
                "step_name": step_names_map.get(s, "unknown"),
                "mean_composite": mu,
            }
            for s, mu in ranked_steps
        ],
    }


def analysis_longitudinal_trend(
    df: pd.DataFrame,
) -> Dict[str, Dict]:
    """
    Jonckheere-Terpstra test for monotonic improvement within each
    family, using the hardcoded version ordering.
    """
    results: Dict[str, Dict] = {}
    for fam in MAIN_FAMILIES:
        versions = VERSION_ORDER.get(fam, [])
        fam_df = df[df["model_family"] == fam]

        ordered_groups: List[np.ndarray] = []
        version_labels: List[str] = []
        for ver in versions:
            ver_scores = fam_df.loc[
                fam_df["model_version"] == ver, "composite"
            ].dropna().values
            if len(ver_scores) > 0:
                ordered_groups.append(ver_scores)
                version_labels.append(ver)

        if len(ordered_groups) < 2:
            results[fam] = {
                "error": f"Fewer than 2 versions with data for {fam}."
            }
            continue

        j_stat, j_p = jonckheere_terpstra_test(ordered_groups)

        group_means = [
            {"version": version_labels[i], "mean_composite": float(g.mean()), "n": len(g)}
            for i, g in enumerate(ordered_groups)
        ]

        results[fam] = {
            "test": "Jonckheere-Terpstra",
            "J_statistic": j_stat,
            "p_value": j_p,
            "significant": j_p < ALPHA if not np.isnan(j_p) else False,
            "n_versions": len(ordered_groups),
            "group_means": group_means,
        }

    return results


def analysis_summary_statistics(
    df: pd.DataFrame,
) -> Dict[str, pd.DataFrame]:
    """
    Compute per-family and per-step descriptive statistics for composite
    scores: mean, median, IQR (Q1, Q3).
    """
    # Per family (main families only)
    main_df = df[df["model_family"].isin(MAIN_FAMILIES)]
    family_stats = (
        main_df.groupby("model_family")["composite"]
        .agg(["count", "mean", "median"])
        .rename(columns={"count": "n"})
    )
    family_q1 = main_df.groupby("model_family")["composite"].quantile(0.25)
    family_q3 = main_df.groupby("model_family")["composite"].quantile(0.75)
    family_stats["q1"] = family_q1
    family_stats["q3"] = family_q3
    family_stats["iqr"] = family_stats["q3"] - family_stats["q1"]

    # Per step (all models)
    step_names_map = dict(zip(df["step_number"], df["step_name"]))
    step_stats = (
        df.groupby("step_number")["composite"]
        .agg(["count", "mean", "median"])
        .rename(columns={"count": "n"})
    )
    step_q1 = df.groupby("step_number")["composite"].quantile(0.25)
    step_q3 = df.groupby("step_number")["composite"].quantile(0.75)
    step_stats["q1"] = step_q1
    step_stats["q3"] = step_q3
    step_stats["iqr"] = step_stats["q3"] - step_stats["q1"]
    step_stats["step_name"] = step_stats.index.map(step_names_map)

    return {"by_family": family_stats, "by_step": step_stats}


# ---------------------------------------------------------------------------
# Global FDR correction
# ---------------------------------------------------------------------------


def collect_and_correct_p_values(
    between_family: Dict,
    per_dimension: Dict[str, Dict],
    step_difficulty: Dict,
    longitudinal: Dict[str, Dict],
) -> Tuple[List[Dict], List[float]]:
    """
    Gather all raw p-values from every test, apply Benjamini-Hochberg FDR
    correction, and return annotated records with both raw and adjusted
    p-values.
    """
    records: List[Dict] = []

    # Between-family composite KW
    if "p_value" in between_family:
        records.append({
            "test_id": "between_family_composite_KW",
            "raw_p": between_family["p_value"],
        })

    # Between-family composite post-hoc
    for ph in between_family.get("posthoc", []):
        pair_label = f"{ph['pair'][0]} vs {ph['pair'][1]}"
        records.append({
            "test_id": f"between_family_composite_MWU_{pair_label}",
            "raw_p": ph["p_value_raw"],
        })

    # Per-dimension KW + post-hoc
    for dim, dim_res in per_dimension.items():
        if "p_value" in dim_res:
            records.append({
                "test_id": f"per_dim_{dim}_KW",
                "raw_p": dim_res["p_value"],
            })
        for ph in dim_res.get("posthoc", []):
            pair_label = f"{ph['pair'][0]} vs {ph['pair'][1]}"
            records.append({
                "test_id": f"per_dim_{dim}_MWU_{pair_label}",
                "raw_p": ph["p_value_raw"],
            })

    # Step difficulty Friedman
    if "p_value" in step_difficulty:
        records.append({
            "test_id": "step_difficulty_Friedman",
            "raw_p": step_difficulty["p_value"],
        })

    # Longitudinal JT
    for fam, fam_res in longitudinal.items():
        if "p_value" in fam_res and not np.isnan(fam_res["p_value"]):
            records.append({
                "test_id": f"longitudinal_JT_{fam}",
                "raw_p": fam_res["p_value"],
            })

    raw_ps = [r["raw_p"] for r in records]
    adjusted_ps = benjamini_hochberg_correction(raw_ps)

    for i, rec in enumerate(records):
        rec["adjusted_p"] = adjusted_ps[i]
        rec["significant_fdr"] = adjusted_ps[i] < ALPHA

    return records, adjusted_ps


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------


def _p_str(p: float) -> str:
    """Format a p-value with appropriate precision."""
    if np.isnan(p):
        return "NaN"
    if p < 0.001:
        return f"{p:.2e}"
    return f"{p:.4f}"


def _sig_marker(p: float) -> str:
    """Return significance stars."""
    if np.isnan(p):
        return ""
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def format_results_text(
    between_family: Dict,
    per_dimension: Dict[str, Dict],
    step_difficulty: Dict,
    longitudinal: Dict[str, Dict],
    summary_stats: Dict[str, pd.DataFrame],
    fdr_records: List[Dict],
) -> str:
    """Format all results as structured plain text / markdown."""
    lines: List[str] = []

    # ---- Header ----
    lines.append("=" * 72)
    lines.append("STATISTICAL ANALYSIS OF LLM METAGENOMICS EVALUATION SCORES")
    lines.append("=" * 72)

    # ---- 1. Between-family composite ----
    lines.append("")
    lines.append("-" * 72)
    lines.append("1. BETWEEN-MODEL FAMILY COMPARISON (Composite Scores)")
    lines.append("-" * 72)

    if "error" in between_family:
        lines.append(f"  Error: {between_family['error']}")
    else:
        lines.append(
            f"  Kruskal-Wallis H = {between_family['statistic']:.4f}, "
            f"p = {_p_str(between_family['p_value'])} "
            f"{_sig_marker(between_family['p_value'])}"
        )
        if between_family["posthoc"]:
            lines.append("")
            lines.append("  Post-hoc pairwise Mann-Whitney U (Holm-Bonferroni corrected):")
            lines.append(
                f"  {'Pair':<25s} {'U':>10s} {'p (raw)':>12s} "
                f"{'p (Holm)':>12s} {'VD-A':>8s} {'Effect':>12s} {'Sig':>5s}"
            )
            lines.append("  " + "-" * 86)
            for ph in between_family["posthoc"]:
                pair_label = f"{ph['pair'][0]} vs {ph['pair'][1]}"
                lines.append(
                    f"  {pair_label:<25s} {ph['U_statistic']:>10.1f} "
                    f"{_p_str(ph['p_value_raw']):>12s} "
                    f"{_p_str(ph['p_value_holm']):>12s} "
                    f"{ph['vd_a']:>8.3f} {ph['vd_interpretation']:>12s} "
                    f"{_sig_marker(ph['p_value_holm']):>5s}"
                )
        elif between_family["significant"]:
            lines.append("  (Post-hoc tests not applicable.)")
        else:
            lines.append("  No significant difference; post-hoc tests skipped.")

    # ---- 2. Per-dimension family comparison ----
    lines.append("")
    lines.append("-" * 72)
    lines.append("2. PER-DIMENSION FAMILY COMPARISON")
    lines.append("-" * 72)

    for dim, dim_res in per_dimension.items():
        lines.append(f"\n  Dimension: {dim}")
        if "error" in dim_res:
            lines.append(f"    Error: {dim_res['error']}")
            continue
        lines.append(
            f"    Kruskal-Wallis H = {dim_res['statistic']:.4f}, "
            f"p = {_p_str(dim_res['p_value'])} "
            f"{_sig_marker(dim_res['p_value'])}"
        )
        if dim_res["posthoc"]:
            lines.append(
                f"    {'Pair':<25s} {'U':>10s} {'p (raw)':>12s} "
                f"{'p (Holm)':>12s} {'VD-A':>8s} {'Effect':>12s} {'Sig':>5s}"
            )
            lines.append("    " + "-" * 86)
            for ph in dim_res["posthoc"]:
                pair_label = f"{ph['pair'][0]} vs {ph['pair'][1]}"
                lines.append(
                    f"    {pair_label:<25s} {ph['U_statistic']:>10.1f} "
                    f"{_p_str(ph['p_value_raw']):>12s} "
                    f"{_p_str(ph['p_value_holm']):>12s} "
                    f"{ph['vd_a']:>8.3f} {ph['vd_interpretation']:>12s} "
                    f"{_sig_marker(ph['p_value_holm']):>5s}"
                )
        else:
            lines.append("    No significant difference; post-hoc tests skipped.")

    # ---- 3. Step difficulty ----
    lines.append("")
    lines.append("-" * 72)
    lines.append("3. STEP DIFFICULTY RANKING (Friedman Test)")
    lines.append("-" * 72)

    if "error" in step_difficulty:
        lines.append(f"  Error: {step_difficulty['error']}")
    else:
        lines.append(
            f"  Friedman chi-sq = {step_difficulty['statistic']:.4f}, "
            f"p = {_p_str(step_difficulty['p_value'])} "
            f"{_sig_marker(step_difficulty['p_value'])} "
            f"(n = {step_difficulty['n_models']} models)"
        )
        lines.append("")
        lines.append(f"  {'Rank':>4s}  {'Step':>4s}  {'Name':<30s} {'Mean Composite':>15s}")
        lines.append("  " + "-" * 60)
        for rank, sr in enumerate(step_difficulty["step_rankings"], 1):
            lines.append(
                f"  {rank:>4d}  {sr['step_number']:>4d}  "
                f"{sr['step_name']:<30s} {sr['mean_composite']:>15.4f}"
            )

    # ---- 4. Longitudinal improvement ----
    lines.append("")
    lines.append("-" * 72)
    lines.append("4. LONGITUDINAL IMPROVEMENT (Jonckheere-Terpstra Trend Test)")
    lines.append("-" * 72)

    for fam in MAIN_FAMILIES:
        fam_res = longitudinal.get(fam, {})
        lines.append(f"\n  Family: {fam}")
        if "error" in fam_res:
            lines.append(f"    Error: {fam_res['error']}")
            continue
        lines.append(
            f"    J = {fam_res['J_statistic']:.1f}, "
            f"p = {_p_str(fam_res['p_value'])} "
            f"{_sig_marker(fam_res['p_value'])} "
            f"(k = {fam_res['n_versions']} versions)"
        )
        lines.append(f"    {'Version':<25s} {'Mean':>8s} {'n':>5s}")
        lines.append("    " + "-" * 40)
        for gm in fam_res["group_means"]:
            lines.append(
                f"    {gm['version']:<25s} {gm['mean_composite']:>8.4f} {gm['n']:>5d}"
            )

    # ---- 5. FDR correction ----
    lines.append("")
    lines.append("-" * 72)
    lines.append("5. BENJAMINI-HOCHBERG FDR CORRECTION (All Tests)")
    lines.append("-" * 72)

    lines.append(
        f"\n  {'Test ID':<50s} {'p (raw)':>12s} {'p (BH adj)':>12s} {'Sig':>5s}"
    )
    lines.append("  " + "-" * 81)
    for rec in sorted(fdr_records, key=lambda r: r["raw_p"]):
        lines.append(
            f"  {rec['test_id']:<50s} "
            f"{_p_str(rec['raw_p']):>12s} "
            f"{_p_str(rec['adjusted_p']):>12s} "
            f"{_sig_marker(rec['adjusted_p']):>5s}"
        )

    # ---- 6. Summary statistics ----
    lines.append("")
    lines.append("-" * 72)
    lines.append("6. SUMMARY STATISTICS")
    lines.append("-" * 72)

    fam_stats = summary_stats["by_family"]
    lines.append("\n  Per-Family Composite Scores:")
    lines.append(
        f"  {'Family':<12s} {'n':>5s} {'Mean':>8s} {'Median':>8s} "
        f"{'Q1':>8s} {'Q3':>8s} {'IQR':>8s}"
    )
    lines.append("  " + "-" * 57)
    for fam in fam_stats.index:
        row = fam_stats.loc[fam]
        lines.append(
            f"  {fam:<12s} {int(row['n']):>5d} {row['mean']:>8.4f} "
            f"{row['median']:>8.4f} {row['q1']:>8.4f} {row['q3']:>8.4f} "
            f"{row['iqr']:>8.4f}"
        )

    step_stats = summary_stats["by_step"]
    lines.append("\n  Per-Step Composite Scores:")
    lines.append(
        f"  {'Step':>4s}  {'Name':<25s} {'n':>5s} {'Mean':>8s} {'Median':>8s} "
        f"{'Q1':>8s} {'Q3':>8s} {'IQR':>8s}"
    )
    lines.append("  " + "-" * 75)
    for step_num in step_stats.index:
        row = step_stats.loc[step_num]
        lines.append(
            f"  {step_num:>4d}  {row['step_name']:<25s} {int(row['n']):>5d} "
            f"{row['mean']:>8.4f} {row['median']:>8.4f} {row['q1']:>8.4f} "
            f"{row['q3']:>8.4f} {row['iqr']:>8.4f}"
        )

    lines.append("")
    lines.append("=" * 72)
    lines.append("END OF STATISTICAL ANALYSIS")
    lines.append("=" * 72)

    return "\n".join(lines)


def format_results_markdown(
    between_family: Dict,
    per_dimension: Dict[str, Dict],
    step_difficulty: Dict,
    longitudinal: Dict[str, Dict],
    summary_stats: Dict[str, pd.DataFrame],
    fdr_records: List[Dict],
) -> str:
    """Format all results as a standalone markdown document."""
    lines: List[str] = []

    lines.append("# Statistical Analysis of LLM Metagenomics Evaluation Scores")
    lines.append("")
    lines.append("*Auto-generated by `scripts/statistical_analysis.py`*")
    lines.append("")

    # ---- 1 ----
    lines.append("## 1. Between-Model Family Comparison (Composite Scores)")
    lines.append("")
    if "error" in between_family:
        lines.append(f"> Error: {between_family['error']}")
    else:
        lines.append(
            f"**Kruskal-Wallis:** H = {between_family['statistic']:.4f}, "
            f"p = {_p_str(between_family['p_value'])} "
            f"{_sig_marker(between_family['p_value'])}"
        )
        if between_family["posthoc"]:
            lines.append("")
            lines.append("### Post-hoc: Mann-Whitney U (Holm-Bonferroni corrected)")
            lines.append("")
            lines.append(
                "| Pair | U | p (raw) | p (Holm) | VD-A | Effect | Sig |"
            )
            lines.append("|:-----|---:|--------:|---------:|-----:|-------:|----:|")
            for ph in between_family["posthoc"]:
                pair_label = f"{ph['pair'][0]} vs {ph['pair'][1]}"
                lines.append(
                    f"| {pair_label} | {ph['U_statistic']:.1f} "
                    f"| {_p_str(ph['p_value_raw'])} "
                    f"| {_p_str(ph['p_value_holm'])} "
                    f"| {ph['vd_a']:.3f} | {ph['vd_interpretation']} "
                    f"| {_sig_marker(ph['p_value_holm'])} |"
                )
        elif not between_family["significant"]:
            lines.append("")
            lines.append("No significant difference; post-hoc tests skipped.")
    lines.append("")

    # ---- 2 ----
    lines.append("## 2. Per-Dimension Family Comparison")
    lines.append("")
    for dim, dim_res in per_dimension.items():
        lines.append(f"### {dim}")
        lines.append("")
        if "error" in dim_res:
            lines.append(f"> Error: {dim_res['error']}")
        else:
            lines.append(
                f"**Kruskal-Wallis:** H = {dim_res['statistic']:.4f}, "
                f"p = {_p_str(dim_res['p_value'])} "
                f"{_sig_marker(dim_res['p_value'])}"
            )
            if dim_res["posthoc"]:
                lines.append("")
                lines.append(
                    "| Pair | U | p (raw) | p (Holm) | VD-A | Effect | Sig |"
                )
                lines.append("|:-----|---:|--------:|---------:|-----:|-------:|----:|")
                for ph in dim_res["posthoc"]:
                    pair_label = f"{ph['pair'][0]} vs {ph['pair'][1]}"
                    lines.append(
                        f"| {pair_label} | {ph['U_statistic']:.1f} "
                        f"| {_p_str(ph['p_value_raw'])} "
                        f"| {_p_str(ph['p_value_holm'])} "
                        f"| {ph['vd_a']:.3f} | {ph['vd_interpretation']} "
                        f"| {_sig_marker(ph['p_value_holm'])} |"
                    )
            else:
                lines.append("")
                lines.append("No significant difference; post-hoc tests skipped.")
        lines.append("")

    # ---- 3 ----
    lines.append("## 3. Step Difficulty Ranking (Friedman Test)")
    lines.append("")
    if "error" in step_difficulty:
        lines.append(f"> Error: {step_difficulty['error']}")
    else:
        lines.append(
            f"**Friedman:** chi-sq = {step_difficulty['statistic']:.4f}, "
            f"p = {_p_str(step_difficulty['p_value'])} "
            f"{_sig_marker(step_difficulty['p_value'])} "
            f"(n = {step_difficulty['n_models']} models)"
        )
        lines.append("")
        lines.append("| Rank | Step | Name | Mean Composite |")
        lines.append("|-----:|-----:|:-----|---------------:|")
        for rank, sr in enumerate(step_difficulty["step_rankings"], 1):
            lines.append(
                f"| {rank} | {sr['step_number']} | {sr['step_name']} "
                f"| {sr['mean_composite']:.4f} |"
            )
    lines.append("")

    # ---- 4 ----
    lines.append("## 4. Longitudinal Improvement (Jonckheere-Terpstra Trend Test)")
    lines.append("")
    for fam in MAIN_FAMILIES:
        fam_res = longitudinal.get(fam, {})
        lines.append(f"### {fam}")
        lines.append("")
        if "error" in fam_res:
            lines.append(f"> Error: {fam_res['error']}")
        else:
            lines.append(
                f"**J-T:** J = {fam_res['J_statistic']:.1f}, "
                f"p = {_p_str(fam_res['p_value'])} "
                f"{_sig_marker(fam_res['p_value'])} "
                f"(k = {fam_res['n_versions']} versions)"
            )
            lines.append("")
            lines.append("| Version | Mean | n |")
            lines.append("|:--------|-----:|--:|")
            for gm in fam_res["group_means"]:
                lines.append(
                    f"| {gm['version']} | {gm['mean_composite']:.4f} | {gm['n']} |"
                )
        lines.append("")

    # ---- 5 ----
    lines.append("## 5. Benjamini-Hochberg FDR Correction (All Tests)")
    lines.append("")
    lines.append("| Test | p (raw) | p (BH adjusted) | Sig |")
    lines.append("|:-----|--------:|----------------:|----:|")
    for rec in sorted(fdr_records, key=lambda r: r["raw_p"]):
        lines.append(
            f"| {rec['test_id']} | {_p_str(rec['raw_p'])} "
            f"| {_p_str(rec['adjusted_p'])} "
            f"| {_sig_marker(rec['adjusted_p'])} |"
        )
    lines.append("")

    # ---- 6 ----
    lines.append("## 6. Summary Statistics")
    lines.append("")
    lines.append("### Per-Family Composite Scores")
    lines.append("")
    lines.append("| Family | n | Mean | Median | Q1 | Q3 | IQR |")
    lines.append("|:-------|--:|-----:|-------:|---:|---:|----:|")
    fam_stats = summary_stats["by_family"]
    for fam in fam_stats.index:
        row = fam_stats.loc[fam]
        lines.append(
            f"| {fam} | {int(row['n'])} | {row['mean']:.4f} "
            f"| {row['median']:.4f} | {row['q1']:.4f} | {row['q3']:.4f} "
            f"| {row['iqr']:.4f} |"
        )
    lines.append("")

    lines.append("### Per-Step Composite Scores")
    lines.append("")
    lines.append("| Step | Name | n | Mean | Median | Q1 | Q3 | IQR |")
    lines.append("|-----:|:-----|--:|-----:|-------:|---:|---:|----:|")
    step_stats = summary_stats["by_step"]
    for step_num in step_stats.index:
        row = step_stats.loc[step_num]
        lines.append(
            f"| {step_num} | {row['step_name']} | {int(row['n'])} "
            f"| {row['mean']:.4f} | {row['median']:.4f} "
            f"| {row['q1']:.4f} | {row['q3']:.4f} | {row['iqr']:.4f} |"
        )
    lines.append("")

    return "\n".join(lines)


def build_csv_records(
    between_family: Dict,
    per_dimension: Dict[str, Dict],
    step_difficulty: Dict,
    longitudinal: Dict[str, Dict],
    fdr_records: List[Dict],
) -> pd.DataFrame:
    """Build a flat DataFrame of all test results for CSV export."""
    rows: List[Dict] = []

    # Build a lookup for FDR-adjusted p-values
    fdr_lookup = {r["test_id"]: r["adjusted_p"] for r in fdr_records}

    # Between-family KW
    if "p_value" in between_family:
        rows.append({
            "analysis": "between_family_composite",
            "test": "Kruskal-Wallis",
            "comparison": "openai vs claude vs gemini",
            "statistic_name": "H",
            "statistic_value": between_family["statistic"],
            "p_raw": between_family["p_value"],
            "p_adjusted_bh": fdr_lookup.get("between_family_composite_KW", np.nan),
            "effect_size_name": "",
            "effect_size_value": np.nan,
            "significant_raw": between_family["p_value"] < ALPHA,
        })

    for ph in between_family.get("posthoc", []):
        pair_label = f"{ph['pair'][0]} vs {ph['pair'][1]}"
        tid = f"between_family_composite_MWU_{pair_label}"
        rows.append({
            "analysis": "between_family_composite",
            "test": "Mann-Whitney U",
            "comparison": pair_label,
            "statistic_name": "U",
            "statistic_value": ph["U_statistic"],
            "p_raw": ph["p_value_raw"],
            "p_adjusted_bh": fdr_lookup.get(tid, np.nan),
            "effect_size_name": "Vargha-Delaney A",
            "effect_size_value": ph["vd_a"],
            "significant_raw": ph["p_value_raw"] < ALPHA,
        })

    # Per-dimension
    for dim, dim_res in per_dimension.items():
        if "p_value" in dim_res:
            tid = f"per_dim_{dim}_KW"
            rows.append({
                "analysis": f"per_dimension_{dim}",
                "test": "Kruskal-Wallis",
                "comparison": "openai vs claude vs gemini",
                "statistic_name": "H",
                "statistic_value": dim_res["statistic"],
                "p_raw": dim_res["p_value"],
                "p_adjusted_bh": fdr_lookup.get(tid, np.nan),
                "effect_size_name": "",
                "effect_size_value": np.nan,
                "significant_raw": dim_res["p_value"] < ALPHA,
            })
        for ph in dim_res.get("posthoc", []):
            pair_label = f"{ph['pair'][0]} vs {ph['pair'][1]}"
            tid = f"per_dim_{dim}_MWU_{pair_label}"
            rows.append({
                "analysis": f"per_dimension_{dim}",
                "test": "Mann-Whitney U",
                "comparison": pair_label,
                "statistic_name": "U",
                "statistic_value": ph["U_statistic"],
                "p_raw": ph["p_value_raw"],
                "p_adjusted_bh": fdr_lookup.get(tid, np.nan),
                "effect_size_name": "Vargha-Delaney A",
                "effect_size_value": ph["vd_a"],
                "significant_raw": ph["p_value_raw"] < ALPHA,
            })

    # Step difficulty
    if "p_value" in step_difficulty:
        rows.append({
            "analysis": "step_difficulty",
            "test": "Friedman",
            "comparison": "steps 1-7",
            "statistic_name": "chi-sq",
            "statistic_value": step_difficulty["statistic"],
            "p_raw": step_difficulty["p_value"],
            "p_adjusted_bh": fdr_lookup.get("step_difficulty_Friedman", np.nan),
            "effect_size_name": "",
            "effect_size_value": np.nan,
            "significant_raw": step_difficulty["p_value"] < ALPHA,
        })

    # Longitudinal
    for fam in MAIN_FAMILIES:
        fam_res = longitudinal.get(fam, {})
        if "p_value" in fam_res and not np.isnan(fam_res["p_value"]):
            tid = f"longitudinal_JT_{fam}"
            rows.append({
                "analysis": f"longitudinal_{fam}",
                "test": "Jonckheere-Terpstra",
                "comparison": f"{fam} version trend",
                "statistic_name": "J",
                "statistic_value": fam_res["J_statistic"],
                "p_raw": fam_res["p_value"],
                "p_adjusted_bh": fdr_lookup.get(tid, np.nan),
                "effect_size_name": "",
                "effect_size_value": np.nan,
                "significant_raw": fam_res["p_value"] < ALPHA,
            })

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ordinal statistical analysis of LLM metagenomics evaluation scores."
    )
    parser.add_argument(
        "--markdown",
        action="store_true",
        help="Write markdown output to results/tables/statistical_tests.md",
    )
    parser.add_argument(
        "--csv",
        action="store_true",
        help="Write key results to results/tables/statistical_tests.csv",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    csv_path = repo_root / "results" / "tables" / "scoring_matrix.csv"

    if not csv_path.exists():
        print(f"Error: {csv_path} not found.", file=sys.stderr)
        sys.exit(1)

    # Load and prepare data
    df = load_scores(str(csv_path))
    df = compute_numeric_columns(df)

    # Filter to main families for family-level analyses
    main_df = df[df["model_family"].isin(MAIN_FAMILIES)].copy()

    # Exclude deep_research / special model versions from family-level
    # comparisons (they are agentic wrappers, not standard models).
    excluded_versions = {"chatgpt_deep_research", "deep_research", "gemini_deep_research"}
    main_df = main_df[~main_df["model_version"].isin(excluded_versions)].copy()

    # Run analyses
    between_family = analysis_between_family_composite(main_df)
    per_dimension = analysis_per_dimension_family(main_df)
    step_difficulty = analysis_step_difficulty(df)
    longitudinal = analysis_longitudinal_trend(main_df)
    summary_stats = analysis_summary_statistics(main_df)

    # FDR correction
    fdr_records, _ = collect_and_correct_p_values(
        between_family, per_dimension, step_difficulty, longitudinal
    )

    # Stdout output
    text_output = format_results_text(
        between_family, per_dimension, step_difficulty, longitudinal,
        summary_stats, fdr_records,
    )
    print(text_output)

    # Optional markdown output
    if args.markdown:
        md_output = format_results_markdown(
            between_family, per_dimension, step_difficulty, longitudinal,
            summary_stats, fdr_records,
        )
        md_path = repo_root / "results" / "tables" / "statistical_tests.md"
        md_path.write_text(md_output, encoding="utf-8")
        print(f"\nMarkdown written to {md_path}")

    # Optional CSV output
    if args.csv:
        csv_df = build_csv_records(
            between_family, per_dimension, step_difficulty, longitudinal,
            fdr_records,
        )
        csv_out_path = repo_root / "results" / "tables" / "statistical_tests.csv"
        csv_df.to_csv(csv_out_path, index=False, float_format="%.6f")
        print(f"CSV written to {csv_out_path}")


if __name__ == "__main__":
    main()
