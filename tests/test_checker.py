import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_eligibility as c


class CheckerTests(unittest.TestCase):
    def test_two_years_after_leap_day(self):
        self.assertEqual(c.two_years_after(dt.date(2024, 2, 29)), dt.date(2026, 3, 1))

    def test_failed_lookup_is_unknown_not_failed(self):
        def boom():
            raise c.Unknown("HTTP 500")
        rows = []
        c.check(rows, "base", "x", boom)
        self.assertIsNone(rows[0][2])

    def test_bots_and_owner_are_not_external_contributors(self):
        def pr(login, kind="User"):
            return {"user": {"login": login, "type": kind}, "author_association": "CONTRIBUTOR"}
        items = [pr("owner"), pr("bot", "Bot"), pr("alice"), pr("alice")]
        with mock.patch.object(c, "search", return_value={"items": items}):
            ok, detail = c.external_contributors("owner/repo")
        self.assertFalse(ok)
        self.assertTrue(detail.startswith("1/20"))


if __name__ == "__main__":
    unittest.main()
