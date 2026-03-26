#!/usr/bin/env python3
"""
Compute inter-rater reliability (Krippendorff's alpha) for multi-rater scoring.

Reads a multi-rater scoring CSV and computes:
- Krippendorff's alpha per scoring dimension (ordinal level)
- Krippendorff's alpha for the composite score (interval level)
- Pairwise agreement rates between all rater pairs
- Calibration report (disagreements, agreements, per-step rates)

Usage:
    python scripts/compute_irr.py
    python scripts/compute_irr.py --input results/tables/irr_scores.csv
    python scripts/compute_irr.py --markdown
    python scripts/compute_irr.py --output-csv results/tables/irr_results.csv
    python scripts/compute_irr.py --generate-template

Flags:
    --input PATH          Path to multi-rater CSV (default: results/tables/irr_scores.csv)
    --generate-template   Generate empty template CSV for new raters
    --markdown            Output report as markdown to results/tables/irr_report.md
    --output-csv PATH     Output results to CSV
"""

import argparse
import itertools
import sys
from pathlib import Path
import krippendorff
import numpy as np
import pandas as pd

# --- Score Mappings (ordinal encoding) ---

ORDINAL_MAP: dict[str, dict[str, int]] = {
    "tool_selection": {"C": 3, "A": 2, "I": 1},
    "parameter_accuracy": {"C": 3, "P": 2, "I": 1},
    "output_compatibility": {"P": 2, "F": 1},
    "scientific_validity": {"S": 3, "Q": 2, "I": 1},
    "executability": {"R": 3, "M": 2, "N": 1},
}

# Numeric score map used for composite score computation (interval level)
COMPOSITE_MAP: dict[str, dict[str, float]] = {
    "tool_selection": {"C": 1.0, "A": 0.5, "I": 0.0},
    "parameter_accuracy": {"C": 1.0, "P": 0.5, "I": 0.0},
    "output_compatibility": {"P": 1.0, "F": 0.0},
    "scientific_validity": {"S": 1.0, "Q": 0.5, "I": 0.0},
    "executability": {"R": 1.0, "M": 0.5, "N": 0.0},
}

DIMENSIONS: list[str] = list(ORDINAL_MAP.keys())

# Reverse map for interpreting ordinal values back to labels (for reporting)
ORDINAL_REVERSE: dict[str, dict[int, str]] = {
    dim: {v: k for k, v in mapping.items()}
    for dim, mapping in ORDINAL_MAP.items()
}


# --- Data Loading ---

def load_irr_data(csv_path: str) -> pd.DataFrame:
    """Load multi-rater scoring CSV and validate expected columns."""
    df = pd.read_csv(csv_path)

    required_columns = [
        "rater", "model_family", "model_version",
        "step_number", "step_name",
    ] + DIMENSIONS

    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        print(f"Error: Missing required columns: {missing}", file=sys.stderr)
        sys.exit(1)

    # Strip whitespace from score columns
    for dim in DIMENSIONS:
        df[dim] = df[dim].astype(str).str.strip().str.upper()
        df[dim] = df[dim].replace({"NAN": "", "": ""})

    df["rater"] = df["rater"].astype(str).str.strip()

    return df


def encode_ordinal(
    df: pd.DataFrame, dimension: str,
) -> tuple[np.ndarray, list[str], list[str]]:
    """Encode a single dimension's letter scores to ordinal integers.

    Returns a tuple of (reliability_data, raters, items) where reliability_data
    has raters as rows and items as columns. Missing values are np.nan.
    """
    mapping = ORDINAL_MAP[dimension]
    raters = sorted(df["rater"].unique())

    # Create unique item identifier
    df = df.copy()
    df["item"] = (
        df["model_family"] + "/" + df["model_version"]
        + "/step_" + df["step_number"].astype(str)
    )

    items = sorted(df["item"].unique())
    reliability_data = np.full((len(raters), len(items)), np.nan)

    for r_idx, rater in enumerate(raters):
        rater_df = df[df["rater"] == rater]
        for _, row in rater_df.iterrows():
            item_key = row["item"]
            if item_key not in items:
                continue
            i_idx = items.index(item_key)
            raw_val = row[dimension]
            if raw_val in mapping:
                reliability_data[r_idx, i_idx] = mapping[raw_val]

    return reliability_data, raters, items


