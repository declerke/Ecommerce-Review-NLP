-- stg_sentiment: clean raw_sentiment
{{
    config(
        materialized='view',
        schema='staging'
    )
}}

SELECT
    id              AS sentiment_id,
    review_id,
    INITCAP(overall_label)          AS overall_label,
    ROUND(overall_score::NUMERIC, 4) AS overall_score,
    ROUND(predicted_rating::NUMERIC, 2) AS predicted_rating,
    ROUND(rating_delta::NUMERIC, 2)     AS rating_delta,
    processed_at
FROM {{ source('public', 'raw_sentiment') }}
WHERE review_id IS NOT NULL
  AND overall_label IS NOT NULL
