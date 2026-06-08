-- mart_rating_accuracy: predicted vs actual rating analysis per category
{{
    config(
        materialized='table',
        schema='marts'
    )
}}

SELECT
    category,
    COUNT(*)                                                    AS total_reviews,
    ROUND(AVG(star_rating)::NUMERIC, 2)                         AS avg_actual_rating,
    ROUND(AVG(predicted_rating)::NUMERIC, 2)                    AS avg_predicted_rating,
    ROUND(AVG(ABS(rating_delta))::NUMERIC, 2)                   AS avg_abs_delta,
    ROUND(AVG(rating_delta)::NUMERIC, 2)                        AS avg_delta,
    -- Contradictions: text suggests opposite of star rating
    -- Positive text but 1-2 stars, or Negative text but 4-5 stars
    COUNT(*) FILTER (
        WHERE overall_label = 'Positive' AND star_rating <= 2
    )                                                           AS positive_text_low_star,
    COUNT(*) FILTER (
        WHERE overall_label = 'Negative' AND star_rating >= 4
    )                                                           AS negative_text_high_star,
    COUNT(*) FILTER (WHERE ABS(rating_delta) > 2)               AS high_delta_count,
    -- Accuracy: within 1 star of prediction
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE ABS(rating_delta) <= 1) / NULLIF(COUNT(*), 0),
        1
    )                                                           AS within_1_star_pct,
    CURRENT_TIMESTAMP                                           AS updated_at
FROM {{ ref('int_review_enriched') }}
WHERE predicted_rating IS NOT NULL
  AND star_rating IS NOT NULL
GROUP BY category
ORDER BY category
