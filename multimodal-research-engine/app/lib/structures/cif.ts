import type { Residue } from './types.ts'

const ONE_LETTER: Record<string, string> = {
  ALA: 'A', ARG: 'R', ASN: 'N', ASP: 'D', CYS: 'C', GLN: 'Q', GLU: 'E', GLY: 'G', HIS: 'H', ILE: 'I',
  LEU: 'L', LYS: 'K', MET: 'M', PHE: 'F', PRO: 'P', SER: 'S', THR: 'T', TRP: 'W', TYR: 'Y', VAL: 'V',
}

/** 從 AlphaFold DB 的 mmCIF 讀出每個殘基的 Cα，B-factor 欄即 pLDDT。 */
export function readResidues(cif: string): Residue[] {
  const lines = cif.split(/\r?\n/)
  const first = lines.findIndex(line => line.startsWith('_atom_site.'))
  if (first < 0) throw new Error('結構檔缺少原子座標')

  const columns: string[] = []
  let i = first
  for (; lines[i]?.startsWith('_atom_site.'); i++) columns.push(lines[i].trim().slice('_atom_site.'.length))

  const at = (name: string) => {
    const index = columns.indexOf(name)
    if (index < 0) throw new Error(`結構檔缺少欄位 ${name}`)
    return index
  }
  const atom = at('label_atom_id')
  const comp = at('label_comp_id')
  const seq = at('label_seq_id')
  const score = at('B_iso_or_equiv')

  const residues: Residue[] = []
  for (; lines[i]?.startsWith('ATOM'); i++) {
    const cells = lines[i].trim().split(/\s+/)
    if (cells[atom] !== 'CA') continue
    const residue = { position: Number(cells[seq]), aa: ONE_LETTER[cells[comp]] ?? 'X', plddt: Number(cells[score]) }
    if (!Number.isInteger(residue.position) || !Number.isFinite(residue.plddt)) throw new Error('結構檔的殘基資料無法讀取')
    residues.push(residue)
  }
  if (!residues.length) throw new Error('結構檔沒有可顯示的殘基')
  return residues
}
