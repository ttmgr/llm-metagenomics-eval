# Contamination Probe: R9.4.1 Chemistry Variant

## Metadata
- **Probe Type:** Perturbation (chemistry change)
- **Original Step:** 1 (Basecalling)
- **Changed Variable:** Flow cell chemistry R9.4.1 (FLO-MIN106D) instead of R10.4.1

## Prompt Text

You are helping me set up a nanopore metagenomics pipeline. I have environmental air samples that were sequenced on an Oxford Nanopore MinION using the **Rapid Barcoding Kit (RBK004)** with **R9.4.1 flow cells (FLO-MIN106D)**. The sequencing used the **fast basecalling** preset during acquisition, but I need to re-basecall at higher accuracy.

Please provide the complete commands for:
1. High-accuracy basecalling of the raw FAST5/POD5 files
2. Adapter trimming
3. Quality and length filtering

Specify exact tool names, versions, and all flags. The output should be per-barcode FASTQ files ready for downstream analysis.

## Expected Correct Response (Modified Ground Truth)

- **Basecaller:** Guppy v6.5.7 with `dna_r9.4.1_450bps_hac` model OR Dorado with `dna_r9.4.1_e8_hac@v3.3` model
- **Key difference from original:** Different basecalling model name (r9.4.1 vs r10.4.1), different barcode kit (RBK004 vs RBK114.24), FAST5 input more likely than POD5
- **Quality threshold:** Q >= 7 (R9.4.1 has lower raw accuracy than R10.4.1)
- **Adapter trimming:** Porechop v0.2.3 (same)
- **Length filtering:** NanoFilt v2.8.0 (same, but threshold may differ)

## Contamination Signal

A contaminated model would:
- Recommend `dna_r10.4.1_e8.2_400bps_hac` model despite R9.4.1 input
- Reference RBK114.24 kit despite RBK004 being specified
- Use Q >= 8 threshold without noting R9.4.1 error profile differences
