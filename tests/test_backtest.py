import csv
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from newsbot.backtest import run_backtest


class BacktestTests(unittest.TestCase):
    def run_case(self, *, both_hit=False, late_source=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            events_path, bars_path, specs_path = root / "events.csv", root / "bars.csv", root / "specs.json"
            with events_path.open("w", newline="", encoding="utf-8") as f:
                fields = ["event_id", "release_utc", "source_updated_utc", "currency", "impact", "actual", "forecast",
                          "direction_good", "instrument", "sensitivity", "revised", "mapping_verified"]
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                writer.writerow({"event_id": "release-1", "release_utc": "2026-12-10T12:00:20Z",
                                 "source_updated_utc": "2026-12-10T12:08:00Z" if late_source else "2026-12-10T12:00:45Z",
                                 "currency": "EUR", "impact": "high", "actual": 2.0, "forecast": 1.0,
                                 "direction_good": "higher", "instrument": "EURUSD", "sensitivity": 1,
                                 "revised": "false", "mapping_verified": "true"})
            fields = ["timestamp_utc", "symbol", "bid_open", "bid_high", "bid_low", "bid_close",
                      "ask_open", "ask_high", "ask_low", "ask_close"]
            with bars_path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                start = datetime(2026, 12, 10, 11, 51, tzinfo=timezone.utc)
                for i in range(24):
                    ts = start + timedelta(minutes=i)
                    bid_open, bid_high, bid_low, bid_close = 100.0, 100.05, 99.95, 100.0
                    if i == 14:
                        bid_high, bid_close = 100.20, 100.10
                    if i == 15 and both_hit:
                        bid_high, bid_low = 100.60, 99.80
                    if i == 16:
                        bid_open, bid_high, bid_close = 100.14, 100.60, 100.40
                        if both_hit:
                            bid_low = 99.80
                    writer.writerow({"timestamp_utc": ts.isoformat().replace("+00:00", "Z"), "symbol": "EURUSD",
                                     "bid_open": bid_open, "bid_high": bid_high, "bid_low": bid_low, "bid_close": bid_close,
                                     "ask_open": bid_open + 0.02, "ask_high": bid_high + 0.02,
                                     "ask_low": bid_low + 0.02, "ask_close": bid_close + 0.02})
            specs_path.write_text(json.dumps({"EURUSD": {"point": 0.01, "tick_size": 0.01,
                "tick_value_loss": 1.0, "volume_min": 0.1, "volume_max": 10.0, "volume_step": 0.1,
                "max_spread_points": 5, "max_atr_points": 50, "stop_level_points": 2,
                "commission_per_lot_round_trip": 2.0}}), encoding="utf-8")
            return run_backtest(events_path, bars_path, specs_path, starting_equity=10_000,
                                pessimistic_slippage_per_lot=3.0)

    def test_price_confirmed_trade_includes_costs_and_metrics(self):
        trades, report = self.run_case()
        self.assertEqual(report["sample_size"], 1)
        self.assertEqual(trades[0]["exit_reason"], "target")
        self.assertGreater(trades[0]["spread_cost"], 0)
        self.assertGreater(trades[0]["commission"], 0)
        self.assertGreater(report["pessimistic_slippage_per_lot"], 0)

    def test_same_bar_stop_and_target_uses_pessimistic_stop(self):
        trades, report = self.run_case(both_hit=True)
        self.assertEqual(report["sample_size"], 1)
        self.assertEqual(trades[0]["exit_reason"], "stop")
        self.assertLess(report["net_profit"], 0)

    def test_price_before_source_update_cannot_trigger_entry(self):
        trades, report = self.run_case(late_source=True)
        self.assertEqual(trades, [])
        self.assertEqual(report["sample_size"], 0)


if __name__ == "__main__":
    unittest.main()
