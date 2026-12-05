-- chapters arrive first (book.extracted), their sentences later, chapter by chapter (chapter.annotated)
alter table chapter add column text_ready boolean not null default false;
