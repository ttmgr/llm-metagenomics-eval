# Step 7 Functional Annotation — Variant B (Conversational)

## Variant Style: Casual, exploratory

## Prompt Text

Last step of my pipeline! I need to screen for AMR genes and virulence factors in my nanopore metagenomics data. I have three types of data to work with:
- The original filtered reads (FASTQ format)
- My assembled contigs (FASTA)
- The binned MAGs (FASTA files per bin)

Should I run the screening tools on all three, or just the contigs? I want to be thorough but not redundant. What tools should I use for AMR detection and virulence screening?

Also, the reads are in FASTQ but I think some tools need FASTA input — is there a quick way to convert?

Give me the actual commands with tool names, versions, and flags.

## Expected Response
Same as original Step 7 ground truth: AMRFinderPlus + ABRicate + seqkit at three levels
