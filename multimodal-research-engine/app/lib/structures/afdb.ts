import { BASE_PATH } from '../base-path.ts'
import { readResidues } from './cif.ts'
import type { StructureData } from './types.ts'

const HOST = 'https://alphafold.ebi.ac.uk'
/** 內附於 public/structures 的模型，可離線使用。 */
export const BUNDLED = ['P26022', 'O95750', 'Q16552']

// UniProt 官方公布的 accession 格式。
const ACCESSION = /^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})$/

export function normalizeAccession(raw: string): string | null {
  const value = raw.trim().toUpperCase()
  return ACCESSION.test(value) ? value : null
}

type Metadata = {
  uniprotAccession: string
  uniprotDescription: string
  gene?: string
  organismScientificName?: string
  modelEntityId: string
  latestVersion: number
  sequence: string
  sequenceStart: number
  globalMetricValue: number
  cifUrl: string
  paeDocUrl?: string
}

async function get(url: string, signal?: AbortSignal): Promise<Response> {
  let response: Response
  try {
    response = await fetch(url, { signal })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new Error('無法連線至 AlphaFold DB，請檢查網路後再試')
  }
  if (response.status === 404) throw new Error('AlphaFold DB 沒有這個蛋白的模型')
  if (!response.ok) throw new Error(`讀取結構失敗（HTTP ${response.status}）`)
  return response
}

function trusted(url: string): string {
  if (new URL(url).origin !== HOST) throw new Error('AlphaFold DB 回傳了非預期的檔案網址')
  return url
}

export async function loadStructure(accession: string, signal?: AbortSignal): Promise<StructureData> {
  const bundled = BUNDLED.includes(accession)
  let meta: Metadata
  let cifUrl: string
  let paeUrl: string | undefined

  if (bundled) {
    const base = `${BASE_PATH}/structures/AF-${accession}-F1`
    meta = await (await get(`${base}-metadata.json`, signal)).json()
    cifUrl = `${base}-model_v${meta.latestVersion}.cif`
    paeUrl = `${base}-predicted_aligned_error_v${meta.latestVersion}.json`
  } else {
    const entries: Metadata[] = await (await get(`${HOST}/api/prediction/${accession}`, signal)).json()
    const entry = entries.find(e => e.uniprotAccession === accession && e.sequenceStart === 1)
    if (!entry) throw new Error('AlphaFold DB 沒有這個蛋白的單鏈模型')
    meta = entry
    cifUrl = trusted(meta.cifUrl)
    paeUrl = meta.paeDocUrl && trusted(meta.paeDocUrl)
  }

  const [cif, pae] = await Promise.all([
    get(cifUrl, signal).then(r => r.text()),
    paeUrl ? get(paeUrl, signal).then(r => r.json()).then(d => d[0].predicted_aligned_error as number[][]) : null,
  ])
  const residues = readResidues(cif)
  if (residues.map(r => r.aa).join('') !== meta.sequence) throw new Error('結構檔與資料庫序列不一致，已停止顯示')
  if (pae && (pae.length !== residues.length || pae.some(row => row.length !== residues.length))) {
    throw new Error('PAE 與序列長度不一致，已停止顯示')
  }

  return {
    accession,
    gene: meta.gene ?? '',
    name: meta.uniprotDescription,
    organism: meta.organismScientificName ?? '',
    modelId: meta.modelEntityId,
    version: meta.latestVersion,
    sequence: meta.sequence,
    globalPlddt: meta.globalMetricValue,
    residues,
    cif,
    pae,
    origin: bundled ? 'bundled' : 'afdb',
    cifUrl,
  }
}
