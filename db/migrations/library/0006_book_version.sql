-- change counter of a book, raised by every transaction that changes what the player sees
-- (chapters, sentences, status; later audio). The read endpoints send it as ETag (D28, web-api.md §6).
alter table book add column version int not null default 0;
