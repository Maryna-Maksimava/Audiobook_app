-- an attempt that was running when its book was deleted (book.deleted -> jobs cancelled)
alter table job_attempt drop constraint job_attempt_outcome_check;
alter table job_attempt add constraint job_attempt_outcome_check
    check (outcome in ('done', 'failed', 'expired', 'cancelled'));
