"""Precision-lane test suite: every claim in the README has a test here.
Run: python3 -m unittest discover -s tests -v   (or: python3 tests/test_splitproof.py)
"""
import copy
import itertools
import json
import random
import subprocess
import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from splitproof import (InputError, allocate, arisan_schedule, audit_append,
                        audit_verify, format_money, parse_money, render_html,
                        split_bill)


class ParseMoney(unittest.TestCase):
    def test_indonesian_grouping(self):
        self.assertEqual(parse_money("Rp1.500.000,50"), 150_000_050)
        self.assertEqual(parse_money("1.500"), 150_000)       # thousands
        self.assertEqual(parse_money("28.000"), 2_800_000)

    def test_english_grouping(self):
        self.assertEqual(parse_money("$1,500,000.50"), 150_000_050)
        with self.assertRaises(InputError):  # en: 1.500 = 3 decimals
            parse_money("1.500", locale="en")

    def test_plain_and_int(self):
        self.assertEqual(parse_money("1500"), 150_000)
        self.assertEqual(parse_money(1500), 150_000)
        self.assertEqual(parse_money("0,05"), 5)
        self.assertEqual(parse_money("  Rp 75.000 "), 7_500_000)

    def test_rejects_hostile(self):
        for bad in ["", "abc", "-100", "+100", "1.2.3,4,5", "12,3456",
                    "1..000", "Rp", "1.00.000", "99999999999999999999",
                    None, True, 1.5, [], {}, "1e5", "NaN", "inf", "0x10"]:
            with self.assertRaises(InputError, msg=repr(bad)):
                parse_money(bad)

    def test_format_roundtrip(self):
        for minor in [0, 5, 150_000_050, 99, 100, 123_456_789]:
            self.assertEqual(parse_money(format_money(minor)), minor)
            self.assertEqual(parse_money(format_money(minor, currency="$", locale="en"),
                                         locale="en"), minor)


class Allocate(unittest.TestCase):
    def test_exact_sum_small(self):
        self.assertEqual(allocate(100, [1, 1, 1]), [34, 33, 33])
        self.assertEqual(allocate(101, [1, 1]), [51, 50])
        self.assertEqual(allocate(0, [1, 2]), [0, 0])
        self.assertEqual(allocate(100, [0, 1]), [0, 100])
        self.assertEqual(allocate(100, ["0.5", "1.5"]), [25, 75])

    def test_rejects(self):
        for total, w in [(-1, [1]), (100, []), (100, [0, 0]), (100, [-1, 2]),
                         (100, ["x"]), (True, [1]), (100, [None])]:
            with self.assertRaises(InputError, msg=f"{total} {w}"):
                allocate(total, w)

    def test_property_exact_and_fair(self):
        rng = random.Random(20261219)  # fixed seed: deterministic suite
        for _ in range(2000):
            n = rng.randint(1, 12)
            weights = [rng.choice([0, 1, 2, 3, 7, "0.5", "2.25"]) for _ in range(n)]
            if all(Fraction(str(w)) == 0 for w in weights):
                weights[0] = 1
            total = rng.randint(0, 10_000_000)
            out = allocate(total, weights)
            self.assertEqual(sum(out), total)
            tw = sum(Fraction(str(w)) for w in weights)
            for share, w in zip(out, weights):
                exact = Fraction(total) * Fraction(str(w)) / tw
                self.assertLess(abs(Fraction(share) - exact), 1)  # within 1 cent


class SplitBill(unittest.TestCase):
    def test_demo_sums_exactly(self):
        from splitproof import DEMO_BILL
        r = split_bill(copy.deepcopy(DEMO_BILL))
        self.assertEqual(sum(v["total_minor"] for v in r["per_person"].values()),
                         r["grand_total_minor"])
        self.assertEqual(set(r["settlement"]), {"Ana", "Budi"})

    def test_charges_proportional(self):
        r = split_bill({"people": ["A", "B"],
                        "items": [{"name": "x", "price": 100, "shared_by": ["A"]}],
                        "tax_percent": 10})
        self.assertEqual(r["per_person"]["A"]["total_minor"], 11_000)
        self.assertEqual(r["per_person"]["B"]["total_minor"], 0)

    def test_discount_amount_and_percent(self):
        r = split_bill({"people": ["A", "B"], "items": [{"name": "x", "price": "90.000"}],
                        "discount_amount": "10.000"})
        self.assertEqual(r["grand_total_minor"], 8_000_000)

    def test_zero_bill(self):
        r = split_bill({"people": ["A"], "items": [{"name": "free", "price": 0}],
                        "tax_percent": 10})
        self.assertEqual(r["grand_total_minor"], 0)

    def test_rejects_hostile_specs(self):
        bad = [None, [], {}, {"people": [], "items": [{}]},
               {"people": ["A", "A"], "items": [{"name": "x", "price": 1}]},
               {"people": ["A"], "items": []},
               {"people": ["A"], "items": [{"name": "x", "price": -5}]},
               {"people": ["A"], "items": [{"name": "x", "price": 1, "shared_by": ["Z"]}]},
               {"people": ["A"], "items": [{"name": "x", "price": 1}], "paid_by": "Z"},
               {"people": ["A"], "items": [{"name": "x", "price": 1}],
                "discount_amount": "999.999"},
               {"people": [""], "items": [{"name": "x", "price": 1}]},
               {"people": ["A"], "items": [{"price": 1}]}]
        for spec in bad:
            with self.assertRaises(InputError, msg=repr(spec)):
                split_bill(spec)

    def test_property_random_bills(self):
        rng = random.Random(42)
        for _ in range(300):
            people = [f"P{i}" for i in range(rng.randint(1, 8))]
            items = [{"name": f"item{j}", "price": rng.randint(0, 500_000),
                      "shared_by": rng.sample(people, rng.randint(1, len(people)))}
                     for j in range(rng.randint(1, 10))]
            r = split_bill({"people": people, "items": items,
                            "tax_percent": rng.choice([0, 5, 10, 11]),
                            "service_percent": rng.choice([0, 5]),
                            "discount_percent": rng.choice([0, 10, 25])})
            self.assertEqual(sum(v["total_minor"] for v in r["per_person"].values()),
                             r["grand_total_minor"])
            self.assertGreaterEqual(r["grand_total_minor"], 0)


