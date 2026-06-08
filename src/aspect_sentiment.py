"""
Aspect-Based Sentiment Analysis (ABSA) using cross-encoder/nli-MiniLM2-L6-H768.

Replaces facebook/bart-large-mnli (~1.6 GB, ~13 h/408 reviews on CPU) with a
90 MB NLI cross-encoder that batches all reviews per aspect in a single pipeline
call — reducing 1,632 serial calls to 4 batched calls (~2-3 min on CPU).
"""
from __future__ import annotations

import logging
from typing import Optional

from dotenv import load_dotenv
from psycopg2.extras import execute_values

from db_utils import get_db_connection

load_dotenv()

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

ZS_MODEL = "cross-encoder/nli-MiniLM2-L6-H768"

# Simplified single-label hypotheses per aspect (positive / negative / neutral)
ASPECT_HYPOTHESES: dict[str, list[str]] = {
    "price":    ["good value for money",    "poor value or overpriced",        "not about price"],
    "quality":  ["good quality or durable", "poor quality or defective",       "not about quality"],
    "delivery": ["fast or good delivery",   "slow or bad delivery",            "not about delivery"],
    "service":  ["good customer service",   "poor customer service or support","not about service"],
}

# Maps hypothesis index (position in ASPECT_HYPOTHESES list) → sentiment
HYPOTHESIS_SENTIMENT = {0: "positive", 1: "negative", 2: "neutral"}

_zs_pipeline = None


def _get_pipeline():
    global _zs_pipeline
    if _zs_pipeline is None:
        from transformers import pipeline as hf_pipeline
        logger.info("Loading zero-shot model: %s", ZS_MODEL)
        _zs_pipeline = hf_pipeline(
            "zero-shot-classification",
            model=ZS_MODEL,
            device=-1,  # CPU
        )
        logger.info("Zero-shot model loaded.")
    return _zs_pipeline


def classify_aspect_batch(
    texts: list[str],
    aspect: str,
) -> list[tuple[str, float]]:
    """
    Run zero-shot classification for one aspect across all texts in one batch.
    Returns list of (sentiment_label, confidence) in the same order as texts.
    """
    hypotheses = ASPECT_HYPOTHESES[aspect]
    pipe = _get_pipeline()

    results = pipe(texts, candidate_labels=hypotheses, multi_label=False, batch_size=32)

    # pipe() returns a list when texts is a list
    if isinstance(results, dict):
        results = [results]

    # Pipeline returns labels/scores sorted descending by score.
    # Recover which hypothesis index won by matching the winning label text
    # back to its original position in the hypotheses list.
    out: list[tuple[str, float]] = []
    for res in results:
        winning_label_text = res["labels"][0]   # highest-scoring hypothesis text
        winning_score = float(res["scores"][0])
        try:
            hyp_idx = hypotheses.index(winning_label_text)
        except ValueError:
            hyp_idx = 2  # fallback to neutral
        sentiment = HYPOTHESIS_SENTIMENT.get(hyp_idx, "neutral")
        out.append((sentiment, winning_score))
    return out


# --------------------------------------------------------------------------- #
# DB helpers
# --------------------------------------------------------------------------- #
def fetch_reviews_without_aspects() -> list[tuple[int, str]]:
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.id, r.review_text
                FROM raw_reviews r
                WHERE r.review_text IS NOT NULL
                  AND LENGTH(r.review_text) > 0
                  AND r.id NOT IN (
                      SELECT review_id FROM raw_aspect_sentiment
                      GROUP BY review_id
                      HAVING COUNT(DISTINCT aspect) = 4
                  )
                ORDER BY r.id
                """
            )
            return cur.fetchall()
    finally:
        conn.close()


def insert_aspect_results(rows: list[tuple]) -> int:
    if not rows:
        return 0
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            execute_values(
                cur,
                """
                INSERT INTO raw_aspect_sentiment
                    (review_id, aspect, sentiment_label, confidence_score)
                VALUES %s
                ON CONFLICT (review_id, aspect) DO NOTHING
                """,
                rows,
            )
            inserted = cur.rowcount
        conn.commit()
    finally:
        conn.close()
    return inserted


# --------------------------------------------------------------------------- #
# Main runner
# --------------------------------------------------------------------------- #
def run_aspect_sentiment() -> int:
    """
    Batch ABSA: for each aspect, classify all unprocessed reviews in one
    pipeline call instead of one call per review per aspect.
    """
    reviews = fetch_reviews_without_aspects()
    logger.info("Reviews needing ABSA: %d", len(reviews))
    if not reviews:
        return 0

    review_ids  = [r[0] for r in reviews]
    review_texts = [r[1] for r in reviews]

    all_rows: list[tuple] = []
    for aspect in ASPECT_HYPOTHESES:
        logger.info("Running ABSA for aspect: %s (%d reviews)", aspect, len(review_texts))
        labels_and_scores = classify_aspect_batch(review_texts, aspect)
        for review_id, (label, score) in zip(review_ids, labels_and_scores):
            all_rows.append((review_id, aspect, label, score))
        logger.info("Aspect '%s' done.", aspect)

    inserted = insert_aspect_results(all_rows)
    logger.info("ABSA complete: %d rows inserted across %d reviews", inserted, len(reviews))
    return inserted


if __name__ == "__main__":
    run_aspect_sentiment()
