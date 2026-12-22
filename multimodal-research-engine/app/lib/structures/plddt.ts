import type { Residue } from './types.ts'

// 顏色與界線沿用 AlphaFold DB 及 Mol* 的 pLDDT 配色，讓序列條與 3D 圖一致。
export const BANDS = [
  { key: 'very-high', label: '很高', range: '> 90', color: '#0053d6' },
  { key: 'confident', label: '高', range: '70–90', color: '#65cbf3' },
  { key: 'low', label: '低', range: '50–70', color: '#ffdb13' },
  { key: 'very-low', label: '很低', range: '< 50', color: '#ff7d45' },
] as const

export function band(score: number) {
  if (score > 90) return BANDS[0]
  if (score > 70) return BANDS[1]
  if (score > 50) return BANDS[2]
  return BANDS[3]
}

export function bandShares(residues: Residue[]) {
  return BANDS.map(b => ({
    ...b,
    count: residues.filter(r => band(r.plddt) === b).length,
  })).map(b => ({ ...b, percent: residues.length ? (100 * b.count) / residues.length : 0 }))
}
