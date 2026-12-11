# forex-bot-

Deriv MT5 news-trading research bot. This repository starts a demo-first forex trading bot for news and provides the implementation and limits below.

> **Demo only.** This software is an unverified research tool. It does not promise an 80% win rate, profit, execution price, or protection from slippage. Do not use on a live account.

## What is included

- `mt5/DerivNewsBot.mq5`: MT5 Expert Advisor. It requires a demo account, has no broker login fields, and sends orders only through the attached MT5 terminal.
- `newsbot/`: standard-library Python event validation, risk-sizing reference, replay metrics, and local monitor.
- `web/`: responsive local pause/status/configuration page. It does not send or modify trades.
- `tests/`: deterministic Python checks.
- `docs/`: system design, setup, security, research protocol, and Deriv demo checklist.

## Start here

Read [the setup and operations guide](docs/SETUP.md), [security guidance](docs/SECURITY.md), [the demo checklist](docs/DEMO_CHECKLIST.md), and the [release-readiness tracker](docs/RELEASE_READINESS.md). The five example broker symbols are placeholders and must be mapped to the exact symbols and properties shown by the Deriv demo terminal.

The EA defaults to `EURUSD,EURGBP,USDJPY,XAUUSD,USTEC`; configure only symbols actually available on the demo account. MT5 point size, tick size/value, contract details, minimum/step/max volume, execution mode, spread, and trading hours are read from the connected terminal. The EA skips if required metadata or guards fail.

## Calendar data boundary

There is no bundled calendar feed or provider API key. The operator must obtain a calendar export from a source whose license permits the intended personal use, then review and map the event to the instrument. The importer rejects stale/future releases, stale source-update timestamps, duplicate, malformed, revised, non-high-impact, and unverified-mapping rows. Missing or ambiguous data does not produce a trade. See the required columns and timestamp semantics in [the data and research guide](docs/RESEARCH.md).

No web scraping is used. FRED is historical economic-series data; this project does not treat it as a real-time event calendar. Provider access, terms, event labels, revisions, and UTC/DST handling remain the operator's responsibility and are not verified by this repo.

## MT5 deviation and fills

Deviation is configured in **points per broker symbol**. It is sent as the MT5 request deviation field and journaled with the detected execution mode. MetaQuotes documents that price/deviation fields may be ignored for Market Execution; deviation is not guaranteed slippage protection. The EA records the requested and reported fill price and halts on its configured abnormal-slippage threshold. Rejections, protection failures, or stale data do not trigger blind retries. See [MetaQuotes OrderSend](https://www.mql5.com/en/docs/trading/ordersend) and [symbol properties](https://www.mql5.com/en/docs/constants/environment_state/marketinfoconstants).

Deriv's current instrument terms and specifications can differ by account type and symbol; verify them in the MT5 demo terminal before testing. See [Deriv trading terms](https://deriv.com/terms-and-conditions/trading-terms), [CFD specifications](https://deriv.com/trading-specifications), and [Deriv MT5 Market Watch guide](https://deriv.com/academy/lessons/get-trading-with-deriv-mt5-market-watch).

## Research standard

An 80%+ win rate is only a research target, never a guarantee. A result counts only after a frozen strategy is evaluated on untouched out-of-sample data and forward-demo fills using realistic spreads, commissions, and slippage. Always report win rate, **expectancy, profit factor, maximum drawdown, sample size**, and cost assumptions. Do not tune on the test period. If validation fails or sample size/cost data are inadequate, say so and keep it demo-only. Code checks are not evidence of trading performance.

## Broker and platform scope

Only the Deriv MT5 demo path is implemented. RoboForex and Exness adapters are unimplemented and unverified. The EA is Windows MT5 software; an MT5 VPS can host it if the VPS supports the broker's MT5 terminal and stays online. Android and iPhone MT5 apps can monitor/manage the account but cannot host/run this EA. macOS support depends on MetaTrader's current Mac packaging or a separately managed Windows VM/VPS; those options have compatibility, availability, and maintenance limitations and have not been tested here. The web monitor itself can render on mobile but is not an EA host.

## License

The original `LICENSE` file is preserved. Review it before redistribution.
