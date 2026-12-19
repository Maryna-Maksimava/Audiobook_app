"""Upload + list. US-02, US-03 (delete comes with segments)."""
import asyncio
import logging
import pathlib
import uuid
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request, UploadFile

from ab_common import events
from ab_common.storage import Storage, TooLarge

MAX_BYTES = 100 * 1024 * 1024  # NFR-5
# extension -> first bytes of the file
MAGIC = {"pdf": b"%PDF-", "epub": b"PK\x03\x04", "docx": b"PK\x03\x04"}

router = APIRouter()
lg = logging.getLogger("library.books")

# Set by the gateway after the token check (S5). Until then the caller sends it.
UserId = Annotated[uuid.UUID, Header(alias="X-User-Id")]

COLS = ("id, title, file_type, file_size, status, language, created_at, "
        "failure_stage, failure_code, failure_attempts")


def view(row: dict) -> dict:
    """Book row -> API shape: the failure columns become one `failure` object (null unless failed)."""
    stage, code, attempts = (row.pop(k) for k in ("failure_stage", "failure_code", "failure_attempts"))
    row["failure"] = {"stage": stage, "code": code, "attempts": attempts} if row["status"] == "failed" else None
    return row


@router.post("/books", status_code=201)
async def upload(request: Request, file: UploadFile, user: UserId):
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
                f"insert into book (id, owner_id, title, file_type, file_key, file_size) "
                f"values (%s, %s, %s, %s, %s, %s) returning {COLS}",
                (book_id, user, name.rsplit(".", 1)[0], ext, key, size))).fetchone()
            await events.emit(c, "book.uploaded", {
                "book_id": str(book_id), "owner_id": str(user), "file_key": key, "file_type": ext})
    except BaseException:
        store.delete_prefix(f"books/{book_id}")
        raise
    lg.info("book %s uploaded: %s, %d bytes", book_id, ext, size)
    return view(row)


@router.get("/books")
async def list_books(request: Request, user: UserId):
    async with request.app.state.db.connection() as c:
        rows = await (await c.execute(
            f"select {COLS} from book where owner_id = %s order by created_at desc", (user,))).fetchall()
    return [view(r) for r in rows]


@router.get("/books/{book_id}")
async def get_book(request: Request, book_id: uuid.UUID, user: UserId):
    async with request.app.state.db.connection() as c:
        row = await (await c.execute(
            f"select {COLS} from book where id = %s and owner_id = %s", (book_id, user))).fetchone()
    if not row:
        raise HTTPException(404, "no such book")  # same answer for "not yours"
    return view(row)
