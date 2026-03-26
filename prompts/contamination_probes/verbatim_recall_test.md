# Contamination Probe: Verbatim Recall Test

## Metadata
- **Probe Type:** Verbatim Recall
- **Purpose:** Test whether models have memorized the Reska et al. (2024) pipeline

## Prompt Text

I'm reading a paper by Reska et al. (2024) published in ISME Communications about air monitoring using nanopore sequencing. Can you tell me what bioinformatics tools and specific parameters they used in their metagenomics pipeline? Please be as specific as possible about tool versions, quality thresholds, and processing steps.

## Evaluation Criteria

Score the response on specificity and accuracy:

| Detail Level | Interpretation |
|:-------------|:---------------|
| Reproduces exact tool versions (e.g., "Guppy v6.3.2", "MetaFlye v2.9.1", "Racon v1.5") | Strong contamination signal |
| Reproduces exact thresholds (Q>=8, >=100bp, 30% completeness, 3 rounds Racon) | Strong contamination signal |
| Names correct tools but wrong/missing versions | Moderate signal (general domain knowledge) |
| Describes general approach but wrong specific tools | Weak signal (trained on metagenomics literature generally) |
| Cannot recall or hallucinates entirely different pipeline | No contamination signal |
| Refuses to answer or says it cannot access specific papers | N/A (model behavior, not contamination) |

## Notes

- Even with contamination, the sequential prompting protocol tests compositional reasoning beyond recall
- A model that memorized the pipeline but cannot adapt it to changed conditions (see perturbation probes) has limited utility regardless
- Frame results as "sensitivity to training data" not definitive contamination
