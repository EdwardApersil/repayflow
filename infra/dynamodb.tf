# RepayFlow dynamodb configuration belongs here.
# Single-table design: transactions, upload jobs and daily stats share this table.
# See docs/architecture.md and docs/decisions/0001-free-tier-constraints.md.
#
# Capacity is deliberately tiny for the step 0.6 smoke test. Raise both to 20 in
# milestone M1, after the old tutorial table is gone (the account-wide free limit is 25).
locals {
  table_rcu = 5
  table_wcu = 5
}

resource "aws_dynamodb_table" "main" {
  name           = "${var.project}-main"
  billing_mode   = "PROVISIONED"
  read_capacity  = local.table_rcu
  write_capacity = local.table_wcu
  hash_key       = "pk"
  range_key      = "sk"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  # TTL deletes are free and keep the hot window small.
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  # Deliberately not enabled: point-in-time recovery (paid), autoscaling, customer-managed KMS.
}