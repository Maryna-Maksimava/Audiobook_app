"""Job queue + worker protocol + what follows each finished job (stage orchestration)."""
import asyncio
import logging
import uuid

from fastapi import APIRouter, HTTPException, Request, Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ab_common import events, log

MAX_ATTEMPTS = 3
CHUNK_SENTENCES = 30          # BA: 20-50
SWEEP_S = 2

router = APIRouter()
lg = logging.getLogger("pipeline.jobs")


# ---- event handlers -------------------------------------------------------------------------

async def on_book_uploaded(c, p: dict) -> None:
    await c.execute(
        "insert into job (kind, book_id, owner_id, payload, trace_id) values ('extract', %s, %s, %s, %s)",
        (p["book_id"], p["owner_id"],
         Jsonb({"file_key": p["file_key"], "file_type": p["file_type"],
                "text_key": f"books/{p['book_id']}/text.json", "profile": p.get("profile")}),
         log.trace_id.get()))


# ---- what follows a finished job ------------------------------------------------------------

def cut_chunks(chapters: list[dict]) -> list[dict]:
    """Chunks of CHUNK_SENTENCES, never across a chapter. chapters = [{"sentences": n}, ...]."""
    out, seq = [], 0
    for ch, c in enumerate(chapters):
        for first in range(0, c["sentences"], CHUNK_SENTENCES):
            out.append({"seq": seq, "chapter": ch, "first_sentence": first,
                        "sentence_count": min(CHUNK_SENTENCES, c["sentences"] - first)})
            seq += 1
    return out


async def after_extract(c, job: dict, result: dict) -> None:
    chunks = cut_chunks(result["chapters"])
    profile = job["payload"].get("profile") or {}
    for ch in chunks:
        row = await (await c.execute(
            "insert into chunk (book_id, seq, chapter, first_sentence, sentence_count) "
            "values (%s, %s, %s, %s, %s) returning id",
            (job["book_id"], ch["seq"], ch["chapter"], ch["first_sentence"], ch["sentence_count"]))).fetchone()
        # no 'analyse' stage yet: synth is queued directly; chunk order = priority
        await c.execute(
            "insert into job (kind, book_id, owner_id, chunk_id, priority, model_code, payload, trace_id) "
            "values ('synth', %s, %s, %s, %s, %s, %s, %s)",
            (job["book_id"], job["owner_id"], row["id"], ch["seq"], profile.get("model"),
             Jsonb({"text_key": result["text_key"], "profile": profile, **ch}), job["trace_id"]))
    await events.emit(c, "book.extracted", {
        "book_id": str(job["book_id"]), "text_key": result["text_key"], "chunks": chunks})


async def after_synth(c, job: dict, result: dict) -> None:
    p = job["payload"]
    await events.emit(c, "chunk.ready", {
        "book_id": str(job["book_id"]), "seq": p["seq"], "chapter": p["chapter"],
        "profile": p.get("profile"), "segments": result["segments"]})


AFTER = {"extract": after_extract, "synth": after_synth}


async def emit_failed(c, job: dict) -> None:
    if job["kind"] == "extract":
        await events.emit(c, "book.extract_failed", {"book_id": str(job["book_id"]), "error": job["error"]})
    else:
        p = job["payload"]
        await events.emit(c, "chunk.failed", {
            "book_id": str(job["book_id"]), "seq": p.get("seq"), "chapter": p.get("chapter"),
            "first_sentence": p.get("first_sentence"), "sentence_count": p.get("sentence_count"),
            "profile": p.get("profile"), "error": job["error"]})


async def sweeper(app) -> None:
    """Expired leases: back to the queue, or failed after MAX_ATTEMPTS (NFR-6)."""
    while True:
        try:
            async with app.state.db.connection() as c:
                failed = await (await c.execute("select * from requeue_expired(%s)", (MAX_ATTEMPTS,))).fetchall()
                for j in failed:
                    tok = log.trace_id.set(j["trace_id"] or "-")
                    lg.warning("job %s (%s) failed: lease expired %d times", j["id"], j["kind"], j["attempts"])
                    await emit_failed(c, j)
                    log.trace_id.reset(tok)
        except asyncio.CancelledError:
            raise
        except Exception:
            lg.exception("sweeper")
        await asyncio.sleep(SWEEP_S)