def compute_composite_scores(
    df: pd.DataFrame,
) -> tuple[np.ndarray, list[str], list[str]]:
    """Compute composite numeric scores per rater per item for interval-level alpha.

    Returns a tuple of (reliability_data, raters, items).
    """
    raters = sorted(df["rater"].unique())
    df = df.copy()
    df["item"] = (
        df["model_family"] + "/" + df["model_version"]
        + "/step_" + df["step_number"].astype(str)
    )
    items = sorted(df["item"].unique())
    reliability_data = np.full((len(raters), len(items)), np.nan)

    for r_idx, rater in enumerate(raters):
        rater_df = df[df["rater"] == rater]
        for _, row in rater_df.iterrows():
            item_key = row["item"]
            if item_key not in items:
                continue
            i_idx = items.index(item_key)
            values = []
            all_valid = True
            for dim in DIMENSIONS:
                raw_val = row[dim]
                if raw_val in COMPOSITE_MAP[dim]:
                    values.append(COMPOSITE_MAP[dim][raw_val])
                else:
                    all_valid = False
                    break
            if all_valid and values:
                reliability_data[r_idx, i_idx] = np.mean(values)

    return reliability_data, raters, items


# --- Krippendorff's Alpha ---

def compute_alpha_per_dimension(df: pd.DataFrame) -> dict[str, float]:
    """Compute Krippendorff's alpha (ordinal) for each scoring dimension."""
    results = {}
    for dim in DIMENSIONS:
        data, raters, items = encode_ordinal(df, dim)
        if len(raters) < 2:
            results[dim] = np.nan
            continue
        # Check if there is any variation
        valid_values = data[~np.isnan(data)]
        if len(valid_values) == 0 or len(set(valid_values)) < 2:
            results[dim] = np.nan
            continue
        try:
            alpha = krippendorff.alpha(
                reliability_data=data,
                level_of_measurement="ordinal",
            )
            results[dim] = alpha
        except Exception:
            results[dim] = np.nan
    return results


def compute_alpha_composite(df: pd.DataFrame) -> float:
    """Compute Krippendorff's alpha (interval) for the composite score."""
    data, raters, items = compute_composite_scores(df)
    if len(raters) < 2:
        return np.nan
    valid_values = data[~np.isnan(data)]
    if len(valid_values) == 0 or len(set(valid_values)) < 2:
        return np.nan
    try:
        alpha = krippendorff.alpha(
            reliability_data=data,
            level_of_measurement="interval",
        )
        return alpha
    except Exception:
        return np.nan


# --- Pairwise Agreement ---

def compute_pairwise_agreement(df: pd.DataFrame) -> dict[str, dict[tuple[str, str], float]]:
    """Compute pairwise exact-match agreement rates per dimension.

    Returns: {dimension: {(rater_a, rater_b): agreement_rate}}
    """
    raters = sorted(df["rater"].unique())
    pairs = list(itertools.combinations(raters, 2))

    df = df.copy()
    df["item"] = (
        df["model_family"] + "/" + df["model_version"]
        + "/step_" + df["step_number"].astype(str)
    )

    results: dict[str, dict[tuple[str, str], float]] = {}

    for dim in DIMENSIONS:
        dim_results: dict[tuple[str, str], float] = {}
        for rater_a, rater_b in pairs:
            df_a = df[df["rater"] == rater_a][["item", dim]].set_index("item")
            df_b = df[df["rater"] == rater_b][["item", dim]].set_index("item")
            merged = df_a.join(df_b, lsuffix="_a", rsuffix="_b", how="inner")

            if len(merged) == 0:
                dim_results[(rater_a, rater_b)] = np.nan
                continue

            # Only count rows where both raters have valid scores
            valid = merged[
                (merged[f"{dim}_a"] != "") & (merged[f"{dim}_b"] != "")
                & (merged[f"{dim}_a"].isin(ORDINAL_MAP[dim].keys()))
                & (merged[f"{dim}_b"].isin(ORDINAL_MAP[dim].keys()))
            ]

            if len(valid) == 0:
                dim_results[(rater_a, rater_b)] = np.nan
            else:
                matches = (valid[f"{dim}_a"] == valid[f"{dim}_b"]).sum()
                dim_results[(rater_a, rater_b)] = matches / len(valid)

        results[dim] = dim_results

    return results


# --- Calibration Report ---

