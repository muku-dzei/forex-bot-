import unittest
from datetime import datetime, timedelta, timezone

from newsbot.dashboard import heartbeat_health, serialize_mt5_config, validate_config


BASE = {
    "demo_only": True,
    "risk_pct": 0.25,
    "daily_loss_pct": 1.0,
    "max_consecutive_losses": 3,
    "instruments": [{"symbol": "EURUSD", "deviation_points": 20, "max_spread_points": 25}],
}


class DashboardConfigTests(unittest.TestCase):
    def test_heartbeat_health_distinguishes_missing_stale_future_and_fresh(self):
        now = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)
        self.assertEqual(heartbeat_health(None, now)["state"], "missing")
        self.assertEqual(heartbeat_health({"utc": "bad"}, now)["state"], "invalid")
        self.assertEqual(heartbeat_health({"utc": (now - timedelta(seconds=31)).isoformat()}, now)["state"], "stale")
        self.assertEqual(heartbeat_health({"utc": (now + timedelta(seconds=10)).isoformat()}, now)["state"], "future")
        fresh = heartbeat_health({"utc": (now - timedelta(seconds=5)).isoformat()}, now)
        self.assertEqual(fresh["state"], "fresh")
        self.assertEqual(fresh["age_seconds"], 5.0)

    def test_valid_demo_config(self):
        self.assertEqual(validate_config(BASE), BASE)

    def test_serializes_exact_mt5_config_rows(self):
        content = serialize_mt5_config(BASE)
        self.assertIn("global,ALL,0.25,1.0,3", content)
        self.assertIn("instrument,EURUSD,20,25,0", content)

    def test_rejects_live_mode_or_excess_symbols(self):
        for config in ({**BASE, "demo_only": False},
                       {**BASE, "instruments": BASE["instruments"] * 6}):
            with self.assertRaises(ValueError):
                validate_config(config)

    def test_rejects_risk_over_cap_and_duplicate_symbol(self):
        duplicate = {**BASE, "instruments": BASE["instruments"] * 2}
        for config in ({**BASE, "risk_pct": 0.3}, duplicate):
            with self.assertRaises(ValueError):
                validate_config(config)


if __name__ == "__main__":
    unittest.main()
