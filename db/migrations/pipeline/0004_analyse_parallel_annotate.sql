-- stages: extract -> analyse (book context) -> annotate (per chapter, parallel) -> synth (D25, D26)
alter table job drop constraint job_kind_check;
alter table job add constraint job_kind_check check (kind in ('extract', 'analyse', 'annotate', 'synth'));

-- chapters are annotated in any order, so a chunk is numbered inside its chapter, not across the book
alter table chunk drop constraint chunk_book_id_seq_key;
alter table chunk rename column seq to idx;
alter table chunk add constraint chunk_book_chapter_idx_key unique (book_id, chapter, idx);