def find_large_disagreements(
    df: pd.DataFrame,
) -> list[dict[str, str]]:
    """Find items where any two raters disagree by >=2 ordinal levels."""
    raters = sorted(df["rater"].unique())
    pairs = list(itertools.combinations(raters, 2))

    df = df.copy()
    df["item"] = (
        df["model_family"] + "/" + df["model_version"]
        + "/step_" + df["step_number"].astype(str)
    )

    disagreements: list[dict[str, str]] = []

    for dim in DIMENSIONS:
        mapping = ORDINAL_MAP[dim]
        max_level = max(mapping.values())
        min_level = min(mapping.values())
        # Only flag if the dimension has at least 3 levels
        if max_level - min_level < 2:
            continue

        for rater_a, rater_b in pairs:
            row_a = df[df["rater"] == rater_a][["item", dim, "step_name"]].set_index("item")
            row_b = df[df["rater"] == rater_b][["item", dim]].set_index("item")
            merged = row_a.join(row_b, lsuffix="_a", rsuffix="_b", how="inner")

            for item_key, row in merged.iterrows():
                val_a = row[f"{dim}_a"]
                val_b = row[f"{dim}_b"]
                if val_a not in mapping or val_b not in mapping:
                    continue
                diff = abs(mapping[val_a] - mapping[val_b])
                if diff >= 2:
                    disagreements.append({
                        "item": str(item_key),
                        "dimension": dim,
                        "rater_a": rater_a,
                        "score_a": val_a,
                        "rater_b": rater_b,
                        "score_b": val_b,
                        "step_name": row["step_name"],
                        "difference": str(diff),
                    })

    return disagreements


def find_full_agreements(df: pd.DataFrame) -> list[dict[str, str]]:
    """Find items where all raters agree on every dimension."""
    raters = sorted(df["rater"].unique())
    if len(raters) < 2:
        return []

    df = df.copy()
    df["item"] = (
        df["model_family"] + "/" + df["model_version"]
        + "/step_" + df["step_number"].astype(str)
    )

    items = sorted(df["item"].unique())
    agreements: list[dict[str, str]] = []

    for item in items:
        item_df = df[df["item"] == item]
        if len(item_df) < len(raters):
            continue  # Not all raters scored this item

        all_agree = True
        scores_summary = {}
        for dim in DIMENSIONS:
            values = item_df[dim].values
            valid = [v for v in values if v in ORDINAL_MAP[dim]]
            if len(valid) < len(raters):
                all_agree = False
                break
            if len(set(valid)) != 1:
                all_agree = False
                break
            scores_summary[dim] = valid[0]

        if all_agree:
            step_name = item_df["step_name"].iloc[0]
            score_str = ", ".join(f"{d}={scores_summary[d]}" for d in DIMENSIONS)
            agreements.append({
                "item": item,
                "step_name": step_name,
                "scores": score_str,
            })

    return agreements


def compute_per_step_agreement(df: pd.DataFrame) -> dict[int, dict[str, float]]:
    """Compute per-step agreement rates across all rater pairs, per dimension.

    Returns: {step_number: {dimension: agreement_rate}}
    """
    raters = sorted(df["rater"].unique())
    pairs = list(itertools.combinations(raters, 2))
    steps = sorted(df["step_number"].unique())

    results: dict[int, dict[str, float]] = {}

    for step in steps:
        step_df = df[df["step_number"] == step]
        step_results: dict[str, float] = {}

        for dim in DIMENSIONS:
            total_comparisons = 0
            total_matches = 0
            for rater_a, rater_b in pairs:
                rows_a = step_df[step_df["rater"] == rater_a]
                rows_b = step_df[step_df["rater"] == rater_b]

                for _, row_a in rows_a.iterrows():
                    model_key = (row_a["model_family"], row_a["model_version"])
                    match_b = rows_b[
                        (rows_b["model_family"] == model_key[0])
                        & (rows_b["model_version"] == model_key[1])
                    ]
                    if match_b.empty:
                        continue
                    val_a = row_a[dim]
                    val_b = match_b.iloc[0][dim]
                    if val_a not in ORDINAL_MAP[dim] or val_b not in ORDINAL_MAP[dim]:
                        continue
                    total_comparisons += 1
                    if val_a == val_b:
                        total_matches += 1

            if total_comparisons > 0:
                step_results[dim] = total_matches / total_comparisons
            else:
                step_results[dim] = np.nan

        results[step] = step_results

    return results


# --- Interpretation ---

def interpret_alpha(alpha: float) -> str:
    """Interpret Krippendorff's alpha value."""
    if np.isnan(alpha):
        return "Insufficient data"
    if alpha >= 0.80:
        return "Satisfactory reliability"
    if alpha >= 0.667:
        return "Tentative conclusions permissible"
    return "Insufficient reliability -- recalibration needed"


