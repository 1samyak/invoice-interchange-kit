"""Strict, original invoice interchange schema. All calculations use integers."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
import csv
import io
import json
import re

SCHEMA = "invoice-v1"
MAX_VALUE = 10**15
MAX_LINES = 1000
MAX_BYTES = 2_000_000
HEADER = ("schema", "invoice_id", "issued_on", "currency", "total_minor")
LINE = ("line_id", "quantity_milli", "unit_price_minor", "line_total_minor")
COLUMNS = HEADER + LINE


def _integer(value, name, minimum=0):
    if type(value) is not int or not minimum <= value <= MAX_VALUE:
        raise ValueError(f"invalid {name}")
    return value


def _token(value, name):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value):
        raise ValueError(f"invalid {name}")
    return value


def _keys(value, fields):
    if type(value) is not dict or set(value) != set(fields):
        raise ValueError("unknown or missing fields")


def _date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("invalid issued_on")
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValueError("invalid issued_on") from None
    return value


def round_line(quantity_milli: int, unit_price_minor: int) -> int:
    """Nearest integer minor unit, ties to even, on the exact product / 1000."""
    quantity = _integer(quantity_milli, "quantity_milli", 1)
    price = _integer(unit_price_minor, "unit_price_minor")
    whole, residue = divmod(quantity * price, 1000)
    rounded = whole + int(residue > 500 or (residue == 500 and whole % 2 == 1))
    return _integer(rounded, "calculated line total")


@dataclass(frozen=True)
class InvoiceLine:
    line_id: str
    quantity_milli: int
    unit_price_minor: int
    line_total_minor: int

    def __post_init__(self):
        _token(self.line_id, "line_id")
        _integer(self.line_total_minor, "line_total_minor")
        if self.line_total_minor != round_line(self.quantity_milli, self.unit_price_minor):
            raise ValueError("line total mismatch")


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    issued_on: str
    currency: str
    total_minor: int
    lines: tuple[InvoiceLine, ...]

    def __post_init__(self):
        _token(self.invoice_id, "invoice_id")
        _date(self.issued_on)
        if not isinstance(self.currency, str) or not re.fullmatch(r"[A-Z]{3}", self.currency):
            raise ValueError("invalid currency")
        _integer(self.total_minor, "total_minor")
        if type(self.lines) is not tuple or not 1 <= len(self.lines) <= MAX_LINES:
            raise ValueError("invalid line count")
        if any(type(line) is not InvoiceLine for line in self.lines):
            raise ValueError("invalid line type")
        if len({line.line_id for line in self.lines}) != len(self.lines):
            raise ValueError("duplicate line ID")
        if self.total_minor != sum(line.line_total_minor for line in self.lines):
            raise ValueError("invoice total mismatch")

    def as_object(self):
        return {"schema": SCHEMA, "invoice_id": self.invoice_id, "issued_on": self.issued_on,
                "currency": self.currency, "total_minor": self.total_minor,
                "lines": [{k: getattr(line, k) for k in LINE} for line in self.lines]}


def parse_object(raw) -> Invoice:
    _keys(raw, HEADER + ("lines",))
    if raw["schema"] != SCHEMA:
        raise ValueError("unknown schema")
    rows = raw["lines"]
    if type(rows) is not list or not 1 <= len(rows) <= MAX_LINES:
        raise ValueError("invalid line count")
    lines = []
    for row in rows:
        _keys(row, LINE)
        lines.append(InvoiceLine(**row))
    return Invoice(**{k: raw[k] for k in HEADER if k != "schema"}, lines=tuple(lines))


def _no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("nonfinite JSON value")


def _bounded(text):
    if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError("input exceeds limit")
    return text


def read_json(text: str) -> Invoice:
    try:
        raw = json.loads(_bounded(text), object_pairs_hook=_no_duplicates,
                         parse_constant=_reject_constant)
    except (RecursionError, ValueError, UnicodeError):
        raise ValueError("invalid JSON invoice") from None
    return parse_object(raw)


def write_json(invoice: Invoice) -> str:
    return json.dumps(invoice.as_object(), indent=2, ensure_ascii=True) + "\n"


def _csv_integer(value):
    if not re.fullmatch(r"0|[1-9][0-9]{0,15}", value):
        raise ValueError("invalid CSV integer")
    return int(value)


def read_csv(text: str) -> Invoice:
    try:
        rows = csv.reader(io.StringIO(_bounded(text), newline=""), strict=True)
        if tuple(next(rows, [])) != COLUMNS:
            raise ValueError("unexpected CSV header")
        header, lines = None, []
        for row in rows:
            if len(row) != len(COLUMNS) or len(lines) >= MAX_LINES:
                raise ValueError("invalid CSV row or row count")
            values = dict(zip(COLUMNS, row))
            for k in ("total_minor", "quantity_milli", "unit_price_minor", "line_total_minor"):
                values[k] = _csv_integer(values[k])
            current = {k: values[k] for k in HEADER}
            if header is None:
                header = current
            elif header != current:
                raise ValueError("inconsistent invoice headers")
            lines.append({k: values[k] for k in LINE})
        if header is None:
            raise ValueError("empty invoice")
        return parse_object({**header, "lines": lines})
    except csv.Error:
        raise ValueError("invalid CSV") from None


def write_csv(invoice: Invoice) -> str:
    obj = invoice.as_object()
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for line in obj["lines"]:
        writer.writerow([obj[k] for k in HEADER] + [line[k] for k in LINE])
    return out.getvalue()
