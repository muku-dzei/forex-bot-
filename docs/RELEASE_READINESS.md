# Release-readiness tracker

Status is deliberately split between code, evidence, and commercial readiness. A checked engineering item is not proof that the strategy works or that Deriv permits a particular customer/account configuration.

## Current release gate

**Status: NOT READY TO SELL OR USE LIVE.** The source is a demo-first research prototype. It has no integrated calendar provider, no MetaEditor compile record, no completed Deriv demo checklist, no out-of-sample performance report, and no forward-demo record. Keep it demo-only and make no performance claims.

## Engineering gates

| Gate | Status | Evidence or next action |
|---|---|---|
| Python parsing, risk, replay, and dashboard logic | In progress | Run the unit suite after edits; preserve the result in release notes. |
| EA compile in supported MetaEditor | Blocked on platform workstation | Compile with the intended MT5 build; resolve all errors/warnings and record build/version. |
| EA order lifecycle and recovery | Requires Deriv demo | Verify order check/send results, partial fills/rejects, stops, timeout/restart behavior, and persistent halt. |
| Broker symbol and contract mapping | Requires Deriv demo | Capture symbol specs for every supported account type; maintain a dated compatibility matrix. |
| Cost and risk reconciliation | Requires Deriv demo | Reconcile requested/filled prices, realized P&L, spread, commission, swap, and slippage against terminal history. |
| Calendar provider integration | Not implemented | Select a provider with suitable license/terms; implement a versioned adapter, source health, revisions, DST handling, deduplication, and failure tests. |
| Dashboard security for customer deployment | In progress | Keep loopback default; perform security review before any remote hosting. Add CSRF protection, audit retention policy, and authenticated TLS deployment if remote access becomes a product feature. |
| Recovery and upgrade support | In progress | Document tested backup/restore, EA update rollback, stale monitor behavior, and customer support diagnostics. |

## Research and performance gates

| Gate | Status | Acceptance evidence |
|---|---|---|
| Historical data provenance | Not started | Licensed/reproducible event and broker bid/ask data, source timestamps, exact symbols, matching contract specs, and documented gaps. |
| Frozen strategy and untouched OOS split | Not started | Date-stamped strategy/config hash and chronological split created before examining test metrics. Never tune on the test window. |
| Costed OOS results | Not started | Report win rate, expectancy, profit factor, max drawdown, sample size, skips, spread, commission, slippage model, and confidence/limitations. |
| Forward demo | Not started | Capture every signal, skip, request, fill, protection, cost, and outage on a Deriv demo account using frozen parameters. |
| 80%+ target decision | Not evaluated | Research target only. Claim it only if adequate, credible OOS and forward-demo evidence supports it without negative expectancy or unacceptable drawdown. Otherwise report failure and remain demo-only. |

## Commercial and customer gates

| Gate | Status | Acceptance evidence |
|---|---|---|
| Distribution route | Not selected | Compare direct distribution with MQL5 Market requirements, compiled EX5 packaging, seller verification, automated tests, refund/support rules, and update delivery. |
| Legal and jurisdiction review | Not started | Qualified review of software-sales terms, marketing claims, consumer rules, privacy, and any financial promotion/advice constraints in seller/customer locations. |
| Product packaging | Not started | Signed/versioned installer or clear EX5/source delivery, supported terminal matrix, checksums, update/rollback, uninstall, and license terms. |
| User experience and support | Not started | Plain-language onboarding, demo-only setup, safe defaults, troubleshooting, changelog, support channel/process, and incident response. |
| Privacy/security | In progress | Data inventory, retention/deletion policy, secure remote access design, audit-log handling, vulnerability review, and no credential collection. |
| Compatibility claims | Not started | Test and document specific Deriv MT5 terminal/account/symbol builds. RoboForex and Exness remain unimplemented until separately integrated and verified. |

## Next actions

1. On a Windows machine with Deriv MT5/MetaEditor, compile the EA and record exact errors/warnings and terminal build.
2. Complete `DEMO_CHECKLIST.md` in controlled demo conditions; attach logs with account identifiers removed.
3. Choose and verify a lawful calendar data provider, then implement its integration only after access/terms are confirmed.
4. Freeze the strategy and gather real, licensed OOS data and forward-demo observations; publish a complete costed metrics report, including failures and skips.
5. Pick a sales route and obtain jurisdiction-specific legal review before charging customers or advertising performance.
6. Re-run all automated checks, review security and failure recovery, tag a version, and maintain rollback instructions.

## Release record template

- Product version / commit:
- EA source hash / compiled EX5 hash:
- Supported MT5 build and OS:
- Broker, demo account type, and symbols verified (no account ID):
- Calendar source and license review date:
- Test dataset period/source and frozen config hash:
- OOS sample size / win rate / expectancy / profit factor / max drawdown:
- Forward-demo sample size / same metrics / total costs:
- Known failures and limitations:
- Reviewer / date / release decision:
