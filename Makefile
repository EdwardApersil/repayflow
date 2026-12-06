.PHONY: setup test lint fmt gen-data tf-init tf-plan tf-apply tf-destroy

setup:
	python3 -m venv .venv
	.venv/bin/pip install -U pip
	.venv/bin/pip install -r requirement.txt

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check .
	.venv/bin/ruff format --check .
	terraform -chdir=infra fmt -check

fmt:
	.venv/bin/ruff check --fix .
	.venv/bin/ruff format .
	terraform -chdir=infra fmt

gen-data:
	.venv/bin/python scripts/generate_transactions.py --rows 100000 --out data/transactions.csv.gz

tf-init:
	terraform -chdir=infra init

tf-plan:
	terraform -chdir=infra plan

tf-apply:
	terraform -chdir=infra apply

tf-destroy:
	terraform -chdir=infra destroy
