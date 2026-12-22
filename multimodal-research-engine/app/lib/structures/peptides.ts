import type { Range } from './types.ts'

export type PeptideMatch = { peptide: string; ranges: Range[] }

/** 取出胜肽的胺基酸序列。支援 FragPipe 的 M[15.9949]、n[42.0106] 等修飾標記與前後鄰接殘基。 */
export function cleanPeptide(raw: string): string {
  let text = raw.trim().replace(/[([][^\])]*[\])]/g, '')
  const flanked = text.match(/^[A-Z-]\.(.+)\.[A-Z-]$/)
  if (flanked) text = flanked[1]
  return text.replace(/^n/, '').replace(/c$/, '').toUpperCase()
}

/** 列出每條胜肽在序列上的所有位置，含重疊位置，座標從 1 起算。 */
export function mapPeptides(sequence: string, input: string): PeptideMatch[] {
  const peptides = [...new Set(input.split(/[\s,;，、；]+/).map(cleanPeptide).filter(Boolean))]
  return peptides.map(peptide => {
    const ranges: Range[] = []
    if (/^[A-Z]+$/.test(peptide)) {
      for (let at = sequence.indexOf(peptide); at >= 0; at = sequence.indexOf(peptide, at + 1)) {
        ranges.push({ start: at + 1, end: at + peptide.length })
      }
    }
    return { peptide, ranges }
  })
}

/** 覆蓋率以殘基聯集計算，重疊胜肽不重複計數。 */
export function coverage(length: number, matches: PeptideMatch[]): number {
  const covered = new Set<number>()
  for (const { ranges } of matches) {
    for (const { start, end } of ranges) for (let p = start; p <= end; p++) covered.add(p)
  }
  return length ? (100 * covered.size) / length : 0
}
