FROM apache/airflow:3.0.1-python3.11

USER root

RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

USER airflow

# CPU-only torch — ~200 MB vs ~2 GB for the CUDA build
RUN pip install --no-cache-dir \
    torch>=2.2.0 --index-url https://download.pytorch.org/whl/cpu

RUN pip install --no-cache-dir \
    "dbt-core==1.9.1" \
    "dbt-postgres==1.9.1" \
    beautifulsoup4>=4.12.0 \
    requests>=2.33.0 \
    transformers>=4.40.0 \
    spacy>=3.7.0 \
    psycopg2-binary>=2.9.9 \
    pandas>=2.2.0 \
    numpy>=1.26.0 \
    lxml>=5.2.0 \
    python-dotenv>=1.2.0 \
    apache-airflow-providers-postgres

# Download spaCy model (small — ~12 MB)
RUN python -m spacy download en_core_web_sm

WORKDIR /opt/airflow
