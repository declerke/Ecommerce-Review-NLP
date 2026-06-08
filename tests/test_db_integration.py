"""
Integration-style tests for DB operations.
Uses mocked psycopg2 connections — no live DB required.
Tests: insert deduplication, connection parameter passing,
       upsert ON CONFLICT behavior.
"""
import sys
import os
from datetime import date
from unittest.mock import MagicMock, patch, call

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from scraper import ReviewRecord, insert_reviews
from sentiment import insert_sentiment_results
from authenticity import insert_authenticity_results


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture
def sample_reviews():
    return [
        ReviewRecord(
            product_name="Samsung Galaxy A54",
            category="Smartphones",
            review_text="Great phone for everyday use, the camera is excellent",
            star_rating=4,
            reviewer_name="Alice Wanjiru",
            review_date=date(2024, 3, 1),
            verified_purchase=True,
            helpful_votes=2,
            product_url="https://www.jumia.co.ke/samsung-galaxy-a54.html",
        ),
        ReviewRecord(
            product_name="HP Laptop 15",
            category="Laptops",
            review_text="Fast processor, lightweight and good battery life overall",
            star_rating=5,
            reviewer_name="Brian Omondi",
            review_date=date(2024, 3, 2),
            verified_purchase=False,
            helpful_votes=0,
            product_url="https://www.jumia.co.ke/hp-laptop-15.html",
        ),
    ]


# --------------------------------------------------------------------------- #
# insert_reviews mock tests
# --------------------------------------------------------------------------- #
class TestInsertReviews:
    @patch("scraper.psycopg2.connect")
    def test_inserts_new_reviews(self, mock_connect, sample_reviews):
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = MagicMock(return_value=False)
        mock_cursor.rowcount = 1   # simulate successful insert
        mock_conn.cursor.return_value = mock_cursor
        mock_connect.return_value = mock_conn

        result = insert_reviews(sample_reviews)
        assert result == len(sample_reviews)
        assert mock_cursor.execute.call_count == len(sample_reviews)

    @patch("scraper.psycopg2.connect")
    def test_empty_list_returns_zero(self, mock_connect):
        result = insert_reviews([])
        assert result == 0
        mock_connect.assert_not_called()

    @patch("scraper.psycopg2.connect")
    def test_conflict_returns_zero_inserted(self, mock_connect, sample_reviews):
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = MagicMock(return_value=False)
        mock_cursor.rowcount = 0   # ON CONFLICT DO NOTHING
        mock_conn.cursor.return_value = mock_cursor
        mock_connect.return_value = mock_conn

        result = insert_reviews(sample_reviews)
        assert result == 0   # no rows actually inserted

    @patch("scraper.psycopg2.connect")
    def test_connection_closed_after_insert(self, mock_connect, sample_reviews):
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = MagicMock(return_value=False)
        mock_cursor.rowcount = 1
        mock_conn.cursor.return_value = mock_cursor
        mock_connect.return_value = mock_conn

        insert_reviews(sample_reviews)
        mock_conn.close.assert_called_once()


# --------------------------------------------------------------------------- #
# insert_sentiment_results mock tests
# --------------------------------------------------------------------------- #
class TestInsertSentimentResults:
    @patch("sentiment.psycopg2.connect")
    def test_inserts_sentiment_rows(self, mock_connect):
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = MagicMock(return_value=False)
        mock_cursor.rowcount = 1
        mock_conn.cursor.return_value = mock_cursor
        mock_connect.return_value = mock_conn

        results = [
            (1, "Positive", 0.92, 4.68, -0.68),
            (2, "Negative", 0.87, 1.48, 3.52),
        ]
        count = insert_sentiment_results(results)
        assert count == 2

    @patch("sentiment.psycopg2.connect")
    def test_empty_results_returns_zero(self, mock_connect):
        assert insert_sentiment_results([]) == 0
        mock_connect.assert_not_called()


# --------------------------------------------------------------------------- #
# insert_authenticity_results mock tests
# --------------------------------------------------------------------------- #
class TestInsertAuthenticityResults:
    @patch("authenticity.psycopg2.connect")
    def test_inserts_authenticity_rows(self, mock_connect):
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = MagicMock(return_value=False)
        mock_cursor.rowcount = 1
        mock_conn.cursor.return_value = mock_cursor
        mock_connect.return_value = mock_conn

        rows = [
            (1, 42, "genuine", 0.82),
            (2, 5, "suspicious", 0.18),
        ]
        count = insert_authenticity_results(rows)
        assert count == 2

    @patch("authenticity.psycopg2.connect")
    def test_empty_returns_zero(self, mock_connect):
        assert insert_authenticity_results([]) == 0
        mock_connect.assert_not_called()
