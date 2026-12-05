-- text of a book, written once when book.extracted arrives (DB.md §3)
alter table book add column language text check (language in ('ru', 'en'));

create table chapter (
    id        uuid primary key default gen_random_uuid(),
    book_id   uuid not null references book (id) on delete cascade,
    position  int  not null,
    title     text not null,
    unique (book_id, position)
);

-- one row = one sentence
create table segment (
    id          uuid primary key default gen_random_uuid(),
    chapter_id  uuid not null references chapter (id) on delete cascade,
    position    int  not null,                  -- inside the chapter, from 0
    paragraph   int  not null,                  -- paragraph number inside the chapter: the player groups sentences by it
    content     text not null,
    is_dialogue boolean not null default false,
    emotion     text check (emotion in ('joy', 'sadness', 'surprise', 'fear', 'anger', 'neutral')),  -- null until analysed
    unique (chapter_id, position)
);
