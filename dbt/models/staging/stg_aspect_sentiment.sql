-- stg_aspect_sentiment: clean raw_aspect_sentiment
{{
    config(
        materialized='view',
        schema='staging'
    )
}}

SELECT
    id                                              AS aspect_id,
    review_id,
    LOWER(TRIM(aspect))                             AS aspect,
    LOWER(TRIM(sentiment_label))                    AS sentiment_label,
    ROUND(confidence_score::NUMERIC, 4)             AS confidence_score,
    processed_at
FROM {{ source('public', 'raw_aspect_sentiment') }}
WHERE review_id IS NOT NULL
  AND aspect IS NOT NULL
  AND sentiment_label IS NOT NULL
