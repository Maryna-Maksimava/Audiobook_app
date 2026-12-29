"""Books: upload, list, one book with its chapter summaries, delete. BA US-02, US-03; web-api.md §4, D28."""
import asyncio
import hashlib
import logging
import pathlib
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, UploadFile

from ab_common import events
from ab_common.storage import Storage, TooLarge

from .schemas import Book, BookDetail, Error, PositionIn, Wanted

MAX_BYTES = 100 * 1024 * 1024  # NFR-5
# extension -> first bytes of the file
MAGIC = {"pdf": b"%PDF-", "epub": b"PK\x03\x04", "docx": b"PK\x03\x04"}

router = APIRouter(tags=["books"])
lg = logging.getLogger("library.books")

# Set by the gateway after the token check (S5). Until then the caller sends it.
def _user(x_user_id: Annotated[uuid.UUID | None, Header(
        alias="X-User-Id", description="set by the gateway from the access token (S5); a client cannot set it")] = None
          ) -> uuid.UUID:
    if x_user_id is None:
        raise HTTPException(401, "sign in first")
    return x_user_id


UserId = Annotated[uuid.UUID, Depends(_user)]
IfNoneMatch = Annotated[str | None, Header(alias="If-None-Match", description="ETag of the copy the client has")]
NOT_FOUND = {404: {"model": Error, "description": "no such book, or it belongs to another user"}}

COLS = ("b.id, b.title, b.file_type, b.file_size, b.status, b.language, b.created_at, b.version, "
        "b.failure_stage, b.failure_code, b.failure_attempts, "
        "b.narrator_voice_id, b.dialogue_voice_id, b.emotions, b.profile_id")

# A sentence is "ready" when it has audio in any profile: after a voice switch the sentences before the
# switch keep their old audio (D15). It is "failed" when synthesis in the current profile failed and
# no audio exists. The same rules are in `audio_of` (text.py) for the single sentence.
READY = "exists (select 1 from segment_audio a where a.segment_id = s.id and a.status = 'done')"
FAILED = (f"(not {READY} and exists (select 1 from segment_audio a where a.segment_id = s.id "
          "and a.status = 'failed' and a.profile_id = b.profile_id))")
PROGRESS = ("coalesce(cc.chapters, 0) as chapters, coalesce(cc.annotated, 0) as chapters_annotated, "
            "coalesce(sc.segments, 0) as segments, coalesce(sc.ready, 0) as segments_ready, "
            "coalesce(sc.failed, 0) as segments_failed, "
            "pc.position as pos_chapter, pp.segment_id as pos_segment, pp.offset_ms as pos_offset, "
            "pp.updated_at as pos_at")
PROGRESS_JOIN = (
    "left join lateral (select count(*) as chapters, count(*) filter (where text_ready) as annotated "
    "                   from chapter where book_id = b.id) cc on true "
    "left join lateral (select count(*) as segments, "
    f"                          count(*) filter (where {READY}) as ready, "
    f"                          count(*) filter (where {FAILED}) as failed "
    "                   from segment s join chapter ch on ch.id = s.chapter_id "
    "                   where ch.book_id = b.id) sc on true "
    "left join playback_position pp on pp.book_id = b.id "
    "left join segment ps on ps.id = pp.segment_id left join chapter pc on pc.id = ps.chapter_id")


def view(row: dict) -> dict:
    """Book row -> API shape (`schemas.Book`)."""
    stage, code, attempts = (row.pop(k) for k in ("failure_stage", "failure_code", "failure_attempts"))
    row["failure"] = {"stage": stage, "code": code, "attempts": attempts} if row["status"] == "failed" else None
    row["progress"] = {k: row.pop(k, 0) for k in ("chapters", "chapters_annotated", "segments",
                                                  "segments_ready", "segments_failed")}
    narrator, dialogue, emotions = (row.pop(k) for k in ("narrator_voice_id", "dialogue_voice_id", "emotions"))
    row.pop("profile_id")
    # D27: null until PUT /books/{id}/voices; synthesis has not started then
    row["voices"] = {"narrator": narrator, "dialogue": dialogue, "emotions": emotions} if narrator else None
    chapter, segment, offset = (row.pop(k, None) for k in ("pos_chapter", "pos_segment", "pos_offset"))
    at = row.get("pos_at")
    row["position"] = ({"chapter": chapter, "segment_id": segment, "offset_ms": offset, "updated_at": at}
                       if segment else None)
    row.pop("pos_at", None)
    return row


