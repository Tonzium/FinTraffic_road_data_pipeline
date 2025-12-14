# Makefile
# -----------------------------------------
# Cross-platform helper commands for Docker-based development.
# Compatible with macOS, Linux, and Windows (via WSL or Git Bash).
# Requires a C compiler (e.g., GCC).

.PHONY: help up down build shell dbt-list dbt-run dbt-test dbt-docs dbt-docs-serve ingest-fintraffic ingest-weather query-warehouse ingest dbt-deps dbt-build pipeline

# Default target
help:
	@echo "Nilviäiset Project - Docker Commands"
	@echo "------------------------------------"
	@echo ""
	@echo "Setup & Management:"
	@echo "  make up              - Start containers (Jupyter + CLI)"
	@echo "  make build           - Build Docker image"
	@echo "  make down            - Stop containers"
	@echo "  make shell           - Open bash shell in container"
	@echo ""
	@echo "dbt Commands:"
	@echo "  make dbt-list        - List all dbt models and sources"
	@echo "  make dbt-run         - Run all dbt models"
	@echo "  make dbt-test        - Run dbt tests"
	@echo "  make dbt-docs        - Generate dbt documentation"
	@echo "  make dbt-docs-serve  - Serve dbt docs at http://localhost:8080"
	@echo "  make dbt-debug       - Debug dbt connection"
	@echo ""
	@echo "Data Ingestion:"
	@echo "  make ingest-fintraffic  - Fetch Fintraffic data"
	@echo "  make ingest-weather     - Fetch weather data (requires START and END dates)"
	@echo "  make ingest             - Run main ingestion pipeline (configure params in Makefile)"
	@echo ""
	@echo "Complete Pipeline:"
	@echo "  make dbt-deps        - Install dbt dependencies"
	@echo "  make dbt-build       - Build all dbt models (run + test)"
	@echo "  make pipeline        - Run complete pipeline: ingest -> dbt-deps -> dbt-build -> docker up -> docs"
	@echo ""
	@echo "Database Queries:"
	@echo "  make query-warehouse - Query data warehouse"
	@echo ""
	@echo "Access Points:"
	@echo "  Jupyter Lab: http://localhost:8888"
	@echo "  dbt docs:    http://localhost:8080"

# Container management
up:
	docker compose up -d
	@echo "✓ Containers started!"
	@echo "  Jupyter Lab: http://localhost:8888"

build:
	docker compose up --build -d
	@echo "✓ Image built and containers started!"

down:
	docker compose down

shell:
	docker compose exec app bash

# dbt commands
dbt-debug:
	docker compose exec app uv run dbt debug --project-dir dbt_warehouse --profiles-dir dbt_warehouse

dbt-list:
	docker compose exec app uv run dbt list --project-dir dbt_warehouse --profiles-dir dbt_warehouse

dbt-run:
	docker compose exec app uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse

dbt-run-model:
	@if [ -z "$(MODEL)" ]; then \
		echo "Error: MODEL not specified. Usage: make dbt-run-model MODEL=lam_raw"; \
		exit 1; \
	fi
	docker compose exec app uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select $(MODEL)

dbt-test:
	docker compose exec app uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse

dbt-docs:
	docker compose exec app uv run dbt docs generate --project-dir dbt_warehouse --profiles-dir dbt_warehouse
	@echo "✓ Documentation generated!"
	@echo "  Run 'make dbt-docs-serve' to view"

dbt-docs-serve:
	@echo "Starting dbt docs server at http://localhost:8080"
	@echo "Press Ctrl+C to stop"
	docker compose exec app uv run dbt docs serve --project-dir dbt_warehouse --profiles-dir dbt_warehouse --port 8080

# Data ingestion
ingest-fintraffic:
	docker compose exec app uv run src/ingestor/fintraffic.py

ingest-weather:
	@if [ -z "$(START)" ] || [ -z "$(END)" ]; then \
		echo "Error: START and END dates required."; \
		echo "Usage: make ingest-weather START=2024-01-01 END=2024-01-07"; \
		exit 1; \
	fi
	docker compose exec app uv run src/ingestor/open_meteo.py --start $(START) --end $(END)

# Database queries
query-warehouse:
	docker compose exec app uv run python -c "\
import duckdb; \
conn = duckdb.connect('data/warehouse/warehouse.duckdb'); \
print('Tables:', conn.execute('SHOW ALL TABLES').fetchdf()); \
print('\nBronze LAM row count:', conn.execute('SELECT COUNT(*) FROM bronze_bronze.lam_raw').fetchone()[0]); \
print('\nSample data:'); \
print(conn.execute('SELECT * FROM bronze_bronze.lam_raw LIMIT 5').fetchdf()); \
conn.close()"

# Test commands
test-queries:
	docker compose exec app uv run python dbt_warehouse/tests/test_queries.py

# Main ingestion pipeline (customizable parameters)
SEGMENT ?= vt4
START_DATE ?= 2025-12-01
END_DATE ?= 2025-12-02
TYPES ?= lam weather forecast holidays
FORECAST_DAYS ?= 5
HOLIDAY_START ?= 2020
HOLIDAY_END ?= 2025

ingest:
	uv run src/ingestor/main.py \
		--segment $(SEGMENT) \
		--start $(START_DATE) \
		--end $(END_DATE) \
		--types $(TYPES) \
		--forecast-days $(FORECAST_DAYS) \
		--holiday-start-year $(HOLIDAY_START) \
		--holiday-end-year $(HOLIDAY_END)
	@echo "✓ Data ingestion completed!"

# dbt dependencies and build
dbt-deps:
	cd dbt_warehouse && uv run dbt deps
	@echo "✓ dbt dependencies installed!"

dbt-build:
	uv run dbt build --project-dir dbt_warehouse --profiles-dir dbt_warehouse
	@echo "✓ dbt models built and tested!"

# Complete pipeline workflow
pipeline: ingest dbt-deps dbt-build
	@echo ""
	@echo "Building and starting Docker containers..."
	docker compose up --build -d
	@echo ""
	@echo "Generating dbt documentation..."
	@sleep 5
	docker compose exec app uv run dbt docs generate --project-dir dbt_warehouse --profiles-dir dbt_warehouse
	@echo ""
	@echo "=========================================="
	@echo "✓ Pipeline completed successfully!"
	@echo "=========================================="
	@echo ""
	@echo "Next steps:"
	@echo "  1. View dbt docs: make dbt-docs-serve"
	@echo "  2. Access Jupyter: http://localhost:8888"
	@echo "  3. Query warehouse: make query-warehouse"
	@echo ""