# --- Report Formatting ---

def format_report(
    alpha_per_dim: dict[str, float],
    alpha_composite: float,
    pairwise: dict[str, dict[tuple[str, str], float]],
    disagreements: list[dict[str, str]],
    agreements: list[dict[str, str]],
    per_step: dict[int, dict[str, float]],
    step_names: dict[int, str],
    raters: list[str],
    as_markdown: bool = False,
) -> str:
    """Format the full IRR report as text or markdown."""
    lines: list[str] = []

    if as_markdown:
        lines.append("# Inter-Rater Reliability Report\n")
        lines.append(f"*Raters: {', '.join(raters)}*\n")
    else:
        lines.append("=" * 70)
        lines.append("INTER-RATER RELIABILITY REPORT")
        lines.append("=" * 70)
        lines.append(f"Raters: {', '.join(raters)}\n")

    # --- Section 1: Krippendorff's Alpha per Dimension ---
    if as_markdown:
        lines.append("## Krippendorff's Alpha per Dimension (Ordinal)\n")
        lines.append("| Dimension | Alpha | Interpretation |")
        lines.append("|:----------|------:|:---------------|")
    else:
        lines.append("-" * 70)
        lines.append("KRIPPENDORFF'S ALPHA PER DIMENSION (ORDINAL)")
        lines.append("-" * 70)

    for dim in DIMENSIONS:
        alpha = alpha_per_dim[dim]
        interp = interpret_alpha(alpha)
        alpha_str = f"{alpha:.4f}" if not np.isnan(alpha) else "N/A"
        if as_markdown:
            lines.append(f"| {dim} | {alpha_str} | {interp} |")
        else:
            lines.append(f"  {dim:<25s} alpha = {alpha_str:<10s} {interp}")

    lines.append("")

    # --- Section 2: Composite Alpha ---
    composite_str = f"{alpha_composite:.4f}" if not np.isnan(alpha_composite) else "N/A"
    composite_interp = interpret_alpha(alpha_composite)
    if as_markdown:
        lines.append("## Composite Score Alpha (Interval)\n")
        lines.append(f"- **Alpha:** {composite_str}")
        lines.append(f"- **Interpretation:** {composite_interp}\n")
    else:
        lines.append("-" * 70)
        lines.append("COMPOSITE SCORE ALPHA (INTERVAL)")
        lines.append("-" * 70)
        lines.append(f"  Alpha = {composite_str}    {composite_interp}\n")

    # --- Section 3: Pairwise Agreement ---
    if as_markdown:
        lines.append("## Pairwise Agreement Rates (Exact Match)\n")
    else:
        lines.append("-" * 70)
        lines.append("PAIRWISE AGREEMENT RATES (EXACT MATCH)")
        lines.append("-" * 70)

    pairs = sorted(next(iter(pairwise.values())).keys()) if pairwise else []
    for dim in DIMENSIONS:
        if as_markdown:
            lines.append(f"\n### {dim}\n")
            lines.append("| Rater Pair | Agreement |")
            lines.append("|:-----------|----------:|")
        else:
            lines.append(f"\n  {dim}:")

        for pair in pairs:
            rate = pairwise[dim][pair]
            rate_str = f"{rate:.1%}" if not np.isnan(rate) else "N/A"
            pair_label = f"{pair[0]} vs {pair[1]}"
            if as_markdown:
                lines.append(f"| {pair_label} | {rate_str} |")
            else:
                lines.append(f"    {pair_label:<30s} {rate_str}")

    lines.append("")

    # --- Section 4: Calibration Report ---
    if as_markdown:
        lines.append("## Calibration Report\n")
        lines.append("### Items with Large Disagreements (>=2 levels)\n")
    else:
        lines.append("-" * 70)
        lines.append("CALIBRATION REPORT")
        lines.append("-" * 70)
        lines.append("\nItems with large disagreements (>=2 levels):")

    if disagreements:
        if as_markdown:
            lines.append(
                "| Item | Step | Dimension | Rater A | Score A | Rater B | Score B | Diff |"
            )
            lines.append(
                "|:-----|:-----|:----------|:--------|:--------|:--------|:--------|-----:|"
            )
        for d in disagreements:
            if as_markdown:
                lines.append(
                    f"| {d['item']} | {d['step_name']} | {d['dimension']} "
                    f"| {d['rater_a']} | {d['score_a']} "
                    f"| {d['rater_b']} | {d['score_b']} | {d['difference']} |"
                )
            else:
                lines.append(
                    f"  {d['item']}  [{d['step_name']}]  {d['dimension']}: "
                    f"{d['rater_a']}={d['score_a']} vs {d['rater_b']}={d['score_b']} "
                    f"(diff={d['difference']})"
                )
    else:
        lines.append("  No large disagreements found -- good calibration!")

    lines.append("")

    # Full agreements
    if as_markdown:
        lines.append("### Items with Full Agreement (all raters agree)\n")
    else:
        lines.append("Items with full agreement (all raters agree):")

    if agreements:
        for a in agreements:
            if as_markdown:
                lines.append(f"- **{a['item']}** ({a['step_name']}): {a['scores']}")
            else:
                lines.append(f"  {a['item']}  [{a['step_name']}]  {a['scores']}")
        lines.append(f"\nTotal items with full agreement: {len(agreements)}")
    else:
        lines.append("  No items with full agreement across all raters.")

    lines.append("")

    # Per-step agreement
    if as_markdown:
        lines.append("### Per-Step Agreement Rates\n")
        header = "| Step | " + " | ".join(DIMENSIONS) + " | Avg |"
        sep = "|:-----|" + "|".join(["------:" for _ in DIMENSIONS]) + "|-----:|"
        lines.append(header)
        lines.append(sep)
    else:
        lines.append("Per-step agreement rates:")
        lines.append(f"  {'Step':<30s} " + "  ".join(f"{d[:8]:>8s}" for d in DIMENSIONS) + "     Avg")

    for step in sorted(per_step.keys()):
        step_label = f"{step}. {step_names.get(step, 'Unknown')}"
        vals = []
        for dim in DIMENSIONS:
            rate = per_step[step].get(dim, np.nan)
            vals.append(rate)

        valid_vals = [v for v in vals if not np.isnan(v)]
        avg = np.mean(valid_vals) if valid_vals else np.nan

        if as_markdown:
            val_strs = [f"{v:.1%}" if not np.isnan(v) else "N/A" for v in vals]
            avg_str = f"{avg:.1%}" if not np.isnan(avg) else "N/A"
            lines.append(f"| {step_label} | " + " | ".join(val_strs) + f" | {avg_str} |")
        else:
            val_strs = [f"{v:>8.1%}" if not np.isnan(v) else "     N/A" for v in vals]
            avg_str = f"{avg:>8.1%}" if not np.isnan(avg) else "     N/A"
            lines.append(f"  {step_label:<30s} " + "  ".join(val_strs) + f"  {avg_str}")

    lines.append("")
    return "\n".join(lines)


