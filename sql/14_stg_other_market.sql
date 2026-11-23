-- stg_other_market_part: the non-World-Cup markets traded by the universe wallets,
-- with their slugs, collected batch by batch from the wallet histories (input of
-- 15_dim_market_other.sql). One row per market and batch of shard files; the
-- shards are split by wallet, so the same market appears in many batches.
CREATE OR REPLACE TABLE stg_other_market_part (condition_id VARCHAR, market_slug VARCHAR, event_slug VARCHAR);
-- per batch:
INSERT INTO stg_other_market_part
SELECT conditionId, any_value(slug), any_value(eventSlug)
FROM read_parquet({ACTIVITY_BATCH})
WHERE type = 'TRADE' AND conditionId IS NOT NULL
  AND conditionId NOT IN (SELECT condition_id FROM dim_market WHERE is_world_cup)
GROUP BY 1;
