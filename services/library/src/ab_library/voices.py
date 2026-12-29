"""Voice catalogue and the voices of a book (D27, web-api.md §4, §5).

`PUT /books/{id}/voices` stores the chosen voices, finds or makes the render profile (D15) and writes the
event `book.voices_set` in the same transaction. `pipeline` starts synthesis when it has the event and the
chunks of a chapter. The same call is the voice switch: `from_segment` says from which sentence on.
"""
import hashlib
import json
import logging
import uuid

from fastapi import APIRouter, HTTPException, Request, Response

from ab_common import events

from .books import NOT_FOUND, UserId, owned_book, view
from .schemas import Book, Credit, Error, Voice, VoicesIn

router = APIRouter(tags=["voices"])
lg = logging.getLogger("library.voices")

VOICE_SQL = (
    "select v.id, v.code, v.name, m.code as model, vc.code as class, v.follows_emotion as emotions, v.sample_key, "
    "       array(select l.language_code from voice_language l where l.voice_id = v.id order by 1) as languages "
    "from voice v join tts_model m on m.id = v.model_id join voice_class vc on vc.id = v.class_id")


def profile_params(model: str, narrator: str, dialogue: str | None, emotions: bool) -> dict:
    """The canonical settings of a render profile. Read only by the tts worker (D15)."""
    return {"model": model, "narrator": narrator, "dialogue": dialogue, "emotions": emotions}


def profile_hash(params: dict) -> str:
    return hashlib.sha256(json.dumps(params, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@router.get("/voices", response_model=list[Voice])
async def list_voices(request: Request, language: str | None = None):
    """The voice catalogue. With `language`, voices that do not speak it are still listed (with their
    `languages`), so the voice-switch sheet can show them disabled."""
    async with request.app.state.db.connection() as c:
        rows = await (await c.execute(VOICE_SQL + " order by v.id")).fetchall()
    store = request.app.state.storage
    for r in rows:
        key = r.pop("sample_key")
        made = bool(key) and store.path(key).exists()      # the file is made with the model (make voice-samples)
        r["sample_url"] = f"{request.scope.get('root_path', '')}/voices/{r['id']}/sample" if made else None
    if language:
        rows.sort(key=lambda r: language not in r["languages"])
    return rows


@router.get("/credits", response_model=list[Credit])
async def credits(request: Request):
    """Models and data the audio is made with, for the About screen (D11)."""
    async with request.app.state.db.connection() as c:
        rows = await (await c.execute("select name, licence, attribution from tts_model order by id")).fetchall()
    return [{**r, "role": "speech synthesis"} for r in rows]


@router.put("/books/{book_id}/voices", status_code=202, response_model=Book,
            responses={**NOT_FOUND,
                       409: {"model": Error, "description": "the book text is not ready yet, or the book failed"},
                       422: {"model": Error, "description": "unknown voice, a voice that does not speak the "
                                                            "book's language, voices of two models, or a "
                                                            "sentence not in this book"}})
async def set_voices(request: Request, book_id: uuid.UUID, body: VoicesIn, user: UserId):
    """Choose the voices and start synthesis (D27). Calling it again switches the voice: sentences from
    `from_segment` on are voiced again, audio already made stays."""
    async with request.app.state.db.connection() as c:     # one transaction: book, profile, event
        book = await owned_book(c, book_id, user)
        if book["status"] == "failed":
            raise HTTPException(409, "the book failed; nothing to voice")
        if book["language"] is None:
            raise HTTPException(409, "the book text is not ready yet")
        ids = [body.narrator] + ([body.dialogue] if body.dialogue is not None else [])
        found = {r["id"]: r for r in await (await c.execute(
            VOICE_SQL + " where v.id = any(%s)", (ids,))).fetchall()}
        for vid in ids:
            v = found.get(vid)
            if v is None:
                raise HTTPException(422, f"no voice {vid}")
            if book["language"] not in v["languages"]:
                raise HTTPException(422, f"voice {v['name']} does not speak {book['language']}")
        narrator = found[body.narrator]
        dialogue = found.get(body.dialogue) if body.dialogue is not None else None
        if dialogue and dialogue["model"] != narrator["model"]:
            raise HTTPException(422, "narrator and dialogue voices must be of the same model")

        start = None
        if body.from_segment is not None:
            start = await (await c.execute(
                "select ch.position as chapter, s.position from segment s join chapter ch on ch.id = s.chapter_id "
                "where s.id = %s and ch.book_id = %s", (body.from_segment, book_id))).fetchone()
            if start is None:
                raise HTTPException(422, "from_segment is not a sentence of this book")

        params = profile_params(narrator["model"], narrator["code"], dialogue["code"] if dialogue else None,
                                body.emotions)
        digest = profile_hash(params)
        await c.execute("insert into render_profile (hash, voice_id, params) values (%s, %s, %s) "
                        "on conflict (hash) do nothing", (digest, body.narrator, json.dumps(params)))
        profile = await (await c.execute("select id from render_profile where hash = %s", (digest,))).fetchone()
        await c.execute(
            "update book set narrator_voice_id = %s, dialogue_voice_id = %s, emotions = %s, profile_id = %s, "
            "version = version + 1 where id = %s",
            (body.narrator, body.dialogue, body.emotions, profile["id"], book_id))
        await events.emit(c, "book.voices_set", {
            "book_id": str(book_id), "owner_id": str(user), "language": book["language"],
            "profile": {"id": str(profile["id"]), "hash": digest, "model": narrator["model"], "params": params},
            "from_segment": dict(start) if start else None})
        row = await owned_book(c, book_id, user)
    lg.info("book %s: voices %s, profile %s, from %s", book_id, params, digest[:12], start)
    return view(row)


@router.get("/voices/{voice_id}/sample", responses={404: {"model": Error, "description": "no sample yet"}})
async def sample(request: Request, voice_id: int):
    """5 s preview of a voice (US-08); the file is sent by the gateway (D14)."""
    async with request.app.state.db.connection() as c:
        row = await (await c.execute("select sample_key from voice where id = %s", (voice_id,))).fetchone()
    if not row or not row["sample_key"] or not request.app.state.storage.path(row["sample_key"]).exists():
        raise HTTPException(404, "no sample for this voice yet")
    return Response(headers={"X-Accel-Redirect": f"/_blobs/{row['sample_key']}", "Content-Type": "audio/mp4"})
