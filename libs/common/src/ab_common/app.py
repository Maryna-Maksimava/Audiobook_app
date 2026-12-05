"""FastAPI app factory shared by the services: db pool, trace id, /health."""
import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from . import config, log

TRACE_HEADER = "X-Request-Id"


def create_app(service: str) -> FastAPI:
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
        lg.info("started")
        yield
        await pool.close()

    app = FastAPI(title=service, lifespan=lifespan)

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

    @app.get("/health")
    async def health(response: Response):
        try:
            async with app.state.db.connection(timeout=2) as c:
                row = await (await c.execute("select current_user as role")).fetchone()
            return {"service": service, "status": "ok", "db_role": row["role"]}
        except Exception as e:  # health must answer, not raise
            lg.warning("health: db failed: %s", e)
            response.status_code = 503
            return {"service": service, "status": "degraded", "db": str(e)}

    return app
