-- Voices, render profiles and rendered audio (DB.md §3, ARCHITECTURE.md D15, D27).
-- Reference tables here are real tables (not text + CHECK): the catalogue is data the app lists.

create table tts_model (
    id          smallint primary key,
    code        text not null unique,              -- what the tts worker claims jobs for (job.model_code)
    name        text not null,
    licence     text not null,
    attribution text not null                      -- shown on the About screen (D11)
);

create table voice_class (
    id   smallint primary key,
    code text not null unique check (code in ('standard', 'expressive'))
);

create table voice (
    id               int primary key,
    model_id         smallint not null references tts_model (id),
    class_id         smallint not null references voice_class (id),
    code             text not null,                -- name of the voice inside the model
    name             text not null,                -- shown to the user
    follows_emotion  boolean not null default false,   -- the model takes an emotion hint for this voice
    sample_key       text,                         -- 5 s preview in storage; null until made
    unique (model_id, code)
);

create table voice_language (
    voice_id      int  not null references voice (id),
    language_code text not null check (language_code in ('ru', 'en')),
    primary key (voice_id, language_code)
);

-- one row per distinct set of synthesis settings; params are read only by the tts worker (D15)
create table render_profile (
    id         uuid primary key default gen_random_uuid(),
    hash       text not null unique,               -- sha256 of the canonical params
    voice_id   int  not null references voice (id),   -- the narrator voice: FK and language check
    params     jsonb not null,
    created_at timestamptz not null default now()
);

-- the voices the user chose for a book; the profile follows from them
alter table book add column narrator_voice_id int references voice (id);
alter table book add column dialogue_voice_id int references voice (id);
alter table book add column emotions          boolean not null default true;
alter table book add column profile_id        uuid references render_profile (id);

-- audio of one sentence in one profile; no row = not made yet. Old profiles stay as a cache (D15).
create table segment_audio (
    segment_id  uuid not null references segment (id) on delete cascade,
    profile_id  uuid not null references render_profile (id),
    status      text not null check (status in ('done', 'failed')),
    audio_key   text,                              -- storage key of the AAC file; null when failed
    duration_ms int,
    created_at  timestamptz not null default now(),
    primary key (segment_id, profile_id),
    check (status = 'failed' or (audio_key is not null and duration_ms > 0))
);

-- the catalogue: Qwen3-TTS 1.7B CustomVoice (D20). It has no Russian preset voice; the presets speak
-- Russian with an accent. A Russian voice (clone of a reference reader) comes with the real worker (S4b-4).
insert into tts_model (id, code, name, licence, attribution) values
    (1, 'qwen3-tts-1.7b', 'Qwen3-TTS 1.7B CustomVoice', 'Apache-2.0',
     'Qwen3-TTS, Qwen team, Alibaba Cloud (huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice)');
insert into voice_class (id, code) values (1, 'standard'), (2, 'expressive');
insert into voice (id, model_id, class_id, code, name, follows_emotion) values
    (1, 1, 2, 'ryan',   'Райан',  true),
    (2, 1, 2, 'serena', 'Серена', true);
insert into voice_language (voice_id, language_code) values (1, 'ru'), (1, 'en'), (2, 'ru'), (2, 'en');
