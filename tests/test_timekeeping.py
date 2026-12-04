import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from bs_skye_workbench.timekeeping import format_utc, sao_paulo_zone, utc_now


class TimekeepingTests(unittest.TestCase):
    def test_utc(self):
        value = utc_now()
        self.assertTrue(value.endswith("Z"))
        self.assertEqual(datetime.fromisoformat(value).utcoffset(), timedelta(0))

    def test_offline_and_historical_rules(self):
        sao_paulo_zone.cache_clear()
        self.addCleanup(sao_paulo_zone.cache_clear)
        # The loader must not rely on ZoneInfo(key) / the host's TZPATH.
        with patch("zoneinfo.TZPATH", ()):
            self.assertEqual(format_utc("2026-12-04T01:02:03Z"), "03/12/2026 22:02:03")
            self.assertEqual(format_utc("2018-12-04T12:00:00Z"), "04/12/2018 10:00:00")
            self.assertEqual(format_utc("1965-02-15T12:00:00Z"), "15/02/1965 10:00:00")
            self.assertEqual(format_utc("1966-03-15T12:00:00Z"), "15/03/1966 09:00:00")

    def test_reject_naive_and_non_utc(self):
        for value in ("2026-12-04T12:00:00", "2026-12-04T12:00:00-03:00", "invalid"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                format_utc(value)
