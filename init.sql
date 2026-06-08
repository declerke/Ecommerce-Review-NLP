-- Create Airflow user and database
CREATE USER airflow WITH PASSWORD 'airflow';
CREATE DATABASE airflow OWNER airflow;

-- Create application user and database
CREATE USER reviews_user WITH PASSWORD 'reviews_pass';
CREATE DATABASE ecommerce_reviews OWNER reviews_user;

-- Grant privileges
\c ecommerce_reviews

-- raw_reviews: holds all scraped review data
CREATE TABLE IF NOT EXISTS raw_reviews (
    id            SERIAL PRIMARY KEY,
    product_name  TEXT NOT NULL,
    category      TEXT NOT NULL,
    review_text   TEXT,
    star_rating   INTEGER CHECK (star_rating BETWEEN 1 AND 5),
    reviewer_name TEXT,
    review_date   DATE,
    verified_purchase BOOLEAN DEFAULT FALSE,
    helpful_votes INTEGER DEFAULT 0,
    product_url   TEXT,
    scraped_at    TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (product_name, reviewer_name, review_date)
);

-- raw_sentiment: overall sentiment from cardiffnlp model
CREATE TABLE IF NOT EXISTS raw_sentiment (
    id              SERIAL PRIMARY KEY,
    review_id       INTEGER REFERENCES raw_reviews(id) ON DELETE CASCADE,
    overall_label   TEXT CHECK (overall_label IN ('Positive', 'Neutral', 'Negative')),
    overall_score   FLOAT CHECK (overall_score BETWEEN 0.0 AND 1.0),
    predicted_rating FLOAT CHECK (predicted_rating BETWEEN 1.0 AND 5.0),
    rating_delta    FLOAT,   -- actual - predicted
    processed_at    TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (review_id)
);

-- raw_aspect_sentiment: ABSA results per review per aspect
CREATE TABLE IF NOT EXISTS raw_aspect_sentiment (
    id               SERIAL PRIMARY KEY,
    review_id        INTEGER REFERENCES raw_reviews(id) ON DELETE CASCADE,
    aspect           TEXT CHECK (aspect IN ('price', 'quality', 'delivery', 'service')),
    sentiment_label  TEXT CHECK (sentiment_label IN ('positive', 'neutral', 'negative')),
    confidence_score FLOAT CHECK (confidence_score BETWEEN 0.0 AND 1.0),
    processed_at     TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (review_id, aspect)
);

-- raw_authenticity: heuristic authenticity scoring
CREATE TABLE IF NOT EXISTS raw_authenticity (
    id                SERIAL PRIMARY KEY,
    review_id         INTEGER REFERENCES raw_reviews(id) ON DELETE CASCADE,
    word_count        INTEGER,
    authenticity_flag TEXT CHECK (authenticity_flag IN ('genuine', 'suspicious', 'unverified')),
    authenticity_score FLOAT CHECK (authenticity_score BETWEEN 0.0 AND 1.0),
    processed_at      TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (review_id)
);

-- Grant all to reviews_user
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO reviews_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO reviews_user;
GRANT USAGE ON SCHEMA public TO reviews_user;

-- Also allow the airflow postgres user
GRANT ALL PRIVILEGES ON DATABASE ecommerce_reviews TO postgres;
