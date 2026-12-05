-- stages are extract -> annotate -> synth (ARCHITECTURE.md D25); 'analyse' was never used
alter table job drop constraint job_kind_check;
alter table job add constraint job_kind_check check (kind in ('extract', 'annotate', 'synth'));
