export HOST_UID := $(shell id -u)
export HOST_GID := $(shell id -g)
DC = docker compose --env-file deploy/.env -f deploy/compose.yml

deploy/.env:
	cp deploy/.env.example $@

up: deploy/.env
	@mkdir -p data/blobs
	$(DC) up --build -d --wait
# test speech worker on the dev stack: voices new books as tones, so the web player can be tried without the
# GPU (S4b-4). Stop it with `make tts-test-stop`, or every new book gets tones.
tts-test: deploy/.env
	$(DC) --profile tts-test up -d --wait tts-test
tts-test-stop:
	$(DC) --profile tts-test stop tts-test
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
# Two phases: first without a tts worker (the tests that play the worker themselves, and queue checks),
# then with the test worker `tts-test` (tone adapter) for the tests marked `tts` (audio end to end).
TEST_PORT ?= 8091
DCT = GATEWAY_PORT=$(TEST_PORT) BLOB_HOST_DIR=../data/test-blobs docker compose -p abtest --env-file deploy/.env -f deploy/compose.yml

test:
	uv run pytest tests/unit
# web app: type check + vitest (needs `npm ci` in web/ once)
test-web:
	cd web && npm run typecheck && npm test
test-int: deploy/.env
	@mkdir -p data/test-blobs
	$(DCT) up --build -d --wait
	export AB_GATEWAY=http://localhost:$(TEST_PORT) AB_BLOBS=data/test-blobs; \
	uv run pytest tests/integration -m "not tts"; s=$$?; \
	if [ $$s -eq 0 ]; then $(DCT) --profile tts-test up -d --wait tts-test && \
	  uv run pytest tests/integration -m tts; s=$$?; fi; \
	if [ $$s -eq 0 ]; then $(MAKE) --no-print-directory e2e; s=$$?; fi; \
	if [ $$s -ne 0 ]; then $(DCT) --profile tts-test logs --tail=80 library pipeline extract annotate tts-test; fi; \
	if [ -z "$(KEEP)" ]; then $(DCT) --profile tts-test down -v; rm -rf data/test-blobs; fi; exit $$s
# browser test of the web app (web/e2e, Playwright) against the running test stack with tts-test; part of
# test-int. Skipped with a note when Playwright is not installed (cd web && npm ci && npx playwright install chromium).
e2e:
	@if [ ! -x web/node_modules/.bin/playwright ]; then echo "e2e skipped: Playwright not installed in web/"; exit 0; fi; \
	mkdir -p data/e2e && uv run python tools/make_test_epub.py data/e2e/test.epub >/dev/null && \
	uv run python tools/make_test_pdf.py --scan data/e2e/scan.pdf >/dev/null && \
	cd web && AB_GATEWAY=http://localhost:$(TEST_PORT) npx playwright test
test-all: test test-int
openapi:                       ## write docs/api/<service>.json from the code (OpenAPI 3.0)
	uv run python tools/export_openapi.py

cov:
	uv run pytest tests/unit --cov=ab_common --cov=ab_pipeline --cov=ab_library --cov=ab_textprep --cov=ab_tts --cov-report=term-missing

health:
	@for s in auth library pipeline; do curl -sS -i localhost:$${GATEWAY_PORT:-8090}/api/$$s/health | grep -iE 'x-request-id|^\{'; echo; done

.PHONY: tts-test tts-test-stop test-web e2e openapi up down wipe ps logs health test test-int test-all cov