# ---- worker protocol ------------------------------------------------------------------------

class Claim(BaseModel):
    worker: str
    kinds: list[str]
    models: list[str] = []
    lease_s: int = Field(60, ge=1, le=3600)


class Beat(BaseModel):
    worker: str
    lease_s: int = Field(60, ge=1, le=3600)


class Done(BaseModel):
    worker: str
    result: dict


class Failed(BaseModel):
    worker: str
    error: str


def _job_view(j: dict) -> dict:
    return {k: j[k] for k in ("id", "kind", "book_id", "attempts", "lease_until", "payload")}


@router.post("/jobs/claim")
async def claim(request: Request, body: Claim):
    async with request.app.state.db.connection() as c:
        j = await (await c.execute("select * from claim_job(%s, %s, %s, %s)",
                                   (body.worker, body.kinds, body.models, body.lease_s))).fetchone()
    if not j:
        return Response(status_code=204)
    log.trace_id.set(j["trace_id"] or "-")
    lg.info("job %s (%s) leased to %s, attempt %d", j["id"], j["kind"], body.worker, j["attempts"])
    return _job_view(j)


@router.post("/jobs/{job_id}/heartbeat")
async def heartbeat(request: Request, job_id: uuid.UUID, body: Beat):
    async with request.app.state.db.connection() as c:
        j = await (await c.execute(
            "update job set lease_until = now() + make_interval(secs => %s), updated_at = now() "
            "where id = %s and status = 'leased' and worker = %s returning lease_until",
            (body.lease_s, job_id, body.worker))).fetchone()
    if not j:
        raise HTTPException(409, "lease lost: stop working on this job")
    return j


@router.post("/jobs/{job_id}/complete")
async def complete(request: Request, job_id: uuid.UUID, body: Done):
    async with request.app.state.db.connection() as c:  # one transaction: job, attempt, next jobs, event
        j = await (await c.execute(
            "update job set status = 'done', result = %s, lease_until = null, updated_at = now() "
            "where id = %s and status = 'leased' and worker = %s returning *",
            (Jsonb(body.result), job_id, body.worker))).fetchone()
        if not j:
            raise HTTPException(409, "lease lost: result dropped")
        log.trace_id.set(j["trace_id"] or "-")
        await c.execute("update job_attempt set finished_at = now(), outcome = 'done' "
                        "where job_id = %s and finished_at is null", (job_id,))
        try:
            await AFTER[j["kind"]](c, j, body.result)
        except (KeyError, TypeError) as e:
            raise HTTPException(422, f"bad result for {j['kind']}: {e!r}")  # rolls the transaction back
    lg.info("job %s (%s) done by %s", j["id"], j["kind"], body.worker)
    return {"status": "done"}


@router.post("/jobs/{job_id}/fail")
async def fail(request: Request, job_id: uuid.UUID, body: Failed):
    async with request.app.state.db.connection() as c:
        j = await (await c.execute(
            "update job set status = case when attempts >= %s then 'failed' else 'queued' end, "
            "error = %s, worker = null, lease_until = null, updated_at = now() "
            "where id = %s and status = 'leased' and worker = %s returning *",
            (MAX_ATTEMPTS, body.error, job_id, body.worker))).fetchone()
        if not j:
            raise HTTPException(409, "lease lost")
        log.trace_id.set(j["trace_id"] or "-")
        await c.execute("update job_attempt set finished_at = now(), outcome = 'failed', error = %s "
                        "where job_id = %s and finished_at is null", (body.error, job_id))
        if j["status"] == "failed":
            await emit_failed(c, j)
    lg.warning("job %s (%s) attempt %d failed: %s", j["id"], j["kind"], j["attempts"], body.error)
    return {"status": j["status"]}


@router.get("/jobs")
async def list_jobs(request: Request, book_id: uuid.UUID):
    """Debug view, beta."""
    async with request.app.state.db.connection() as c:
        return await (await c.execute(
            "select id, kind, status, priority, attempts, worker, lease_until, error from job "
            "where book_id = %s order by kind, priority", (book_id,))).fetchall()
