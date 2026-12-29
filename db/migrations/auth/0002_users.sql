-- Users and sign-in (DB.md §2, D6). A guest is a user with no identity row. `user` is a reserved word in
-- SQL, so the table is `app_user`.
create table role (
    id   smallint primary key,
    code text not null unique
);
insert into role (id, code) values (1, 'user'), (2, 'admin');

create table app_user (
    id           uuid primary key default gen_random_uuid(),
    role_id      smallint not null default 1 references role (id),
    display_name text,
    created_at   timestamptz not null default now(),
    deleted_at   timestamptz
);

create table provider (
    id   smallint primary key,
    code text not null unique
);
insert into provider (id, code) values (1, 'google');

create table identity (
    id          uuid primary key default gen_random_uuid(),
    user_id     uuid not null references app_user (id) on delete cascade,
    provider_id smallint not null references provider (id),
    subject     text not null,                   -- the user's id at the provider (Google: `sub`)
    email       text,
    created_at  timestamptz not null default now(),
    unique (provider_id, subject)
);
create index identity_by_user on identity (user_id);

-- One row per signed-in browser. The browser keeps `<session id>.<secret>` in an HttpOnly cookie; only a
-- hash of the secret is stored. Every refresh replaces the secret (rotation).
create table session (
    id                 uuid primary key default gen_random_uuid(),
    user_id            uuid not null references app_user (id) on delete cascade,
    refresh_token_hash text not null,
    created_at         timestamptz not null default now(),
    refreshed_at       timestamptz not null default now(),
    expires_at         timestamptz not null,
    revoked_at         timestamptz
);
create index session_by_user on session (user_id) where revoked_at is null;

-- For support: who a user is, without the full address (DB.md §2).
create view v_user_masked as
select u.id, u.display_name, u.created_at, u.deleted_at, p.code as provider,
       regexp_replace(i.email, '^(.).*(@.*)$', '\1***\2') as email
from app_user u left join identity i on i.user_id = u.id left join provider p on p.id = i.provider_id;

do $$ begin
    if exists (select 1 from pg_roles where rolname = 'support_ro') then
        execute 'grant select on v_user_masked to support_ro';
    end if;
end $$;
