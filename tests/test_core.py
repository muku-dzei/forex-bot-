import csv
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from newsbot.core import calculate_volume, load_events, normalized_events_csv, parse_utc, resolve_signal, risk_halt
from newsbot.replay import replay


NOW = datetime(2026, 12, 10, 12, 1, tzinfo=timezone.utc)
FIELDS = ["event_id", "release_utc", "source_updated_utc", "currency", "impact", "actual", "forecast",
          "direction_good", "instrument", "sensitivity", "revised", "mapping_verified"]


def write_events(rows):
    temp = tempfile.NamedTemporaryFile(mode="w", newline="", encoding="utf-8", delete=False)
    with temp:
        writer = csv.DictWriter(temp, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return Path(temp.name)


def event_row(**changes):
    row = dict(event_id="e1", release_utc="2026-12-10T12:00:00Z", source_updated_utc="2026-12-10T12:00:30Z", currency="USD",
               impact="high", actual="2.0", forecast="1.0", direction_good="higher",
               instrument="USDJPY", sensitivity="1", revised="false", mapping_verified="true")
    row.update(changes)
    return row


class CoreTests(unittest.TestCase):
    def test_fresh_event_and_signal_after_delay(self):
        path = write_events([event_row()])
        try:
            event = load_events(path, now=NOW)[0]
            self.assertIsNone(resolve_signal(event, now=datetime(2026, 12, 10, 12, 0, 29, tzinfo=timezone.utc)))
            self.assertEqual(resolve_signal(event, now=NOW).side, "BUY")
        finally:
            path.unlink()

    def test_stale_duplicate_revised_and_ambiguous_rows_fail_closed(self):
        for rows in ([event_row(release_utc="2026-12-10T11:00:00Z")],
                     [event_row(source_updated_utc="2026-12-10T11:00:00Z")],
                     [event_row(), event_row()], [event_row(mapping_verified="false")],
                     [event_row(actual="1.0")]):
            path = write_events(rows)
            try:
                if rows[0].get("mapping_verified") == "false":
                    with self.assertRaises(ValueError):
                        load_events(path, now=NOW)
                elif rows[0].get("actual") == "1.0":
                    event = load_events(path, now=NOW)[0]
                    self.assertIsNone(resolve_signal(event, now=NOW))
                else:
                    with self.assertRaises(ValueError):
                        load_events(path, now=NOW)
            finally:
                path.unlink()

    def test_lower_is_better_and_negative_mapping_reverse_side(self):
        path = write_events([event_row(direction_good="lower", sensitivity="-1")])
        try:
            signal = resolve_signal(load_events(path, now=NOW)[0], now=NOW)
            self.assertEqual(signal.side, "BUY")
        finally:
            path.unlink()

    def test_revised_events_are_loaded_but_never_signal(self):
        path = write_events([event_row(revised="true")])
        try:
            self.assertIsNone(resolve_signal(load_events(path, now=NOW)[0], now=NOW))
        finally:
            path.unlink()

    def test_same_event_can_map_to_multiple_unique_instruments(self):
        path = write_events([event_row(), event_row(instrument="EURUSD", sensitivity="-1")])
        try:
            self.assertEqual(len(load_events(path, now=NOW)), 2)
        finally:
            path.unlink()

    def test_calendar_offsets_are_normalized_to_utc_for_ea_file(self):
        path = write_events([event_row(release_utc="2026-12-10T14:00:00+02:00",
                                       source_updated_utc="2026-12-10T14:00:30+02:00")])
        try:
            event = load_events(path, now=NOW)[0]
            normalized = normalized_events_csv([event])
            self.assertIn("2026-12-10T12:00:00Z", normalized)
            self.assertIn("2026-12-10T12:00:30Z", normalized)
            self.assertEqual(parse_utc("2026-12-10T14:00:00+02:00"), event.release_utc)
        finally:
            path.unlink()

    def test_risk_size_rounds_down_and_enforces_caps(self):
        volume = calculate_volume(equity=10_000, risk_fraction=0.0025, stop_distance=1,
                                  tick_size=0.1, tick_value_loss=1, volume_min=0.01,
                                  volume_max=100, volume_step=0.01, estimated_round_trip_cost_per_lot=1)
        self.assertLessEqual(volume * 11, 25)
        with self.assertRaises(ValueError):
            calculate_volume(equity=10_000, risk_fraction=0.01, stop_distance=1,
                             tick_size=0.1, tick_value_loss=1, volume_min=0.01,
                             volume_max=100, volume_step=0.01)

    def test_risk_halts(self):
        self.assertIsNotNone(risk_halt(daily_loss_fraction=0.01, consecutive_losses=0))
        self.assertIsNotNone(risk_halt(daily_loss_fraction=0.0, consecutive_losses=3))
        self.assertIsNone(risk_halt(daily_loss_fraction=0.005, consecutive_losses=2))

    def test_replay_reports_costed_metrics_and_slippage(self):
        with tempfile.NamedTemporaryFile(mode="w", newline="", encoding="utf-8", delete=False) as f:
            f.write("gross_pnl,spread_cost,commission,volume\n100,5,2,1\n-30,5,2,1\n")
            path = Path(f.name)
        try:
            report = replay(path, starting_equity=1000, pessimistic_slippage_per_lot=3)
            self.assertEqual(report["sample_size"], 2)
            self.assertEqual(report["win_rate"], 0.5)
            self.assertEqual(report["expectancy"], 25.0)
            self.assertAlmostEqual(report["profit_factor"], 90 / 40)
            self.assertGreater(report["max_drawdown"], 0)
        finally:
            path.unlink()


if __name__ == "__main__":
    unittest.main()
