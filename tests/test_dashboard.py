import unittest

from newsbot.dashboard import serialize_mt5_config, validate_config


BASE = {
    "demo_only": True,
    "risk_pct": 0.25,
    "daily_loss_pct": 1.0,
    "max_consecutive_losses": 3,
    "instruments": [{"symbol": "EURUSD", "deviation_points": 20, "max_spread_points": 25}],
}


class DashboardConfigTests(unittest.TestCase):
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
