-- Shared notes, one thread per task. Members read everything and delete only their own notes.
-- "authenticated" means "member" only while self sign-up and anonymous sign-ins are switched off.
create table public.task_notes (
  id uuid primary key default gen_random_uuid(),
  task_id text not null check (task_id ~ '^[A-Za-z0-9_-]{1,32}$'),
  body text not null check (char_length(btrim(body)) between 1 and 4000),
  author_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  author_email text not null default (auth.jwt() ->> 'email'),
  created_at timestamptz not null default now()
);

create index task_notes_task_idx on public.task_notes (task_id, created_at);
create index task_notes_author_idx on public.task_notes (author_id);

alter table public.task_notes enable row level security;

create policy "members read notes" on public.task_notes
  for select to authenticated using (true);
create policy "members write as themselves" on public.task_notes
  for insert to authenticated
  with check (author_id = (select auth.uid()) and author_email = (select auth.jwt() ->> 'email'));
create policy "members delete own notes" on public.task_notes
  for delete to authenticated using (author_id = (select auth.uid()));

-- Column grants keep author and time under the database's control. No policy or grant allows UPDATE.
revoke all on public.task_notes from anon, authenticated;
grant select, delete on public.task_notes to authenticated;
grant insert (task_id, body) on public.task_notes to authenticated;
