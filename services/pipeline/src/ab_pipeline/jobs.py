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
                "raw_key": f"books/{p['book_id']}/raw.json", "profile": p.get("profile")}),
         log.trace_id.get()))


async def on_book_deleted(c, p: dict) -> None:
    """The user deleted the book: its unfinished jobs stop. A worker that holds one gets 409 on its next
    heartbeat or on complete and drops the result. Finished jobs stay as history."""
    await c.execute(
        "update job_attempt a set finished_at = now(), outcome = 'cancelled' from job j "
        "where a.job_id = j.id and j.book_id = %s and j.status = 'leased' and a.finished_at is null",
        (p["book_id"],))
    cur = await c.execute(
        "update job set status = 'cancelled', worker = null, lease_until = null, updated_at = now() "
        "where book_id = %s and status in ('queued', 'leased')", (p["book_id"],))
    lg.info("book %s deleted: %d jobs cancelled", p["book_id"], cur.rowcount)


# ---- what follows a finished job ------------------------------------------------------------
# Stages: extract (file -> raw text, per book)
#         -> analyse (raw text -> book context: what holds for the whole book, per book)
#         -> annotate (raw text + context -> sentences + labels, per chapter, in parallel)
#         -> synth (sentences -> audio, per chunk).

def cut_chunks(chapter: int, sentences: int) -> list[dict]:
    """Chunks of CHUNK_SENTENCES inside one chapter; idx = number of the chunk inside the chapter."""
    return [{"chapter": chapter, "idx": n, "first_sentence": first,
             "sentence_count": min(CHUNK_SENTENCES, sentences - first)}
            for n, first in enumerate(range(0, sentences, CHUNK_SENTENCES))]


def reading_order(chapter: int, idx: int = 0) -> int:
    """Job priority that follows the book: chapters finish annotation in any order, synthesis still
    takes the earliest text first."""
    return chapter * 1000 + idx


async def after_extract(c, job: dict, result: dict) -> None:
    chapters = result["chapters"]            # [{"title", "paragraphs": n}]
    await events.emit(c, "book.extracted", {
        "book_id": str(job["book_id"]), "title": result.get("title"), "language": result["language"],
        "chapters": [{"title": ch["title"]} for ch in chapters]})
    await c.execute(
        "insert into job (kind, book_id, owner_id, payload, trace_id) values ('analyse', %s, %s, %s, %s)",
        (job["book_id"], job["owner_id"],
         Jsonb({"raw_key": result["raw_key"], "chapter_count": len(chapters),
                "context_key": f"books/{job['book_id']}/context.json",
                "profile": job["payload"].get("profile")}), job["trace_id"]))


async def after_analyse(c, job: dict, result: dict) -> None:
    """The book context exists: every chapter can be annotated, independently of the others."""
    p = job["payload"]
    for chapter in range(p["chapter_count"]):
        await c.execute(
            "insert into job (kind, book_id, owner_id, priority, payload, trace_id) "
            "values ('annotate', %s, %s, %s, %s, %s)",
            (job["book_id"], job["owner_id"], reading_order(chapter),
             Jsonb({"raw_key": p["raw_key"], "context_key": result["context_key"], "chapter": chapter,
                    "text_key": f"books/{job['book_id']}/text/{chapter:04d}.json",
                    "profile": p.get("profile")}), job["trace_id"]))


async def after_annotate(c, job: dict, result: dict) -> None:
    p = job["payload"]
    profile = p.get("profile") or {}
    chunks = cut_chunks(p["chapter"], result["sentences"])
    for ch in chunks:
        row = await (await c.execute(
            "insert into chunk (book_id, chapter, idx, first_sentence, sentence_count) "
            "values (%s, %s, %s, %s, %s) returning id",
            (job["book_id"], ch["chapter"], ch["idx"], ch["first_sentence"], ch["sentence_count"]))).fetchone()
        await c.execute(
            "insert into job (kind, book_id, owner_id, chunk_id, priority, model_code, payload, trace_id) "
            "values ('synth', %s, %s, %s, %s, %s, %s, %s)",
            (job["book_id"], job["owner_id"], row["id"], reading_order(ch["chapter"], ch["idx"]),
             profile.get("model"), Jsonb({"text_key": result["text_key"], "profile": profile, **ch}),
             job["trace_id"]))
    await events.emit(c, "chapter.annotated", {
        "book_id": str(job["book_id"]), "chapter": p["chapter"], "text_key": result["text_key"],
        "chunks": chunks})


async def after_synth(c, job: dict, result: dict) -> None:
    p = job["payload"]
    await events.emit(c, "chunk.ready", {
        "book_id": str(job["book_id"]), "chapter": p["chapter"], "idx": p["idx"],
        "profile": p.get("profile"), "segments": result["segments"]})


AFTER = {"extract": after_extract, "analyse": after_analyse, "annotate": after_annotate, "synth": after_synth}


async def emit_failed(c, job: dict) -> None:
    p = job["payload"]
    if job["kind"] == "synth":
        await events.emit(c, "chunk.failed", {
            "book_id": str(job["book_id"]), "chapter": p.get("chapter"), "idx": p.get("idx"),
            "first_sentence": p.get("first_sentence"), "sentence_count": p.get("sentence_count"),
            "profile": p.get("profile"), "error": job["error"],
            "code": job.get("error_code") or "internal"})
    else:   # no text -> the book fails (skeleton rule also for one failed chapter)
        await events.emit(c, "book.failed", {"book_id": str(job["book_id"]), "stage": job["kind"],
                                             "chapter": p.get("chapter"), "error": job["error"],
                                             "code": job.get("error_code") or "internal",
                                             "attempts": job["attempts"]})


async def sweeper(app) -> None:
    """Expired leases: back to the queue, or failed after MAX_ATTEMPTS (NFR-6)."""
    while True:
        try:
            async with app.state.db.connection() as c:
                failed = await (await c.execute("select * from requeue_expired(%s)", (MAX_ATTEMPTS,))).fetchall()
                for j in failed:
                    j["error_code"] = "lease_expired"
                    await c.execute("update job set error_code = 'lease_expired' where id = %s", (j["id"],))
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
    code: str = "internal"      # shown to the user: no_text_layer, bad_file, ...
    retry: bool = True          # False: the same input fails the same way, do not try again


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
            "update job set status = case when attempts >= %s or not %s then 'failed' else 'queued' end, "
            "error = %s, error_code = %s, worker = null, lease_until = null, updated_at = now() "
            "where id = %s and status = 'leased' and worker = %s returning *",
            (MAX_ATTEMPTS, body.retry, body.error, body.code, job_id, body.worker))).fetchone()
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
            "select id, kind, status, priority, attempts, worker, lease_until, error, error_code from job "
            "where book_id = %s order by kind, priority", (book_id,))).fetchall()
