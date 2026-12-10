# Calendar data and performance research

## Calendar import contract

The Python importer expects these columns exactly (additional columns are ignored):

`event_id,release_utc,source_updated_utc,currency,impact,actual,forecast,direction_good,instrument,sensitivity,revised,mapping_verified`

- `release_utc`: ISO-8601 including a timezone (`Z` recommended). Convert using the source's documented timezone and DST rules before import. A naive local timestamp is rejected.
- `source_updated_utc`: timestamp supplied by the calendar source for when event data was published/refreshed. It must be timezone-aware, not future-dated, and at most five minutes old at import; the EA checks it again before entry. The importer normalizes it and `release_utc` to UTC `Z` form.
- `event_id`: stable provider event identifier plus release instance. An event may map to multiple instruments, but each `(event_id, instrument)` pair must be unique.
- `impact`: currently only `high` passes.
- `actual` and `forecast`: finite numeric values in the same units and scale. Revised/ambiguous values should be excluded. `revised=true` is skipped by the EA.
- `direction_good`: `higher` or `lower`, manually reviewed for that specific indicator. Unknown or mixed interpretation is not tradeable.
- `instrument`: exact configured broker symbol.
- `sensitivity`: `1` if a positive surprise under the indicator rule maps to BUY for this instrument; `-1` if it maps to SELL. This is a researched operator mapping, not inferred market truth. Commodity/index mappings require special care.
- `mapping_verified`: must be `true` only after operator review of the instrument/event relationship.

Rows must be no more than 15 minutes past the release at import; future and stale releases are rejected. Source freshness is checked separately using `source_updated_utc`. The EA independently waits at least 30 seconds, requires a high-impact verified mapping and non-revised actual/forecast, then checks spread, ATR, and a post-release closed M1 breakout. Missed, late, revised, unchanged, or ambiguous releases are skipped. Do not use the included sample row for live news.

There is no integrated calendar vendor. Obtain data only from a provider whose documented terms/license permit your use and export workflow. Verify provider availability, entitlement, refresh delay, actual/forecast definitions, corrections, timezone/DST behavior, and permitted storage/redistribution directly with that provider. This code does not scrape sites or redistribute event content. FRED data is not treated as a live release calendar.

## Replay ledger and costs

`newsbot.backtest` runs the event strategy against historical M1 bid/ask bars. Its bars CSV requires `timestamp_utc,symbol,bid_open,bid_high,bid_low,bid_close,ask_open,ask_high,ask_low,ask_close`. Bars must be genuine UTC minute bars with consistent bid/ask OHLC. Its specs JSON must provide each symbol's `point`, `tick_size`, `tick_value_loss`, `volume_min`, `volume_max`, `volume_step`, `max_spread_points`, `max_atr_points`, `commission_per_lot_round_trip`, and optionally `stop_level_points`. Use the contract metadata and observed round-trip commission for the same demo account and date range; [the example specs](../config/research_specs.example.json) are placeholders only.

The historical replay waits until both the post-release delay and `source_updated_utc` have elapsed before considering a signal, preventing actual/forecast look-ahead. It requires the same surprise mapping and post-release closed-bar breakout, checks spread and ATR, sizes to a 0.25% risk cap, models the stop/target and a 15-bar time exit, and rejects same-bar stop/target ambiguity in favor of the stop. Trades without a complete forward horizon are excluded. OHLC cannot reconstruct tick ordering, liquidity, queueing, latency, or actual stop fills; the fixed pessimistic per-lot slippage charge is applied to every simulated trade.

Run it with frozen inputs and save the generated ledger:

```powershell
python -m newsbot.backtest --events .\data\oos_events.csv --bars .\data\oos_m1.csv --specs .\data\deriv_demo_specs.json --starting-equity 10000 --pessimistic-slippage-per-lot 8 --dataset-label untouched-oos-2026 --output-trades .\data\oos_trades.csv
```

`newsbot.replay.replay()` and `python -m newsbot.replay` also read any frozen closed-trade ledger with columns `gross_pnl,spread_cost,commission,volume`. Costs must be in account currency and represent the actual round-trip spread and commission per trade. The caller supplies a separate conservative round-trip slippage charge per lot, which is applied to every trade (including winners). Record source, time period, symbol, contract settings, and cost conversion assumptions alongside the ledger. Reject synthetic or incomplete data as evidence.

The report contains:

- win rate and sample size (every ledger trade, including break-even rows)
- net expectancy per trade after all costs
- profit factor on net winning and net losing trades
- maximum peak-to-trough equity drawdown
- net profit, ending equity, and pessimistic slippage assumption

Split chronologically before examining results. Keep an untouched out-of-sample period, freeze all thresholds before that evaluation, and run forward demo next. Do not alter parameters in response to test-period outcomes and then report that same period as validation. Report all trades, skips, costs, and missing data. A high win rate with negative expectancy, weak profit factor, unacceptable drawdown, or insufficient sample is a failed validation. No valid dataset is bundled, so this repository reports no bot performance.

## Current limitations

The provided M1 replay cannot model tick-level broker fills, queueing, latency, partial fills, dynamic spread widening inside a bar, or calendar revisions. A user must supply documented real bid/ask bars, source timestamps, exact contract specs, observed costs, and pessimistic slippage; synthetic data is only suitable for logic tests. Forward-demo fills remain required. No market data or measured result is bundled, and no 80%+ result is claimed.
