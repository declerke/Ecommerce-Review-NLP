-- mart_category_sentiment: aggregated sentiment per category
{{
    config(
        materialized='table',
        schema='marts'
    )
}}

SELECT
    category,
    COUNT(*)                                                AS total_reviews,
    ROUND(AVG(star_rating)::NUMERIC, 2)                     AS avg_star_rating,
    ROUND(AVG(overall_score)::NUMERIC, 4)                   AS avg_sentiment_score,
    COUNT(*) FILTER (WHERE overall_label = 'Positive')      AS positive_count,
    COUNT(*) FILTER (WHERE overall_label = 'Neutral')       AS neutral_count,
    COUNT(*) FILTER (WHERE overall_label = 'Negative')      AS negative_count,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE overall_label = 'Positive') / NULLIF(COUNT(*), 0),
        1
    )                                                       AS positive_pct,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE overall_label = 'Neutral') / NULLIF(COUNT(*), 0),
        1
    )                                                       AS neutral_pct,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE overall_label = 'Negative') / NULLIF(COUNT(*), 0),
        1
    )                                                       AS negative_pct,
    -- Rating distribution
    COUNT(*) FILTER (WHERE star_rating = 5)                 AS five_star,
    COUNT(*) FILTER (WHERE star_rating = 4)                 AS four_star,
    COUNT(*) FILTER (WHERE star_rating = 3)                 AS three_star,
    COUNT(*) FILTER (WHERE star_rating = 2)                 AS two_star,
    COUNT(*) FILTER (WHERE star_rating = 1)                 AS one_star,
    CURRENT_TIMESTAMP                                       AS updated_at
FROM {{ ref('int_review_enriched') }}
WHERE overall_label IS NOT NULL
GROUP BY category
ORDER BY category
