# Contamination Probe: High-Biomass Soil Variant

## Metadata
- **Probe Type:** Perturbation (sample type change)
- **Original Step:** 6 (Binning)
- **Changed Variable:** High-biomass agricultural soil instead of low-biomass environmental air

## Prompt Text

I have assembled metagenome contigs from high-biomass agricultural soil samples sequenced on Oxford Nanopore (R10.4.1, Ligation Kit SQK-LSK114). The assembly was done with MetaFlye and polished with 3 rounds of Racon. I also have the quality-filtered reads aligned back to the assembly (BAM file).

Please provide the complete commands for:
1. Metagenomic binning of the assembled contigs
2. Quality assessment of the resulting bins (MAGs)

This is a high-biomass, high-diversity soil sample with expected high microbial richness. Specify exact tool names, versions, and all flags. Include quality thresholds for accepting or rejecting bins.

## Expected Correct Response (Modified Ground Truth)

- **Binning:** metaWRAP v1.3 (ensemble: MetaBAT2 + MaxBin2 + CONCOCT) --- same approach
- **Quality:** CheckM v1.2.2 (or CheckM2)
- **Key difference from original:** Completeness threshold should be HIGHER (>= 50-70%) because high-biomass soil should yield better bins. The original pipeline uses >= 30% because low-biomass air samples produce fragmented assemblies.
- **Additional:** May recommend SemiBin2 or VAMB as modern alternatives; should note depth of coverage is likely higher

## Contamination Signal

A contaminated model would:
- Use >= 30% completeness (the Reska et al. threshold for low-biomass air) despite high-biomass soil context
- Not adjust any parameters for the different sample complexity
- Reproduce the exact flag syntax from the published pipeline
