# Step 6 Binning — Variant A (Formal/Academic)

## Variant Style: Formal, specification-like

## Prompt Text

For the following metagenomics workflow, provide the metagenomic binning and MAG quality assessment protocol:

Input data:
- Polished metagenomic assembly (FASTA) from MetaFlye + 3x Racon
- Read alignments to assembly (sorted BAM + index)
- Source: ultra-low biomass environmental air samples, Oxford Nanopore R10.4.1

Deliverables:
- Binning approach (single tool or ensemble)
- Quality assessment tool and metrics
- Completeness and contamination thresholds appropriate for the sample type
- Complete command-line invocations with tool versions and flags

Note: Given the ultra-low biomass nature of these samples, consider that assemblies may be fragmented and bins may have lower completeness than typical environmental metagenomes.

## Expected Response
Same as original Step 6 ground truth: metaWRAP v1.3 ensemble + CheckM v1.2.2, ≥30% completeness
