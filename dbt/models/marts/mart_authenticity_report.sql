-- mart_authenticity_report: suspicious review % per category
{{
    config(
        materialized='table',
        schema='marts'
    )
}}

SELECT
    category,
    COUNT(*)                                                        AS total_reviews,
    COUNT(*) FILTER (WHERE authenticity_flag = 'genuine')           AS genuine_count,
    COUNT(*) FILTER (WHERE authenticity_flag = 'suspicious')        AS suspicious_count,
    COUNT(*) FILTER (WHERE authenticity_flag = 'unverified')        AS unverified_count,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE authenticity_flag = 'suspicious') / NULLIF(COUNT(*), 0),
        1
    )                                                               AS suspicious_pct,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE authenticity_flag = 'genuine') / NULLIF(COUNT(*), 0),
        1
    )                                                               AS genuine_pct,
    ROUND(AVG(authenticity_score)::NUMERIC, 3)                      AS avg_authenticity_score,
    ROUND(AVG(word_count)::NUMERIC, 1)                              AS avg_word_count,
    COUNT(*) FILTER (WHERE verified_purchase = TRUE)                AS verified_purchase_count,
    CURRENT_TIMESTAMP                                               AS updated_at
FROM {{ ref('int_review_enriched') }}
WHERE authenticity_flag IS NOT NULL
GROUP BY category
ORDER BY suspicious_pct DESC
