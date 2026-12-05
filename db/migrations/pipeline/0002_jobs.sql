-- skeleton queue (DB.md §4). Kind and status are text + CHECK until the reference tables come with the full DDL.
create table chunk (
    id              uuid primary key default gen_random_uuid(),
    book_id         uuid not null,              -- library book, no FK across schemas
    seq             int  not null,              -- order of chunks inside the book, from 0
    chapter         int  not null,              -- chapter position, from 0
    first_sentence  int  not null,              -- position inside the chapter, from 0
    sentence_count  int  not null check (sentence_count > 0),
    unique (book_id, seq)
);

create table job (
    id          uuid primary key default gen_random_uuid(),
    kind        text not null check (kind in ('extract', 'analyse', 'synth')),
    status      text not null default 'queued'
                check (status in ('queued', 'leased', 'done', 'failed', 'cancelled')),
    book_id     uuid not null,
    owner_id    uuid not null,
    chunk_id    uuid references chunk (id) on delete cascade,   -- null for extract
    priority    int  not null default 0,        -- lower = sooner
    attempts    smallint not null default 0,
    worker      text,                           -- holder of the lease
    lease_until timestamptz,
    model_code  text,                           -- synth: which tts worker can take it
    payload     jsonb not null default '{}',    -- input for the worker
    result      jsonb,                          -- output reported by the worker
    error       text,
    trace_id    text,
    created_at  timestamptz not null default now(),
    updated_at  timestamptz not null default now()
);
-- the claim query reads only queued rows, in this order
create index job_queue on job (priority, created_at) where status = 'queued';
create index job_lease on job (lease_until) where status = 'leased';
create index job_book  on job (book_id);

create table job_attempt (
    id          uuid primary key default gen_random_uuid(),
    job_id      uuid not null references job (id) on delete cascade,
    worker      text not null,
    started_at  timestamptz not null default now(),
    finished_at timestamptz,
    outcome     text check (outcome in ('done', 'failed', 'expired')),
    error       text
);
create index job_attempt_open on job_attempt (job_id) where finished_at is null;

-- A worker takes the next job it can do. SKIP LOCKED: two workers asking at once get different rows,
-- neither waits for the other.
create function claim_job(p_worker text, p_kinds text[], p_models text[], p_lease_s int)
returns setof job
language plpgsql
set search_path = pipeline
as $$
declare
    j job;
begin
    select * into j
      from job
     where status = 'queued'
       and kind = any (p_kinds)
       and (model_code is null or model_code = any (p_models))
     order by priority, created_at
     limit 1
       for update skip locked;
    if not found then
        return;
    end if;
    update job
       set status = 'leased', attempts = attempts + 1, worker = p_worker,
           lease_until = now() + make_interval(secs => p_lease_s), updated_at = now()
     where id = j.id
    returning * into j;
    insert into job_attempt (job_id, worker) values (j.id, p_worker);
    return next j;
end
$$;

-- Jobs whose worker stopped sending heartbeats go back to the queue; after max attempts they fail.
-- Returns the rows that became 'failed' so the caller can publish the event.
create function requeue_expired(p_max_attempts int)
returns setof job
language sql
set search_path = pipeline
as $$
    with expired as (
        select id from job
         where status = 'leased' and lease_until < now()
           for update skip locked
    ), closed as (
        update job_attempt a
           set finished_at = now(), outcome = 'expired'
          from expired e
         where a.job_id = e.id and a.finished_at is null
    ), moved as (
        update job j
           set status = case when j.attempts >= p_max_attempts then 'failed' else 'queued' end,
               error  = case when j.attempts >= p_max_attempts then 'lease expired' else j.error end,
               worker = null, lease_until = null, updated_at = now()
          from expired e
         where j.id = e.id
        returning j.*
    )
    select * from moved where status = 'failed';
$$;
