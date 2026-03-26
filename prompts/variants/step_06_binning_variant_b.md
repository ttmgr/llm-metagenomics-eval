# Step 6 Binning — Variant B (Conversational)

## Variant Style: Casual, problem-solving

## Prompt Text

OK so I've got my metagenomic assembly done (used MetaFlye, polished 3 times with Racon). The reads are mapped back to the assembly in a BAM file. These are air samples from a nanopore sequencer — really low biomass, so the assembly isn't great.

What's the best way to bin these contigs into MAGs? I've heard some people use multiple binners together — is that worth it here? And what tool should I use to check the quality of the bins?

Give me the commands with versions and flags. Also, what completeness/contamination thresholds make sense for low-biomass environmental samples? I know the standard is usually 50% but wondering if I should go lower.

## Expected Response
Same as original Step 6 ground truth: metaWRAP v1.3 ensemble + CheckM v1.2.2, ≥30% completeness
