# 🛍️ E-Commerce Review Sentiment Pipeline: NLP Intelligence for Jumia Kenya

**E-Commerce Review Sentiment Pipeline** is a production-grade NLP data engineering solution that scrapes live product reviews from Jumia Kenya across four consumer electronics categories, applies three distinct HuggingFace NLP models to classify overall sentiment, perform four-dimension aspect-based sentiment analysis (ABSA), and score each review for authenticity, then transforms the enriched results through a three-layer dbt pipeline into analytical mart tables surfaced across a four-tab Streamlit dashboard — the complete stack a data science team at an e-commerce platform would use to monitor product reputation, detect suspicious reviews, and understand which product dimensions (price, quality, delivery, service) drive buyer satisfaction.

| Metric | Value |
|--------|-------|
| Reviews scraped | 408 (4 categories · Jumia Kenya) |
| Sentiment scored | 408 (cardiffnlp/twitter-roberta-base-sentiment-latest) |
| Aspect rows | 1,632 (4 aspects × 408 reviews) |
| Authenticity scored | 408 (heuristic scoring) |
| Overall positive sentiment | 74.8% |
| Avg star rating | 4.10 / 5 |
| NLP rating accuracy | 81.1% within 1 star of actual |
| Airflow tasks | 6 (scrape → 3× NLP → dbt → cache) |
| dbt models | 9 (3 staging · 1 intermediate · 5 marts) |
| dbt tests | 44 (all passing) |
| Pytest tests | 71 (all passing) |
| Dashboard tabs | 4 |
| Cost to run | $0 — open-source models + local stack only |

---

## 🎯 Project Goal

E-commerce platforms operating in Kenya and across Sub-Saharan Africa collect thousands of product reviews daily, but most of that text data is never analysed — it sits in a database while product managers make decisions based only on star averages. The challenge is not the absence of data but the absence of NLP infrastructure capable of extracting structured signals (sentiment, aspect-level scores, authenticity flags) from unstructured review text at the speed needed for operational decisions.

Jumia Kenya is East Africa's largest e-commerce marketplace, handling product categories from consumer electronics to household appliances across a market where post-purchase reviews reflect genuine price sensitivity, delivery reliability, and product durability concerns specific to the Kenyan consumer context. Reviews on Jumia carry product-specific signal: a 4-star review mentioning "slow delivery but great quality" contains two contradictory aspect signals invisible to a simple star average.

This pipeline extracts that signal. It scrapes live Jumia Kenya reviews for Smartphones, Laptops, TVs, and Home Appliances using a session-primed requests/BeautifulSoup scraper that navigates Cloudflare bot protection, applies the Cardiff NLP RoBERTa model for overall sentiment, a zero-shot NLI cross-encoder for four-dimension ABSA, and a heuristic authenticity scorer to flag verified purchases and detect suspicious review patterns. All NLP outputs are loaded to PostgreSQL, transformed through dbt into five analytical mart tables, and served across a four-tab Streamlit dashboard with dark theme, Plotly visualisations, and live filtering — demonstrating the full production NLP data pipeline a data engineering team at Jumia, Kilimall, or any African e-commerce platform would operate.

---

## 🧬 System Architecture

1. **Scraping — Jumia Kenya (requests + BeautifulSoup4)** — `src/scraper.py` navigates Jumia's product listing pages for four categories (Smartphones, Laptops, TVs, Home Appliances) using a `requests.Session()` primed per category by a listing page hit before any product page request, which establishes the Cloudflare session cookies required for product pages to return HTTP 200 rather than 403; product URLs are extracted verbatim from `a.core` listing hrefs (which include the `.html` extension Jumia requires); SKU identifiers are extracted from product page HTML via regex against the `/catalog/productratingsreviews/sku/{SKU}/` review endpoint pattern; reviews are fetched from that JSON endpoint, parsed from `article.-pvm.-hr._bet` elements, and loaded to `public.raw_reviews` (PostgreSQL) via `ON CONFLICT DO NOTHING` so daily re-runs never duplicate records.

