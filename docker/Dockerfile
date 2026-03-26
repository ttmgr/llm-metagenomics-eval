# Automated Executability Scoring Environment
# Provides all bioinformatics tools referenced in the evaluation pipeline
# Used by scripts/auto_executability.py to test generated commands
#
# Build:  docker build -t pipebench docker/
# Run:    docker run --rm -v ./scripts:/mounted pipebench /scripts/run_pipeline.sh /mounted/test.sh

FROM condaforge/mambaforge:latest

LABEL maintainer="llm-metagenomics-eval"
LABEL description="Bioinformatics environment for automated LLM pipeline executability testing"

ENV DEBIAN_FRONTEND=noninteractive

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    wget \
    curl \
    git \
    unzip \
    bc \
    && rm -rf /var/lib/apt/lists/*

# Create conda environment with bioinformatics tools
# Note: some tools may not be available in exact versions via conda;
# adjust versions as needed for your platform
RUN mamba create -n pipebench -y -c bioconda -c conda-forge \
    python=3.10 \
    porechop=0.2.3 \
    nanofilt=2.8.0 \
    nanoplot \
    nanostat \
    minimap2=2.17 \
    samtools=1.17 \
    kraken2 \
    flye=2.9.1 \
    racon=1.5.0 \
    checkm-genome \
    amrfinderplus \
    abricate \
    seqkit \
    && mamba clean -afy

# Activate environment by default
ENV PATH=/opt/conda/envs/pipebench/bin:$PATH

# Create working directories
RUN mkdir -p /data/input /data/output /data/test /scripts

# Copy test data and execution harness
COPY test_data/ /data/test/
COPY run_pipeline.sh /scripts/

RUN chmod +x /scripts/run_pipeline.sh

WORKDIR /data

CMD ["/scripts/run_pipeline.sh"]