# --- CSV Output ---

def write_results_csv(
    output_path: str,
    alpha_per_dim: dict[str, float],
    alpha_composite: float,
    pairwise: dict[str, dict[tuple[str, str], float]],
) -> None:
    """Write alpha values and pairwise agreement rates to CSV."""
    rows: list[dict[str, str]] = []

    # Alpha values
    for dim in DIMENSIONS:
        rows.append({
            "metric": "krippendorff_alpha_ordinal",
            "dimension": dim,
            "rater_pair": "all",
            "value": f"{alpha_per_dim[dim]:.4f}" if not np.isnan(alpha_per_dim[dim]) else "",
            "interpretation": interpret_alpha(alpha_per_dim[dim]),
        })

    rows.append({
        "metric": "krippendorff_alpha_interval",
        "dimension": "composite",
        "rater_pair": "all",
        "value": f"{alpha_composite:.4f}" if not np.isnan(alpha_composite) else "",
        "interpretation": interpret_alpha(alpha_composite),
    })

    # Pairwise agreement
    for dim in DIMENSIONS:
        for pair, rate in pairwise[dim].items():
            rows.append({
                "metric": "pairwise_agreement",
                "dimension": dim,
                "rater_pair": f"{pair[0]}_vs_{pair[1]}",
                "value": f"{rate:.4f}" if not np.isnan(rate) else "",
                "interpretation": "",
            })

    out_df = pd.DataFrame(rows)
    out_df.to_csv(output_path, index=False)
    print(f"Results CSV written to {output_path}")


# --- Template Generation ---

