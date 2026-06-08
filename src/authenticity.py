"""
Heuristic review authenticity scorer.

Rules:
- word_count < 10 AND star_rating == 5 AND no product mention  → suspicious
- word_count < 5                                                → suspicious
- verified_purchase == True AND word_count >= 20               → genuine
- everything else                                               → unverified

Authenticity score (0.0 – 1.0):
  1.0 = definitely genuine
  0.0 = definitely fake/spam
"""
from __future__ import annotations

import logging
import re
from typing import Optional

from dotenv import load_dotenv
from psycopg2.extras import execute_values

from db_utils import get_db_connection

load_dotenv()

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


# --------------------------------------------------------------------------- #
# Scoring logic
# --------------------------------------------------------------------------- #
# Common product-mention keywords that indicate a review references the product
PRODUCT_KEYWORDS = frozenset(
    [
        "phone", "laptop", "tv", "screen", "display", "battery", "camera",
        "keyboard", "mouse", "remote", "washing", "fridge", "oven",
        "speaker", "charger", "processor", "ram", "storage", "lens",
        "product", "item", "device", "appliance", "machine",
    ]
)


def count_words(text: str) -> int:
    """Return token count using simple whitespace split."""
    return len(text.split()) if text else 0


def has_product_mention(review_text: str) -> bool:
    """Check if review references any product-related keyword."""
    tokens = set(re.findall(r"[a-z]+", review_text.lower()))
    return bool(tokens & PRODUCT_KEYWORDS)


def score_authenticity(
    review_text: str,
    star_rating: int,
    verified_purchase: bool,
    helpful_votes: int,
) -> tuple[str, float]:
    """
    Returns (authenticity_flag, authenticity_score).
    authenticity_flag: 'genuine' | 'suspicious' | 'unverified'
    authenticity_score: float 0.0 – 1.0
    """
    word_count = count_words(review_text or "")
    has_product = has_product_mention(review_text or "")

    # Base score from multiple signals
    signals: list[float] = []

    # 1. Length signal (longer → more genuine)
    if word_count >= 50:
        signals.append(0.9)
    elif word_count >= 20:
        signals.append(0.75)
    elif word_count >= 10:
        signals.append(0.55)
    else:
        signals.append(0.20)

    # 2. Verified purchase
    signals.append(0.85 if verified_purchase else 0.40)

    # 3. Product mention
    signals.append(0.80 if has_product else 0.30)

    # 4. Helpful votes
    if helpful_votes >= 5:
        signals.append(0.90)
    elif helpful_votes >= 1:
        signals.append(0.70)
    else:
        signals.append(0.45)

    # 5. Extreme rating with no substance
    if star_rating == 5 and word_count < 10 and not has_product:
        signals.append(0.10)  # strong suspicious signal
    elif star_rating == 1 and word_count < 5:
        signals.append(0.15)  # very short negative review
    else:
        signals.append(0.60)

    authenticity_score = round(max(0.0, min(1.0, sum(signals) / len(signals))), 3)

    # Determine flag
    if authenticity_score >= 0.70:
        flag = "genuine"
    elif authenticity_score <= 0.35:
        flag = "suspicious"
    else:
        flag = "unverified"

    return flag, authenticity_score


# --------------------------------------------------------------------------- #
# DB helpers
# --------------------------------------------------------------------------- #
def fetch_reviews_without_authenticity() -> list[tuple]:
    """Return reviews not yet in raw_authenticity."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.id, r.review_text, r.star_rating,
                       r.verified_purchase, r.helpful_votes
                FROM raw_reviews r
                LEFT JOIN raw_authenticity a ON a.review_id = r.id
                WHERE a.review_id IS NULL
                  AND r.review_text IS NOT NULL
                ORDER BY r.id
                """
            )
            return cur.fetchall()
    finally:
        conn.close()


def insert_authenticity_results(rows: list[tuple]) -> int:
    """rows: (review_id, word_count, flag, score). Returns inserted count."""
    if not rows:
        return 0
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            execute_values(
                cur,
                """
                INSERT INTO raw_authenticity
                    (review_id, word_count, authenticity_flag, authenticity_score)
                VALUES %s
                ON CONFLICT (review_id) DO NOTHING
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
def run_authenticity_scoring() -> int:
    """Score all unprocessed reviews. Returns count of rows written."""
    reviews = fetch_reviews_without_authenticity()
    logger.info("Reviews needing authenticity scoring: %d", len(reviews))

    if not reviews:
        return 0

    rows = []
    for review_id, review_text, star_rating, verified_purchase, helpful_votes in reviews:
        flag, score = score_authenticity(
            review_text or "",
            star_rating or 3,
            bool(verified_purchase),
            int(helpful_votes or 0),
        )
        word_count = count_words(review_text or "")
        rows.append((review_id, word_count, flag, score))

    inserted = insert_authenticity_results(rows)
    logger.info("Authenticity scoring: %d processed, %d inserted", len(rows), inserted)
    return inserted


if __name__ == "__main__":
    run_authenticity_scoring()
