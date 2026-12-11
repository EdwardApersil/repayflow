import csv
import gzip
import json
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pytest

from common.validation import dedupe_key, validate_row

DATA_DIR = Path(__file__).resolve().parent

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
GOOD = {
    "txn_id": "TXN0000000001",
    "customer_id": "C000001",
    "loan_id": "L000001-1",
    "amount_minor": "12500",
    "currency": "GHS",
    "channel": "MOBILE_MONEY",
    "status": "SUCCESS",
    "ts": "2026-12-05T10:00:00Z",
}


def test_good_row_becomes_dynamodb_item():
    item, reason = validate_row(GOOD, "job1", now=NOW)
    assert reason is None
    assert item["pk"] == "CUSTOMER#C000001"
    assert item["sk"] == "TXN#2026-12-05T10:00:00Z#TXN0000000001"
    assert item["amount_minor"] == 12500 and isinstance(item["amount_minor"], int)
    assert item["expires_at"] == int(NOW.timestamp()) + 30 * 86400
    assert item["job_id"] == "job1"


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("txn_id", "", "missing_txn_id"),
        ("customer_id", "", "missing_customer"),
        ("loan_id", "", "missing_loan_id"),
        ("amount_minor", "-500", "negative_amount"),
        ("amount_minor", "N/A", "non_numeric_amount"),
        ("amount_minor", "12.50", "non_numeric_amount"),
        ("amount_minor", "0", "amount_out_of_range"),
        ("amount_minor", "99999999999", "amount_out_of_range"),
        ("currency", "USD", "invalid_currency"),
        ("channel", "CARRIER_PIGEON", "invalid_channel"),
        ("status", "PENDING??", "invalid_status"),
        ("ts", "31/02/2026 25:61", "bad_timestamp"),
        ("ts", "2027-01-01T00:00:00Z", "bad_timestamp"),  # in the future
        ("customer_id", "C 001; DROP", "invalid_customer_id"),
    ],
)
def test_bad_rows_get_a_reason(field, value, reason):
    item, got = validate_row({**GOOD, field: value}, "job1", now=NOW)
    assert item is None
    assert got == reason


def test_whitespace_is_trimmed():
    item, reason = validate_row({**GOOD, "customer_id": "  C000001 "}, "job1", now=NOW)
    assert reason is None and item["customer_id"] == "C000001"


def test_short_csv_row_with_none_values_is_rejected_not_crashed():
    item, reason = validate_row({**GOOD, "status": None}, "job1", now=NOW)
    assert item is None and reason == "missing_status"


@pytest.mark.parametrize("filename", ["tx.csv", "tx.csv.gz"])
def test_integration_matches_generator_manifest(tmp_path, filename):
    """Run the generator, validate and dedupe every row, and reconcile the counts."""
    gen = Path(__file__).resolve().parents[2] / "scripts" / "generate_transactions.py"
    out = tmp_path / filename
    subprocess.run(
        [sys.executable, str(gen), "--rows", "20000", "--seed", "7", "--out", str(out)],
        check=True,
        capture_output=True,
    )
    manifest = json.loads(Path(str(out) + ".manifest.json").read_text())

    seen, duplicates, bad = set(), 0, Counter()
    opener = gzip.open if out.suffix == ".gz" else open
    with opener(out, "rt", newline="") as f:
        for row in csv.DictReader(f):
            item, reason = validate_row(row, "job-test")
            if reason:
                bad[reason] += 1
            elif dedupe_key(item) in seen:
                duplicates += 1
            else:
                seen.add(dedupe_key(item))

    assert len(seen) == manifest["valid_unique"]
    assert duplicates == manifest["duplicates"]
    assert sum(bad.values()) == manifest["bad_total"]
    assert dict(bad) == manifest["bad_by_kind"]
    assert len(seen) + duplicates + sum(bad.values()) == manifest["rows_total"]
