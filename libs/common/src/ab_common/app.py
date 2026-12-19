"""FastAPI app factory shared by the services: db pool, trace id, /health, event loops."""
import asyncio
import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from pydantic import BaseModel, Field
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from . import config, events, log, openapi
from .storage import Storage

TRACE_HEADER = "X-Request-Id"


API_VERSION = "0.1.0-beta"     # D23: no versioning while beta; the number only marks the document


class Health(BaseModel):
    service: str
    status: str = Field(description="ok, or degraded when the database does not answer (then 503)")
    db_role: str | None = Field(None, description="database role of the service (D13: one per schema)")
    db: str | None = Field(None, description="the database error, when degraded")


def create_app(service: str, *, routers=(), outbox: bool = False, consume: dict | None = None,
               tasks=(), description: str = "", tags: list[dict] | None = None) -> FastAPI:
    """description, tags: text of the OpenAPI document (`/api/<service>/docs` behind the gateway).
    outbox:  run the relay loop that publishes this schema's outbox rows.
    consume: {topic: async handler(conn, payload)}; queue `<service>.events`, dedupe by inbox.
    tasks:   async functions (app) -> None, run for the life of the process (sweepers).
    """
    cfg = config.load(service)
    log.setup(service, cfg.log_level)
    lg = logging.getLogger(service)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool = AsyncConnectionPool(cfg.db_dsn, min_size=1, max_size=5, open=False,
                                   kwargs={"row_factory": dict_row})
        await pool.open(wait=True, timeout=30)
        app.state.db = pool
        app.state.cfg = cfg
        app.state.storage = Storage(cfg.blob_dir) if cfg.blob_dir else None
        bg = []
        if outbox:
            bg.append(asyncio.create_task(events.relay(pool, cfg.amqp_url)))
        if consume:
            bg.append(asyncio.create_task(events.consume(pool, cfg.amqp_url, f"{service}.events", consume)))
        bg += [asyncio.create_task(t(app)) for t in tasks]
        lg.info("started")
        yield
        for t in bg:
            t.cancel()
        await pool.close()

    # The gateway serves this service under /api/<service>/ and cuts that prefix off. uvicorn gets
    # `--root-path /api/<service>` (deploy/compose.yml), so /docs asks for /api/<service>/openapi.json;
    # `servers` puts the same prefix into the document, also when it is exported without a server.
    app = FastAPI(title=f"audiobookapp {service}", version=API_VERSION, description=description,
                  openapi_tags=tags, servers=[{"url": f"/api/{service}", "description": "through the gateway"}],
                  lifespan=lifespan)
    openapi.install(app)

    @app.middleware("http")
    async def trace(request: Request, call_next):
        tid = request.headers.get(TRACE_HEADER) or uuid.uuid4().hex
        tok = log.trace_id.set(tid)
        try:
            resp: Response = await call_next(request)
        finally:
            log.trace_id.reset(tok)
        resp.headers[TRACE_HEADER] = tid
        return resp

    @app.get("/health", response_model=Health, response_model_exclude_none=True, tags=["health"],
             responses={503: {"model": Health, "description": "the database does not answer"}})
    async def health(response: Response):
        """Liveness and database check; used by Docker health checks and `make health`."""
        try:
            async with app.state.db.connection(timeout=2) as c:
                row = await (await c.execute("select current_user as role")).fetchone()
            return {"service": service, "status": "ok", "db_role": row["role"]}
        except Exception as e:  # health must answer, not raise
            lg.warning("health: db failed: %s", e)
            response.status_code = 503
            return {"service": service, "status": "degraded", "db": str(e)}

    for r in routers:
        app.include_router(r)
    return app
