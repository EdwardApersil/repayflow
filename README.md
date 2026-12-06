# repayflow
loan repayments flowing through a pipeline

## Development

Use `make setup` to create a virtual environment and install the development
dependencies from `requirement.txt`. Run `make test` once tests are added.

Copy `.env.example` to `.env` for local configuration. Export `AWS_REGION`
in your shell before running Terraform. Initialize Terraform with
`terraform -chdir=infra init`, then use `make plan`, `make apply`, or
`make destroy` as needed once resources are defined.

See [the architecture overview](docs/architecture.md) for the planned pipeline.
Generated transaction files go in `data/`.
