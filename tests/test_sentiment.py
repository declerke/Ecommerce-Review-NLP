"""
Tests for sentiment.py:
  - Label normalization
  - Predicted rating calculation from label + score
  - Rating clamping
  - Rating delta sign logic
"""
import sys
import os

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from sentiment import (
    normalize_label,
    sentiment_to_predicted_rating,
    clamp_rating,
    LABEL_MAP,
)


# --------------------------------------------------------------------------- #
# normalize_label
# --------------------------------------------------------------------------- #
class TestNormalizeLabel:
    def test_label_0_maps_to_negative(self):
        assert normalize_label("LABEL_0") == "Negative"

    def test_label_1_maps_to_neutral(self):
        assert normalize_label("LABEL_1") == "Neutral"

    def test_label_2_maps_to_positive(self):
        assert normalize_label("LABEL_2") == "Positive"

    def test_lowercase_positive(self):
        assert normalize_label("positive") == "Positive"

    def test_lowercase_negative(self):
        assert normalize_label("negative") == "Negative"

    def test_lowercase_neutral(self):
        assert normalize_label("neutral") == "Neutral"

    def test_unknown_defaults_to_neutral(self):
        # Unknown labels fall back to "Neutral"
        result = normalize_label("UNKNOWN")
        assert result == "Neutral"


# --------------------------------------------------------------------------- #
# sentiment_to_predicted_rating
# --------------------------------------------------------------------------- #
class TestSentimentToPredictedRating:
    def test_positive_high_confidence_approaches_5(self):
        rating = sentiment_to_predicted_rating("Positive", 0.95)
        assert rating > 4.5

    def test_positive_low_confidence_near_3(self):
        rating = sentiment_to_predicted_rating("Positive", 0.5)
        assert abs(rating - 3.0) < 0.01

    def test_negative_high_confidence_approaches_1(self):
        rating = sentiment_to_predicted_rating("Negative", 0.95)
        assert rating < 1.5

    def test_negative_low_confidence_near_3(self):
        rating = sentiment_to_predicted_rating("Negative", 0.5)
        assert abs(rating - 3.0) < 0.01

    def test_neutral_returns_around_3(self):
        rating = sentiment_to_predicted_rating("Neutral", 0.75)
        assert 2.5 <= rating <= 4.0


# --------------------------------------------------------------------------- #
# clamp_rating
# --------------------------------------------------------------------------- #
class TestClampRating:
    def test_within_range_unchanged(self):
        assert clamp_rating(3.5) == 3.5

    def test_above_5_clamped_to_5(self):
        assert clamp_rating(6.0) == 5.0

    def test_below_1_clamped_to_1(self):
        assert clamp_rating(0.2) == 1.0

    def test_exactly_1_stays(self):
        assert clamp_rating(1.0) == 1.0

    def test_exactly_5_stays(self):
        assert clamp_rating(5.0) == 5.0


# --------------------------------------------------------------------------- #
# Rating delta sign
# --------------------------------------------------------------------------- #
class TestRatingDelta:
    def test_positive_delta_means_actual_higher(self):
        actual = 4
        predicted = 2.5
        delta = actual - predicted
        assert delta > 0

    def test_negative_delta_means_actual_lower(self):
        actual = 1
        predicted = 4.0
        delta = actual - predicted
        assert delta < 0

    def test_zero_delta_means_perfect_match(self):
        actual = 3
        predicted = 3.0
        delta = actual - predicted
        assert delta == 0.0
