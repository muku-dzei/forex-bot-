from __future__ import annotations

import csv
import math
from pathlib import Path


def replay(path: str | Path, *, starting_equity: float,
           pessimistic_slippage_per_lot: float) -> dict[str, float | int]:
    """Replay an out-of-sample closed-trade ledger; costs are debited per row.

    CSV: gross_pnl, spread_cost, commission, volume. Slippage is added
    pessimistically as a caller-supplied round-trip cash cost per lot.
    """
    if not math.isfinite(starting_equity) or starting_equity <= 0:
        raise ValueError("starting_equity must be positive")
    if not math.isfinite(pessimistic_slippage_per_lot) or pessimistic_slippage_per_lot < 0:
        raise ValueError("pessimistic slippage must be non-negative")
    trades = []
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"gross_pnl", "spread_cost", "commission", "volume"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"ledger requires columns: {sorted(required)}")
        for line, row in enumerate(reader, start=2):
            try:
                gross = float(row["gross_pnl"])
                spread = float(row["spread_cost"])
                commission = float(row["commission"])
                volume = float(row["volume"])
                if not all(math.isfinite(x) for x in (gross, spread, commission, volume)) or volume <= 0 or min(spread, commission) < 0:
                    raise ValueError("invalid/non-finite trade or negative cost")
            except (ValueError, TypeError) as exc:
                raise ValueError(f"line {line}: {exc}") from exc
            trades.append({"gross_pnl": gross, "spread_cost": spread, "commission": commission, "volume": volume})
    return summarize_ledger(trades, starting_equity=starting_equity,
                            pessimistic_slippage_per_lot=pessimistic_slippage_per_lot)


def summarize_ledger(trades: list[dict], *, starting_equity: float,
                     pessimistic_slippage_per_lot: float) -> dict[str, float | int | str | None]:
    equity = peak = starting_equity
    max_dd = 0.0
    wins = losses = count = 0
    gross_profit = gross_loss = net_total = 0.0
    for trade in trades:
        net = float(trade["gross_pnl"]) - float(trade["spread_cost"]) - float(trade["commission"]) - pessimistic_slippage_per_lot * float(trade["volume"])
        count += 1
        net_total += net
        equity += net
        peak = max(peak, equity)
        max_dd = max(max_dd, (peak - equity) / peak if peak else 0.0)
        if net > 0:
            wins += 1
            gross_profit += net
        elif net < 0:
            losses += 1
            gross_loss += -net
    profit_factor = gross_profit / gross_loss if gross_loss else (math.inf if gross_profit else None)
    return {
        "sample_size": count,
        "win_rate": wins / count if count else 0.0,
        "expectancy": net_total / count if count else 0.0,
        "profit_factor": profit_factor if profit_factor is None or math.isfinite(profit_factor) else None,
        "profit_factor_note": ("no net losing trades in sample" if profit_factor is not None and math.isinf(profit_factor)
                               else "no net winning or losing trades in sample" if profit_factor is None else None),
        "max_drawdown": max_dd,
        "net_profit": net_total,
        "ending_equity": equity,
        "pessimistic_slippage_per_lot": pessimistic_slippage_per_lot,
    }


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Replay a frozen closed-trade ledger after costs.")
    parser.add_argument("ledger", help="CSV with gross_pnl, spread_cost, commission, volume")
    parser.add_argument("--starting-equity", required=True, type=float)
    parser.add_argument("--pessimistic-slippage-per-lot", required=True, type=float,
                        help="round-trip account-currency slippage charge applied to every trade")
    parser.add_argument("--dataset-label", required=True,
                        help="record split/source, e.g. untouched-oos-2026; label does not verify data")
    args = parser.parse_args()
    report = replay(args.ledger, starting_equity=args.starting_equity,
                    pessimistic_slippage_per_lot=args.pessimistic_slippage_per_lot)
    report["dataset_label"] = args.dataset_label
    print(json.dumps(report, indent=2, allow_nan=False))
