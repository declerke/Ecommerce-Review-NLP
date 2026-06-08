-- int_review_enriched: join all enrichment tables onto cleaned reviews
{{
    config(
        materialized='view',
        schema='intermediate'
    )
}}

SELECT
    r.review_id,
    r.product_name,
    r.category,
    r.review_text,
    r.star_rating,
    r.reviewer_name,
    r.review_date,
    r.verified_purchase,
    r.helpful_votes,
    r.product_url,
    r.scraped_at,

    -- Overall sentiment
    s.overall_label,
    s.overall_score,
    s.predicted_rating,
    s.rating_delta,

    -- Authenticity
    a.word_count,
    a.authenticity_flag,
    a.authenticity_score,

    -- Aspect sentiments (pivoted via MAX FILTER)
    MAX(asp.sentiment_label) FILTER (WHERE asp.aspect = 'price')    AS price_sentiment,
    MAX(asp.confidence_score) FILTER (WHERE asp.aspect = 'price')   AS price_confidence,
    MAX(asp.sentiment_label) FILTER (WHERE asp.aspect = 'quality')  AS quality_sentiment,
    MAX(asp.confidence_score) FILTER (WHERE asp.aspect = 'quality') AS quality_confidence,
    MAX(asp.sentiment_label) FILTER (WHERE asp.aspect = 'delivery') AS delivery_sentiment,
    MAX(asp.confidence_score) FILTER (WHERE asp.aspect = 'delivery') AS delivery_confidence,
    MAX(asp.sentiment_label) FILTER (WHERE asp.aspect = 'service')  AS service_sentiment,
    MAX(asp.confidence_score) FILTER (WHERE asp.aspect = 'service') AS service_confidence

FROM {{ ref('stg_reviews') }} r
LEFT JOIN {{ ref('stg_sentiment') }} s
    ON s.review_id = r.review_id
LEFT JOIN {{ source('public', 'raw_authenticity') }} a
    ON a.review_id = r.review_id
LEFT JOIN {{ ref('stg_aspect_sentiment') }} asp
    ON asp.review_id = r.review_id
GROUP BY
    r.review_id, r.product_name, r.category, r.review_text,
    r.star_rating, r.reviewer_name, r.review_date,
    r.verified_purchase, r.helpful_votes, r.product_url, r.scraped_at,
    s.overall_label, s.overall_score, s.predicted_rating, s.rating_delta,
    a.word_count, a.authenticity_flag, a.authenticity_score
