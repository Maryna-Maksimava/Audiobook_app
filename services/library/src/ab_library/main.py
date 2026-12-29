from ab_common.app import create_app

from . import audio, books, text, voices

DESCRIPTION = """Books of a user: upload, list, status and progress, the text by chapter, delete.

Behind the gateway at `/api/library`. The caller is named by the header `X-User-Id`; from step S5 the
gateway sets it after checking the access token, until then the client sends it (do not expose the port).
A book of another user answers 404, the same as a book that does not exist.

Read endpoints send an `ETag`; send it back in `If-None-Match` and the answer is `304` while nothing changed.
Screens and polling: `docs/web-api.md`. How it works inside: `docs/as-built.md` §4, §9."""

TAGS = [{"name": "books", "description": "upload, list, one book, delete"},
        {"name": "text", "description": "chapters and sentences for the player"},
        {"name": "audio", "description": "audio of one sentence, sent by the gateway"},
        {"name": "voices", "description": "voice catalogue, the voices of a book (starts synthesis), credits"},
        {"name": "health", "description": "service check"}]

app = create_app("library", routers=[books.router, text.router, voices.router, audio.router], outbox=True, description=DESCRIPTION,
                 tags=TAGS, consume={
                     "book.extracted": text.on_book_extracted,
                     "chapter.annotated": text.on_chapter_annotated,
                     "book.failed": text.on_book_failed,
                     "chunk.ready": audio.on_chunk_ready,
                     "chunk.failed": audio.on_chunk_failed,
                 })