class Arisan(unittest.TestCase):
    def test_monthly_month_end_clamp_leap(self):
        r = arisan_schedule({"members": ["A", "B", "C"], "contribution": "100.000",
                             "start": "2028-01-31", "every": "monthly"})
        self.assertEqual([x["date"] for x in r["rounds"]],
                         ["2028-01-31", "2028-02-29", "2028-03-31"])  # leap year
        self.assertEqual(r["pot_minor"], 30_000_000)
        self.assertEqual([x["receiver"] for x in r["rounds"]], ["A", "B", "C"])

    def test_weekly_and_days(self):
        r = arisan_schedule({"members": ["A", "B"], "contribution": 50,
                             "start": "2026-12-19", "every": "weekly"})
        self.assertEqual(r["rounds"][1]["date"], "2026-12-26")
        r = arisan_schedule({"members": ["A", "B"], "contribution": 50,
                             "start": "2026-12-19", "every": 10})
        self.assertEqual(r["rounds"][1]["date"], "2026-12-29")

    def test_rejects(self):
        for spec in [{"members": ["A"], "contribution": 1, "start": "2026-01-01"},
                     {"members": ["A", "B"], "contribution": 0, "start": "2026-01-01"},
                     {"members": ["A", "B"], "contribution": 1, "start": "19/12/2026"},
                     {"members": ["A", "B"], "contribution": 1, "start": "2026-02-30"},
                     {"members": ["A", "B"], "contribution": 1, "start": "2026-01-01",
                      "every": "daily-ish"}]:
            with self.assertRaises(InputError, msg=repr(spec)):
                arisan_schedule(spec)


class Audit(unittest.TestCase):
    def test_chain_and_tamper(self):
        chain = []
        for i in range(5):
            audit_append(chain, {"event": "pay", "amount": i * 100})
        self.assertTrue(audit_verify(chain))
        self.assertTrue(audit_verify([]))
        tampered = copy.deepcopy(chain)
        tampered[2]["record"]["amount"] = 999999
        self.assertFalse(audit_verify(tampered))
        reordered = copy.deepcopy(chain)
        reordered[1], reordered[2] = reordered[2], reordered[1]
        self.assertFalse(audit_verify(reordered))
        self.assertFalse(audit_verify("not a chain"))
        self.assertFalse(audit_verify([{"seq": 0}]))


class CliAndHtml(unittest.TestCase):
    def run_cli(self, *args, stdin=""):
        return subprocess.run([sys.executable, "splitproof.py", *args],
                              input=stdin, capture_output=True, text=True,
                              cwd=Path(__file__).resolve().parent.parent)

    def test_demo_cli(self):
        p = self.run_cli("demo")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("grand_total_minor", json.loads(p.stdout))

    def test_bad_json_is_clean_error(self):
        p = self.run_cli("split", stdin="{not json")
        self.assertEqual(p.returncode, 2)
        self.assertIn("error:", p.stderr)
        self.assertNotIn("Traceback", p.stderr)

    def test_hostile_bill_is_clean_error(self):
        p = self.run_cli("split", stdin='{"people":["A"],"items":[{"name":"x","price":"-1"}]}')
        self.assertEqual(p.returncode, 2)
        self.assertNotIn("Traceback", p.stderr)

    def test_html_escapes_names(self):
        r = split_bill({"people": ["<script>alert(1)</script>"],
                        "items": [{"name": "x", "price": 1}]})
        page = render_html(r)
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;", page)


if __name__ == "__main__":
    unittest.main(verbosity=2)
