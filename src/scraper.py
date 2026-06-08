"""
Jumia Kenya product review scraper.
Scrapes listings for 4 categories then fetches reviews per product.
Uses requests + BeautifulSoup4 (server-side rendered pages).

Key design:
- A single requests.Session is primed by hitting the category listing page
  first.  This sets Cloudflare/session cookies that let product-page requests
  return 200 instead of 404.
- Product page URLs come verbatim from the listing href (they end in .html).
- Reviews live at /catalog/productratingsreviews/sku/{SKU}/ — the SKU is
  extracted from the product-page HTML, not guessed from the URL.
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from psycopg2.extras import execute_values

from db_utils import get_db_connection

load_dotenv()

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #
BASE_URL = "https://www.jumia.co.ke"

# Direct category URLs — same pattern as the working Jumia price scraper
CATEGORIES: dict[str, str] = {
    "Smartphones":      f"{BASE_URL}/smartphones/",
    "Laptops":          f"{BASE_URL}/laptops/",
    "TVs":              f"{BASE_URL}/televisions/",
    "Home Appliances":  f"{BASE_URL}/home-appliances/",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}

MAX_PRODUCTS_PER_CATEGORY = 20
MAX_REVIEWS_PER_PRODUCT   = 15
REQUEST_DELAY             = 2.0   # seconds between requests


# --------------------------------------------------------------------------- #
# Data class
# --------------------------------------------------------------------------- #
@dataclass
class ReviewRecord:
    product_name:     str
    category:         str
    review_text:      str
    star_rating:      int
    reviewer_name:    str
    review_date:      Optional[date]
    verified_purchase: bool
    helpful_votes:    int
    product_url:      str


# --------------------------------------------------------------------------- #
# HTTP helpers
# --------------------------------------------------------------------------- #
def _make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update(HEADERS)
    return s


def _get(session: requests.Session, url: str, referer: str = "", retries: int = 3) -> Optional[BeautifulSoup]:
    if referer:
        session.headers["Referer"] = referer
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, timeout=20)
            if resp.status_code == 200:
                return BeautifulSoup(resp.text, "html.parser")
            logger.warning("HTTP %s for %s (attempt %d)", resp.status_code, url, attempt)
        except requests.RequestException as exc:
            logger.warning("Request error %s (attempt %d): %s", url, attempt, exc)
        time.sleep(REQUEST_DELAY * attempt)
    return None


# --------------------------------------------------------------------------- #
# Parse helpers
# --------------------------------------------------------------------------- #
def _parse_star_rating(stars_tag) -> int:
    """Extract integer rating from a div.stars whose text is 'N out of 5'."""
    if stars_tag is None:
        return 0
    text = stars_tag.get_text(strip=True)
    m = re.search(r"(\d+)\s+out\s+of", text)
    if m:
        return max(1, min(5, int(m.group(1))))
    return 0


def _parse_date(date_text: str) -> Optional[date]:
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%B %d, %Y"):
        try:
            return datetime.strptime(date_text.strip(), fmt).date()
        except ValueError:
            pass
    return None


def _extract_sku(product_page_html: str) -> Optional[str]:
    """Pull the Jumia SKU from the link to the ratings/reviews page."""
    m = re.search(r"/catalog/productratingsreviews/sku/([^/\"']+)/", product_page_html)
    return m.group(1) if m else None


# --------------------------------------------------------------------------- #
# Category listing → product URLs
# --------------------------------------------------------------------------- #
def scrape_product_urls(
    session: requests.Session,
    category_label: str,
    category_url: str,
) -> list[tuple[str, str]]:
    """
    Returns list of (product_name, full_product_url) from category listing.
    The href from a.core already ends in .html — use it verbatim.
    """
    products: list[tuple[str, str]] = []
    page = 1

    while len(products) < MAX_PRODUCTS_PER_CATEGORY:
        url = category_url if page == 1 else f"{category_url}?page={page}"
        soup = _get(session, url)
        if soup is None:
            logger.warning("Failed to fetch listing page %d for %s", page, category_label)
            break

        cards = soup.select("article.prd")
        if not cards:
            logger.info("No products on page %d for %s — stopping", page, category_label)
            break

        for card in cards:
            if len(products) >= MAX_PRODUCTS_PER_CATEGORY:
                break
            link_tag = card.select_one("a.core")
            name_tag = card.select_one("h3.name") or card.select_one(".name")
            if not link_tag:
                continue
            href = link_tag.get("href", "")
            if not href:
                continue
            full_url = href if href.startswith("http") else urljoin(BASE_URL, href)
            name = name_tag.get_text(strip=True) if name_tag else link_tag.get("title", "Unknown")
            products.append((name, full_url))

        logger.info("Category '%s' page %d: %d products so far", category_label, page, len(products))
        page += 1
        time.sleep(REQUEST_DELAY)

    return products[:MAX_PRODUCTS_PER_CATEGORY]


# --------------------------------------------------------------------------- #
# Product page → SKU → reviews page
# --------------------------------------------------------------------------- #
def scrape_reviews_for_product(
    session: requests.Session,
    product_name: str,
    product_url: str,
    category: str,
) -> list[ReviewRecord]:
    """
    1. Fetch the product page to extract the Jumia SKU.
    2. Fetch /catalog/productratingsreviews/sku/{SKU}/ for review articles.
    """
    product_soup = _get(session, product_url)
    if product_soup is None:
        logger.warning("Could not fetch product page: %s", product_url)
        return []

    sku = _extract_sku(str(product_soup))
    if not sku:
        logger.warning("No SKU found for %s", product_url)
        return []

    reviews_url = f"{BASE_URL}/catalog/productratingsreviews/sku/{sku}/"
    rev_soup = _get(session, reviews_url, referer=product_url)
    if rev_soup is None:
        logger.warning("Could not fetch reviews page for SKU %s", sku)
        return []

    records: list[ReviewRecord] = []

    # Review articles have class "-pvm -hr _bet"; skip the cookies-notice article
    review_articles = [
        art for art in rev_soup.select("article.-pvm.-hr._bet")
    ]
    if not review_articles:
        # Fallback: all articles except the first (cookies banner)
        all_arts = rev_soup.select("article")
        review_articles = all_arts[1:] if len(all_arts) > 1 else []

    for article in review_articles[:MAX_REVIEWS_PER_PRODUCT]:
        try:
            stars_tag     = article.select_one("div.stars")
            title_tag     = article.select_one("h3")
            body_tag      = article.select_one("p.-pvm") or article.select_one("p")
            date_span     = article.select_one("span.-prm")
            # "by Name" span sits right after the date span
            by_span       = date_span.find_next_sibling("span") if date_span else None
            verified_icon = article.select_one("svg.ic.-f-gn5") or article.select_one("use[href*='check-verified']")

            review_title = title_tag.get_text(strip=True) if title_tag else ""
            review_body  = body_tag.get_text(strip=True) if body_tag else ""

            # Combine title + body so NLP has full context
            full_text = f"{review_title}. {review_body}".strip(". ") if review_title and review_body else (review_title or review_body)
            if not full_text:
                continue

            star_rating   = _parse_star_rating(stars_tag)
            if star_rating == 0:
                continue

            raw_name      = by_span.get_text(strip=True) if by_span else ""
            reviewer_name = raw_name.lstrip("by").strip() or "Anonymous"

            raw_date      = date_span.get_text(strip=True) if date_span else ""
            review_date   = _parse_date(raw_date)

            records.append(ReviewRecord(
                product_name=product_name[:300],
                category=category,
                review_text=full_text[:2000],
                star_rating=star_rating,
                reviewer_name=reviewer_name[:100],
                review_date=review_date,
                verified_purchase=bool(verified_icon),
                helpful_votes=0,
                product_url=product_url[:500],
            ))
        except Exception as exc:
            logger.warning("Error parsing review article: %s", exc)

    logger.info("Product '%s' (%s): %d reviews from SKU %s", product_name[:60], category, len(records), sku)
    time.sleep(REQUEST_DELAY)
    return records


# --------------------------------------------------------------------------- #
# DB operations
# --------------------------------------------------------------------------- #
def insert_reviews(records: list[ReviewRecord]) -> int:
    if not records:
        return 0
    rows = [
        (r.product_name, r.category, r.review_text, r.star_rating,
         r.reviewer_name, r.review_date, r.verified_purchase,
         r.helpful_votes, r.product_url)
        for r in records
    ]
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            execute_values(
                cur,
                """
                INSERT INTO raw_reviews
                    (product_name, category, review_text, star_rating,
                     reviewer_name, review_date, verified_purchase,
                     helpful_votes, product_url)
                VALUES %s
                ON CONFLICT (product_name, reviewer_name, review_date) DO NOTHING
                """,
                rows,
            )
            inserted = cur.rowcount
        conn.commit()
    finally:
        conn.close()
    return inserted


# --------------------------------------------------------------------------- #
# Main entry point
# --------------------------------------------------------------------------- #
def run_scrape() -> int:
    """Full scrape across all categories. Returns total reviews inserted."""
    total_inserted = 0

    for category_label, category_url in CATEGORIES.items():
        logger.info("=== Scraping category: %s ===", category_label)

        # Fresh session per category — primed by the listing page request
        session = _make_session()

        products = scrape_product_urls(session, category_label, category_url)
        logger.info("Found %d products for %s", len(products), category_label)

        all_records: list[ReviewRecord] = []
        for product_name, product_url in products:
            records = scrape_reviews_for_product(session, product_name, product_url, category_label)
            all_records.extend(records)

        inserted = insert_reviews(all_records)
        logger.info("Category '%s': %d reviews scraped, %d inserted", category_label, len(all_records), inserted)
        total_inserted += inserted

    logger.info("Total reviews inserted this run: %d", total_inserted)
    return total_inserted


if __name__ == "__main__":
    run_scrape()
