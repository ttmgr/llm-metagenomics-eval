# Step 7 Functional Annotation — Variant A (Formal/Academic)

## Variant Style: Formal, comprehensive specification

## Prompt Text

Describe the functional annotation protocol for a nanopore metagenomics dataset, specifically focusing on antimicrobial resistance (AMR) gene detection and virulence factor screening.

Input data:
- Quality-filtered reads (FASTQ)
- Polished metagenomic assembly (contigs, FASTA)
- Refined metagenome-assembled genomes (bins, FASTA)

Requirements:
- AMR gene detection using a curated reference database
- Virulence factor screening
- Annotation must be performed at multiple levels (reads, contigs, and bins) to capture genes at different stages of the pipeline
- Include any necessary format conversion steps
- Provide complete command-line invocations with tool versions

## Expected Response
Same as original Step 7 ground truth: AMRFinderPlus + ABRicate + seqkit at three levels
