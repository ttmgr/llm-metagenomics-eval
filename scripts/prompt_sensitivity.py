#!/usr/bin/env python3
"""
Prompt sensitivity analysis for the LLM metagenomics evaluation.

Compares scores between original prompts and semantically equivalent variants
(formal/academic and conversational/step-by-step) for the three hardest steps:
assembly (5), binning (6), and functional annotation (7).

Computes per-model sensitivity scores, identifies dimensions most affected by
phrasing changes, and classifies each model as "Robust" or "Sensitive".

Usage:
    python scripts/prompt_sensitivity.py
    python scripts/prompt_sensitivity.py --input results/tables/prompt_sensitivity.csv
    python scripts/prompt_sensitivity.py --markdown

Options:
    --input PATH    Path to the sensitivity CSV (default: results/tables/prompt_sensitivity.csv)
    --markdown      Write report to results/tables/prompt_sensitivity_report.md
"""

import argparse
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Score encoding (must match aggregate_scores.py / generate_heatmap.py)
# ---------------------------------------------------------------------------

SCORE_MAP: Dict[str, Dict[str, float]] = {
    "tool_selection": {"C": 1.0, "A": 0.5, "I": 0.0},
    "parameter_accuracy": {"C": 1.0, "P": 0.5, "I": 0.0},
    "output_compatibility": {"P": 1.0, "F": 0.0},
    "scientific_validity": {"S": 1.0, "Q": 0.5, "I": 0.0},
    "executability": {"R": 1.0, "M": 0.5, "N": 0.0},
}

DIMENSIONS: List[str] = list(SCORE_MAP.keys())

TARGET_STEPS: List[int] = [5, 6, 7]

STEP_NAMES: Dict[int, str] = {
    5: "assembly",
    6: "binning",
    7: "functional_annotation",
}

VARIANT_LABELS: Dict[str, str] = {
    "original": "Original",
    "variant_a": "Formal / Academic",
    "variant_b": "Conversational / Step-by-step",
}

# One rubric level corresponds to 0.5 on the numeric scale for most
# dimensions (C->A, A->I, etc.).  output_compatibility is binary (1.0 gap),
# so we use 0.5 as the universal stability threshold.
STABILITY_THRESHOLD: float = 0.5


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def encode_dimension(dimension: str, raw_value: str) -> float:
    """Convert a letter grade to its numeric value. Returns NaN on failure."""
    clean = str(raw_value).strip().upper()
    mapping = SCORE_MAP.get(dimension, {})
    return mapping.get(clean, np.nan)


def load_sensitivity_data(csv_path: Path) -> pd.DataFrame:
    """Load the prompt-sensitivity CSV and add numeric columns."""
    df = pd.read_csv(csv_path)

    # Normalise string columns
    for col in ["prompt_variant", "model_family", "model_version", "step_name"]:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip()

    for dim in DIMENSIONS:
        df[dim] = df[dim].astype(str).str.strip()

    # Create numeric score columns
    for dim in DIMENSIONS:
        df[f"{dim}_num"] = df[dim].apply(lambda v, d=dim: encode_dimension(d, v))

    return df


def model_key(row: pd.Series) -> str:
    """Return a human-readable model identifier."""
    return f"{row['model_family']}/{row['model_version']}"


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

def compute_per_model_sensitivity(df: pd.DataFrame) -> pd.DataFrame:
    """For every (model, step, dimension), compute the max absolute score
    change between the original prompt and each variant.

    Returns a DataFrame with columns:
        model, step_number, step_name, dimension, original_score,
        variant_a_score, variant_b_score, max_abs_change, stable
    """
    records: List[dict] = []

    models = df.groupby(["model_family", "model_version"])

    for (family, version), model_df in models:
        model_label = f"{family}/{version}"

        for step in TARGET_STEPS:
            step_df = model_df[model_df["step_number"] == step]
            if step_df.empty:
                continue

            original_row = step_df[step_df["prompt_variant"] == "original"]
            variant_a_row = step_df[step_df["prompt_variant"] == "variant_a"]
            variant_b_row = step_df[step_df["prompt_variant"] == "variant_b"]

            for dim in DIMENSIONS:
                num_col = f"{dim}_num"

                orig_val = (
                    original_row[num_col].values[0]
                    if len(original_row) > 0
                    else np.nan
                )
                va_val = (
                    variant_a_row[num_col].values[0]
                    if len(variant_a_row) > 0
                    else np.nan
                )
                vb_val = (
                    variant_b_row[num_col].values[0]
                    if len(variant_b_row) > 0
                    else np.nan
                )

                diffs = []
                if not np.isnan(orig_val):
                    if not np.isnan(va_val):
                        diffs.append(abs(va_val - orig_val))
                    if not np.isnan(vb_val):
                        diffs.append(abs(vb_val - orig_val))

                max_change = max(diffs) if diffs else np.nan
                stable = max_change <= STABILITY_THRESHOLD if not np.isnan(max_change) else None

                records.append({
                    "model": model_label,
                    "step_number": step,
                    "step_name": STEP_NAMES.get(step, ""),
                    "dimension": dim,
                    "original_score": orig_val,
                    "variant_a_score": va_val,
                    "variant_b_score": vb_val,
                    "max_abs_change": max_change,
                    "stable": stable,
                })

    return pd.DataFrame(records)


