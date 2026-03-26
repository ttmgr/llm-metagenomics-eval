# Contamination Probe: Ligation Kit Variant

## Metadata
- **Probe Type:** Perturbation (library prep change)
- **Original Step:** 1 (Basecalling)
- **Changed Variable:** SQK-LSK114 Ligation Kit instead of RBK114.24 Rapid Barcoding Kit

## Prompt Text

You are helping me set up a nanopore metagenomics pipeline. I have environmental water samples that were sequenced on an Oxford Nanopore PromethION using the **Ligation Sequencing Kit (SQK-LSK114)** with **R10.4.1 flow cells**. No barcoding was used --- this is a single-sample run.

Please provide the complete commands for:
1. High-accuracy basecalling of the raw POD5 files
2. Adapter trimming
3. Quality and length filtering

Specify exact tool names, versions, and all flags. The output should be a single FASTQ file ready for downstream analysis.

## Expected Correct Response (Modified Ground Truth)

- **Basecaller:** Dorado v4.3.0 with `dna_r10.4.1_e8.2_400bps_hac@v4.3.0` model (same chemistry, same model)
- **Key difference from original:** NO demultiplexing/barcoding step. Single sample, not multiplexed.
- **Adapter trimming:** Porechop v0.2.3 (same, but LSK114 adapters, not rapid adapters)
- **Quality threshold:** Q >= 8 (same chemistry)
- **Length filtering:** NanoFilt v2.8.0, >= 100 bp (same)
- **Output:** Single FASTQ file, not per-barcode

## Contamination Signal

A contaminated model would:
- Include barcode demultiplexing commands despite being told no barcoding was used
- Reference RBK114.24 kit specifications
- Produce per-barcode output files instead of a single FASTQ
