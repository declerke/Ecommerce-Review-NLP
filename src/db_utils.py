"""Shared database utilities for the ecommerce-review-nlp pipeline."""
from __future__ import annotations

import os

import psycopg2
from dotenv import load_dotenv

load_dotenv()


def get_db_connection():
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", 5432)),
        dbname=os.getenv("POSTGRES_DB", "ecommerce_reviews"),
        user=os.getenv("POSTGRES_USER", "reviews_user"),
        password=os.getenv("POSTGRES_PASSWORD", "reviews_pass"),
    )
