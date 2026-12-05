"""Book text: filled from text.json when `book.extracted` arrives; served as the player manifest."""
import asyncio
import json
import logging
import uuid

from fastapi import APIRouter, HTTPException, Request

from ab_common import storage

from .books import UserId

router = APIRouter()
lg = logging.getLogger("library.text")


def _load(key: str) -> dict:
    with storage.default().open(key) as f:
        return json.load(f)


async def on_book_extracted(c, p: dict) -> None:
    doc = await asyncio.to_thread(_load, p["text_key"])
    book = await (await c.execute(
        "update book set status = 'ready', language = %s where id = %s returning id",
        (doc["language"], p["book_id"]))).fetchone()
    if not book:            # deleted while extracting
        return
    n = 0
    async with c.cursor() as cur:
        for pos, ch in enumerate(doc["chapters"]):
            await cur.execute("insert into chapter (book_id, position, title) values (%s, %s, %s) returning id",
                              (p["book_id"], pos, ch["title"]))
            chapter_id = (await cur.fetchone())["id"]
            await cur.executemany(
                "insert into segment (chapter_id, position, paragraph, content, is_dialogue) values (%s, %s, %s, %s, %s)",
                [(chapter_id, i, s["paragraph"], s["text"], s["is_dialogue"]) for i, s in enumerate(ch["sentences"])])
            n += len(ch["sentences"])
    lg.info("book %s: stored %d chapters, %d sentences", p["book_id"], len(doc["chapters"]), n)


async def on_book_extract_failed(c, p: dict) -> None:
    await c.execute("update book set status = 'failed' where id = %s", (p["book_id"],))


@router.get("/books/{book_id}/manifest")
async def manifest(request: Request, book_id: uuid.UUID, user: UserId):
    """Everything the player needs for one book. Beta: the whole book in one answer."""
    async with request.app.state.db.connection() as c:
        book = await (await c.execute(
            "select id, title, status, language from book where id = %s and owner_id = %s",
            (book_id, user))).fetchone()
        if not book:
            raise HTTPException(404, "no such book")
        rows = await (await c.execute(
            "select c.position as chapter, c.title, s.id, s.position, s.paragraph, s.content, s.is_dialogue, s.emotion "
            "from chapter c join segment s on s.chapter_id = c.id "
            "where c.book_id = %s order by c.position, s.position", (book_id,))).fetchall()
    chapters: list[dict] = []
    for r in rows:
        if not chapters or chapters[-1]["position"] != r["chapter"]:
            chapters.append({"position": r["chapter"], "title": r["title"], "segments": []})
        chapters[-1]["segments"].append({
            "id": r["id"], "position": r["position"], "paragraph": r["paragraph"], "text": r["content"],
            "is_dialogue": r["is_dialogue"], "emotion": r["emotion"], "audio": None})
    return {"book": book, "chapters": chapters}
