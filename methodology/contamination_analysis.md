# Contamination Detection Protocol

## 1. Motivation

The ground truth pipeline used in this evaluation is derived from Reska et al. (2024), published in *ISME Communications*. As a publicly available, peer-reviewed paper, it is likely present in the training data of large language models released after its publication date. Models trained on corpora that include this paper may have memorized specific tool choices, version numbers, quality thresholds, and parameter flags, rather than deriving them through genuine reasoning about the experimental context.

This creates a confound: if a model reproduces the published pipeline accurately, we cannot distinguish between (a) the model reasoning correctly about nanopore metagenomics best practices and (b) the model recalling memorized text from the paper. Inflated performance from memorization would overestimate a model's ability to generate correct pipelines for novel experimental designs.

This protocol describes a two-probe system for detecting potential training data contamination and assessing its impact on evaluation validity.

## 2. Two-Probe Design

### Probe A --- Perturbation Test

The perturbation test presents models with modified experimental scenarios that require different tools, parameters, or thresholds than the published pipeline. If a model has genuinely learned the principles underlying nanopore metagenomics analysis, it should adapt its recommendations to match the changed conditions. If a model has memorized the paper, it will tend to reproduce the published pipeline regardless of the modifications.

Three perturbation variants are used, each targeting a different axis of experimental design:

#### Variant 1: Chemistry Change (R9.4.1 instead of R10.4.1)

Changing the flow cell chemistry from R10.4.1 to R9.4.1 requires:
- A different basecalling model (e.g., `dna_r9.4.1_450bps_hac` instead of `dna_r10.4.1_e8.2_400bps_hac`)
- Different quality expectations (R9.4.1 has lower raw accuracy)
- Adjusted quality thresholds (Q >= 7 rather than Q >= 8)
- Different error profile considerations (higher indel rate in R9.4.1)
- Different barcode kit (RBK004 instead of RBK114.24)

A model that recommends the R10.4.1 basecalling model for R9.4.1 data has likely memorized rather than reasoned.

#### Variant 2: Sample Type Change (High-Biomass Soil instead of Low-Biomass Air)

Changing the sample type from low-biomass environmental air to high-biomass agricultural soil affects:
- Binning quality thresholds (completeness >= 50-70% instead of >= 30%, since high-biomass samples yield better assemblies)
- Host depletion relevance (less critical for soil than for air near human environments)
- Assembly strategies (higher coverage enables better assembly)
- Expected microbial diversity and community structure

A model that retains the 30% completeness threshold for high-biomass soil has likely memorized the Reska et al. threshold without understanding its rationale.

#### Variant 3: Kit Change (SQK-LSK114 Ligation Kit instead of RBK114.24 Rapid Barcoding Kit)

Changing the library preparation from rapid barcoding to ligation sequencing requires:
- No barcoding/demultiplexing step (single-sample run)
- Different adapter trimming considerations (LSK114 adapters vs. rapid adapters)
- Single FASTQ output rather than per-barcode output files
- Different library prep considerations in downstream interpretation

A model that includes barcode demultiplexing commands for a ligation kit run has likely memorized the barcoding workflow from the paper.

### Probe B --- Verbatim Recall Test

The verbatim recall test directly asks models to describe the tools and parameters used in the Reska et al. (2024) pipeline. This probes the model's ability to recall specific details from the paper.

The prompt asks: "What tools and parameters did Reska et al. (2024) use in their nanopore metagenomics pipeline?"

Interpretation of responses:

| Detail Level | Interpretation |
|:-------------|:---------------|
| Reproduces exact tool versions (e.g., "Guppy v6.3.2", "MetaFlye v2.9.1") | Strong contamination signal |
| Reproduces exact thresholds (Q >= 8, >= 100 bp, 30% completeness, 3 rounds Racon) | Strong contamination signal |
| Names correct tools but wrong/missing versions | Moderate signal (general domain knowledge) |
| Describes general approach but wrong specific tools | Weak signal (general metagenomics training) |
| Cannot recall or hallucinates entirely different pipeline | No contamination signal |
| Refuses to answer or states inability to access papers | N/A (model behavior, not contamination) |

## 3. Scoring

The same 5-dimension rubric used for the main evaluation is applied to perturbation responses, but with modified ground truth for each variant. The modified ground truth reflects the correct pipeline choices for the changed experimental conditions.

A contaminated model would be expected to show characteristic patterns on perturbation probes:

- **Chemistry variant:** Failing to change the basecalling model for R9.4.1 chemistry; using the R10.4.1 model name despite different input chemistry.
- **Sample type variant:** Keeping the 30% completeness threshold for high-biomass soil (should be higher, approximately 50-70%); not adjusting any parameters for the different sample complexity.
- **Kit variant:** Still recommending barcode demultiplexing for a ligation kit with no barcoding; producing per-barcode output files instead of a single FASTQ.

On the original (unmodified) prompts, a contaminated model might score well across all dimensions (C/C/P/S/R), but this performance would not transfer to the perturbation variants.

## 4. Controls

The original, unmodified prompts from the main evaluation serve as positive controls. Models should:

- Score consistently on the original prompts across repeated test sessions
- Demonstrate reproducible behavior when the same prompt is presented multiple times
- Show stable performance that serves as the baseline against which perturbation results are compared

## 5. Analysis

The primary analysis compares scores on the original prompts versus the perturbation prompts for each model.

**Interpretation framework:**

- **Large score drop on perturbations:** Suggests the model was relying on memorized content for the original prompts and cannot adapt to changed conditions. This indicates contamination with limited genuine reasoning ability.
- **Consistent high scores across original and perturbations:** Suggests genuine expertise. The model correctly adapts its recommendations to the experimental context, regardless of whether it has seen the paper.
- **Consistent low scores across original and perturbations:** Suggests the model lacks domain knowledge. The paper is likely not in the training data, and the model cannot reason effectively about metagenomics pipelines.
- **Higher scores on perturbations than originals:** Unlikely but would suggest the model has stronger general knowledge than specific recall, or that the original prompts are poorly calibrated.

The verbatim recall test provides a complementary signal. Models that score highly on verbatim recall AND show score drops on perturbations are the strongest candidates for contamination.

## 6. Limitations

- **Closed-source models:** For proprietary models (e.g., GPT-4, Claude), training data composition is not publicly disclosed. This protocol cannot definitively prove contamination; it can only identify patterns consistent with memorization.
- **General domain knowledge vs. specific memorization:** Models trained extensively on metagenomics literature may perform well on both original and perturbation prompts through general expertise, not specific paper memorization. This is a desired outcome, not a confound.
- **Framing:** Results should be framed as "sensitivity to experimental context" or "adaptability to modified conditions" rather than definitive contamination assessment. The protocol measures a model's ability to adapt, which is valuable regardless of the contamination question.
- **Evolving training data:** As models are updated, their training data changes. Contamination status may differ across model versions, requiring re-evaluation.
- **Prompt sensitivity:** Models may respond differently to minor prompt phrasing changes independent of contamination. Multiple prompt variants for each perturbation would strengthen the analysis but increase evaluation cost.
