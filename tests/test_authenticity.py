"""
Tests for authenticity.py:
  - word_count function
  - has_product_mention
  - score_authenticity logic and flag assignment
  - Edge cases: empty text, verified purchase boosting, helpful votes
"""
import sys
import os

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from authenticity import (
    count_words,
    has_product_mention,
    score_authenticity,
)


# --------------------------------------------------------------------------- #
# count_words
# --------------------------------------------------------------------------- #
class TestCountWords:
    def test_normal_sentence(self):
        assert count_words("This phone has great battery life") == 6

    def test_empty_string(self):
        assert count_words("") == 0

    def test_none_returns_zero(self):
        assert count_words(None) == 0

    def test_single_word(self):
        assert count_words("Good") == 1

    def test_extra_spaces(self):
        # Python split() handles multiple spaces
        assert count_words("good  phone  great") == 3


# --------------------------------------------------------------------------- #
# has_product_mention
# --------------------------------------------------------------------------- #
class TestHasProductMention:
    def test_mentions_phone(self):
        assert has_product_mention("This phone has amazing camera") is True

    def test_mentions_laptop(self):
        assert has_product_mention("My laptop runs very fast") is True

    def test_no_product_mention(self):
        assert has_product_mention("Great!!!! 5 stars love it!!!") is False

    def test_empty_text(self):
        assert has_product_mention("") is False

    def test_mentions_device(self):
        assert has_product_mention("This device exceeded my expectations") is True

    def test_case_insensitive(self):
        assert has_product_mention("The SCREEN is bright and clear") is True


# --------------------------------------------------------------------------- #
# score_authenticity
# --------------------------------------------------------------------------- #
class TestScoreAuthenticity:
    def test_genuine_long_verified(self):
        text = ("This laptop is absolutely fantastic. The keyboard feels great, "
                "the screen is crisp, battery lasts all day. Very happy with the device. "
                "Highly recommend this product to anyone looking for quality.")
        flag, score = score_authenticity(text, 5, True, 8)
        assert flag == "genuine"
        assert score >= 0.70

    def test_suspicious_short_5star_no_product(self):
        text = "Love it!!"
        flag, score = score_authenticity(text, 5, False, 0)
        # Short + 5 star + no product mention = suspicious
        assert flag == "suspicious"
        assert score <= 0.35

    def test_suspicious_very_short_review(self):
        text = "OK"
        flag, score = score_authenticity(text, 5, False, 0)
        assert flag == "suspicious"

    def test_unverified_medium_length(self):
        text = "The phone works well but battery could be better"
        flag, score = score_authenticity(text, 3, False, 0)
        assert flag == "unverified"
        assert 0.35 < score < 0.70

    def test_score_range_0_to_1(self):
        for text, rating, verified, helpful in [
            ("Great phone", 5, True, 5),
            ("Bad", 1, False, 0),
            ("Excellent laptop excellent screen excellent battery", 4, True, 10),
        ]:
            _, score = score_authenticity(text, rating, verified, helpful)
            assert 0.0 <= score <= 1.0, f"Score out of range: {score}"

    def test_helpful_votes_boost_score(self):
        text = "This product is okay"
        _, score_no_votes = score_authenticity(text, 3, False, 0)
        _, score_with_votes = score_authenticity(text, 3, False, 10)
        assert score_with_votes > score_no_votes

    def test_verified_purchase_boosts_score(self):
        text = "Good product, works as expected with great screen"
        _, score_unverified = score_authenticity(text, 4, False, 0)
        _, score_verified = score_authenticity(text, 4, True, 0)
        assert score_verified > score_unverified


# --------------------------------------------------------------------------- #
# Aspect label validation
# --------------------------------------------------------------------------- #
class TestAspectLabels:
    def test_valid_aspect_labels(self):
        valid = {"positive", "negative", "neutral"}
        from aspect_sentiment import ASPECT_HYPOTHESES, SENTIMENT_LABELS
        assert set(SENTIMENT_LABELS) == valid

    def test_all_4_aspects_defined(self):
        from aspect_sentiment import ASPECT_HYPOTHESES
        assert set(ASPECT_HYPOTHESES.keys()) == {"price", "quality", "delivery", "service"}

    def test_each_aspect_has_3_hypotheses(self):
        from aspect_sentiment import ASPECT_HYPOTHESES
        for aspect, hypotheses in ASPECT_HYPOTHESES.items():
            assert len(hypotheses) == 3, f"Aspect '{aspect}' should have 3 hypotheses"