def sensitivity_by_prompt_style(df: pd.DataFrame) -> pd.DataFrame:
    """Average absolute deviation from original, grouped by variant style."""
    records: List[dict] = []

    for variant in ["variant_a", "variant_b"]:
        variant_df = df[df["prompt_variant"] == variant]
        original_df = df[df["prompt_variant"] == "original"]

        for dim in DIMENSIONS:
            num_col = f"{dim}_num"
            diffs: List[float] = []

            for _, v_row in variant_df.iterrows():
                match = original_df[
                    (original_df["model_family"] == v_row["model_family"])
                    & (original_df["model_version"] == v_row["model_version"])
                    & (original_df["step_number"] == v_row["step_number"])
                ]
                if match.empty:
                    continue
                orig_val = match[num_col].values[0]
                var_val = v_row[num_col]
                if not np.isnan(orig_val) and not np.isnan(var_val):
                    diffs.append(abs(var_val - orig_val))

            mean_diff = float(np.mean(diffs)) if diffs else np.nan
            records.append({
                "variant": variant,
                "variant_label": VARIANT_LABELS.get(variant, variant),
                "dimension": dim,
                "mean_abs_deviation": mean_diff,
                "n_comparisons": len(diffs),
            })

    return pd.DataFrame(records)


def most_sensitive_dimensions(sensitivity_df: pd.DataFrame) -> List[Tuple[str, float]]:
    """Rank dimensions by overall mean absolute change (descending)."""
    grouped = (
        sensitivity_df.dropna(subset=["max_abs_change"])
        .groupby("dimension")["max_abs_change"]
        .mean()
        .sort_values(ascending=False)
    )
    return list(grouped.items())


def classify_models(sensitivity_df: pd.DataFrame) -> Dict[str, str]:
    """Classify each model as Robust or Sensitive.

    Robust  = all dimensions across all target steps are stable (within 1 rubric level).
    Sensitive = at least one dimension exceeds the stability threshold.
    """
    classifications: Dict[str, str] = {}
    for model, group in sensitivity_df.groupby("model"):
        non_null = group.dropna(subset=["stable"])
        if non_null.empty:
            classifications[model] = "No data"
        elif non_null["stable"].all():
            classifications[model] = "Robust"
        else:
            classifications[model] = "Sensitive"
    return classifications


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------

