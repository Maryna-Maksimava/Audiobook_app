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
health:
	@for s in auth library pipeline; do curl -sS -i localhost:$${GATEWAY_PORT:-8090}/api/$$s/health | grep -iE 'x-request-id|^\{'; echo; done

.PHONY: up down wipe ps logs health