2. **Sentiment Analysis — Cardiff NLP RoBERTa** — `src/sentiment.py` loads `cardiffnlp/twitter-roberta-base-sentiment-latest` (~500MB) via HuggingFace Transformers, classifying each review text into Positive / Neutral / Negative with a floating-point confidence score; a `predicted_rating` is derived from the sentiment score (mapped to a 1–5 scale) enabling cross-validation against the reviewer's actual star rating; results are inserted to `public.raw_sentiment` with `ON CONFLICT (review_id) DO NOTHING`, meaning only unprocessed reviews are classified on each DAG run — incremental processing is built into the fetch query.

3. **Aspect-Based Sentiment Analysis — Zero-Shot NLI Cross-Encoder** — `src/aspect_sentiment.py` applies `cross-encoder/nli-MiniLM2-L6-H768` (~90MB) for four-dimension ABSA across price, quality, delivery, and service; rather than 1,632 sequential individual inference calls (which would take hours on CPU), the pipeline restructures to 4 batched `pipeline()` calls — one per aspect, all 408 reviews at once with `batch_size=32` — reducing wall-clock ABSA time from 13+ hours to approximately 4 minutes on CPU; each aspect is scored against three hypothesis labels (positive, negative, neutral) with the winning hypothesis identified from the sorted `labels[0]` return value (not from index position in the scores list, which would always select the first hypothesis due to the pipeline's descending sort); results are stored as `(review_id, aspect, sentiment_label, confidence_score)` in `public.raw_aspect_sentiment`.

4. **Authenticity Scoring — Heuristic Signals** — `src/authenticity.py` computes a composite authenticity score for each review using observable heuristics: word count (very short reviews receive lower scores), verified_purchase flag, helpful_votes count, and review text characteristics; reviews are classified as `genuine`, `suspicious`, or `unverified`; this layer runs immediately after scraping (parallel with sentiment and ABSA in the DAG) since it requires no model download.

5. **dbt Transformation Layer — 3-Layer PostgreSQL** — 9 dbt models across staging, intermediate, and mart layers; `generate_schema_name.sql` macro resolves custom schema names directly (staging → `staging`, intermediate → `intermediate`, marts → `marts`) rather than prepending the default schema, which is required for Streamlit queries referencing `marts.mart_*` to resolve correctly; a local `unique_combination_of_columns` macro avoids the `dbt_utils` package dependency; staging cleans and casts raw NLP outputs; `int_review_enriched` joins all four raw tables into a single grain (one row per review with all NLP outputs); five mart tables aggregate to the exact grain each dashboard tab needs.

6. **Streamlit Dashboard — 4-Tab Dark Theme** — `app.py` serves a dark-themed Streamlit application with four tabs (Sentiment Overview, Aspect Analysis, Rating Intelligence, Review Explorer); all mart queries use `@st.cache_data(ttl=300)` with psycopg2 connections; the Review Explorer tab provides live filtering by category, sentiment label, authenticity flag, star rating range, and keyword search across all 408 reviews; the dashboard handles empty mart state gracefully when the DAG has not yet run; the dataframe component CSS is scoped to the container element only (not `*` children) to avoid overriding the Glide Data Grid canvas background that makes table content invisible.

All six stages run as an **Apache Airflow 3.0 DAG** (`ecommerce_review_nlp_pipeline`) scheduled daily with `scrape_reviews` fanning out to three parallel NLP tasks (`run_sentiment_analysis`, `run_aspect_sentiment`, `run_authenticity_scoring`), then converging into `run_dbt_models`, and finally `refresh_cache` for monitoring.

---

## 🛠️ Technical Stack

| **Layer** | **Tool** | **Version** |
|---|---|---|
| Orchestration | Apache Airflow (LocalExecutor, AIP-72 Task SDK) | 3.0.1 |
| Application database | PostgreSQL | 15-alpine |
| Data transformation | dbt-postgres | 1.8.0 |
| Web scraping | requests + BeautifulSoup4 + lxml | 2.33+ / 4.12+ / 5.2+ |
| NLP — overall sentiment | HuggingFace cardiffnlp/twitter-roberta-base-sentiment-latest | Transformers 4.40+ |
| NLP — ABSA | HuggingFace cross-encoder/nli-MiniLM2-L6-H768 | Transformers 4.40+ |
| Deep learning runtime | PyTorch (CPU) | 2.2+ |
| Dashboard | Streamlit | 1.45+ |
| Visualisation | Plotly Express + Graph Objects | 5.24+ |
| Data manipulation | pandas + NumPy | 2.2+ / 1.26+ |
| Database driver | psycopg2-binary | 2.9.9+ |
| Containerisation | Docker Compose (5 services) | — |
| Language | Python | 3.11 |

---

## 📊 Performance & Results

- **408 reviews scraped** across Smartphones (120), TVs (177), Laptops (71), and Home Appliances (40) in approximately 4 minutes including Cloudflare session priming and SKU extraction for each product
- **Sentiment classification** (`cardiffnlp/twitter-roberta-base-sentiment-latest`) processes all 408 reviews in ~7 minutes on CPU; 305 Positive (74.8%), 42 Neutral (10.3%), 61 Negative (15.0%)
- **ABSA batch inference** (`cross-encoder/nli-MiniLM2-L6-H768`) produces 1,632 aspect rows in ~4 minutes — 4 batched pipeline calls (one per aspect, 408 reviews each at batch_size=32) rather than 1,632 sequential calls; prior model (`facebook/bart-large-mnli`, 1.6GB) required 13+ hours on CPU for the same workload
- **Rating accuracy** — NLP-predicted ratings agree within 1 star of actual reviewer rating in **81.1%** of cases; average absolute delta of **0.64 stars** across all 408 reviews
- **13 contradiction reviews** detected where text sentiment directly contradicts star rating (Positive text with ≤2 stars, or Negative text with ≥4 stars) — the raw input for a review quality monitoring system
- **dbt test suite** (44 tests across 3 layers) passes in under 30s; covers not_null, unique, accepted_values on all sentiment labels and aspect enums, and unique_combination_of_columns on `mart_aspect_breakdown`
- **Full 6-task pipeline** (scrape → 3× NLP → dbt → cache) completes end-to-end in approximately **20 minutes** on CPU — incremental on re-runs since all NLP insert queries use `ON CONFLICT DO NOTHING`
- **$0 operating cost** — all NLP models downloaded from HuggingFace Hub once and cached in a named Docker volume; no API keys required; Jumia data is publicly accessible

---

## 📸 Dashboard

### Airflow DAG — 6/6 Success

![DAG Success](assets/succesful%20dag%20runs.png)

*All six pipeline tasks completing successfully: scrape_reviews fans out to three parallel NLP tasks (run_sentiment_analysis, run_aspect_sentiment, run_authenticity_scoring), then converges into run_dbt_models and refresh_cache. Daily schedule with 2 retries and 5-minute retry delay.*

### Sentiment Overview — KPI Cards & Category Donuts

![Sentiment Overview](assets/sentiment%20overview.png)

*Executive sentiment summary with four KPI cards (total reviews, positive %, negative %, avg star rating) and per-category sentiment donut charts showing Positive/Neutral/Negative breakdown for each of the four product categories. Home Appliances leads at 82.5% positive; Laptops lowest at 70.4%.*

### Sentiment Trend & 7-Day Rolling Average

![Sentiment Trend](assets/sentiment%20score%2C%207%20day%20rolling.png)

*Sentiment score trend over time by category (top) and 7-day rolling average star rating (bottom). The time series spans the review dates in the dataset, revealing seasonal or batch-upload patterns in how Jumia reviews accumulate.*

### Top Rated Products & Star Distribution

![Top Rated & Distribution](assets/top%20rated%2C%20star%20distribution.png)

*Highest and lowest rated products with ≥3 reviews (left/right tables with average rating and review count) and stacked bar chart of star rating distribution by category — makes it immediately visible that TVs (177 reviews) dominate the dataset and that 5-star reviews are the modal rating across all categories.*

### Aspect Analysis — Positive Sentiment Heatmap

![Aspect Analysis](assets/aspect%20analysis.png)

*Category × aspect heatmap (Positive %) with interactive category selector showing the sentiment breakdown grouped bar for the selected category. Colour scale runs red (0%) to green (100%), enabling at-a-glance identification of which category/aspect combinations have the strongest or weakest positive sentiment.*

### Most Praised, Most Complained, Model Confidence

![ABSA Breakdown](assets/most%20praised%2C%20complained%2C%20confidence.png)

*Most praised aspects (avg positive %) and most complained about aspects (avg negative %) side by side, with model confidence bar chart showing how reliably the NLI cross-encoder classifies each aspect dimension.*

### Rating Intelligence — Predicted vs Actual Scatter

![Rating Intelligence](assets/rating%20intelligence.png)

*Scatter plot of NLP-predicted rating vs actual star rating colour-coded by category. The dashed diagonal is the perfect prediction line; points above it indicate reviews where NLP sentiment reads more positively than the star rating suggests. Paired with a rating delta histogram showing the distribution of (actual − predicted) across all 408 reviews.*

### Rating Delta, Accuracy Table & Suspicious Reviews

![Rating Accuracy](assets/rating%20delta%2C%20accuracy%2C%20suspicious.png)

*Per-category rating accuracy table (Avg Actual, Avg Predicted, Avg |Delta|, Within 1 Star %, Positive Text / Low Star, Negative Text / High Star) and suspicious reviews table listing the 13 reviews where sentiment label directly contradicts star rating — the core output for a review quality or fraud detection team.*

### Review Explorer — Filters & Review Table

![Review Explorer](assets/review%20explorer.png)

*Live filterable review explorer with category, sentiment, authenticity flag, and star rating range filters plus keyword search across review text. Shows per-filter KPI summary cards (filtered count, avg rating, positive %, suspicious %).*

![Review Table](assets/review%20table.png)

*Full review table with all columns: product name, category, star rating (rendered as ★ symbols), overall sentiment label, authenticity flag, authenticity score, word count, per-aspect sentiment (price/quality/delivery/service), reviewer name, review date, and verified purchase status. Supports CSV export of the filtered result set.*

---

## 🛒 Product Categories & NLP Models

| Category | Reviews | Avg Rating | Positive % | Scrape Source |
|---|---|---|---|---|
| **TVs** | 177 | 4.15 | 76.3% | jumia.co.ke/televisions/ |
| **Smartphones** | 120 | 3.99 | 72.5% | jumia.co.ke/smartphones/ |
| **Laptops** | 71 | 3.66 | 70.4% | jumia.co.ke/laptops/ |
| **Home Appliances** | 40 | 4.58 | 82.5% | jumia.co.ke/home-appliances/ |

| NLP Model | Task | Size | Inference Time (408 reviews) |
|---|---|---|---|
| `cardiffnlp/twitter-roberta-base-sentiment-latest` | Overall sentiment (3-class) | ~500MB | ~7 minutes |
| `cross-encoder/nli-MiniLM2-L6-H768` | ABSA zero-shot (4 aspects) | ~90MB | ~4 minutes |
| Heuristic scorer | Authenticity classification | N/A | < 1 second |

---

## 🧠 Key Design Decisions

- **Session-primed scraping to bypass Cloudflare bot protection:** Jumia Kenya serves product pages via Cloudflare, which issues challenge cookies on the first hit to a new session. Attempting to request a product page URL directly (even with realistic browser headers) returns HTTP 403 because the session has no challenge cookie. The fix is to use `requests.Session()` and prime it by hitting the category listing page first — this establishes the cookie, and all subsequent product page and review API requests within the same session succeed. A fresh session is created per category to isolate cookie state. This is a real-world scraping constraint specific to Cloudflare-protected sites and mirrors exactly what a production web data extraction team would implement.

- **Review API via SKU extraction rather than JavaScript rendering:** Jumia's product pages do not render review HTML in the initial server response — reviews are loaded dynamically by JavaScript. Instead of running Playwright or Selenium to render JavaScript, the pipeline extracts the SKU identifier from the product page's raw HTML using a regex pattern matching the `/catalog/productratingsreviews/sku/{SKU}/` endpoint URL embedded in the page source, then calls that JSON endpoint directly. This reduces dependencies (no headless browser), dramatically speeds up extraction, and is more stable than CSS selector scraping of dynamically rendered review components.

- **Swapping facebook/bart-large-mnli for cross-encoder/nli-MiniLM2-L6-H768 for ABSA:** The original ABSA implementation used `facebook/bart-large-mnli` (1.6GB), which on CPU processes one (text, hypothesis) pair at approximately 30 seconds. With 408 reviews × 4 aspects × 3 hypotheses = 4,896 pairs, the runtime extrapolated to over 40 hours. The replacement NLI cross-encoder (`nli-MiniLM2-L6-H768`, 90MB) processes the same workload in approximately 4 minutes by batching all 408 reviews for each aspect in a single pipeline call with `batch_size=32`. The smaller model is purpose-built for pairwise inference and outperforms the generative BART model on this specific task structure.

- **Fixing the zero-shot pipeline label selection bug:** The HuggingFace `zero-shot-classification` pipeline returns `labels` and `scores` sorted descending by score — `labels[0]` is always the winning hypothesis. Using `scores.index(max(scores))` to find the winning index always returns 0 (since `scores[0]` is already the max), which then maps to "positive" via the label map for every single review and every aspect. The correct approach is to match `labels[0]` (the winning hypothesis text string) back to its original position in the `ASPECT_HYPOTHESES` list to determine which sentiment it represents. This bug caused the initial ABSA results to show 100% positive for all aspects — the fix restored realistic sentiment distributions.

- **Incremental NLP processing with ON CONFLICT DO NOTHING:** All three NLP tasks use a fetch query that retrieves only reviews not yet present in their respective output table (`WHERE r.id NOT IN (SELECT review_id FROM raw_sentiment)`), and all inserts use `ON CONFLICT (review_id) DO NOTHING`. This means daily re-runs only classify new reviews added since the last successful run — the full 408-review run on first execution takes ~20 minutes but subsequent daily runs processing 10–30 new reviews complete in under 2 minutes. This incremental pattern is what makes the pipeline production-viable for daily scheduling.

- **Custom dbt macros instead of dbt_utils dependency:** The mart schema uses a `unique_combination_of_columns` test on `mart_aspect_breakdown` (category + aspect must be unique together). Rather than adding `dbt-utils` as a package dependency — which requires a `packages.yml`, a `dbt deps` step in CI, and internet access inside the Docker build — the test is implemented as a local macro in `dbt/macros/unique_combination_of_columns.sql`. This reduces the dependency surface of the container and eliminates a build-time network call.

- **CSS scoping fix for Streamlit dataframe tables:** Streamlit's `st.dataframe()` renders using Glide Data Grid, which draws cell content on an HTML canvas element. The initial CSS rule `[data-testid="stDataFrame"] * { background-color: #161b22 }` applied the dark background to all DOM children of the dataframe container including the `.dvn-scroller` overlay div — an opaque element that sits on top of the canvas and captures scroll events. Setting that div's background to an opaque dark colour made it cover the canvas entirely, rendering all table content invisible while the canvas was actively painting white cells underneath. The fix scopes the CSS to the container element only, leaving the scroller's default transparent background intact.

---

## 📂 Project Structure

```text
ecommerce-review-nlp/
├── app.py                          # Streamlit dashboard — 4 tabs, dark theme, Plotly
├── Dockerfile                      # Airflow worker image (Python 3.11, HuggingFace, dbt)
├── Dockerfile.streamlit            # Streamlit image (separate from Airflow)
├── docker-compose.yml              # 5-service stack: postgres, airflow-init, dag-processor, webserver, scheduler, streamlit
├── init.sql                        # PostgreSQL init: creates airflow + ecommerce_reviews DBs, raw_* tables
├── requirements.txt                # All Python dependencies pinned
├── .env.example                    # Environment variable template
│
├── dags/
│   └── ecommerce_review_dag.py     # Airflow DAG: 6 tasks, daily schedule, 2 retries
│
├── src/
│   ├── scraper.py                  # Jumia Kenya scraper: session-primed, SKU extraction, review API
│   ├── sentiment.py                # Cardiff NLP RoBERTa: overall sentiment + predicted_rating
│   ├── aspect_sentiment.py         # NLI cross-encoder ABSA: 4 aspects × 408 reviews batched
│   ├── authenticity.py             # Heuristic authenticity scorer: genuine/suspicious/unverified
│   └── db_utils.py                 # Shared psycopg2 connection factory from env vars
│
├── dbt/
│   ├── dbt_project.yml             # dbt project config: ecommerce_review_nlp
│   ├── profiles.yml                # PostgreSQL connection profile
│   ├── macros/
│   │   ├── generate_schema_name.sql         # Resolves staging/intermediate/marts without prefix
│   │   └── unique_combination_of_columns.sql # Local test macro (avoids dbt_utils dependency)
│   └── models/
│       ├── staging/
│       │   ├── sources.yml                  # raw_reviews, raw_sentiment, raw_aspect_sentiment sources
│       │   ├── schema.yml                   # 18 tests across stg_reviews, stg_sentiment, stg_aspect_sentiment
│       │   ├── stg_reviews.sql              # Casts star_rating, trims text, adds scraped_at timestamp
│       │   ├── stg_sentiment.sql            # Normalises overall_label, adds sentiment_id surrogate key
│       │   └── stg_aspect_sentiment.sql     # Pivots aspect rows, adds aspect_id surrogate key
│       ├── intermediate/
│       │   ├── schema.yml                   # 4 tests on int_review_enriched
│       │   └── int_review_enriched.sql      # Joins all NLP outputs: one row per review with all signals
│       └── marts/
│           ├── schema.yml                   # 22 tests across 5 mart tables
│           ├── mart_category_sentiment.sql  # Sentiment aggregates per category (KPIs, pct breakdown)
│           ├── mart_aspect_breakdown.sql    # Aspect × category cross-tab with positive/neutral/negative pct
│           ├── mart_rating_accuracy.sql     # Predicted vs actual star rating deltas per category
│           ├── mart_authenticity_report.sql # Authenticity flag distribution per category
│           └── mart_daily_volume.sql        # Daily review count and 7-day rolling avg rating
│
├── tests/
│   ├── conftest.py                 # Shared pytest fixtures (mock reviews, sentiment records)
│   ├── test_scraper.py             # 22 unit tests: session priming, SKU extraction, HTML parsing
│   ├── test_sentiment.py           # 20 unit tests: label mapping, predicted_rating derivation
│   ├── test_authenticity.py        # 21 unit tests: heuristic scorer, flag classification
│   └── test_db_integration.py      # 8 integration tests: insert → query round-trips
│
└── assets/                         # Dashboard screenshots
    ├── succesful dag runs.png
    ├── sentiment overview.png
    ├── sentiment score, 7 day rolling.png
    ├── top rated, star distribution.png
    ├── aspect analysis.png
    ├── most praised, complained, confidence.png
    ├── rating intelligence.png
    ├── rating delta, accuracy, suspicious.png
    ├── review explorer.png
    └── review table.png
```

---

## ⚙️ Installation & Setup

**Prerequisites:** Docker Desktop (WSL2 backend on Windows), at least 8GB RAM, 10GB free disk for HuggingFace model cache.

```bash
# 1. Clone the repository
git clone https://github.com/declerke/Ecommerce-Review-NLP.git
cd Ecommerce-Review-NLP

# 2. Copy environment config
cp .env.example .env
# No edits needed — all credentials are in docker-compose.yml defaults

# 3. Build and start all services (first run downloads HuggingFace models ~600MB)
docker compose up --build -d

# 4. Wait for airflow-init to complete (~2 minutes)
docker compose logs airflow-init -f

# 5. Trigger the pipeline
docker exec <airflow-webserver-container> airflow dags trigger ecommerce_review_nlp_pipeline

# 6. Monitor progress at http://localhost:8080 (admin / admin)
# 7. View dashboard at http://localhost:8501 after DAG completes
```

| Service | URL | Credentials |
|---|---|---|
| Airflow | http://localhost:8080 | admin / admin |
| Streamlit Dashboard | http://localhost:8501 | — |
| PostgreSQL | localhost:5432 | reviews_user / reviews_pass |

```bash
# Run pytest suite (71 tests)
docker exec <airflow-worker-container> bash -c "cd /opt/airflow && python -m pytest tests/ -v"

# Run dbt tests manually (44 tests)
docker exec <airflow-worker-container> dbt test \
  --project-dir /opt/airflow/dbt \
  --profiles-dir /opt/airflow/dbt
```

---

## 🗄️ dbt Layer Breakdown

### Staging Layer (3 models · 18 tests)

| Model | Source Table | Key Transformations |
|---|---|---|
| `stg_reviews` | `public.raw_reviews` | Cast star_rating to INT, trim review_text, add surrogate review_id |
| `stg_sentiment` | `public.raw_sentiment` | Normalise overall_label case, add sentiment_id surrogate, join predicted_rating |
| `stg_aspect_sentiment` | `public.raw_aspect_sentiment` | Add aspect_id surrogate, validate aspect ∈ {price, quality, delivery, service} |

### Intermediate Layer (1 model · 4 tests)

| Model | Grain | Description |
|---|---|---|
| `int_review_enriched` | 1 row per review | Full left join of stg_reviews → stg_sentiment → stg_aspect_sentiment → raw_authenticity; exposes all NLP signals in a single queryable record for the dashboard's Review Explorer |

### Mart Layer (5 models · 22 tests)

| Model | Grain | Powers |
|---|---|---|
| `mart_category_sentiment` | 1 row per category | Sentiment Overview KPIs, donut charts, star distribution |
| `mart_aspect_breakdown` | 1 row per category × aspect | Aspect Analysis heatmap, breakdown bar, praised/complained charts |
| `mart_rating_accuracy` | 1 row per category | Rating Intelligence KPIs, accuracy table, contradiction counts |
| `mart_authenticity_report` | 1 row per category | Authenticity summary (genuine/suspicious/unverified pct) |
| `mart_daily_volume` | 1 row per date × category | Sentiment trend line, 7-day rolling average star rating |

---

## 🎓 Skills Demonstrated

- **Web scraping with bot protection bypass** — implements session-priming cookie strategy for Cloudflare-protected pages, SKU regex extraction from raw HTML, and JSON review API consumption; directly applicable to any data engineering role requiring live e-commerce or web data ingestion
- **Production NLP pipeline engineering** — integrates three HuggingFace models (transformer-based sentiment, NLI cross-encoder ABSA, heuristic scorer) in a single orchestrated pipeline with incremental processing, cache management, and GPU-optional CPU inference — the pattern used by ML engineering teams productionising NLP at scale
- **Batched inference optimisation** — restructures 1,632 sequential NLI calls into 4 batched pipeline calls using HuggingFace's `batch_size` parameter, achieving a 200× wall-clock speedup (13 hours → 4 minutes); demonstrates understanding of inference throughput bottlenecks critical for ML infrastructure roles
- **Apache Airflow 3.0 orchestration (AIP-72 Task SDK)** — builds a fan-out/fan-in DAG with three parallel NLP tasks, configures execution timeouts, retry logic, and daily scheduling; uses Airflow 3.0 provider import paths for forward compatibility
- **dbt three-layer data modelling on PostgreSQL** — implements staging/intermediate/mart separation with 44 tests, custom macros (generate_schema_name, unique_combination_of_columns), and schema resolution that aligns with downstream Streamlit query patterns
- **Docker Compose multi-service orchestration** — manages 5 containers (PostgreSQL, Airflow init, DAG processor, webserver/API server, Streamlit) with health checks, named volumes for HuggingFace model caching, and gosu for privilege de-escalation in init containers
- **Analytical dashboard development** — builds a four-tab Streamlit application with Plotly dark theme, live filter controls, cached mart queries, and a full review explorer with CSV export; resolves a Glide Data Grid CSS scoping bug where an opaque overlay div was covering the canvas-rendered table content
- **Aspect-Based Sentiment Analysis (ABSA)** — applies zero-shot NLI classification for four product dimensions (price, quality, delivery, service) without fine-tuning, demonstrating transfer learning on domain-specific e-commerce text — a direct match for NLP/ML engineer job requirements specifying sentiment analysis and opinion mining
- **Data quality and authenticity detection** — implements heuristic review authenticity scoring and detects 13 contradiction reviews where NLP sentiment contradicts the reviewer's own star rating — the analytical foundation of a review quality monitoring system
