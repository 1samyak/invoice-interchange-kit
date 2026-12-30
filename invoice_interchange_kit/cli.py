"""Offline CLI: read one file, validate fully, then emit stdout."""
import argparse
import sys
from .core import MAX_BYTES, read_csv, read_json, write_csv, write_json


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("--from", dest="source", required=True, choices=("json", "csv"))
    parser.add_argument("--to", dest="target", required=True, choices=("json", "csv"))
    args = parser.parse_args(argv)
    try:
        with open(args.input, "rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("oversized input")
        invoice = {"csv": read_csv, "json": read_json}[args.source](raw.decode("utf-8"))
        result = {"csv": write_csv, "json": write_json}[args.target](invoice)
    except (ValueError, OSError, UnicodeError):
        print("invalid invoice input", file=sys.stderr)
        return 2
    sys.stdout.write(result)
    return 0
