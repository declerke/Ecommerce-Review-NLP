"""
Airflow DAG: ecommerce_review_nlp_pipeline
Schedule: daily

Tasks:
  1. scrape_reviews
  2. run_sentiment_analysis
  3. run_aspect_sentiment
  4. run_authenticity_scoring
  5. run_dbt_models
  6. refresh_cache
"""
from __future__ import annotations

import logging
import subprocess
import sys
from datetime import datetime, timedelta

from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator

logger = logging.getLogger(__name__)

# Ensure src/ is on path inside the container
sys.path.insert(0, "/opt/airflow/src")

DEFAULT_ARGS = {
    "owner": "airflow",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "email_on_failure": False,
    "email_on_retry": False,
}

DBT_DIR = "/opt/airflow/dbt"
DBT_PROFILES_DIR = "/opt/airflow/dbt"


# --------------------------------------------------------------------------- #
# Task functions
# --------------------------------------------------------------------------- #
def task_scrape_reviews(**context):
    """Scrape Jumia Kenya reviews for all 4 categories."""
    from scraper import run_scrape
    inserted = run_scrape()
    logger.info("scrape_reviews: %d new reviews inserted", inserted)
    return {"inserted": inserted}


def task_run_sentiment_analysis(**context):
    """Run overall sentiment (cardiffnlp) on unprocessed reviews."""
    from sentiment import run_sentiment_analysis
    count = run_sentiment_analysis()
    logger.info("run_sentiment_analysis: %d rows processed", count)
    return {"processed": count}


def task_run_aspect_sentiment(**context):
    """Run ABSA (bart-large-mnli zero-shot) for all 4 aspects."""
    from aspect_sentiment import run_aspect_sentiment
    count = run_aspect_sentiment()
    logger.info("run_aspect_sentiment: %d rows inserted", count)
    return {"inserted": count}


def task_run_authenticity_scoring(**context):
    """Heuristic authenticity scoring for all unscored reviews."""
    from authenticity import run_authenticity_scoring
    count = run_authenticity_scoring()
    logger.info("run_authenticity_scoring: %d rows inserted", count)
    return {"inserted": count}


def task_run_dbt_models(**context):
    """Execute dbt run + dbt test."""
    result_run = subprocess.run(
        ["dbt", "run", "--project-dir", DBT_DIR, "--profiles-dir", DBT_PROFILES_DIR],
        capture_output=True,
        text=True,
    )
    logger.info("dbt run stdout:\n%s", result_run.stdout)
    if result_run.returncode != 0:
        logger.error("dbt run stderr:\n%s", result_run.stderr)
        raise RuntimeError(f"dbt run failed (exit {result_run.returncode})")

    result_test = subprocess.run(
        ["dbt", "test", "--project-dir", DBT_DIR, "--profiles-dir", DBT_PROFILES_DIR],
        capture_output=True,
        text=True,
    )
    logger.info("dbt test stdout:\n%s", result_test.stdout)
    if result_test.returncode != 0:
        logger.error("dbt test stderr:\n%s", result_test.stderr)
        raise RuntimeError(f"dbt test failed (exit {result_test.returncode})")

    return {"dbt_run": "success", "dbt_test": "success"}


def task_refresh_cache(**context):
    """
    Lightweight cache refresh — queries mart tables to prime connection pool
    and logs key metrics for monitoring.
    """
    from db_utils import get_db_connection

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    (SELECT COUNT(*) FROM raw_reviews)          AS raw_reviews,
                    (SELECT COUNT(*) FROM raw_sentiment)        AS raw_sentiment,
                    (SELECT COUNT(*) FROM raw_aspect_sentiment) AS raw_aspect_sentiment,
                    (SELECT COUNT(*) FROM raw_authenticity)     AS raw_authenticity
            """)
            row = cur.fetchone()
    finally:
        conn.close()

    tables = ["raw_reviews", "raw_sentiment", "raw_aspect_sentiment", "raw_authenticity"]
    metrics = dict(zip(tables, row))
    for table, cnt in metrics.items():
        logger.info("Cache refresh — %s: %d rows", table, cnt)

    return metrics


# --------------------------------------------------------------------------- #
# DAG definition
# --------------------------------------------------------------------------- #
with DAG(
    dag_id="ecommerce_review_nlp_pipeline",
    default_args=DEFAULT_ARGS,
    description="Scrape Jumia Kenya reviews → NLP pipeline → dbt → cache refresh",
    schedule="@daily",
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["ecommerce", "nlp", "reviews", "sentiment"],
    max_active_runs=1,
) as dag:

    t1_scrape = PythonOperator(
        task_id="scrape_reviews",
        python_callable=task_scrape_reviews,
        execution_timeout=timedelta(minutes=60),
        do_xcom_push=False,
    )

    t2_sentiment = PythonOperator(
        task_id="run_sentiment_analysis",
        python_callable=task_run_sentiment_analysis,
        execution_timeout=timedelta(minutes=90),
        do_xcom_push=False,
    )

    t3_aspect = PythonOperator(
        task_id="run_aspect_sentiment",
        python_callable=task_run_aspect_sentiment,
        execution_timeout=timedelta(minutes=120),
        do_xcom_push=False,
    )

    t4_auth = PythonOperator(
        task_id="run_authenticity_scoring",
        python_callable=task_run_authenticity_scoring,
        execution_timeout=timedelta(minutes=30),
        do_xcom_push=False,
    )

    t5_dbt = PythonOperator(
        task_id="run_dbt_models",
        python_callable=task_run_dbt_models,
        execution_timeout=timedelta(minutes=30),
        do_xcom_push=False,
    )

    t6_cache = PythonOperator(
        task_id="refresh_cache",
        python_callable=task_refresh_cache,
        execution_timeout=timedelta(minutes=5),
        do_xcom_push=False,
    )

    # Pipeline flow
    t1_scrape >> [t2_sentiment, t3_aspect, t4_auth]
    [t2_sentiment, t3_aspect, t4_auth] >> t5_dbt
    t5_dbt >> t6_cache
