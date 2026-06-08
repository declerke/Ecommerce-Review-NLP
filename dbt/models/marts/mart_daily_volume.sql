-- mart_daily_volume: daily review volume + avg rating trend
{{
    config(
        materialized='table',
        schema='marts'
    )
}}

SELECT
    review_date,
    category,
    COUNT(*)                                    AS review_count,
    ROUND(AVG(star_rating)::NUMERIC, 2)         AS avg_star_rating,
    ROUND(AVG(overall_score)::NUMERIC, 4)       AS avg_sentiment_score,
    COUNT(*) FILTER (WHERE overall_label = 'Positive') AS positive_count,
    COUNT(*) FILTER (WHERE overall_label = 'Neutral')  AS neutral_count,
    COUNT(*) FILTER (WHERE overall_label = 'Negative') AS negative_count,
    -- Rolling 7-day average using window
    ROUND(
        AVG(AVG(star_rating)) OVER (
            PARTITION BY category
            ORDER BY review_date
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        )::NUMERIC,
        2
    )                                           AS rolling_7d_avg_rating,
    CURRENT_TIMESTAMP                           AS updated_at
FROM {{ ref('int_review_enriched') }}
WHERE review_date IS NOT NULL
GROUP BY review_date, category
ORDER BY review_date DESC, category
