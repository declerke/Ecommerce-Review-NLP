-- mart_aspect_breakdown: aspect sentiment % breakdown per category
{{
    config(
        materialized='table',
        schema='marts'
    )
}}

WITH aspect_flat AS (
    SELECT
        category,
        review_id,
        'price'    AS aspect, price_sentiment    AS sentiment, price_confidence    AS confidence
    FROM {{ ref('int_review_enriched') }}
    WHERE price_sentiment IS NOT NULL

    UNION ALL

    SELECT
        category,
        review_id,
        'quality'  AS aspect, quality_sentiment  AS sentiment, quality_confidence  AS confidence
    FROM {{ ref('int_review_enriched') }}
    WHERE quality_sentiment IS NOT NULL

    UNION ALL

    SELECT
        category,
        review_id,
        'delivery' AS aspect, delivery_sentiment AS sentiment, delivery_confidence AS confidence
    FROM {{ ref('int_review_enriched') }}
    WHERE delivery_sentiment IS NOT NULL

    UNION ALL

    SELECT
        category,
        review_id,
        'service'  AS aspect, service_sentiment  AS sentiment, service_confidence  AS confidence
    FROM {{ ref('int_review_enriched') }}
    WHERE service_sentiment IS NOT NULL
)

SELECT
    category,
    aspect,
    COUNT(*)                                                        AS total_mentions,
    COUNT(*) FILTER (WHERE sentiment = 'positive')                  AS positive_count,
    COUNT(*) FILTER (WHERE sentiment = 'neutral')                   AS neutral_count,
    COUNT(*) FILTER (WHERE sentiment = 'negative')                  AS negative_count,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE sentiment = 'positive') / NULLIF(COUNT(*), 0),
        1
    )                                                               AS positive_pct,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE sentiment = 'neutral') / NULLIF(COUNT(*), 0),
        1
    )                                                               AS neutral_pct,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE sentiment = 'negative') / NULLIF(COUNT(*), 0),
        1
    )                                                               AS negative_pct,
    ROUND(AVG(confidence)::NUMERIC, 4)                              AS avg_confidence,
    CURRENT_TIMESTAMP                                               AS updated_at
FROM aspect_flat
GROUP BY category, aspect
ORDER BY category, aspect
