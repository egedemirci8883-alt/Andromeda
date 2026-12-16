"""Trusted, synthetic T001 reference for validating the independent verifier."""
import csv
import json
import re
import sys


def summarize(lines):
    rows = csv.reader(lines, strict=True)
    if next(rows, None) != ["ad", "tutar"]:
        raise ValueError
    count = total = 0
    for name, amount in rows:
        if not name.strip() or not re.fullmatch(r"[+-]?[0-9]+", amount):
            raise ValueError
        count += 1
        total += int(amount)
    return {"sayi": count, "toplam": total}


if __name__ == "__main__":
    try:
        print(json.dumps(summarize(sys.stdin)))
    except (ValueError, csv.Error):
        print("HATALI_CSV", file=sys.stderr)
        sys.exit(2)