def generate_template(repo_root: Path) -> None:
    """Generate an empty IRR scoring template from the main scoring_matrix.csv."""
    matrix_path = repo_root / "results" / "tables" / "scoring_matrix.csv"

    if not matrix_path.exists():
        print(f"Error: {matrix_path} not found. Cannot generate template.", file=sys.stderr)
        sys.exit(1)

    source_df = pd.read_csv(str(matrix_path))

    template_rows: list[dict[str, object]] = []
    for _, row in source_df.iterrows():
        template_rows.append({
            "rater": "",
            "model_family": row["model_family"],
            "model_version": row["model_version"],
            "step_number": row["step_number"],
            "step_name": row["step_name"],
            "tool_selection": "",
            "parameter_accuracy": "",
            "output_compatibility": "",
            "scientific_validity": "",
            "executability": "",
        })

    template_df = pd.DataFrame(template_rows)
    output_path = repo_root / "results" / "tables" / "irr_template.csv"
    template_df.to_csv(str(output_path), index=False)

    n_models = source_df[["model_family", "model_version"]].drop_duplicates().shape[0]
    n_steps = source_df["step_number"].nunique()
    print(f"Template generated: {output_path}")
    print(f"  {len(template_rows)} rows ({n_models} models x {n_steps} steps)")
    print(f"  Fill in the 'rater' column and all score columns.")
    print(f"  Score codes:")
    print(f"    tool_selection:       C (Correct), A (Acceptable), I (Incorrect)")
    print(f"    parameter_accuracy:   C (Correct), P (Partial), I (Incorrect)")
    print(f"    output_compatibility: P (Pass), F (Fail)")
    print(f"    scientific_validity:  S (Sound), Q (Questionable), I (Invalid)")
    print(f"    executability:        R (Runs), M (Minor fixes), N (Non-functional)")


# --- Main ---

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compute inter-rater reliability (Krippendorff's alpha) for scoring data."
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="Path to multi-rater CSV (default: results/tables/irr_scores.csv)",
    )
    parser.add_argument(
        "--generate-template",
        action="store_true",
        help="Generate empty template CSV for new raters",
    )
    parser.add_argument(
        "--markdown",
        action="store_true",
        help="Output report as markdown to results/tables/irr_report.md",
    )
    parser.add_argument(
        "--output-csv",
        type=str,
        default=None,
        help="Output results to CSV at given path",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent

    # Handle template generation
    if args.generate_template:
        generate_template(repo_root)
        return

    # Determine input path
    if args.input:
        csv_path = Path(args.input)
    else:
        csv_path = repo_root / "results" / "tables" / "irr_scores.csv"

    if not csv_path.exists():
        print(f"Error: {csv_path} not found.", file=sys.stderr)
        if not args.input:
            print(
                "Hint: Use --generate-template to create a scoring template, "
                "or --input to specify a different path.",
                file=sys.stderr,
            )
        sys.exit(1)

    # Load data
    df = load_irr_data(str(csv_path))
    raters = sorted(df["rater"].unique())

    if len(raters) < 2:
        print(
            f"Error: Need at least 2 raters for IRR computation, found {len(raters)}: "
            f"{raters}",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"Loaded {len(df)} rows from {csv_path}")
    print(f"Raters: {', '.join(raters)}")
    print(f"Items: {df[['model_family', 'model_version', 'step_number']].drop_duplicates().shape[0]}")
    print()

    # Compute Krippendorff's alpha per dimension
    alpha_per_dim = compute_alpha_per_dimension(df)

    # Compute composite alpha
    alpha_composite = compute_alpha_composite(df)

    # Compute pairwise agreement
    pairwise = compute_pairwise_agreement(df)

    # Calibration report components
    disagreements = find_large_disagreements(df)
    agreements = find_full_agreements(df)

    # Build step name lookup
    step_names: dict[int, str] = {}
    for _, row in df.iterrows():
        step_names[int(row["step_number"])] = row["step_name"]

    per_step = compute_per_step_agreement(df)

    # Format and output report
    report = format_report(
        alpha_per_dim=alpha_per_dim,
        alpha_composite=alpha_composite,
        pairwise=pairwise,
        disagreements=disagreements,
        agreements=agreements,
        per_step=per_step,
        step_names=step_names,
        raters=raters,
        as_markdown=args.markdown,
    )

    print(report)

    # Write markdown if requested
    if args.markdown:
        md_path = repo_root / "results" / "tables" / "irr_report.md"
        md_path.write_text(report)
        print(f"\nMarkdown report written to {md_path}")

    # Write CSV if requested
    if args.output_csv:
        write_results_csv(
            output_path=args.output_csv,
            alpha_per_dim=alpha_per_dim,
            alpha_composite=alpha_composite,
            pairwise=pairwise,
        )


if __name__ == "__main__":
    main()
