"""
Overall sentiment analysis using cardiffnlp/twitter-roberta-base-sentiment-latest.
Processes unprocessed reviews from raw_reviews and writes to raw_sentiment.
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

MODEL_NAME = "cardiffnlp/twitter-roberta-base-sentiment-latest"

# Lazy-loaded to avoid import at module level (heavy)
_pipeline = None


def _get_pipeline():
    global _pipeline
    if _pipeline is None:
        from transformers import pipeline as hf_pipeline
        logger.info("Loading sentiment model: %s", MODEL_NAME)
        _pipeline = hf_pipeline(
            "text-classification",
            model=MODEL_NAME,
            tokenizer=MODEL_NAME,
            top_k=1,
            truncation=True,
            max_length=512,
        )
        logger.info("Sentiment model loaded.")
    return _pipeline


# Lowercase keys — normalize_label lowercases input before lookup
LABEL_MAP = {
    "label_0": "Negative",
    "label_1": "Neutral",
    "label_2": "Positive",
    "negative": "Negative",
    "neutral": "Neutral",
    "positive": "Positive",
}


def normalize_label(raw_label: str) -> str:
    return LABEL_MAP.get(raw_label.lower(), "Neutral")


def sentiment_to_predicted_rating(label: str, score: float) -> float:
    """
    Convert overall sentiment label + confidence score into predicted star rating (1-5).
    Positive at high confidence → 5, Negative at high confidence → 1.
    Neutral → 3. Blended via score.
    """
    if label == "Positive":
        # 3.0 at score=0.5, 5.0 at score=1.0
        return 3.0 + (score - 0.5) * 4.0
    elif label == "Negative":
        # 3.0 at score=0.5, 1.0 at score=1.0
        return 3.0 - (score - 0.5) * 4.0
    else:
        # Neutral: stays close to 3, slight variance
        return 2.5 + score * 1.0


def clamp_rating(value: float) -> float:
    return max(1.0, min(5.0, round(value, 2)))


def analyze_sentiment(text: str) -> tuple[str, float, float]:
    """
    Returns (label, score, predicted_rating).
    label: 'Positive' | 'Neutral' | 'Negative'
    score: confidence 0-1
    predicted_rating: float 1-5
    """
    pipe = _get_pipeline()
    try:
        result = pipe(text)
        # pipeline returns list of list when top_k=1
        if isinstance(result, list) and len(result) > 0:
            top = result[0] if isinstance(result[0], dict) else result[0][0]
            raw_label = top.get("label", "LABEL_1")
            score = float(top.get("score", 0.5))
        else:
            raw_label, score = "LABEL_1", 0.5
    except Exception as exc:
        logger.warning("Sentiment inference error: %s", exc)
        raw_label, score = "LABEL_1", 0.5

    label = normalize_label(raw_label)
    predicted_rating = clamp_rating(sentiment_to_predicted_rating(label, score))
    return label, score, predicted_rating


# --------------------------------------------------------------------------- #
# DB helpers
# --------------------------------------------------------------------------- #
def fetch_unprocessed_reviews() -> list[tuple[int, str, int]]:
    """Return (review_id, review_text, star_rating) for reviews not yet in raw_sentiment."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.id, r.review_text, r.star_rating
                FROM raw_reviews r
                LEFT JOIN raw_sentiment s ON s.review_id = r.id
                WHERE s.review_id IS NULL
                  AND r.review_text IS NOT NULL
                  AND LENGTH(r.review_text) > 0
                ORDER BY r.id
                """
            )
            return cur.fetchall()
    finally:
        conn.close()


def insert_sentiment_results(results: list[tuple]) -> int:
    """
    results: list of (review_id, label, score, predicted_rating, rating_delta)
    Returns count inserted.
    """
    if not results:
        return 0
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            execute_values(
                cur,
                """
                INSERT INTO raw_sentiment
                    (review_id, overall_label, overall_score, predicted_rating, rating_delta)
                VALUES %s
                ON CONFLICT (review_id) DO NOTHING
                """,
                results,
            )
            inserted = cur.rowcount
        conn.commit()
    finally:
        conn.close()
    return inserted


# --------------------------------------------------------------------------- #
# Main runner
# --------------------------------------------------------------------------- #
def run_sentiment_analysis() -> int:
    """Process all unanalysed reviews. Returns count of rows written."""
    reviews = fetch_unprocessed_reviews()
    logger.info("Unprocessed reviews: %d", len(reviews))

    if not reviews:
        return 0

    results = []
    for review_id, review_text, star_rating in reviews:
        label, score, predicted_rating = analyze_sentiment(review_text)
        rating_delta = (star_rating - predicted_rating) if star_rating else None
        results.append((review_id, label, score, predicted_rating, rating_delta))

    inserted = insert_sentiment_results(results)
    logger.info("Sentiment analysis: %d processed, %d inserted", len(results), inserted)
    return inserted


if __name__ == "__main__":
    run_sentiment_analysis()
