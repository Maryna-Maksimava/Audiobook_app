"""Audio of the sentences: stored from `chunk.ready` / `chunk.failed`, served through the gateway (D14, D15).

Which audio a sentence plays: the file of the book's current profile; if there is none (yet), the newest
file of any profile, so after a voice switch the sentences before the switch keep their old voice. A
sentence is `failed` when synthesis in the current profile failed and no file exists.

`GET /audio/{segment}` checks that the book is the caller's and answers with `X-Accel-Redirect`; nginx then
sends the file from the shared storage itself, with Range requests (seeking), and Python never reads it.
"""
import logging
import uuid

from fastapi import APIRouter, HTTPException, Request, Response

from .books import UserId
from .schemas import Error

router = APIRouter(tags=["audio"])
lg = logging.getLogger("library.audio")

# best audio row of segment s for book b (lateral join; aliases s and b must exist)
BEST_AUDIO = (
    "left join lateral (select a.profile_id, a.audio_key, a.duration_ms from segment_audio a "
    "                   where a.segment_id = s.id and a.status = 'done' "
    "                   order by a.profile_id = b.profile_id desc, a.created_at desc limit 1) au on true")
FAILED_NOW = ("exists (select 1 from segment_audio f where f.segment_id = s.id and f.status = 'failed' "
              "and f.profile_id = b.profile_id)")


def audio_url(request: Request, segment_id, profile_id) -> str:
    # the profile is in the URL: the file behind it never changes, so the browser may keep it
    return f"{request.scope.get('root_path', '')}/audio/{segment_id}?p={profile_id}"


async def _chapter(c, book_id: str, chapter: int):
    return await (await c.execute(
        "select ch.id from chapter ch join book b on b.id = ch.book_id where b.id = %s and ch.position = %s",
        (book_id, chapter))).fetchone()


async def on_chunk_ready(c, p: dict) -> None:
    """Sentences of one chunk have audio files (or failed alone)."""
    ch = await _chapter(c, p["book_id"], p["chapter"])
    if not ch:          # book deleted meanwhile
        return
    profile = p["profile"]["id"]
    done = [s for s in p["segments"] if not s.get("failed")]
    failed = [s["position"] for s in p["segments"] if s.get("failed")]
    async with c.cursor() as cur:
        await cur.executemany(
            "insert into segment_audio (segment_id, profile_id, status, audio_key, duration_ms) "
            "select s.id, %s, 'done', %s, %s from segment s where s.chapter_id = %s and s.position = %s "
            "on conflict (segment_id, profile_id) do update set status = 'done', audio_key = excluded.audio_key, "
            "duration_ms = excluded.duration_ms, created_at = now()",
            [(profile, s["audio_key"], s["duration_ms"], ch["id"], s["position"]) for s in done])
    await _mark_failed(c, ch["id"], profile, failed)
    await c.execute("update book set version = version + 1 where id = %s", (p["book_id"],))
    lg.info("book %s chapter %d chunk %d: %d sentences with audio, %d failed",
            p["book_id"], p["chapter"], p["idx"], len(done), len(failed))


async def on_chunk_failed(c, p: dict) -> None:
    """The whole chunk failed 3 times: its sentences are failed in that profile."""
    ch = await _chapter(c, p["book_id"], p["chapter"])
    if not ch or not p.get("profile"):
        return
    positions = list(range(p["first_sentence"], p["first_sentence"] + p["sentence_count"]))
    await _mark_failed(c, ch["id"], p["profile"]["id"], positions)
    await c.execute("update book set version = version + 1 where id = %s", (p["book_id"],))
    lg.warning("book %s chapter %d chunk %d failed: %s", p["book_id"], p["chapter"], p["idx"], p.get("error"))


async def _mark_failed(c, chapter_id, profile, positions: list[int]) -> None:
    if not positions:
        return
    # a file made earlier in the same profile is kept (a late failure does not delete audio)
    await c.execute(
        "insert into segment_audio (segment_id, profile_id, status) "
        "select s.id, %s, 'failed' from segment s where s.chapter_id = %s and s.position = any(%s) "
        "on conflict (segment_id, profile_id) do nothing", (profile, chapter_id, positions))


@router.get("/audio/{segment_id}", response_class=Response,
            responses={200: {"content": {"audio/mp4": {}}, "description": "AAC audio of the sentence (sent by "
                                                                          "the gateway; Range requests work)"},
                       404: {"model": Error, "description": "no such sentence, not yours, or no audio yet"}})
async def audio(request: Request, segment_id: uuid.UUID, user: UserId, p: uuid.UUID | None = None):
    """Audio of one sentence. `p` (as in the `audio.url` of the chapter answer) picks the render profile;
    without it, the same rule as the chapter answer."""
    async with request.app.state.db.connection() as c:
        if p is None:
            row = await (await c.execute(
                f"select au.audio_key from segment s join chapter ch on ch.id = s.chapter_id "
                f"join book b on b.id = ch.book_id {BEST_AUDIO} where s.id = %s and b.owner_id = %s",
                (segment_id, user))).fetchone()
        else:
            row = await (await c.execute(
                "select a.audio_key from segment_audio a join segment s on s.id = a.segment_id "
                "join chapter ch on ch.id = s.chapter_id join book b on b.id = ch.book_id "
                "where a.segment_id = %s and a.profile_id = %s and a.status = 'done' and b.owner_id = %s",
                (segment_id, p, user))).fetchone()
    if not row or not row["audio_key"]:
        raise HTTPException(404, "no audio for this sentence")
    cache = "private, max-age=31536000, immutable" if p else "private, no-cache"
    return Response(headers={"X-Accel-Redirect": f"/_blobs/{row['audio_key']}", "Content-Type": "audio/mp4",
                             "Cache-Control": cache})