def stamp(row: dict) -> str:
    """Version of what the reader sees in a book answer: the change counter plus the saved position (saving
    the position does not raise `book.version`, so the chapter answers stay cached while playing)."""
    at = row.get("pos_at")
    return f"{row['version']}" + (f"p{int(at.timestamp() * 1000)}" if at else "")


def etag(book_id, version) -> str:
    return f'W/"{book_id}.{version}"'


def not_modified(if_none_match: str | None, tag: str) -> bool:
    if not if_none_match:
        return False
    tags = [t.strip().removeprefix("W/") for t in if_none_match.split(",")]
    return "*" in tags or tag.removeprefix("W/") in tags


async def owned_book(c, book_id: uuid.UUID, user: uuid.UUID) -> dict:
    row = await (await c.execute(
        f"select {COLS}, {PROGRESS} from book b {PROGRESS_JOIN} where b.id = %s and b.owner_id = %s",
        (book_id, user))).fetchone()
    if not row:
        raise HTTPException(404, "no such book")  # same answer for "not yours"
    return row


@router.post("/books", status_code=201, response_model=Book,
             responses={413: {"model": Error, "description": "file larger than 100 MB"},
                        415: {"model": Error, "description": "not pdf, epub or docx, or content does not match"}})
async def upload(request: Request, file: UploadFile, user: UserId):
    """Store an uploaded book and start text extraction (event `book.uploaded`)."""
    name = pathlib.PurePath(file.filename or "").name
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in MAGIC:
        raise HTTPException(415, "allowed types: pdf, epub, docx")
    head = await file.read(8)
    if not head.startswith(MAGIC[ext]):
        raise HTTPException(415, f"content is not {ext}")
    await file.seek(0)

    book_id = uuid.uuid4()
    key = f"books/{book_id}/source.{ext}"
    store: Storage = request.app.state.storage
    try:
        size = await asyncio.to_thread(store.put, key, file.file, MAX_BYTES)
    except TooLarge:
        raise HTTPException(413, "file is larger than 100 MB")
    try:
        async with request.app.state.db.connection() as c:  # one transaction: book + event
            row = await (await c.execute(
                "insert into book (id, owner_id, title, file_type, file_key, file_size) "
                "values (%s, %s, %s, %s, %s, %s) returning *",
                (book_id, user, name.rsplit(".", 1)[0], ext, key, size))).fetchone()
            await events.emit(c, "book.uploaded", {
                "book_id": str(book_id), "owner_id": str(user), "file_key": key, "file_type": ext})
    except BaseException:
        store.delete_prefix(f"books/{book_id}")
        raise
    lg.info("book %s uploaded: %s, %d bytes", book_id, ext, size)
    keep = COLS.replace("b.", "").split(", ")
    return view({k: row[k] for k in keep})


@router.get("/books", response_model=list[Book])
async def list_books(request: Request, response: Response, user: UserId,
                     if_none_match: IfNoneMatch = None):
    """The caller's books, newest first, with progress. Poll every 5 s while a book is not finished."""
    async with request.app.state.db.connection() as c:
        rows = await (await c.execute(
            f"select {COLS}, {PROGRESS} from book b {PROGRESS_JOIN} "
            "where b.owner_id = %s order by b.created_at desc", (user,))).fetchall()
    tag = 'W/"l-' + hashlib.sha1(",".join(f"{r['id']}.{stamp(r)}" for r in rows).encode()).hexdigest()[:16] + '"'
    if not_modified(if_none_match, tag):
        return Response(status_code=304, headers={"ETag": tag})
    response.headers["ETag"] = tag
    return [view(r) for r in rows]


