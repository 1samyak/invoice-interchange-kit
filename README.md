# Invoice Interchange Kit

ERP integrations often disagree about what a quantity or line total means. This small offline reference adapter validates one versioned invoice and converts between JSON and CSV without losing any represented facts. It does not accept arbitrary third-party invoices, import a tax schema, or execute payments.

## Quickstart

Python 3.11+; no runtime dependencies.

```sh
python -m invoice_interchange_kit examples/fictional.json --from json --to csv
python -m invoice_interchange_kit examples/fictional.csv --from csv --to json
python -m unittest discover -s tests -v
```

Install using `python -m pip install .` (setuptools >=77 required to build), then use the installed command `invoice-interchange-kit` with the same arguments. Output goes to stdout only after successful validation; exit 2 means invalid input. Neither input file nor business state is modified.

## Contract

The supplied synthetic JSON is the entire v1 schema. One invoice has schema label `invoice-v1`, an opaque invoice ID, a valid Gregorian issue date (YYYY-MM-DD), a three-letter uppercase currency label, integer total in caller-defined minor units, and 1–1,000 ordered lines. Each line contains an opaque unique ID, strictly positive quantity in thousandths of one unit, nonnegative unit price in minor units, and stated total in minor units. The entire invoice uses one currency. Currency labels are format-checked, not checked against a live ISO registry; no FX or currency-scale inference.

For each line compute `quantity_milli * unit_price_minor / 1000`; round **once per line** to the nearest integer minor unit, ties to even, using integer quotient/remainder. Invoice total is the sum of the separately rounded line totals, not a rounded unrounded aggregate. Example: 1.5 units at 6,667 minor units gives 10,000.5 -> 10,000; 0.5 units at 5 minor units gives 2.5 -> 2; invoice total 10,002. The supplied amount must equal the calculated amount. Integers are bounded at 10^15; calculated overflow beyond this domain is rejected.

CSV columns must exactly match the supplied header, in order. Each line repeats the entire invoice header; mixed currency, ID, date or total is rejected. Reject duplicate line IDs instead of deduplicating. CSV integers are canonical unsigned decimal strings (no sign, leading zeros, decimals or exponent); JSON uses integer tokens, not floats or booleans. Fail on missing/unknown fields, duplicate JSON keys, malformed CSV, wrong types or invalid totals. IDs contain only ASCII letters, digits, dots, underscores, and hyphens, start with a letter/digit, and are bounded to 64 characters. This intentional contract avoids free-form fields and spreadsheet formula-prefix tokens; no spreadsheet safety certification. Input UTF-8 limit 2 MB. Roundtrip preserves **semantic fields and line order** exactly, not whitespace, JSON object key order, or arbitrary source bytes.

```python
from invoice_interchange_kit import read_json, read_csv, write_csv
from pathlib import Path
invoice = read_json(Path("examples/fictional.json").read_text())
assert invoice.total_minor == 10002
assert read_csv(write_csv(invoice)) == invoice
```

## Scope

Offline reference only. No real customer invoices, tax rules, allowances, discounts, invoice issuance, catalog integration, UBL/Peppol/GST mapping, XML adapter, negative credit notes, signed documents, decimals beyond the declared units, multiple invoices, accounts payable matching, persistence, network calls or compliance claims. A future format adapter must map explicitly into this contract or report unsupported fields rather than silently discard them. Host systems own authenticity, permissions and retention.

Apache-2.0.
