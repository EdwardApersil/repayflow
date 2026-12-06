# Architecture

RepayFlow is structured around three planned AWS Lambda functions.

- The API handles client requests.
- The splitter divides uploaded transaction files into chunks.
- The worker processes those chunks.

Shared validation, logging, and configuration helpers belong in `src/common`. Terraform configuration lives in `infra`, grouped by resource concern. The frontend is reserved for M5 and deployment automation for M6.