@router.get("/books/{book_id}", response_model=BookDetail, responses={**NOT_FOUND, 304: {"description": "not changed"}})
async def get_book(request: Request, response: Response, book_id: uuid.UUID, user: UserId,
                   if_none_match: IfNoneMatch = None):
    """One book with its chapter summaries (D28). Poll every 3 s with If-None-Match."""
    async with request.app.state.db.connection() as c:
        row = await owned_book(c, book_id, user)
        tag = etag(book_id, stamp(row))
        if not_modified(if_none_match, tag):
            return Response(status_code=304, headers={"ETag": tag})
        chapters = await (await c.execute(
            "select c.position, c.title, c.text_ready, "
            "       count(s.id) as segments, "
            f"      count(s.id) filter (where {READY}) as segments_ready, "
            f"      count(s.id) filter (where {FAILED}) as segments_failed, "
            "       (select s2.content from segment s2 where s2.chapter_id = c.id and s2.content <> c.title "
            "         order by s2.position limit 1) as first_line, "
            "       sum((select a.duration_ms from segment_audio a where a.segment_id = s.id and a.status = 'done' "
            "            order by a.profile_id = b.profile_id desc, a.created_at desc limit 1)) as duration_ms "
            "from chapter c join book b on b.id = c.book_id left join segment s on s.chapter_id = c.id "
            "where c.book_id = %s group by c.id, b.profile_id order by c.position", (book_id,))).fetchall()
    response.headers["ETag"] = tag
    book = view(row)
    for ch in chapters:     # the length is known when every sentence has audio
        if not ch["text_ready"] or ch["segments_ready"] < ch["segments"] or not ch["segments"]:
            ch["duration_ms"] = None
        else:
            ch["duration_ms"] = int(ch["duration_ms"])
    book["chapters"] = chapters
    return book


@router.delete("/books/{book_id}", status_code=204, responses=NOT_FOUND)
async def delete_book(request: Request, book_id: uuid.UUID, user: UserId):
    """Delete the book with its text and files; `pipeline` cancels its unfinished jobs (event `book.deleted`).
    Cannot be undone."""
    async with request.app.state.db.connection() as c:  # one transaction: rows + event
        row = await (await c.execute(
            "delete from book where id = %s and owner_id = %s returning id", (book_id, user))).fetchone()
        if not row:
            raise HTTPException(404, "no such book")
        await events.emit(c, "book.deleted", {"book_id": str(book_id), "owner_id": str(user)})
    # files after the commit: if this fails the rows are gone anyway and the files are orphans, not the reverse
    store: Storage = request.app.state.storage
    await asyncio.to_thread(store.delete_prefix, f"books/{book_id}")
    lg.info("book %s deleted", book_id)
    return Response(status_code=204)


@router.put("/books/{book_id}/position", status_code=204,
            responses={**NOT_FOUND, 422: {"model": Error, "description": "the sentence is not in this book"}})
async def save_position(request: Request, book_id: uuid.UUID, body: PositionIn, user: UserId):
    """Where the user stopped (BA US-10). The player sends it on pause, on leaving and every 10 s while
    playing; the library and the player open the book there."""
    async with request.app.state.db.connection() as c:
        await owned_book(c, book_id, user)
        n = await c.execute(
            "insert into playback_position (book_id, segment_id, offset_ms) "
            "select %s, s.id, %s from segment s join chapter ch on ch.id = s.chapter_id "
            "where s.id = %s and ch.book_id = %s "
            "on conflict (book_id) do update set segment_id = excluded.segment_id, "
            "offset_ms = excluded.offset_ms, updated_at = now()",
            (book_id, body.offset_ms, body.segment_id, book_id))
        if n.rowcount == 0:
            raise HTTPException(422, "the sentence is not in this book")
    return Response(status_code=204)


@router.post("/books/{book_id}/priority", status_code=202,
             responses={**NOT_FOUND, 422: {"model": Error, "description": "the sentence is not in this book"}})
async def want_segment(request: Request, book_id: uuid.UUID, body: Wanted, user: UserId):
    """Voice this sentence first: the user clicked a sentence without audio, or "озвучить раньше" in the
    chapter list. `pipeline` moves the chunk with this sentence, and the chunks after it in the chapter, to
    the front of the book's queue (event `segment.wanted`)."""
    async with request.app.state.db.connection() as c:
        await owned_book(c, book_id, user)
        seg = await (await c.execute(
            "select ch.position as chapter, s.position from segment s join chapter ch on ch.id = s.chapter_id "
            "where s.id = %s and ch.book_id = %s", (body.segment_id, book_id))).fetchone()
        if not seg:
            raise HTTPException(422, "the sentence is not in this book")
        await events.emit(c, "segment.wanted", {"book_id": str(book_id), "chapter": seg["chapter"],
                                                "segment_position": seg["position"]})
    return Response(status_code=202)
