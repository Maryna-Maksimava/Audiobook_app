-- technical: events waiting to be published (DB.md §5)
create table outbox (
    id           uuid primary key default gen_random_uuid(),
    topic        text not null,
    payload      jsonb not null,
    trace_id     text,
    created_at   timestamptz not null default now(),
    published_at timestamptz
);
create index outbox_unpublished on outbox (created_at) where published_at is null;

-- technical: ids of events already processed (dedupe)
create table inbox (
    event_id     uuid primary key,
    processed_at timestamptz not null default now()
);
