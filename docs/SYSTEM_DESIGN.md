# Deriv MT5 News Bot — Design

## Intent

Build a demo-first MetaTrader 5 Expert Advisor for transparent post-release news experiments. The EA is the only order execution component. A small local Python service accepts licensed calendar exports, hosts a password-token-protected monitoring/configuration page, and maintains a pause flag shared with the EA. A Python package provides deterministic signal/risk logic and a cost-aware replay harness.

## Goals and constraints

- Support at most five configured broker symbols; no symbol naming or contract details are assumed. Validate live terminal metadata at startup.
- Consume an operator-provided CSV exported from a licensed/documented calendar source. No scraping, API keys, broker credentials, or unverified provider integrations. Missing, stale, ambiguous, duplicate, or unmapped events fail closed.
- Wait at least 30 seconds after release, require actual/forecast and a configured direction mapping, then require spread and closed-bar price confirmation.
- Demo/paper by default. Config uses explicit `demo_only=true`; the EA also refuses non-demo accounts unless an operator makes a code-level/configured change. No live mode in this build.
- Risk defaults: 0.25% equity per trade, 1% daily stop, three consecutive losses, one open position, and no martingale or averaging down.
- Treat MT5 deviation as a request field expressed in points, not a slippage cap. Execution mode and actual fill are journaled; Market Execution can ignore the requested price/deviation behavior.
- 80% win rate is an unverified research target. No strategy-performance claim until out-of-sample and forward-demo results include all requested metrics and realistic costs.

## Approaches considered

1. EA-only with hand-entered events: few dependencies, but weak replayability and monitoring.
2. External Python service executes trades: more portable APIs, but adds credentials, network failure, and a second order authority.
3. **Selected:** EA executes; Python handles local calendar-file validation, monitoring, pause/config files, and research replay. This keeps order authority at MT5 while making decision logic testable and provides a replaceable source boundary.

## Components and data flow

Licensed calendar export → local importer validates schema, timestamps, freshness, deduplicates and UTC-normalizes → operator-confirmed instrument/direction mapping → `news_events.csv` in MT5 Common Files → EA waits, checks current quotes/spread/volatility and closed M1 confirmation → risk sizing from broker tick metadata → `OrderCheck`/`OrderSend` with per-symbol deviation points → transaction callback verifies fill and protection → append-only journal/health snapshot → local dashboard. Historical M1 bid/ask bars, event data, and matching broker specs feed a separate costed replay.

```mermaid
flowchart LR
  A[Licensed calendar export] --> B[Python validator and UTC normalizer]
  C[Operator event/instrument mapping] --> B
  B --> D[MT5 Common Files]
  E[Deriv MT5 quotes and contract metadata] --> F[MQL5 EA]
  D --> F
  F --> G[OrderCheck and OrderSend]
  G --> H[Fill, stops, slippage and halt journal]
  H --> I[Local authenticated monitor]
  J[Frozen closed-trade ledger] --> K[Costed Python replay metrics]
```

Calendar rows carry a UTC release timestamp, currency, impact, actual, forecast, previous/revised marker, event key, and explicit signed direction mapping for a specific configured instrument. A user must configure the mapping; the system does not infer whether an indicator or instrument is bullish. The EA never treats missing/ambiguous mapping as a signal.

## Security and deployment

The Python monitor binds to loopback by default and reads its random access token from an environment variable. Remote access requires operator-managed TLS and network restrictions. It never accepts trading credentials or submits orders. MT5 files, config, backups, and logs stay outside Git. A pause request persists across EA restarts; clearing it requires an explicit operator action.

## Validation and limits

Python unit tests exercise parsing, freshness, signal direction, risk caps, pause state, and replay costs. The replay is research tooling and cannot model broker execution completely; data inputs and cost assumptions must be recorded. The EA must be compiled in MetaEditor and verified on a Deriv demo account. Symbol specifications, calendar provenance, server-time conversion, stops, fills, rejection recovery, and actual slippage remain demo checks. RoboForex and Exness adapters, live operation, and any 80%+ result are out of scope/unverified.
