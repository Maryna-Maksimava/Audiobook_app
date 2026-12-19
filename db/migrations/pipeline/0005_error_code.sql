-- why a job failed, as a code the user can be told about (web-api.md §4 `failure`):
-- no_text_layer, bad_file, type_not_supported, lease_expired, internal
alter table job add column error_code text;
