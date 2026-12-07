import unittest
from decimal import Decimal

from Api.usage import counter_delta, parse_routeros_uptime


class RouterOSUptimeTests(unittest.TestCase):
    def test_parses_compound_durations(self):
        self.assertEqual(parse_routeros_uptime("1w2d3h4m5s"), 788645)
        self.assertEqual(parse_routeros_uptime("1h20m"), 4800)
        self.assertEqual(parse_routeros_uptime("1d 02:03:04"), 93784)
        self.assertEqual(parse_routeros_uptime("00:01:10"), 70)
        self.assertEqual(parse_routeros_uptime("active"), None)

    def test_rejects_malformed_numeric_duration(self):
        with self.assertRaises(ValueError):
            parse_routeros_uptime("1h20")


class CounterDeltaTests(unittest.TestCase):
    def test_first_snapshot_is_a_baseline(self):
        self.assertEqual(counter_delta(None, Decimal("20.5")), 0)

    def test_returns_increment_between_snapshots(self):
        self.assertEqual(counter_delta(Decimal("10.25"), Decimal("15.75")), Decimal("5.50"))

    def test_counter_reset_starts_a_new_usage_period(self):
        self.assertEqual(counter_delta(900, 120), 120)

    def test_missing_current_sample_does_not_add_usage(self):
        self.assertEqual(counter_delta(900, None), 0)


if __name__ == "__main__":
    unittest.main()
