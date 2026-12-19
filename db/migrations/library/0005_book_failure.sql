-- why a book failed: copied from book.failed (stage of the job, its error code, attempts used)
alter table book add column failure_stage    text;
alter table book add column failure_code     text;
alter table book add column failure_attempts smallint;
