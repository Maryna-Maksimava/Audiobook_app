-- Where the user stopped listening (BA US-10). Keyed by book: a book has one owner (DB.md §6, point 4).
create table playback_position (
    book_id     uuid primary key references book (id) on delete cascade,
    segment_id  uuid not null references segment (id) on delete cascade,
    offset_ms   int  not null default 0 check (offset_ms >= 0),
    updated_at  timestamptz not null default now()
);
