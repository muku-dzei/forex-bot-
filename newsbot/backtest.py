from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .core import Event, calculate_volume, parse_utc, resolve_signal
from .replay import summarize_ledger


@dataclass(frozen=True)
class Bar:
    time: datetime
    symbol: str
    bid_open: float
    bid_high: float
    bid_low: float
    bid_close: float
    ask_open: float
    ask_high: float
    ask_low: float
    ask_close: float


def load_historical_events(path: str | Path) -> list[Event]:
    required = {"event_id", "release_utc", "source_updated_utc", "currency", "impact", "actual", "forecast",
                "direction_good", "instrument", "sensitivity", "revised", "mapping_verified"}
    events: list[Event] = []
    seen: set[tuple[str, str]] = set()
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"historical events require columns: {sorted(required)}")
        for line, row in enumerate(reader, start=2):
            try:
                release = parse_utc(row["release_utc"] or "")
                updated = parse_utc(row["source_updated_utc"] or "")
                event_id, symbol = (row["event_id"] or "").strip(), (row["instrument"] or "").strip()
                key = (event_id, symbol)
                direction = (row["direction_good"] or "").strip().lower()
                sensitivity = int(row["sensitivity"] or "0")
                actual, forecast = float(row["actual"] or "nan"), float(row["forecast"] or "nan")
                revised = (row["revised"] or "").strip().lower()
                verified = (row["mapping_verified"] or "").strip().lower()
                currency = (row["currency"] or "").strip().upper()
                if not event_id or not symbol or key in seen or updated < release or len(currency) != 3 or not currency.isalpha():
                    raise ValueError("empty/duplicate mapping or source update predates release")
                if (row["impact"] or "").strip().lower() != "high" or revised not in {"true", "false"} or verified != "true":
                    raise ValueError("event is not high-impact with a verified mapping")
                if direction not in {"higher", "lower"} or sensitivity not in {-1, 1}:
                    raise ValueError("indicator/instrument mapping is invalid")
                if not all(math.isfinite(v) for v in (actual, forecast)):
                    raise ValueError("actual/forecast is not finite")
                events.append(Event(event_id, release, updated, currency, "high",
                                    actual, forecast, direction, symbol, sensitivity, revised == "true"))
                seen.add(key)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"event line {line}: {exc}") from exc
    return sorted(events, key=lambda event: (event.release_utc, event.event_id, event.instrument))


BAR_COLUMNS = {"timestamp_utc", "symbol", "bid_open", "bid_high", "bid_low", "bid_close",
               "ask_open", "ask_high", "ask_low", "ask_close"}


def load_bars(path: str | Path) -> dict[str, list[Bar]]:
    bars: dict[str, list[Bar]] = {}
    seen: set[tuple[str, datetime]] = set()
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not BAR_COLUMNS.issubset(reader.fieldnames):
            raise ValueError(f"M1 bars require columns: {sorted(BAR_COLUMNS)}")
        for line, row in enumerate(reader, start=2):
            try:
                time = parse_utc(row["timestamp_utc"] or "")
                symbol = (row["symbol"] or "").strip()
                prices = {key: float(row[key]) for key in BAR_COLUMNS - {"timestamp_utc", "symbol"}}
                if not symbol or time.second != 0 or time.microsecond != 0 or not all(math.isfinite(v) and v > 0 for v in prices.values()):
                    raise ValueError("symbol/prices must be present, positive, and finite")
                if prices["ask_open"] < prices["bid_open"] or prices["ask_high"] < prices["bid_high"] or \
                   prices["ask_low"] < prices["bid_low"] or prices["ask_close"] < prices["bid_close"]:
                    raise ValueError("ask prices cannot be below bid prices")
                for prefix in ("bid", "ask"):
                    if prices[f"{prefix}_high"] < max(prices[f"{prefix}_open"], prices[f"{prefix}_close"]) or \
                       prices[f"{prefix}_low"] > min(prices[f"{prefix}_open"], prices[f"{prefix}_close"]):
                        raise ValueError("bar high/low does not contain its open and close")
                key = (symbol, time)
                if key in seen:
                    raise ValueError("duplicate symbol/minute bar")
                seen.add(key)
                bars.setdefault(symbol, []).append(Bar(time, symbol, **prices))
            except (ValueError, TypeError) as exc:
                raise ValueError(f"bar line {line}: {exc}") from exc
    for items in bars.values():
        items.sort(key=lambda bar: bar.time)
    return bars


def _atr(bars: list[Bar], end: int, period: int) -> float | None:
    if end < period:
        return None
    trs = []
    for index in range(end - period + 1, end + 1):
        bar, previous = bars[index], bars[index - 1]
        trs.append(max(bar.bid_high - bar.bid_low,
                       abs(bar.bid_high - previous.bid_close), abs(bar.bid_low - previous.bid_close)))
    return sum(trs) / period


