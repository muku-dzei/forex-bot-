# Deriv MT5 demo verification checklist

Do not enable news events until the compile, account, and symbol checks pass. Record terminal build, demo server/account type (do not record account IDs), symbol specifications, EA inputs, UTC time, event source/version, and result for each item.

## Build and account

- [ ] Compile in the target MetaEditor build with no errors; review all warnings.
- [ ] Confirm the terminal account reports demo and the EA refuses a non-demo account.
- [ ] Confirm Algo Trading/chart settings are understood and the EA stops safely when trading is disabled.
- [ ] Verify the EA and monitor reference the same MT5 Common/Files folder.
- [ ] Confirm event file missing, unreadable, empty, malformed, stale release, stale source-update time, future-dated, revised, duplicate, or unmapped => no order.

## Symbol and risk metadata

- [ ] Verify exact broker symbol names for two EUR pairs, USDJPY, gold, and Nasdaq (up to five total); do not assume XAUUSD/USTEC aliases.
- [ ] Record digits, point, tick size, tick value loss, contract size, volume min/max/step/limit, trade sessions, stop/freeze levels, execution mode, and allowed fill policies for each configured symbol.
- [ ] Verify the demo account's round-trip commission in account currency and set `InpEstimatedCommissionPerLot`; zero is allowed only after confirming no commission is charged.
- [ ] Confirm spread, ATR, closed-M1 post-release confirmation and 30-second minimum delay each block invalid entries.
- [ ] Verify position sizing stays at or below 0.25% estimated equity risk including stop distance, spread, configured slippage budget, and commission estimate; below-minimum size skips.
- [ ] Trigger daily loss and 3-loss safeguards in a controlled test; confirm `newsbot.halt` persists through terminal restart and does not auto-clear on the next day. Verify the explicit reset clears the halt and stored streak/reject counters only after operator review.
- [ ] Confirm max one open EA position by default, no averaging down, and duplicate event IDs do not create duplicate requests.

## Execution and recovery

- [ ] First use a broker-approved demo symbol/order permitted by the account; verify `OrderCheck`, request retcode, requested/filled price, volume, and actual stop/TP in the terminal.
- [ ] Compare deviation input with per-symbol points. Confirm execution mode in logs. Market Execution may ignore the requested deviation/price behavior.
- [ ] Confirm protective SL and TP exist after fill. Simulate/observe a missing-protection condition only in demo and verify persistent halt/alert behavior.
- [ ] Verify partial fill, reject, requote, timeout, market closed, disconnect, restart, terminal shutdown, and duplicate/late feed cases do not cause blind retries.
- [ ] Observe spread, commission, swap, and realized slippage in the account statement and compare to the journal; verify abnormal-slippage halt.
- [ ] Pause via UI and pause file; verify new entries stop. Resume only after reviewing positions and state.

## Calendar and research

- [ ] Verify event source license/terms, freshness, UTC conversion/DST, stable event key, revisions, actual/forecast units, indicator direction, and specific instrument sensitivity mapping.
- [ ] Do not use a release until that event/instrument mapping has been reviewed; test ambiguous or revised release rows skip.
- [ ] Freeze strategy and risk parameters before an untouched chronological out-of-sample evaluation.
- [ ] Record forward demo results with realistic spread, commission, and slippage; report win rate, expectancy, profit factor, maximum drawdown, sample size, skip count, and data/cost assumptions.
- [ ] If costs erase expectancy, profit factor is weak, drawdown is unacceptable, or the sample is inadequate, report validation failure and keep demo-only. No target is met by code tests.

No Deriv demo verification has been performed by this project. The checklist must be completed by the operator before any performance claim. Live trading is outside this build.
