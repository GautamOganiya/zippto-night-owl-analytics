-- Q10: How many duplicate order rows did you remove?
-- Headline: all excess duplicate order_id rows across raw_orders (3,702).
-- Sub-breakdowns provided alongside for full audit transparency.
SELECT
    (SELECT COUNT(*) FROM raw_orders) AS raw_rows,
    (SELECT COUNT(*) FROM stg_orders_dedup) AS unique_order_ids,
    (SELECT COUNT(*) FROM audit_duplicate_rows) AS duplicate_rows_removed_all_raw,
    (SELECT COUNT(*) FROM audit_duplicate_rows WHERE is_test = FALSE) AS duplicate_rows_non_test,
    (SELECT COUNT(*) FROM audit_duplicate_rows WHERE status = 'DELIVERED') AS duplicate_rows_delivered_all,
    (SELECT COUNT(*) FROM audit_duplicate_rows WHERE status = 'DELIVERED' AND is_test = FALSE) AS duplicate_rows_delivered_non_test,
    (SELECT COUNT(*) FROM audit_duplicate_rows WHERE status = 'REFUNDED') AS duplicate_rows_refunded,
    (SELECT COUNT(*) FROM audit_duplicate_rows WHERE status = 'CANCELLED') AS duplicate_rows_cancelled;
