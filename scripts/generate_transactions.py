#!/usr/bin/env python3
"""Synthetic loan-repayment transaction generator. Synthetic data only; no real customer data.

Writes a CSV (or .csv.gz if the output name ends in .gz) plus a manifest JSON with the
expected counts, so the pipeline's reconciliation can be checked:

    rows_total == valid_unique + duplicates + bad_total

Usage:
    python generate_transactions.py --rows 1000000 --out data/transactions.csv.gz
"""

import argparse
import csv
import gzip
import json
import os
import random
from collections import Counter
from datetime import UTC, datetime, timedelta

FIELDS = ["txn_id", "customer_id", "loan_id", "amount_minor", "currency", "channel", "status", "ts"]
CHANNELS = ["MOBILE_MONEY", "BANK_TRANSFER", "CASH_AGENT", "CARD"]
STATUSES = ["SUCCESS", "FAILED", "REVERSED"]
STATUS_WEIGHTS = [90, 7, 3]
BAD_KINDS = [
    "missing_customer",
    "negative_amount",
    "non_numeric_amount",
    "invalid_status",
    "bad_timestamp",
    "missing_txn_id",
]
RECENT_POOL = 5000  # duplicates are re-emitted copies of recently generated good rows


def make_row(i, rng, customers, start, span_seconds):
    customer = rng.randrange(customers)
    ts = start + timedelta(seconds=rng.randrange(span_seconds))
    return {
        "txn_id": f"TXN{i:010d}",
        "customer_id": f"C{customer:06d}",
        "loan_id": f"L{customer:06d}-{rng.randint(1, 3)}",
        "amount_minor": max(100, int(rng.lognormvariate(8.5, 1.0))),  # pesewas
        "currency": "GHS",
        "channel": rng.choice(CHANNELS),
        "status": rng.choices(STATUSES, STATUS_WEIGHTS)[0],
        "ts": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def corrupt(row, kind):
    row = dict(row)
    if kind == "missing_customer":
        row["customer_id"] = ""
    elif kind == "negative_amount":
        row["amount_minor"] = -abs(row["amount_minor"])
    elif kind == "non_numeric_amount":
        row["amount_minor"] = "N/A"
    elif kind == "invalid_status":
        row["status"] = "PENDING??"
    elif kind == "bad_timestamp":
        row["ts"] = "31/02/2026 25:61"
    elif kind == "missing_txn_id":
        row["txn_id"] = ""
    return row


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rows", type=int, default=100_000)
    p.add_argument("--out", default="data/transactions.csv")
    p.add_argument("--customers", type=int, default=20_000)
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--dup-rate", type=float, default=0.02)
    p.add_argument("--bad-rate", type=float, default=0.01)
    p.add_argument("--seed", type=int, default=42)
    a = p.parse_args()

    rng = random.Random(a.seed)
    start = datetime.now(UTC).replace(microsecond=0) - timedelta(days=a.days)
    span = a.days * 86400
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)

    opener = gzip.open if a.out.endswith(".gz") else open
    recent, valid_unique, duplicates, bad = [], 0, 0, Counter()

    with opener(a.out, "wt", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for i in range(a.rows):
            r = rng.random()
            row = make_row(i, rng, a.customers, start, span)
            if r < a.bad_rate:
                kind = rng.choice(BAD_KINDS)
                bad[kind] += 1
                w.writerow(corrupt(row, kind))
            elif r < a.bad_rate + a.dup_rate and recent:
                duplicates += 1
                w.writerow(rng.choice(recent))
            else:
                valid_unique += 1
                w.writerow(row)
                if len(recent) < RECENT_POOL:
                    recent.append(row)
                else:
                    recent[rng.randrange(RECENT_POOL)] = row

    manifest = {
        "file": os.path.basename(a.out),
        "seed": a.seed,
        "rows_total": a.rows,
        "valid_unique": valid_unique,
        "duplicates": duplicates,
        "bad_total": sum(bad.values()),
        "bad_by_kind": dict(bad),
    }
    assert manifest["rows_total"] == valid_unique + duplicates + manifest["bad_total"]
    with open(a.out + ".manifest.json", "w") as m:
        json.dump(manifest, m, indent=2)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