def run_backtest(events_path: str | Path, bars_path: str | Path, specs_path: str | Path, *,
                 starting_equity: float, pessimistic_slippage_per_lot: float,
                 risk_fraction: float = 0.0025, min_delay_seconds: int = 30,
                 max_event_age_seconds: int = 900, atr_period: int = 14,
                 stop_atr_multiple: float = 1.5, reward_risk: float = 1.5,
                 max_hold_bars: int = 15,
                 slippage_budget_points: int = 20, daily_loss_limit: float = 0.01,
                 max_consecutive_losses: int = 3) -> tuple[list[dict], dict]:
    """Chronological M1 event replay. Same-minute stop+target resolves to stop first."""
    if not all(math.isfinite(v) for v in (starting_equity, pessimistic_slippage_per_lot, risk_fraction,
                                          daily_loss_limit, stop_atr_multiple, reward_risk)) or \
       starting_equity <= 0 or pessimistic_slippage_per_lot < 0 or atr_period < 2 or stop_atr_multiple <= 0 or reward_risk <= 0 or max_hold_bars < 1:
        raise ValueError("equity, costs, and strategy parameters are outside valid limits")
    if risk_fraction <= 0 or risk_fraction > 0.0025 or daily_loss_limit <= 0 or daily_loss_limit > 0.01 or \
       min_delay_seconds < 30 or max_event_age_seconds <= min_delay_seconds or max_consecutive_losses < 1 or max_consecutive_losses > 3:
        raise ValueError("risk settings exceed demo research caps")
    events = load_historical_events(events_path)
    bars_by_symbol = load_bars(bars_path)
    specs = json.loads(Path(specs_path).read_text(encoding="utf-8"))
    if not isinstance(specs, dict):
        raise ValueError("instrument specs must be a JSON object")
    equity = starting_equity
    daily_start = starting_equity
    daily_key = None
    loss_streak = 0
    previous_exit: datetime | None = None
    ledger: list[dict] = []

    for event in events:
        if event.revised:
            continue
        spec = specs.get(event.instrument)
        bars = bars_by_symbol.get(event.instrument, [])
        if not isinstance(spec, dict) or not bars:
            continue
        decision_time = max(event.release_utc + timedelta(seconds=min_delay_seconds), event.source_updated_utc)
        if (decision_time - event.release_utc).total_seconds() > max_event_age_seconds:
            continue
        signal = resolve_signal(event, now=decision_time,
                                min_delay_seconds=min_delay_seconds, max_age_seconds=max_event_age_seconds)
        if signal is None:
            continue
        required_specs = {"point", "tick_size", "tick_value_loss", "volume_min", "volume_max", "volume_step",
                          "max_spread_points", "max_atr_points", "commission_per_lot_round_trip"}
        if not required_specs.issubset(spec):
            raise ValueError(f"missing broker specs for {event.instrument}: {sorted(required_specs-set(spec))}")
        point, tick_size, tick_value = (float(spec[k]) for k in ("point", "tick_size", "tick_value_loss"))
        volume_min, volume_max, volume_step = (float(spec[k]) for k in ("volume_min", "volume_max", "volume_step"))
        max_spread = int(spec["max_spread_points"])
        max_atr_points = float(spec["max_atr_points"])
        commission = float(spec.get("commission_per_lot_round_trip", 0.0))
        stop_points = float(spec.get("stop_level_points", 0.0))
        spec_values = (point, tick_size, tick_value, volume_min, volume_max, volume_step,
                       max_spread, max_atr_points, commission, stop_points)
        if not all(math.isfinite(value) for value in spec_values) or \
           min(point, tick_size, tick_value, volume_min, volume_step, max_spread, max_atr_points) <= 0 or \
           volume_max < volume_min or commission < 0 or stop_points < 0:
            raise ValueError(f"invalid broker spec for {event.instrument}")
        candidate = None
        for index in range(max(atr_period, 1), len(bars) - 1):
            bar, previous_bar = bars[index], bars[index - 1]
            close_time = bar.time.timestamp() + 60
            if close_time < decision_time.timestamp():
                continue
            if close_time <= event.release_utc.timestamp():
                continue
            if close_time - event.release_utc.timestamp() > max_event_age_seconds:
                break
            confirmed = bar.bid_close > previous_bar.bid_high if signal.side == "BUY" else bar.bid_close < previous_bar.bid_low
            if not confirmed:
                continue
            atr = _atr(bars, index, atr_period)
            if atr is None or atr / point > max_atr_points:
                continue
            entry_bar = bars[index + 1]
            spread_points = (entry_bar.ask_open - entry_bar.bid_open) / point
            if spread_points > max_spread:
                continue
            candidate = (index + 1, atr, spread_points)
            break
        if candidate is None:
            continue
        entry_index, atr, spread_points = candidate
        entry_bar = bars[entry_index]
        entry_time = entry_bar.time
        if previous_exit is not None and entry_time <= previous_exit:
            continue
        if daily_key != entry_time.date():
            daily_key, daily_start = entry_time.date(), equity
        if equity <= 0 or (daily_start - equity) / daily_start >= daily_loss_limit or loss_streak >= max_consecutive_losses:
            break
        side = 1 if signal.side == "BUY" else -1
        entry = entry_bar.ask_open if side > 0 else entry_bar.bid_open
        spread_cash_per_lot = spread_points * point / tick_size * tick_value
        stop_distance = max(atr * stop_atr_multiple, stop_points * point + tick_size)
        estimated_cost = spread_cash_per_lot + commission + slippage_budget_points * point / tick_size * tick_value
        try:
            volume = calculate_volume(equity=equity, risk_fraction=risk_fraction, stop_distance=stop_distance,
                                      tick_size=tick_size, tick_value_loss=tick_value,
                                      volume_min=volume_min, volume_max=volume_max, volume_step=volume_step,
                                      estimated_round_trip_cost_per_lot=estimated_cost)
        except ValueError as exc:
            if "below broker minimum" in str(exc) or "does not permit a valid volume step" in str(exc):
                continue
            raise
        stop = entry - side * stop_distance
        target = entry + side * stop_distance * reward_risk
        exit_bar = None
        exit_mid = 0.0
        exit_index = -1
        end_index = min(len(bars) - 1, entry_index + max_hold_bars)
        for index in range(entry_index, end_index + 1):
            bar = bars[index]
            stop_hit = bar.bid_low <= stop if side > 0 else bar.ask_high >= stop
            target_hit = bar.bid_high >= target if side > 0 else bar.ask_low <= target
            if stop_hit:
                if side > 0:
                    exit_price = min(stop, bar.bid_open)
                    exit_mid = exit_price + (bar.ask_close - bar.bid_close) / 2
                else:
                    exit_price = max(stop, bar.ask_open)
                    exit_mid = exit_price - (bar.ask_close - bar.bid_close) / 2
                exit_bar, exit_index = bar, index
                exit_reason = "stop"
                break
            if target_hit:
                exit_mid = target + side * (bar.ask_close - bar.bid_close) / 2
                exit_bar, exit_index = bar, index
                exit_reason = "target"
                break
        if exit_bar is None:
            if end_index < entry_index + max_hold_bars:
                continue  # incomplete forward horizon is not counted as a closed trade
            exit_bar = bars[end_index]
            exit_mid = (exit_bar.bid_close + exit_bar.ask_close) / 2
            exit_index = end_index
            exit_reason = "time_exit"
        exit_time = exit_bar.time
        exit_spread_points = max((exit_bar.ask_open-exit_bar.bid_open)/point,
                                 (exit_bar.ask_high-exit_bar.bid_high)/point,
                                 (exit_bar.ask_low-exit_bar.bid_low)/point,
                                 (exit_bar.ask_close-exit_bar.bid_close)/point)
        entry_mid = (entry_bar.ask_open + entry_bar.bid_open) / 2
        gross = side * (exit_mid - entry_mid) / tick_size * tick_value * volume
        spread_cost = ((spread_points + exit_spread_points) / 2) * point / tick_size * tick_value * volume
        ledger.append({"event_id": event.event_id, "symbol": event.instrument, "side": signal.side,
                       "entry_utc": entry_time.isoformat(), "exit_utc": exit_time.isoformat(),
                       "gross_pnl": gross, "spread_cost": spread_cost,
                       "commission": commission * volume, "volume": volume,
                       "exit_reason": exit_reason})
        net = gross - spread_cost - commission * volume - pessimistic_slippage_per_lot * volume
        equity += net
        previous_exit = exit_time
        loss_streak = loss_streak + 1 if net < 0 else (0 if net > 0 else loss_streak)
    metrics = summarize_ledger(ledger, starting_equity=starting_equity,
                               pessimistic_slippage_per_lot=pessimistic_slippage_per_lot)
    return ledger, metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a costed, chronological M1 news-strategy replay.")
    parser.add_argument("--events", required=True)
    parser.add_argument("--bars", required=True)
    parser.add_argument("--specs", required=True)
    parser.add_argument("--starting-equity", required=True, type=float)
    parser.add_argument("--pessimistic-slippage-per-lot", required=True, type=float)
    parser.add_argument("--dataset-label", required=True)
    parser.add_argument("--output-trades", required=True, help="path for generated trade ledger CSV")
    args = parser.parse_args()
    ledger, metrics = run_backtest(args.events, args.bars, args.specs,
                                   starting_equity=args.starting_equity,
                                   pessimistic_slippage_per_lot=args.pessimistic_slippage_per_lot)
    metrics["dataset_label"] = args.dataset_label
    out = Path(args.output_trades)
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = ["event_id", "symbol", "side", "entry_utc", "exit_utc", "gross_pnl",
              "spread_cost", "commission", "volume", "exit_reason"]
    with out.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(ledger)
    print(json.dumps({"metrics": metrics, "trades_csv": str(out), "trades": ledger}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
