# Demo-first Deriv MT5 News Bot Implementation Plan

**Goal:** Deliver a transparent, demo-only MT5 news EA with testable Python research logic and local monitoring.

**Architecture:** MQL5 owns all orders and reads validated event/config/pause files from MT5 Common Files. A Python standard-library service imports licensed CSV calendar exports, maintains a token-protected local dashboard and pause state, and offers deterministic signal/risk/replay functions.

**Tech Stack:** MQL5, Python 3.11+, Python standard library and `unittest`.

**Spec:** `docs/SYSTEM_DESIGN.md` and the user build brief.

## Global Constraints

- Demo only; no broker credentials or live order path.
- Five instruments maximum; broker symbols are configurable.
- Default risk 0.25%; daily stop 1%; consecutive loss stop 3.
- Event data must be fresh, timestamped in UTC, mapped, and unambiguous or the system skips.
- Deviation is in points and is not guaranteed slippage protection.
- Never tune on evaluation data or claim a win-rate target from implementation checks.

## Review Focus

- Stale or malformed event data: importer rejects it and EA skips.
- Zero/invalid tick metadata or volume limits: sizing rejects the order.
- Market Execution mode: request records deviation but does not promise it is honored.
- Missing stop protection after fill: EA persists halt and alerts.
- Restart with pause/risk state: persistent halt remains until deliberate reset.

### Task 1: Research core and replay

**Files:** `newsbot/` package and `tests/`.

- [x] Implement strict event CSV parsing, UTC/freshness checks, deduplication, direction resolution, risk sizing, M1 strategy replay, and cost-adjusted closed-ledger replay with spread/commission/slippage.
- [x] Add deterministic `unittest` coverage for valid/invalid/stale/duplicate events, positive/negative/ambiguous signals, broker-volume bounds, risk halts, and cost-sensitive metrics.
- [x] Report win rate, expectancy, profit factor, max drawdown, sample size, and explicit data/cost assumptions; do not tune on evaluation data. No real market dataset is bundled, so no strategy result is reported.

### Task 2: MT5 Expert Advisor

**Files:** `mt5/DerivNewsBot.mq5`, `mt5/news_events.example.csv`.

- [x] Implement max-five symbol configuration, demo account gate, event delay, UTC parsing, impact/mapping checks, spread/ATR/closed-M1 confirmation, tick-metadata risk sizing, daily and loss-streak circuit breakers, max positions, persistent pause, structured journal, and safe order checks.
- [x] Set deviation from per-symbol points; log execution mode and requested/filled price; verify SL after fill and halt if missing. Never blindly retry uncertain orders.
- [x] Include source timestamp/readability checks and safe behavior for stale/unavailable data.

**Platform checks remaining:** MQL5 compile and the full execution/recovery checklist require MetaEditor and a Deriv MT5 demo terminal; they were not available in this workspace.

### Task 3: Local monitor and operations

**Files:** `newsbot/dashboard.py`, `web/`, configuration examples.

- [x] Add a loopback-only, token-authenticated monitor/config/pause interface that writes only files consumed by the EA and never submits orders.
- [x] Add responsive dashboard, heartbeat freshness classification, config validation, pause and explicit resume.
- [x] Store user config and audit logs outside the repository; document TLS/network controls and limitations for remote use.
- [ ] Add a production CSRF/session model, rate limits, secure remote hosting, and external security review before offering a hosted monitor.

### Task 4: Documentation and delivery

**Files:** `README.md`, `docs/`.

- [x] Document architecture, lawful calendar import, Windows/VPS setup, Mac limitations, mobile monitoring-only behavior, security, stop/recovery, uninstall, known limitations, and Deriv demo verification.
- [x] Preserve `LICENSE`; inspect the deliverables and run available Python checks. Report exact pass/fail and unverified broker checks.
- [x] Publish initial implementation on a clearly named branch instead of directly on `main` when GitHub write access is available.
- [ ] Publish this release-readiness follow-up to the feature branch after review.

## Release gate

See [RELEASE_READINESS.md](RELEASE_READINESS.md) for status across engineering, demo evidence, research, commercial, and legal gates. The project remains not ready to sell or use live until those gates are satisfied; the 80%+ win rate is unverified.
