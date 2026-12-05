# Convenience wrappers around docker compose. Run `make help` for the list.
SHELL := /bin/bash
COMPOSE := docker compose

# Load .env (if present) so targets can use the same variables as Compose.
ifneq (,$(wildcard .env))
include .env
export
endif

.DEFAULT_GOAL := help
.PHONY: help init up down ps logs psql clean

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-8s\033[0m %s\n", $$1, $$2}'

init: ## Create .env from .env.example (never overwrites an existing one)
	@if [ -f .env ]; then echo ".env already exists, leaving it untouched"; \
	else cp .env.example .env && echo "Created .env - edit it before 'make up'"; fi

up: ## Start the stack in the background and wait until it is healthy
	$(COMPOSE) up -d --wait

down: ## Stop and remove containers (data volume is kept)
	$(COMPOSE) down

ps: ## Show service status
	$(COMPOSE) ps

logs: ## Follow logs of all services
	$(COMPOSE) logs -f --tail=100

psql: ## Open a psql shell on the jobs database inside the container
	$(COMPOSE) exec postgres psql -U $(POSTGRES_USER) -d $(JOBS_DB)

clean: ## Stop the stack AND delete this project's volumes (all data!)
	@read -p "This deletes the remote-de-jobs-radar data volume. Continue? [y/N] " ans; \
	[ "$$ans" = "y" ] && $(COMPOSE) down -v --remove-orphans || echo "Aborted"
