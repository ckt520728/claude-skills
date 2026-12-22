'use client'

import { useEffect, useRef, useState } from 'react'
import type { Range } from '@/lib/structures/types'
import styles from './structures.module.css'

export const SCORED = '#d6336c'
export const ALIGNED = '#7048e8'
export type PaeSelection = { scored: Range; aligned: Range }

const MAX = 31.75
const ordered = (a: number, b: number): Range => ({ start: Math.min(a, b), end: Math.max(a, b) })

type Props = {
  pae: number[][]
  selection: PaeSelection | null
  onSelect(selection: PaeSelection | null): void
}

/** 橫軸為被評估殘基，縱軸為對齊基準殘基，與 AlphaFold DB 相同。 */
export default function PaePlot({ pae, selection, onSelect }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const anchor = useRef<[number, number] | null>(null)
  const [cell, setCell] = useState<[number, number] | null>(null)
  const n = pae.length

  useEffect(() => {
    const context = canvas.current!.getContext('2d')!
    const image = context.createImageData(n, n)
    pae.forEach((row, y) => row.forEach((value, x) => {
      const t = Math.min(1, value / MAX)
      const at = 4 * (y * n + x)
      // 深綠代表低誤差，漸層至近白色。
      image.data[at] = 0 + 245 * t
      image.data[at + 1] = 90 + 160 * t
      image.data[at + 2] = 50 + 195 * t
      image.data[at + 3] = 255
    }))
    context.putImageData(image, 0, 0)
  }, [pae, n])

  const locate = (event: React.PointerEvent): [number, number] => {
    const box = canvas.current!.getBoundingClientRect()
    const index = (offset: number, size: number) => Math.min(n, Math.max(1, Math.floor((offset / size) * n) + 1))
    return [index(event.clientX - box.left, box.width), index(event.clientY - box.top, box.height)]
  }
  const percent = (position: number) => `${(100 * position) / n}%`

  return (
    <div>
      <div className={styles.pae}>
        <span className={styles.paeY}>縱軸：對齊基準殘基</span>
        <div className={styles.paePlot}>
          <canvas
            ref={canvas} width={n} height={n} role="img" aria-label="PAE 殘基對預測誤差熱圖，可拖曳框選區域"
            onPointerDown={e => { e.currentTarget.setPointerCapture(e.pointerId); anchor.current = locate(e); onSelect(null) }}
            onPointerMove={e => {
              const at = locate(e)
              setCell(at)
              const from = anchor.current
              if (from && (from[0] !== at[0] || from[1] !== at[1])) {
                onSelect({ scored: ordered(from[0], at[0]), aligned: ordered(from[1], at[1]) })
              }
            }}
            onPointerUp={() => { anchor.current = null }}
            onPointerCancel={() => { anchor.current = null }}
            onPointerLeave={() => setCell(null)}
          />
          {selection && (
            <i className={styles.paeBox} style={{
              left: percent(selection.scored.start - 1), width: percent(selection.scored.end - selection.scored.start + 1),
              top: percent(selection.aligned.start - 1), height: percent(selection.aligned.end - selection.aligned.start + 1),
            }} />
          )}
        </div>
        <span className={styles.paeX}><b>1</b>橫軸：被評估殘基<b>{n}</b></span>
      </div>
      <div className={styles.paeKey}><span>0 Å</span><i /><span>31 Å</span></div>
      <p className={styles.readout} aria-live="off">
        {cell ? `殘基 ${cell[0]}，以殘基 ${cell[1]} 對齊時，預期誤差 ${pae[cell[1] - 1][cell[0] - 1]} Å` : '移到圖上查看誤差，拖曳框選可在 3D 圖標示對應區段。'}
      </p>
    </div>
  )
}
