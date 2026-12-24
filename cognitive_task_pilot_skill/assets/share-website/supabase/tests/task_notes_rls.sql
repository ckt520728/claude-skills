-- Permission test for task_notes. Paste into the SQL Editor, or run with psql. Everything is rolled back.
-- Success prints "task_notes permissions OK"; any failure raises an exception.
begin;

insert into auth.users (id, email) values
  ('00000000-0000-4000-8000-00000000000a', 'rls-test-a@example.invalid'),
  ('00000000-0000-4000-8000-00000000000b', 'rls-test-b@example.invalid');

do $$
declare
  a constant text := '{"sub":"00000000-0000-4000-8000-00000000000a","role":"authenticated","email":"rls-test-a@example.invalid"}';
  b constant text := '{"sub":"00000000-0000-4000-8000-00000000000b","role":"authenticated","email":"rls-test-b@example.invalid"}';
  n integer;
begin
  set local role authenticated;

  perform set_config('request.jwt.claims', a, true);
  insert into public.task_notes (task_id, body) values ('RLS-TEST', 'note from A');
  select count(*) into n from public.task_notes
    where task_id = 'RLS-TEST' and author_id = '00000000-0000-4000-8000-00000000000a' and author_email = 'rls-test-a@example.invalid';
  if n <> 1 then raise exception 'A cannot write or read their own note'; end if;

  perform set_config('request.jwt.claims', b, true);
  select count(*) into n from public.task_notes where task_id = 'RLS-TEST';
  if n <> 1 then raise exception 'B cannot read the shared note'; end if;
  delete from public.task_notes where task_id = 'RLS-TEST';
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'B deleted a note that belongs to A'; end if;

  begin
    insert into public.task_notes (task_id, body, author_id) values ('RLS-TEST', 'forged', '00000000-0000-4000-8000-00000000000a');
    raise exception 'B can forge the author' using errcode = 'P0002';
  exception when insufficient_privilege then null;
  end;
  begin
    update public.task_notes set body = 'changed' where task_id = 'RLS-TEST';
    raise exception 'members can edit notes' using errcode = 'P0002';
  exception when insufficient_privilege then null;
  end;

  set local role anon;
  perform set_config('request.jwt.claims', '{"role":"anon"}', true);
  begin
    perform count(*) from public.task_notes;
    raise exception 'signed-out visitors can read notes' using errcode = 'P0002';
  exception when insufficient_privilege then null;
  end;

  set local role authenticated;
  perform set_config('request.jwt.claims', a, true);
  delete from public.task_notes where task_id = 'RLS-TEST';
  get diagnostics n = row_count;
  if n <> 1 then raise exception 'A cannot delete their own note'; end if;
  reset role;
end $$;

select 'task_notes permissions OK' as result;
rollback;
