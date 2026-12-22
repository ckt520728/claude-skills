-- 3D 結構頁的蛋白目錄。只放公開的 UniProt accession 與文獻摘要，請勿存入受試者資料。
create table if not exists public.structure_targets (
  accession text primary key check (accession ~ '^[A-Z0-9]{6,10}$'),
  gene text not null,
  name text not null,
  direction text check (direction in ('上升', '下降')),
  caveat text,
  domain_start integer check (domain_start >= 1),
  domain_end integer,
  sort_order integer not null default 100,
  created_at timestamptz not null default now(),
  check ((domain_start is null) = (domain_end is null)),
  check (domain_end >= domain_start)
);

-- 任何人可讀，網站端不能寫入。新增蛋白請從 Supabase 的 Table Editor 操作。
alter table public.structure_targets enable row level security;

drop policy if exists "structure_targets are publicly readable" on public.structure_targets;
create policy "structure_targets are publicly readable"
  on public.structure_targets for select
  to anon, authenticated
  using (true);

grant select on public.structure_targets to anon, authenticated;

insert into public.structure_targets
  (accession, gene, name, direction, caveat, domain_start, domain_end, sort_order)
values
  ('P26022', 'PTX3', 'Pentraxin-related protein PTX3', '下降', 'PTX3 可形成雙硫鍵連接的同源八聚體。這裡只顯示一條鏈，無法由此判定血清中的完整八聚體構形。', 175, 381, 1),
  ('O95750', 'FGF19', 'Fibroblast growth factor 19', '上升', 'FGF19 可與 FGF 受體及輔受體交互作用。這裡只顯示單鏈，不包含受體複合體。', 51, 170, 2),
  ('Q16552', 'IL17A', 'Interleukin-17A', '上升', 'IL-17A 可形成同源二聚體。這裡只顯示一條鏈，無法由此推定二聚體界面。', 53, 125, 3)
on conflict (accession) do nothing;
