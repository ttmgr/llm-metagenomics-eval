# Cross-Domain Evaluation Framework

## Overview

This document describes how to adapt the LLM metagenomics evaluation framework to other scientific and technical domains. The 5-dimension scoring rubric and stateless cumulative prompting protocol are domain-agnostic by design.

## Core Framework (Domain-Agnostic)

### Evaluation Dimensions

| Dimension | Domain-Agnostic Definition | What It Tests |
|:----------|:---------------------------|:--------------|
| Tool Selection | The recommended tool is appropriate for the data type and analysis goal | Conceptual knowledge |
| Parameter Accuracy | Parameters are correct for the specific experimental context | Implementation detail |
| Output Compatibility | Output format/path chains correctly to the next pipeline step | Integration awareness |
| Scientific/Technical Validity | Analytical choices reflect current domain best practices | Domain expertise |
| Executability | Generated code runs without modification | Practical utility |

### Stateless Cumulative Prompting Protocol

1. Each pipeline step is prompted independently in sequence
2. Context from previous steps is manually provided (not auto-carried)
3. No error correction between steps
4. Same prompts across all models tested
5. Errors at step N propagate to steps N+1...N_final

### Requirements for Each New Domain

1. **Published ground truth pipeline** — peer-reviewed, validated on real data
2. **Domain expert evaluator(s)** — hands-on practitioners who can identify "plausible but wrong" errors
3. **Step decomposition** — break the pipeline into 5-10 discrete steps with clear inputs/outputs
4. **Standardized prompts** — same level of specificity as the metagenomics prompts
5. **Tool classification** — correct/acceptable/incorrect tool list per step
6. **Scoring calibration** — domain-specific examples for each rubric level

## Priority Domains

### Tier 1: Bioinformatics Extensions

#### Nanopore Variant Calling
- **Steps (8):** Basecalling -> Alignment -> Variant calling -> Filtering -> Phasing -> Annotation -> Structural variants -> Quality metrics
- **Ground truth:** PEPPER-Margin-DeepVariant or Clair3 pipeline
- **Expert needed:** Clinical genomics or variant calling specialist
- **Synergy:** Reuses nanopore expertise from metagenomics evaluation
- **Unique challenge:** Clinical accuracy requirements (sensitivity/specificity thresholds)

#### Single-Cell RNA-seq (10x Chromium)
- **Steps (10):** Demultiplexing -> Alignment/counting -> QC/filtering -> Normalization -> HVG selection -> Dimensionality reduction -> Clustering -> Differential expression -> Cell type annotation -> Trajectory inference
- **Ground truth:** Scanpy or Seurat canonical tutorial workflow
- **Expert needed:** Single-cell bioinformatician
- **Unique challenge:** Many valid parameter choices; less consensus on "correct" than metagenomics

#### Proteomics (LC-MS/MS)
- **Steps (7):** Raw conversion -> Database search -> FDR control -> Quantification -> Normalization -> Differential analysis -> Pathway enrichment
- **Ground truth:** MaxQuant or DIA-NN based workflow
- **Expert needed:** Mass spectrometry bioinformatician
- **Unique challenge:** Commercial software dominance; fewer open-source tools

### Tier 2: Non-Bioinformatics Scientific Domains

#### Neuroimaging (fMRI Analysis)
- **Steps (8):** Format conversion -> Preprocessing -> Motion correction -> Spatial normalization -> Smoothing -> First-level analysis -> Group analysis -> Multiple comparison correction
- **Ground truth:** FSL FEAT or SPM-based pipeline
- **Expert needed:** Neuroimaging analyst
- **Unique challenge:** 223+ unique workflows reported; "garden of forking paths" problem
- **Impact:** Zero existing LLM benchmarks for neuroimaging pipeline generation

#### Computational Chemistry (Molecular Dynamics)
- **Steps (7):** System setup -> Solvation -> Energy minimization -> Equilibration -> Production -> Trajectory analysis -> Free energy calculation
- **Ground truth:** GROMACS or AMBER standard protocol
- **Expert needed:** Computational chemist
- **Unique challenge:** Force field selection is context-dependent; long simulation times

### Tier 3: Engineering/Technical Domains

#### Infrastructure-as-Code (Terraform/AWS)
- **Steps (8):** Provider config -> VPC/networking -> Security groups -> Compute resources -> Storage -> Database -> Load balancing -> Monitoring
- **Ground truth:** AWS Well-Architected Framework reference architecture
- **Expert needed:** Cloud infrastructure engineer
- **Existing precedent:** IaC-Eval (NeurIPS 2024) validates the concept
- **Unique challenge:** Security implications of incorrect configurations

## Adaptation Checklist

For each new domain, complete the following:

- [ ] Identify ground truth pipeline with peer-reviewed publication
- [ ] Recruit domain expert evaluator(s) with hands-on experience
- [ ] Decompose pipeline into 5-10 discrete steps
- [ ] Define correct/acceptable/incorrect tools for each step
- [ ] Create standardized prompts with domain-specific context
- [ ] Create domain-specific examples for each scoring dimension
- [ ] Perform inter-rater reliability calibration
- [ ] Design contamination probes (perturbation variants)
- [ ] Run evaluation on minimum 3 model families
- [ ] Analyze results with the statistical analysis framework

## Cross-Domain Analysis

When 3+ domains are evaluated:

1. Compare "plausible but wrong" error rates across domains
2. Test whether step difficulty rankings correlate across domains
3. Identify universal vs. domain-specific failure patterns
4. Compare model family rankings across domains (do the same models win everywhere?)
5. Test the compounding error hypothesis across domain complexities

## Publication Strategy

### Single-Domain Paper (metagenomics)
- **Target:** Nature Methods, Briefings in Bioinformatics, Genome Biology
- **Framing:** "Systematic evaluation reveals domain-specific blind spots in LLM-generated bioinformatics pipelines"

### Cross-Domain Paper (3+ domains)
- **Target:** Nature Machine Intelligence, Nature Methods
- **Framing:** "'Plausible but wrong': A cross-domain evaluation framework reveals universal failure patterns in LLM-generated scientific workflows"
- **Minimum:** 3 domains (metagenomics + 1 bioinformatics + 1 non-bioinformatics)

### Framework/Benchmark Paper
- **Target:** NeurIPS Datasets and Benchmarks, Nature Scientific Data
- **Framing:** Release as open benchmark with community contribution guidelines