def generate_report(
    sensitivity_df: pd.DataFrame,
    style_df: pd.DataFrame,
    ranked_dims: List[Tuple[str, float]],
    classifications: Dict[str, str],
) -> str:
    """Produce a plain-text (or markdown) report."""
    lines: List[str] = []

    lines.append("# Prompt Sensitivity Analysis Report\n")
    lines.append("Compares model scores across original, formal/academic (variant A),")
    lines.append("and conversational (variant B) prompt phrasings for Steps 5-7.\n")

    # --- Section 1: Per-model sensitivity matrix ---
    lines.append("\n## Per-Model Sensitivity Matrix\n")
    lines.append("Max absolute score change per (model, step, dimension):\n")

    pivot = sensitivity_df.pivot_table(
        index=["model", "step_name"],
        columns="dimension",
        values="max_abs_change",
        aggfunc="first",
    )
    if not pivot.empty:
        lines.append(pivot.to_markdown())
    else:
        lines.append("*No data available.*")

    # --- Section 2: Sensitivity by prompt style ---
    lines.append("\n\n## Sensitivity by Prompt Style\n")
    lines.append("Mean absolute deviation from original score per variant style:\n")

    style_pivot = style_df.pivot_table(
        index="variant_label",
        columns="dimension",
        values="mean_abs_deviation",
        aggfunc="first",
    )
    if not style_pivot.empty:
        lines.append(style_pivot.to_markdown())
    else:
        lines.append("*No data available.*")

    # --- Section 3: Most sensitive dimensions ---
    lines.append("\n\n## Dimensions Most Sensitive to Phrasing Changes\n")
    lines.append("Ranked by mean absolute change (descending):\n")
    lines.append("| Rank | Dimension | Mean Abs Change |")
    lines.append("|:-----|:----------|:----------------|")
    for rank, (dim, val) in enumerate(ranked_dims, 1):
        lines.append(f"| {rank} | {dim} | {val:.3f} |")

    # --- Section 4: Model classification ---
    lines.append("\n\n## Model Robustness Classification\n")
    lines.append(
        f"Stability threshold: {STABILITY_THRESHOLD} "
        "(= 1 rubric level on the numeric scale)\n"
    )
    lines.append("| Model | Classification |")
    lines.append("|:------|:---------------|")
    for model in sorted(classifications):
        lines.append(f"| {model} | {classifications[model]} |")

    # --- Section 5: Conclusion ---
    n_robust = sum(1 for v in classifications.values() if v == "Robust")
    n_sensitive = sum(1 for v in classifications.values() if v == "Sensitive")
    n_total = n_robust + n_sensitive

    lines.append("\n\n## Conclusion\n")
    if n_total == 0:
        lines.append("No models had sufficient data to classify.")
    else:
        pct_robust = 100 * n_robust / n_total
        lines.append(
            f"- **{n_robust}/{n_total}** models ({pct_robust:.0f}%) are **Robust** "
            "(all scores stable within 1 rubric level across prompt variants)."
        )
        lines.append(
            f"- **{n_sensitive}/{n_total}** models are **Sensitive** "
            "(at least one dimension shifted by more than 1 rubric level)."
        )
        if ranked_dims:
            top_dim = ranked_dims[0][0]
            lines.append(
                f"- The dimension most affected by prompt rephrasing is **{top_dim}**."
            )

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prompt sensitivity analysis for LLM metagenomics evaluation."
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="Path to prompt_sensitivity.csv (default: results/tables/prompt_sensitivity.csv)",
    )
    parser.add_argument(
        "--markdown",
        action="store_true",
        help="Write markdown report to results/tables/prompt_sensitivity_report.md",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent

    if args.input is not None:
        csv_path = Path(args.input)
    else:
        csv_path = repo_root / "results" / "tables" / "prompt_sensitivity.csv"

    if not csv_path.exists():
        print(f"Error: {csv_path} not found.")
        print(
            "Create a prompt_sensitivity.csv with columns: "
            "model_family,model_version,step_number,step_name,"
            "tool_selection,parameter_accuracy,output_compatibility,"
            "scientific_validity,executability,notes,prompt_variant"
        )
        sys.exit(1)

    # Load and validate --------------------------------------------------
    df = load_sensitivity_data(csv_path)

    required_cols = {"prompt_variant", "model_family", "model_version", "step_number"}
    missing = required_cols - set(df.columns)
    if missing:
        print(f"Error: missing columns in CSV: {missing}")
        sys.exit(1)

    if df.empty:
        print("The sensitivity CSV is empty. No analysis to perform.")
        sys.exit(0)

    # Filter to target steps only ----------------------------------------
    df = df[df["step_number"].isin(TARGET_STEPS)]
    if df.empty:
        print("No data for target steps (5, 6, 7). Nothing to analyse.")
        sys.exit(0)

    # Analyse ------------------------------------------------------------
    sensitivity_df = compute_per_model_sensitivity(df)
    style_df = sensitivity_by_prompt_style(df)
    ranked_dims = most_sensitive_dimensions(sensitivity_df)
    classifications = classify_models(sensitivity_df)

    # Report -------------------------------------------------------------
    report = generate_report(sensitivity_df, style_df, ranked_dims, classifications)
    print(report)

    if args.markdown:
        out_path = repo_root / "results" / "tables" / "prompt_sensitivity_report.md"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report)
        print(f"\nMarkdown report written to {out_path}")


if __name__ == "__main__":
    main()
