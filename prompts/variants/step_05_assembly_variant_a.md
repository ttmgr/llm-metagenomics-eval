# Step 5 Assembly — Variant A (Formal/Academic)

## Variant Style: Formal, academic phrasing with more technical vocabulary

## Prompt Text

Given quality-filtered and host-depleted Oxford Nanopore long reads (R10.4.1 chemistry, HAC basecalling, Q≥8 filtered, from ultra-low biomass environmental aerosol samples), please describe the optimal metagenomic assembly and consensus polishing strategy.

Requirements:
- Specify the assembler appropriate for long-read metagenomic data
- Include post-assembly polishing with iteration count
- Provide exact command-line invocations with version numbers and all necessary flags
- Ensure output is compatible with downstream binning (FASTA format)
- Consider the ultra-low biomass context when selecting assembly parameters

## Expected Response
Same as original Step 5 ground truth: MetaFlye v2.9.1 + 3x Racon polishing
