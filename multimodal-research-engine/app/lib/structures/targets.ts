import { supabase } from '../supabase.ts'
import { normalizeAccession } from './afdb.ts'
import type { Target } from './types.ts'

/** 內附目錄，內容與前一版 RA 報告相同。Supabase 未設定或無法連線時使用。 */
export const DEFAULT_TARGETS: Target[] = [
  {
    accession: 'P26022', gene: 'PTX3', name: 'Pentraxin-related protein PTX3', direction: '下降',
    caveat: 'PTX3 可形成雙硫鍵連接的同源八聚體。這裡只顯示一條鏈，無法由此判定血清中的完整八聚體構形。',
    domain: { start: 175, end: 381 },
  },
  {
    accession: 'O95750', gene: 'FGF19', name: 'Fibroblast growth factor 19', direction: '上升',
    caveat: 'FGF19 可與 FGF 受體及輔受體交互作用。這裡只顯示單鏈，不包含受體複合體。',
    domain: { start: 51, end: 170 },
  },
  {
    accession: 'Q16552', gene: 'IL17A', name: 'Interleukin-17A', direction: '上升',
    caveat: 'IL-17A 可形成同源二聚體。這裡只顯示一條鏈，無法由此推定二聚體界面。',
    domain: { start: 53, end: 125 },
  },
]

type Row = {
  accession: string
  gene: string
  name: string
  direction: Target['direction']
  caveat: string | null
  domain_start: number | null
  domain_end: number | null
}

export async function getTargets(): Promise<{ targets: Target[]; source: 'supabase' | 'bundled' }> {
  const client = supabase()
  if (client) {
    const { data, error } = await client
      .from('structure_targets')
      .select('accession,gene,name,direction,caveat,domain_start,domain_end')
      .order('sort_order')
      .returns<Row[]>()
    if (error) console.error('讀取 structure_targets 失敗，改用內附目錄：', error.message)
    const targets = (data ?? [])
      .filter(row => normalizeAccession(row.accession))
      .map(({ domain_start, domain_end, ...row }) => ({
        ...row,
        domain: domain_start != null && domain_end != null ? { start: domain_start, end: domain_end } : null,
      }))
    if (targets.length) return { targets, source: 'supabase' }
  }
  return { targets: DEFAULT_TARGETS, source: 'bundled' }
}
