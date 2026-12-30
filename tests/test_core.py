import copy
from decimal import Decimal, ROUND_HALF_EVEN
import json
from pathlib import Path
import random
import subprocess
import sys
import unittest

from invoice_interchange_kit import Invoice, InvoiceLine, parse_object, read_csv, read_json, round_line, write_csv, write_json

ROOT = Path(__file__).resolve().parents[1]
JSON = ROOT.joinpath("examples/fictional.json").read_text()
CSV = ROOT.joinpath("examples/fictional.csv").read_text()


class Schema(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads(JSON)

    def test_invoice_value(self):
        x = read_json(JSON)
        self.assertEqual(x.total_minor, 10002)
        self.assertEqual([line.line_total_minor for line in x.lines], [10000, 2])

    def test_json_roundtrip(self):
        self.assertEqual(read_json(write_json(read_json(JSON))), read_json(JSON))

    def test_csv_roundtrip(self):
        x = read_csv(CSV)
        self.assertEqual(x, read_json(JSON))
        self.assertEqual(write_csv(x), CSV)

    def test_preserve_line_order(self):
        self.raw["lines"].reverse()
        x = parse_object(self.raw)
        self.assertEqual(read_csv(write_csv(x)).lines, x.lines)

    def test_even_ties(self):
        self.assertEqual([round_line(500, x) for x in (1, 3, 5, 7)], [0, 2, 2, 4])

    def test_oracle(self):
        rnd = random.Random(52)
        for _ in range(2000):
            q, p = rnd.randint(1, 100000), rnd.randint(0, 100000)
            expected = int((Decimal(q) * Decimal(p) / 1000).quantize(Decimal(1), rounding=ROUND_HALF_EVEN))
            self.assertEqual(round_line(q, p), expected)

    def test_wrong_total(self):
        self.raw["total_minor"] += 1
        with self.assertRaises(ValueError): parse_object(self.raw)

    def test_wrong_line_total(self):
        self.raw["lines"][0]["line_total_minor"] += 1
        with self.assertRaises(ValueError): parse_object(self.raw)

    def test_unknown_root(self):
        self.raw["tax"] = 0
        with self.assertRaises(ValueError): parse_object(self.raw)

    def test_unknown_line(self):
        self.raw["lines"][0]["currency"] = "USD"
        with self.assertRaises(ValueError): parse_object(self.raw)

    def test_missing_field(self):
        del self.raw["issued_on"]
        with self.assertRaises(ValueError): parse_object(self.raw)

    def test_blank_lines(self):
        self.raw["lines"] = []
        with self.assertRaises(ValueError): parse_object(self.raw)

    def test_duplicate_line_id(self):
        self.raw["lines"][1]["line_id"] = "L1"
        with self.assertRaises(ValueError): parse_object(self.raw)

    def test_duplicate_key(self):
        with self.assertRaises(ValueError): read_json(JSON.replace('"schema":', '"schema":"invoice-v1","schema":'))
        with self.assertRaises(ValueError): read_json(JSON.replace('"line_id":', '"line_id":"L1","line_id":', 1))

    def test_integer_only(self):
        for value in [True, 1.5, "1", -1, None, 10**16]:
            with self.subTest(value=value):
                bad = copy.deepcopy(self.raw); bad["lines"][0]["unit_price_minor"] = value
                with self.assertRaises(ValueError): parse_object(bad)

    def test_invalid_date(self):
        for value in ("2027-02-29", "2027-1-01", "20270101"):
            self.raw["issued_on"] = value
            with self.assertRaises(ValueError): parse_object(self.raw)

    def test_formula_token_rejected(self):
        self.raw["invoice_id"] = "=10+10"
        with self.assertRaises(ValueError): parse_object(self.raw)

    def test_currency_label(self):
        self.raw["currency"] = "inr"
        with self.assertRaises(ValueError): parse_object(self.raw)

    def test_schema_label(self):
        self.raw["schema"] = "invoice-v2"
        with self.assertRaises(ValueError): parse_object(self.raw)

    def test_csv_mixed_currency(self):
        first, a, b = CSV.splitlines()
        with self.assertRaises(ValueError): read_csv("\n".join([first, a, b.replace("INR", "USD")]))

    def test_csv_duplicate_header(self):
        with self.assertRaises(ValueError): read_csv(CSV.replace("issued_on", "invoice_id", 1))

    def test_csv_extra_col(self):
        with self.assertRaises(ValueError): read_csv(CSV.replace("line_id", "line_id,discount", 1))

    def test_csv_short_row(self):
        with self.assertRaises(ValueError): read_csv(CSV.rstrip().rsplit(",", 1)[0] + "\n")

    def test_csv_noncanonical_integer(self):
        with self.assertRaises(ValueError): read_csv(CSV.replace(",1500,", ",01500,"))

    def test_csv_malformed_quote(self):
        with self.assertRaises(ValueError): read_csv(CSV.replace("DEMO-1", '"DEMO-1', 1))

    def test_direct_constructor_validation(self):
        with self.assertRaises(ValueError): InvoiceLine("L1", 0, 1, 0)
        with self.assertRaises(ValueError): Invoice("DEMO", "2027-01-01", "INR", 0, ())

    def test_overflow_limit(self):
        with self.assertRaises(ValueError): round_line(10**15, 10**15)

    def test_bounded_input(self):
        with self.assertRaises(ValueError): read_json(" " * 2_000_001)
        with self.assertRaises(ValueError): read_csv(" " * 2_000_001)

    def test_cli_success(self):
        result = subprocess.run([sys.executable, "-m", "invoice_interchange_kit",
                                 "examples/fictional.json", "--from", "json", "--to", "csv"],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, CSV)

    def test_cli_failure_no_leak(self):
        result = subprocess.run([sys.executable, "-m", "invoice_interchange_kit",
                                 "private-nonexistent-file", "--from", "json", "--to", "csv"],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertNotIn("private-nonexistent-file", result.stderr)
