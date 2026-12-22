export type Range = { start: number; end: number }

/** 內附或存於 Supabase 的蛋白目錄項目。文獻欄位可留空。 */
export type Target = {
  accession: string
  gene: string
  name: string
  direction: '上升' | '下降' | null
  caveat: string | null
  domain: Range | null
}

export type Residue = { position: number; aa: string; plddt: number }

export type StructureData = {
  accession: string
  gene: string
  name: string
  organism: string
  modelId: string
  version: number
  sequence: string
  globalPlddt: number
  residues: Residue[]
  cif: string
  /** 列為對齊基準殘基，欄為被評估殘基，單位 Å。 */
  pae: number[][] | null
  origin: 'bundled' | 'afdb'
  cifUrl: string
}
