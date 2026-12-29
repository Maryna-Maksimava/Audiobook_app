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
# The real speech worker: Qwen3-TTS 1.7B on the GPU of this PC, a host process next to the dev stack (D22).
# `make tts-env` once (CUDA PyTorch + Qwen3-TTS, about 5 GB in .venv-tts; the weights, 4.3 GB, come from the
# Hugging Face cache or are downloaded once), then `make voice-samples` once, then `make tts` while listening.
# The worker reaches `pipeline` through the gateway and writes audio to data/blobs like the containers.
GATEWAY_PORT ?= $(shell sed -n 's/^GATEWAY_PORT=//p' deploy/.env 2>/dev/null || echo 8090)
TTS_PY = $(firstword $(wildcard .venv-tts/Scripts/python.exe .venv-tts/bin/python) .venv-tts/bin/python)
TTS_RUN = PIPELINE_URL=http://localhost:$(GATEWAY_PORT)/api/pipeline BLOB_DIR=data/blobs TTS_ADAPTER=qwen3 \
	HF_HUB_OFFLINE=$(if $(TTS_ALLOW_DOWNLOAD),0,1) TTS_ALLOW_DOWNLOAD=$(TTS_ALLOW_DOWNLOAD) $(TTS_PY) -W ignore -m
tts-env:
	uv venv .venv-tts -p 3.12 --allow-existing
	uv pip install -p $(TTS_PY) --index-url https://download.pytorch.org/whl/cu128 torch
	uv pip install -p $(TTS_PY) --extra-index-url https://download.pytorch.org/whl/cu128 \
		qwen-tts faster-qwen3-tts -e libs/common -e workers/tts
	$(TTS_PY) -c "import torch; assert torch.cuda.is_available(), 'no CUDA GPU'; print(torch.cuda.get_device_name(0))"
tts:
	@mkdir -p data/blobs
	$(TTS_RUN) ab_tts.worker
voice-samples:
	@mkdir -p data/blobs
	$(TTS_RUN) ab_tts.samples
down:
	$(DC) down
wipe:
	$(DC) down -v
	rm -rf data/blobs
ps:
	$(DC) ps
logs:
	$(DC) logs -f --tail=100
# Emotion classifier study (ml/emotion, docs/emotion.md): its own environment .venv-ml (CUDA PyTorch, about
# 5 GB). `make emotion-train` downloads CEDR and the base models once (Hugging Face cache), trains and compares
# the five methods, exports the BERT models to ONNX for the annotate worker (data/models/emotion) and writes
# ml/emotion/results/REPORT.md. The zero-shot LLM needs about 8 GB of GPU memory: stop `make tts` first.
# `make emotion-sheet` makes the sheet for the hand-labelled book test set from the stories in
# ml/emotion/data/books (BOOKS= names other files or folders).
ML_PY = $(firstword $(wildcard .venv-ml/Scripts/python.exe .venv-ml/bin/python) .venv-ml/bin/python)
ML_RUN = cd ml/emotion && PYTHONIOENCODING=utf-8 ../../$(ML_PY) -W ignore
emotion-env:
	uv venv .venv-ml -p 3.12 --allow-existing
	cd ml/emotion && uv pip install -p ../../$(ML_PY) --index-strategy unsafe-best-match -r requirements.txt
emotion-train:
	$(if $(wildcard ml/emotion/data/book_test.xlsx),$(ML_RUN) make_sheet.py --import)
	$(ML_RUN) run_rules.py
	$(ML_RUN) run_tfidf.py
	$(ML_RUN) run_bert.py tiny
	$(ML_RUN) run_bert.py base
	$(ML_RUN) export_onnx.py tiny
	$(ML_RUN) export_onnx.py base
	$(ML_RUN) run_llm.py
	$(ML_RUN) report.py
BOOKS ?= ml/emotion/data/books
emotion-sheet:
	$(ML_RUN) make_sheet.py $(foreach b,$(BOOKS),$(abspath $(b)))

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

.PHONY: tts-test tts-test-stop tts-env tts voice-samples emotion-env emotion-train emotion-sheet test-web e2e openapi up down wipe ps logs health test test-int test-all cov
