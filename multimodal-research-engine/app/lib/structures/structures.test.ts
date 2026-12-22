import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { BUNDLED, loadStructure, normalizeAccession } from './afdb.ts'
import { readResidues } from './cif.ts'
import { cleanPeptide, coverage, mapPeptides } from './peptides.ts'
import { band, bandShares } from './plddt.ts'
import { DEFAULT_TARGETS } from './targets.ts'

const file = (name: string) => new URL(`../../public/structures/${name}`, import.meta.url)

// 前一版 Python 引擎 evidence/ra-jak 的已核對數值，作為獨立預期值。
const EXPECTED = {
  P26022: { residues: 381, mean: 76.7194, below50: 62, above90: 182, sha: '89bd531eccb8555a7f57105b284ca31e91805ecefe045239ef51ffaff0c24d4e' },
  O95750: { residues: 216, mean: 79.8281, below50: 12, above90: 115, sha: 'e4e25460bd8114cee1131b811af383d5e8e31dfd362ec4c0bb7f7693b7c28775' },
  Q16552: { residues: 155, mean: 84.3417, below50: 2, above90: 76, sha: '8a2315a65c5f5e536aaf4282949f7c2cfa602a01f252ca17f1045b0d7c62b4ed' },
}

for (const [accession, want] of Object.entries(EXPECTED)) {
  test(`${accession} 與原 Python 引擎的結果一致`, () => {
    const bytes = readFileSync(file(`AF-${accession}-F1-model_v6.cif`))
    assert.equal(createHash('sha256').update(bytes).digest('hex'), want.sha)
    const residues = readResidues(bytes.toString('utf8'))
    assert.equal(residues.length, want.residues)
    const mean = residues.reduce((sum, r) => sum + r.plddt, 0) / residues.length
    assert.ok(Math.abs(mean - want.mean) < 1e-3)
    assert.equal(residues.filter(r => r.plddt < 50).length, want.below50)
    assert.equal(bandShares(residues)[0].count, want.above90)
    assert.equal(bandShares(residues).reduce((sum, b) => sum + b.count, 0), want.residues)
  })
}

test('loadStructure 讀取內附檔案並核對序列與 PAE', async t => {
  t.mock.method(globalThis, 'fetch', async (url: string) => new Response(readFileSync(file(url.split('/').pop()!))))
  for (const accession of BUNDLED) {
    const d = await loadStructure(accession)
    assert.equal(d.pae?.length, d.sequence.length)
    assert.equal(d.origin, 'bundled')
  }
})

test('loadStructure 拒絕非 AlphaFold DB 的檔案網址', async t => {
  const meta = JSON.parse(readFileSync(file('AF-Q16552-F1-metadata.json'), 'utf8'))
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json([{ ...meta, uniprotAccession: 'P01308', cifUrl: 'https://example.com/x.cif' }]))
  await assert.rejects(loadStructure('P01308'), /非預期/)
})

test('loadStructure 說明查無模型', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response('', { status: 404 }))
  await assert.rejects(loadStructure('P01308'), /沒有這個蛋白/)
})

test('accession 格式', () => {
  assert.equal(normalizeAccession(' p26022 '), 'P26022')
  assert.equal(normalizeAccession('A0A024R1R8'), 'A0A024R1R8')
  for (const bad of ['', 'PTX3', '../secret', 'P26022/..']) assert.equal(normalizeAccession(bad), null)
})

test('pLDDT 分級界線', () => {
  assert.deepEqual([90.1, 90, 70.1, 70, 50.1, 50].map(s => band(s).key),
    ['very-high', 'confident', 'confident', 'low', 'low', 'very-low'])
})

test('胜肽定位', () => {
  assert.equal(cleanPeptide('K.AC[57.0215]DEM[15.9949]K.R'), 'ACDEMK')
  assert.equal(cleanPeptide('n[42.0106]PEPTIDE'), 'PEPTIDE')
  const matches = mapPeptides('AAABCDE', 'AA, BCD\nBCD ZZZ')
  assert.deepEqual(matches, [
    { peptide: 'AA', ranges: [{ start: 1, end: 2 }, { start: 2, end: 3 }] },
    { peptide: 'BCD', ranges: [{ start: 4, end: 6 }] },
    { peptide: 'ZZZ', ranges: [] },
  ])
  assert.ok(Math.abs(coverage(7, matches) - 600 / 7) < 1e-9)
})

test('內附目錄的區段在序列範圍內', () => {
  for (const t of DEFAULT_TARGETS) {
    const n = EXPECTED[t.accession as keyof typeof EXPECTED].residues
    assert.ok(t.domain && t.domain.start >= 1 && t.domain.end <= n)
  }
})
