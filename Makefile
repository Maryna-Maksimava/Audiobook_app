export HOST_UID := $(shell id -u)
export HOST_GID := $(shell id -g)
DC = docker compose --env-file deploy/.env -f deploy/compose.yml

deploy/.env:
	cp deploy/.env.example $@

up: deploy/.env
	@mkdir -p data/blobs
	$(DC) up --build -d --wait
down:
	$(DC) down
wipe:
	$(DC) down -v
	rm -rf data/blobs
ps:
	$(DC) ps
logs:
	$(DC) logs -f --tail=100
# Tests. Unit: no stack needed. Integration: a separate compose project `abtest` on port 8091 with its
# own volumes and blob directory, removed afterwards (KEEP=1 leaves it running for a look).
TEST_PORT ?= 8091
DCT = GATEWAY_PORT=$(TEST_PORT) BLOB_HOST_DIR=../data/test-blobs docker compose -p abtest --env-file deploy/.env -f deploy/compose.yml

test:
	uv run pytest tests/unit
test-int: deploy/.env
	@mkdir -p data/test-blobs
	$(DCT) up --build -d --wait
	AB_GATEWAY=http://localhost:$(TEST_PORT) AB_BLOBS=data/test-blobs uv run pytest tests/integration; s=$$?; \
	if [ $$s -ne 0 ]; then $(DCT) logs --tail=80 library pipeline extract annotate; fi; \
	if [ -z "$(KEEP)" ]; then $(DCT) down -v; rm -rf data/test-blobs; fi; exit $$s
test-all: test test-int
openapi:                       ## write docs/api/<service>.json from the code (OpenAPI 3.0)
	uv run python tools/export_openapi.py

cov:
	uv run pytest tests/unit --cov=ab_common --cov=ab_pipeline --cov=ab_library --cov=ab_textprep --cov-report=term-missing

health:
	@for s in auth library pipeline; do curl -sS -i localhost:$${GATEWAY_PORT:-8090}/api/$$s/health | grep -iE 'x-request-id|^\{'; echo; done

.PHONY: openapi up down wipe ps logs health test test-int test-all cov
