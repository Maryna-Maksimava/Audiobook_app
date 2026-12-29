-- Synthesis waits for the voices (D27). `book_voice` holds the current render profile of a book, copied
-- from the event book.voices_set; a synth job is made for a chunk once both the chunk and this row exist.
create table book_voice (
    book_id    uuid primary key,                -- library book, no FK across schemas
    owner_id   uuid not null,
    language   text not null,
    profile    jsonb not null,                  -- {id, hash, model, params}, opaque except hash and model
    set_at     timestamptz not null default now()
);

-- the sentences of a chunk are in this file (written by annotate)
alter table chunk add column text_key text;
create index chunk_book on chunk (book_id, chapter, first_sentence);
