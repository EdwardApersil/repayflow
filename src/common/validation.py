"""Row validation shared by the splitter and worker Lambdas.

Pure Python: no AWS calls, so it is fast to unit test and cheap to run.
The reason codes deliberately match the generator's `bad_by_kind` names, so a
pipeline run can be reconciled against the generator's manifest.
"""

import re
from datetime import UTC, datetime, timedelta

FIELDS = ("txn_id", "customer_id", "loan_id", "amount_minor", "currency", "channel", "status", "ts")
VALID_STATUSES = frozenset({"SUCCESS", "FAILED", "REVERSED"})
VALID_CHANNELS = frozenset({"MOBILE_MONEY", "BANK_TRANSFER", "CASH_AGENT", "CARD"})
VALID_CURRENCIES = frozenset({"GHS"})
MAX_AMOUNT_MINOR = 1_000_000_000  # 10 million GHS, in pesewas
DEFAULT_TTL_DAYS = 30  # how long a row stays in the hot DynamoDB window

_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_POSITIVE_INT_RE = re.compile(r"[0-9]+")
_NEGATIVE_INT_RE = re.compile(r"-[0-9]+")
_MISSING_REASON = {"txn_id": "missing_txn_id", "customer_id": "missing_customer"}
_TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def validate_row(row, job_id, now=None, ttl_days=DEFAULT_TTL_DAYS):
    """Validate one CSV row (a dict of strings).

    Returns (item, None) for a good row, where `item` is ready for DynamoDB,
    or (None, reason) for a bad one.
    """
    now = now or datetime.now(UTC)
    clean = {f: (row.get(f) or "").strip() for f in FIELDS}

    for f in FIELDS:
        if not clean[f]:
            return None, _MISSING_REASON.get(f, f"missing_{f}")

    for f in ("txn_id", "customer_id", "loan_id"):
        if not _ID_RE.fullmatch(clean[f]):
            return None, f"invalid_{f}"

    amount = clean["amount_minor"]
    if _NEGATIVE_INT_RE.fullmatch(amount):
        return None, "negative_amount"
    if not _POSITIVE_INT_RE.fullmatch(amount):
        return None, "non_numeric_amount"
    amount_minor = int(amount)
    if amount_minor == 0 or amount_minor > MAX_AMOUNT_MINOR:
        return None, "amount_out_of_range"

    if clean["currency"] not in VALID_CURRENCIES:
        return None, "invalid_currency"
    if clean["channel"] not in VALID_CHANNELS:
        return None, "invalid_channel"
    if clean["status"] not in VALID_STATUSES:
        return None, "invalid_status"

    try:
        ts = datetime.strptime(clean["ts"], _TS_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        return None, "bad_timestamp"
    if ts > now + timedelta(days=1):  # allow small clock skew, reject the future
        return None, "bad_timestamp"

    item = {
        "pk": f"CUSTOMER#{clean['customer_id']}",
        "sk": f"TXN#{clean['ts']}#{clean['txn_id']}",
        "txn_id": clean["txn_id"],
        "customer_id": clean["customer_id"],
        "loan_id": clean["loan_id"],
        "amount_minor": amount_minor,
        "currency": clean["currency"],
        "channel": clean["channel"],
        "status": clean["status"],
        "ts": clean["ts"],
        "job_id": job_id,
        "expires_at": int(now.timestamp()) + ttl_days * 86400,  # DynamoDB TTL (epoch seconds)
    }
    return item, None


def dedupe_key(item):
    """Identity of a transaction. The same key arriving twice is a duplicate."""
    return (item["pk"], item["sk"])
