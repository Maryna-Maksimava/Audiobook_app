-- skeleton: only what the upload flow touches. Reference tables (file type, status, language) come with the full DDL.
create table book (
    id          uuid primary key default gen_random_uuid(),
    owner_id    uuid not null,                 -- auth user, no FK across schemas
    title       text not null,
    file_type   text not null check (file_type in ('pdf', 'epub', 'docx')),
    file_key    text not null,
    file_size   bigint not null,
    status      text not null default 'uploaded' check (status in ('uploaded', 'extracting', 'ready', 'failed')),
    created_at  timestamptz not null default now()
);
create index book_owner on book (owner_id, created_at desc);
