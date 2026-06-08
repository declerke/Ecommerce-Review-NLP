-- stg_reviews: clean and type-cast raw_reviews
{{
    config(
        materialized='view',
        schema='staging'
    )
}}

SELECT
    id                                          AS review_id,
    TRIM(product_name)                          AS product_name,
    INITCAP(TRIM(category))                     AS category,
    TRIM(review_text)                           AS review_text,
    COALESCE(star_rating, 3)                    AS star_rating,
    COALESCE(TRIM(reviewer_name), 'Anonymous')  AS reviewer_name,
    COALESCE(review_date, CURRENT_DATE)         AS review_date,
    COALESCE(verified_purchase, FALSE)          AS verified_purchase,
    COALESCE(helpful_votes, 0)                  AS helpful_votes,
    product_url,
    scraped_at
FROM {{ source('public', 'raw_reviews') }}
WHERE review_text IS NOT NULL
  AND LENGTH(TRIM(review_text)) > 0
