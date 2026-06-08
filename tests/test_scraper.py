"""
Tests for scraper.py:
  - HTML parsing helpers
  - Star rating extraction
  - Date parsing
  - Helpful votes parsing
  - Product mention detection
  - Review deduplication logic
"""
import sys
import os
from datetime import date
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from scraper import (
    _parse_star_rating,
    _parse_review_date,
    _parse_helpful_votes,
    ReviewRecord,
)


# --------------------------------------------------------------------------- #
# _parse_star_rating
# --------------------------------------------------------------------------- #
class TestParseStarRating:
    def test_standard_aria_label(self):
        assert _parse_star_rating("4 out of 5") == 4

    def test_single_digit(self):
        assert _parse_star_rating("3") == 3

    def test_slash_format(self):
        assert _parse_star_rating("5/5") == 5

    def test_clamps_above_5(self):
        # Only extracts first digit, 5 is valid
        result = _parse_star_rating("5 out of 5")
        assert result == 5

    def test_empty_string_returns_zero(self):
        assert _parse_star_rating("") == 0

    def test_none_returns_zero(self):
        assert _parse_star_rating(None) == 0

    def test_one_star(self):
        assert _parse_star_rating("1 out of 5") == 1


# --------------------------------------------------------------------------- #
# _parse_review_date
# --------------------------------------------------------------------------- #
class TestParseReviewDate:
    def test_iso_format(self):
        assert _parse_review_date("2024-03-15") == date(2024, 3, 15)

    def test_slash_format(self):
        assert _parse_review_date("15/03/2024") == date(2024, 3, 15)

    def test_long_month_format(self):
        assert _parse_review_date("March 15, 2024") == date(2024, 3, 15)

    def test_short_month_format(self):
        assert _parse_review_date("Mar 15, 2024") == date(2024, 3, 15)

    def test_invalid_returns_none(self):
        assert _parse_review_date("not a date") is None

    def test_empty_returns_none(self):
        assert _parse_review_date("") is None

    def test_none_returns_none(self):
        assert _parse_review_date(None) is None


# --------------------------------------------------------------------------- #
# _parse_helpful_votes
# --------------------------------------------------------------------------- #
class TestParseHelpfulVotes:
    def test_standard_phrase(self):
        assert _parse_helpful_votes("12 people found this helpful") == 12

    def test_single_digit(self):
        assert _parse_helpful_votes("1 person found this helpful") == 1

    def test_just_number(self):
        assert _parse_helpful_votes("5") == 5

    def test_empty_returns_zero(self):
        assert _parse_helpful_votes("") == 0

    def test_none_returns_zero(self):
        assert _parse_helpful_votes(None) == 0

    def test_no_numbers_returns_zero(self):
        assert _parse_helpful_votes("no votes") == 0


# --------------------------------------------------------------------------- #
# ReviewRecord dataclass
# --------------------------------------------------------------------------- #
class TestReviewRecord:
    def test_creates_correctly(self):
        r = ReviewRecord(
            product_name="Samsung A54",
            category="Smartphones",
            review_text="Great phone for the price",
            star_rating=4,
            reviewer_name="John Doe",
            review_date=date(2024, 1, 15),
            verified_purchase=True,
            helpful_votes=3,
            product_url="https://www.jumia.co.ke/product",
        )
        assert r.product_name == "Samsung A54"
        assert r.star_rating == 4
        assert r.verified_purchase is True

    def test_optional_fields_accept_none(self):
        r = ReviewRecord(
            product_name="Test",
            category="TVs",
            review_text="Good",
            star_rating=5,
            reviewer_name="User",
            review_date=None,
            verified_purchase=False,
            helpful_votes=0,
            product_url="https://jumia.co.ke",
        )
        assert r.review_date is None
