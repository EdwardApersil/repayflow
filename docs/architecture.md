# Architecture

A serverless platform that ingests large files of loan-repayment transactions, validates and
de-duplicates them, serves fast queries, and shows the results in a dashboard.
All data is synthetic. The design is shaped to stay inside AWS always-free limits
(see `decisions/0001-free-tier-constraints.md`).

Status: design agreed, nothing deployed yet. Each component is tagged with its milestone.

## Overview

```
 Browser (static frontend, M5)
     │  HTTPS                                   │ presigned PUT (CSV, uncompressed)
     ▼                                          ▼
 API (M1)  ──▶  API Lambda  ──▶  DynamoDB   S3  raw/  ──S3 event──▶  Splitter Lambda (M3)
 (API Gateway    (M1)           (hot window)                              │ one SQS message per
  or Function URL)                  ▲                                     │ byte range of the file
                                    │ conditional PutItem                 ▼
                                    └────────────  Worker Lambda (M2) ◀── SQS ──▶ DLQ
                                                     │        │
                                        S3 processed/ (M4)    S3 quarantine/
                                        Parquet, by date      rejected rows + reason
```

## Data flow

1. The client asks the API for an upload. The API creates a job record (`PENDING`) and returns
   a presigned S3 URL and a job ID.
2. The client uploads an **uncompressed CSV** to `raw/`. The S3 trigger fires on the `raw/`
   prefix only, and nothing is ever written back under that prefix (no trigger loops).
3. The splitter streams the file once, finds row boundaries, and sends one SQS message per
   chunk: `{job_id, key, byte_start, byte_end, chunk_no}`. Messages carry byte ranges, not rows,
   because SQS messages are limited to 256 KB. Compressed files cannot be range-read.
4. A worker reads its byte range from S3 and validates each row with `common.validation`.
   Valid rows are written to DynamoDB with a conditional `PutItem`; a failed condition means a
   duplicate. Rejected rows go to `quarantine/` with a reason code.
5. Workers update job counters atomically. When every chunk is accounted for, the job becomes
   `DONE` (or `PARTIAL` if the DLQ holds chunks) and the reconciliation check runs.
6. The API serves reads from DynamoDB and from pre-computed aggregates. The frontend renders them.

## DynamoDB single-table model

| Entity | `pk` | `sk` | Notes |
|---|---|---|---|
| Transaction | `CUSTOMER#<customer_id>` | `TXN#<iso_ts>#<txn_id>` | `expires_at` TTL keeps a 30-day hot window |
| Upload job | `JOB#<job_id>` | `META` | status and counters |
| Daily stats | `STATS#DAILY` | `<yyyy-mm-dd>` | updated once per chunk, not per row |

Amounts are stored as integer pesewas (`amount_minor`). There is no GSI at the start.

## API surface (M1, M3, M4)

| Route | Purpose |
|---|---|
| `POST /uploads` | Create a job, return a presigned URL |
| `GET /uploads/{jobId}` | Job status, counts, error summary |
| `GET /transactions?customerId=&from=&to=&limit=&cursor=` | Paginated query (no `Scan`) |
| `GET /transactions/{id}` | Single transaction |
| `GET /stats/daily?from=&to=` | Pre-aggregated daily volume |
| `GET /stats/summary` | Dashboard headline numbers |

## Invariant (the acceptance test for the whole pipeline)

For every processed file:

```
rows_total == valid_unique + duplicates + rejected
```

`scripts/generate_transactions.py` writes a manifest with the expected counts per file, and
the pipeline must reproduce them exactly.

## Deliberately out of scope

Athena and Glue crawlers, WAF, customer-managed KMS keys, VPCs and NAT gateways, a custom
domain, and multiple environments. Reasons are in decision 0001.