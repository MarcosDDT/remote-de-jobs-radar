# Convenience wrappers around docker compose. Run `make help` for the list.
SHELL := /bin/bash
COMPOSE := docker compose

# Load .env (if present) so targets can use the same variables as Compose.
ifneq (,$(wildcard .env))
include .env
export
endif

.DEFAULT_GOAL := help
VENV := .venv
PY := $(VENV)/bin/python

.PHONY: help init build up db-init airflow-shell dbt-debug dbt-build dbt-freshness down ps logs psql clean venv lint test extract-load notify telegram-chat-id telegram-test

help: ## Show available targets
	@grep -hE '^[a-zA-Z_-]+:.*?## ' Makefile | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

init: ## Create .env from .env.example (never overwrites) and the logs folder
	@mkdir -p logs
	@if [ -f .env ]; then echo ".env already exists, leaving it untouched"; \
	else sed "s/^AIRFLOW_UID=.*/AIRFLOW_UID=$$(id -u)/" .env.example > .env \
	&& echo "Created .env - set POSTGRES_PASSWORD before 'make up'"; fi

build: ## Build the custom Airflow image (Airflow + dbt venv)
	$(COMPOSE) build

up: ## Start the stack in the background and wait until it is healthy
	$(COMPOSE) up -d --build --wait

db-init: ## Re-run the (idempotent) database init script on an existing volume
	$(COMPOSE) exec postgres sh /docker-entrypoint-initdb.d/01-create-databases.sh

airflow-shell: ## Open a bash shell inside the Airflow container
	$(COMPOSE) exec airflow bash

# dbt runs inside the Airflow container: same image, venv and env vars as the DAG.
DBT := $(COMPOSE) exec -w /opt/airflow/dbt airflow /opt/dbt-venv/bin/dbt

dbt-debug: ## Check dbt can reach Postgres
	$(DBT) debug

dbt-build: ## Seed, run and test every dbt model
	$(DBT) build

dbt-freshness: ## Check how recent the raw data is
	$(DBT) source freshness

down: ## Stop and remove containers (data volume is kept)
	$(COMPOSE) down

ps: ## Show service status
	$(COMPOSE) ps

logs: ## Follow logs of all services
	$(COMPOSE) logs -f --tail=100

psql: ## Open a psql shell on the jobs database inside the container
	$(COMPOSE) exec postgres psql -U $(POSTGRES_USER) -d $(JOBS_DB)

venv: ## Create .venv with the package (editable) and dev tools
	python3.12 -m venv $(VENV)
	$(PY) -m pip install --quiet --upgrade pip
	$(PY) -m pip install --quiet -e ".[dev]"

lint: ## Run ruff (lint + format check)
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

test: ## Run pytest (DB tests use a throwaway jobs_test database; need `make up`)
	$(PY) -m pytest -v

extract-load: ## Fetch both sources from the real APIs into the jobs database
	$(PY) -m jobs_tracker extract-load --source remoteok --source arbeitnow

notify: ## Send new matches to Telegram (dry-run if no token in .env)
	$(PY) -m jobs_tracker notify

telegram-chat-id: ## Print the chat id of whoever messaged your bot
	$(PY) -m jobs_tracker telegram-chat-id

telegram-test: ## Send a test message to TELEGRAM_CHAT_ID
	$(PY) -m jobs_tracker telegram-test

clean: ## Stop the stack AND delete this project's volumes (all data!)
	@read -p "This deletes the remote-de-jobs-radar data volume. Continue? [y/N] " ans; \
	[ "$$ans" = "y" ] && $(COMPOSE) down -v --remove-orphans || echo "Aborted"
