'use client'

import dynamic from 'next/dynamic'
import { useEffect, useMemo, useRef, useState } from 'react'
import { BASE_PATH } from '@/lib/base-path'
import { loadStructure, normalizeAccession } from '@/lib/structures/afdb'
import { coverage, mapPeptides } from '@/lib/structures/peptides'
import { band, bandShares } from '@/lib/structures/plddt'
import type { StructureData, Target } from '@/lib/structures/types'
import type { CanvasHandle, Coloring, Mark, Shape } from './MolstarCanvas'
import PaePlot, { ALIGNED, SCORED, type PaeSelection } from './PaePlot'
import styles from './structures.module.css'

const MolstarCanvas = dynamic(() => import('./MolstarCanvas'), { ssr: false })

const SHAPES: [Shape, string][] = [['cartoon', '飄帶'], ['sticks', '原子'], ['surface', '表面']]
const COLORINGS: [Coloring, string][] = [['plddt', '預測信心'], ['secondary', '二級結構'], ['sequence', '序列順序']]
const PEPTIDE = '#0a8f5b'
const MUTED = '#cfd8dc'

type Props = { targets: Target[]; initialAccession: string; initialPeptides: string }

export default function StructureExplorer({ targets, initialAccession, initialPeptides }: Props) {
  const [accession, setAccession] = useState(initialAccession)
  const [query, setQuery] = useState('')
  const [queryError, setQueryError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<{ key: string; data?: StructureData; error?: string } | null>(null)
  const [shape, setShape] = useState<Shape>('cartoon')
  const [coloring, setColoring] = useState<Coloring>('plddt')
  const [spin, setSpin] = useState(false)
  const [onlyDomain, setOnlyDomain] = useState(false)
  const [peptideText, setPeptideText] = useState(initialPeptides)
  const [selection, setSelection] = useState<PaeSelection | null>(null)
  const [hovered, setHovered] = useState<number | null>(null)
  const [cursor, setCursor] = useState<number | null>(null)
  const [notice, setNotice] = useState('')
  const viewer = useRef<CanvasHandle>(null)

  const key = `${accession}:${attempt}`
  useEffect(() => {
    const abort = new AbortController()
    loadStructure(accession, abort.signal).then(
      data => setResult({ key, data }),
      error => { if (!abort.signal.aborted) setResult({ key, error: error.message }) },
    )
    return () => abort.abort()
  }, [accession, key])

  const current = result?.key === key ? result : null
  const data = current?.data
  // 切換蛋白時保留畫布，避免重建 WebGL 環境。
  const drawn = result?.data
  const target = targets.find(t => t.accession === accession)
  const domain = target?.domain && data && target.domain.end <= data.residues.length ? target.domain : null

  const matches = useMemo(() => (data ? mapPeptides(data.sequence, peptideText) : []), [data, peptideText])
  const marks = useMemo<Mark[]>(() => {
    if (!data) return []
    if (selection) {
      return [
        { start: 1, end: data.residues.length, color: MUTED },
        { ...selection.aligned, color: ALIGNED },
        { ...selection.scored, color: SCORED },
      ]
    }
    const found = matches.flatMap(m => m.ranges)
    if (!found.length) return []
    return [{ start: 1, end: data.residues.length, color: MUTED }, ...found.map(r => ({ ...r, color: PEPTIDE }))]
  }, [data, matches, selection])

  function choose(next: string) {
    if (next === accession) return
    setAccession(next)
    setSelection(null)
    setOnlyDomain(false)
    setHovered(null)
    setCursor(null)
    setPeptideText('')
    setNotice('')
    window.history.replaceState(null, '', `${BASE_PATH}/structures/?acc=${next}`)
  }

  function search(event: React.FormEvent) {
    event.preventDefault()
    const next = normalizeAccession(query)
    setQueryError(next ? '' : '請輸入 UniProt accession，例如 P05231')
    if (next) choose(next)
  }

  async function saveImage() {
    try {
      const link = document.createElement('a')
      link.href = await viewer.current!.image()
      link.download = `${data!.modelId}.png`
      link.click()
      setNotice('')
    } catch {
      setNotice('圖片尚未就緒，請稍後再試')
    }
  }

  const residue = data?.residues[(cursor ?? hovered ?? 0) - 1]

  return (
    <>
      <div className={styles.picker}>
        <div role="group" aria-label="選擇蛋白" className={styles.targets}>
          {targets.map(t => (
            <button key={t.accession} aria-pressed={t.accession === accession} onClick={() => choose(t.accession)}>
              <strong>{t.gene}</strong>
              <small>{t.direction ? `治療後${t.direction}` : t.accession}</small>
            </button>
          ))}
        </div>
        <form onSubmit={search}>
          <label htmlFor="accession">查看其他蛋白</label>
          <div>
            <input id="accession" value={query} onChange={e => setQuery(e.target.value)} placeholder="UniProt accession，例如 P05231" autoComplete="off" spellCheck={false} />
            <button>開啟</button>
          </div>
          <small role={queryError ? 'alert' : undefined}>{queryError || '只會把這組代號送到 AlphaFold DB 查詢。'}</small>
        </form>
      </div>

      <div className={styles.layout}>
        <section className={styles.viewer} aria-label="3D 結構">
          <div className={styles.toolbar}>
            <div role="group" aria-label="呈現方式" className={styles.segment}>
              {SHAPES.map(([value, label]) => <button key={value} aria-pressed={shape === value} onClick={() => setShape(value)}>{label}</button>)}
            </div>
            <label>配色
              <select value={coloring} onChange={e => setColoring(e.target.value as Coloring)}>
                {COLORINGS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            {domain && (
              <label className={styles.check}>
                <input type="checkbox" checked={onlyDomain} onChange={e => setOnlyDomain(e.target.checked)} />
                只看 PAE 推估區段 {domain.start}–{domain.end}
              </label>
            )}
          </div>

          <div className={styles.stage}>
            {drawn && (
              <MolstarCanvas
                ref={viewer} id={drawn.modelId} cif={drawn.cif} shape={shape} coloring={coloring}
                region={onlyDomain ? domain : null} marks={marks} spin={spin} cursor={cursor} onHover={setHovered}
              />
            )}
            {!current && <p className={styles.message} role="status">正在載入 {target?.gene ?? accession} 的結構…</p>}
            {current?.error && (
              <div className={styles.message} role="alert">
                <p>{current.error}</p>
                <button onClick={() => setAttempt(n => n + 1)}>再試一次</button>
              </div>
            )}
            {data && (
              <div className={styles.zoom}>
                <button aria-label="放大" onClick={() => viewer.current?.zoom(1.25)}>＋</button>
                <button aria-label="縮小" onClick={() => viewer.current?.zoom(0.8)}>−</button>
              </div>
            )}
          </div>

          <p className={styles.readout}>
            {residue
              ? <><b>{residue.aa}{residue.position}</b>　pLDDT {residue.plddt}（{band(residue.plddt).label}）</>
              : '拖曳旋轉，滾輪縮放，右鍵拖曳平移。移到結構上查看殘基。'}
          </p>

          <div className={styles.actions}>
            <button onClick={() => viewer.current?.reset()} disabled={!data}>重設視角</button>
            <button aria-pressed={spin} onClick={() => setSpin(!spin)} disabled={!data}>{spin ? '停止旋轉' : '自動旋轉'}</button>
            <button onClick={saveImage} disabled={!data}>下載圖片</button>
            {data && <a href={data.cifUrl} download>下載結構檔</a>}
          </div>
          {notice && <p role="alert">{notice}</p>}
        </section>

        <aside className={styles.info}>
          {data && (
            <>
              <h2>{data.name}</h2>
              <p className={styles.meta}>{data.gene}　{data.organism}</p>
              <dl>
                <div><dt>序列長度</dt><dd>{data.residues.length} aa</dd></div>
                <div><dt>全域 pLDDT</dt><dd>{data.globalPlddt}</dd></div>
                <div><dt>UniProt</dt><dd><a href={`https://www.uniprot.org/uniprotkb/${data.accession}/entry`}>{data.accession}</a></dd></div>
                <div><dt>模型</dt><dd><a href={`https://alphafold.ebi.ac.uk/entry/${data.accession}`}>{data.modelId} v{data.version}</a></dd></div>
              </dl>
              <h3>模型信心（pLDDT）</h3>
              <ul className={styles.legend}>
                {bandShares(data.residues).map(b => (
                  <li key={b.key}><i style={{ background: b.color }} />{b.label}<span>{b.range}</span><b>{b.percent.toFixed(1)}%</b></li>
                ))}
              </ul>
              <p>低於 50 的區段可能沒有固定形狀，不宜解讀。局部信心無法證明整體構形，也不代表檢體中的實際結構。</p>
              {target?.caveat && <p className={styles.caveat}>{target.caveat}</p>}
            </>
          )}
        </aside>
      </div>

      {data && (
        <>
          <section className={styles.panel}>
            <h2>序列上的信心分布</h2>
            <SequenceStrip data={data} marks={marks} current={cursor ?? hovered} onCursor={setCursor} />
          </section>

          <div className={styles.pair}>
            <section className={styles.panel}>
              <h2>區段的相對位置可信嗎？（PAE）</h2>
              {data.pae
                ? <PaePlot key={data.modelId} pae={data.pae} selection={selection} onSelect={setSelection} />
                : <p>這個模型沒有提供 PAE。</p>}
              {selection && (
                <div className={styles.selected}>
                  <span><i style={{ background: SCORED }} />{selection.scored.start}–{selection.scored.end}</span>
                  <span><i style={{ background: ALIGNED }} />{selection.aligned.start}–{selection.aligned.end}</span>
                  <button onClick={() => setSelection(null)}>清除框選</button>
                </div>
              )}
              <p>深綠代表兩個殘基的相對位置較可信。即使兩個區段各自的 pLDDT 都很高，若交會處顏色偏淺，它們之間的排列仍不能當真。</p>
            </section>

            <section className={styles.panel}>
              <h2>標示質譜偵測到的胜肽</h2>
              <label htmlFor="peptides">貼上胜肽序列，以逗號、空格或換行分隔</label>
              <textarea id="peptides" rows={4} value={peptideText} spellCheck={false}
                onChange={e => { setPeptideText(e.target.value); setSelection(null) }} />
              <button onClick={() => { setPeptideText(tryptic(data.sequence).join('\n')); setSelection(null) }}>填入示範胜肽</button>
              {matches.length > 0 && (
                <>
                  <p>序列覆蓋率 <b>{coverage(data.sequence.length, matches).toFixed(1)}%</b></p>
                  <ul className={styles.peptides}>
                    {matches.map(m => (
                      <li key={m.peptide} data-missing={!m.ranges.length}>
                        <code>{m.peptide}</code>
                        <span>{m.ranges.length ? m.ranges.map(r => `${r.start}–${r.end}`).join('、') : '不在這個蛋白的序列中'}</span>
                      </li>
                    ))}
                  </ul>
                </>
              )}
              <p>示範胜肽由序列依胰蛋白酶規則切出，不是實測結果。比對只看序列是否相符，不能取代蛋白鑑定。</p>
            </section>
          </div>
        </>
      )}
    </>
  )
}

/** 依胰蛋白酶規則切割，取前三條 8–25 個殘基的胜肽作為操作示範。 */
function tryptic(sequence: string) {
  return sequence.split(/(?<=[KR])(?!P)/).filter(p => p.length >= 8 && p.length <= 25).slice(0, 3)
}

function SequenceStrip({ data, marks, current, onCursor }: {
  data: StructureData
  marks: Mark[]
  current: number | null
  onCursor(position: number | null): void
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const n = data.residues.length

  useEffect(() => {
    const context = canvas.current!.getContext('2d')!
    context.clearRect(0, 0, n, 100)
    data.residues.forEach((r, i) => {
      context.fillStyle = band(r.plddt).color
      context.fillRect(i, 100 - r.plddt, 1, r.plddt)
    })
  }, [data, n])

  const highlighted = marks.filter(m => m.color !== MUTED)
  return (
    <div className={styles.strip}>
      <canvas ref={canvas} width={n} height={100} role="img" aria-label="每個殘基的 pLDDT 高度圖"
        onPointerMove={e => {
          const box = e.currentTarget.getBoundingClientRect()
          onCursor(Math.min(n, Math.max(1, Math.floor(((e.clientX - box.left) / box.width) * n) + 1)))
        }}
        onPointerLeave={() => onCursor(null)} />
      <div className={styles.track}>
        {highlighted.map((m, i) => (
          <i key={i} style={{ background: m.color, left: `${(100 * (m.start - 1)) / n}%`, width: `${(100 * (m.end - m.start + 1)) / n}%` }} />
        ))}
      </div>
      {current && <i className={styles.needle} style={{ left: `${(100 * (current - 0.5)) / n}%` }} />}
      <div className={styles.axis}><span>1</span><span>{n}</span></div>
    </div>
  )
}
