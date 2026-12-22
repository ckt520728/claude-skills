"use client";

import { useState, type PointerEvent, type ReactNode } from "react";
import type { Difference, SampleQc } from "@/lib/fragpipe/analyze";
import type { Sample } from "@/lib/fragpipe/types";
import s from "./fragpipe.module.css";

const INK = "#49636a";
const GRID = "#e3eae8";
const NEUTRAL = "#a9b7b5";
export const UP = "#ec4647";
export const DOWN = "#257de0";
const GROUPS = ["#257de0", "#f47230", "#00b894"];

/** 組別依首次出現順序固定配色，第四組以後併為灰色 */
export const groupColor = (groups: string[], g: string) => (g ? GROUPS[groups.indexOf(g)] : undefined) ?? NEUTRAL;

export function ticks(lo: number, hi: number, n = 5): number[] {
  const raw = (hi - lo) / n || 1;
  const base = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((k) => k * base).find((k) => k >= raw)!;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}

interface Tip { x: number; y: number; body: ReactNode }

function Frame({ width, height, label, tip, children, onMove, onLeave }: {
  width: number; height: number; label: string; tip: Tip | null; children: ReactNode;
  onMove?: (x: number, y: number) => void; onLeave: () => void;
}) {
  const move = (e: PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    onMove?.(((e.clientX - r.left) / r.width) * width, ((e.clientY - r.top) / r.height) * height);
  };
  return (
    <div className={s.frame}>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label} onPointerMove={move} onPointerDown={move} onPointerLeave={onLeave}>{children}</svg>
      {tip && (
        <div className={s.tip} style={{ left: `${(tip.x / width) * 100}%`, top: `${(tip.y / height) * 100}%`, transform: `translate(${tip.x > width / 2 ? "calc(-100% - 12px)" : "12px"}, -50%)` }}>{tip.body}</div>
      )}
    </div>
  );
}

export function Legend({ items }: { items: { color: string; label: string }[] }) {
  return <ul className={s.legend}>{items.map((i) => <li key={i.label}><i style={{ background: i.color }} />{i.label}</li>)}</ul>;
}

/** 每個樣本的分布：線為 5–95 百分位，盒為四分位，白線為中位數 */
export function SampleBoxes({ qc, samples, groups, unit }: { qc: SampleQc[]; samples: Sample[]; groups: string[]; unit: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 560, row = 22, top = 8, left = 118, H = top + qc.length * row + 40;
  const lo = Math.min(...qc.map((q) => q.low)), hi = Math.max(...qc.map((q) => q.high));
  const pad = (hi - lo) * 0.04 || 1;
  const x = (v: number) => left + ((v - lo + pad) / (hi - lo + 2 * pad)) * (W - left - 14);
  const y = (i: number) => top + i * row + row / 2;
  const q = hover === null ? null : qc[hover];
  return (
    <Frame width={W} height={H} label="各樣本數值分布" onLeave={() => setHover(null)}
      onMove={(_, py) => { const i = Math.floor((py - top) / row); setHover(i >= 0 && i < qc.length ? i : null); }}
      tip={q && hover !== null ? { x: x(q.median), y: y(hover), body: <><b>{q.name}</b><span>中位數 {q.median.toFixed(2)}</span><span>四分位 {q.q1.toFixed(2)} 至 {q.q3.toFixed(2)}</span><span>有定量 {q.quantified.toLocaleString()} 項，缺失 {(q.missing * 100).toFixed(1)}%</span></> } : null}>
      {ticks(lo - pad, hi + pad).map((t) => (
        <g key={t}><line x1={x(t)} x2={x(t)} y1={top} y2={H - 38} stroke={GRID} /><text x={x(t)} y={H - 22} textAnchor="middle" fontSize="12" fill={INK}>{t}</text></g>
      ))}
      <text x={(left + W) / 2} y={H - 5} textAnchor="middle" fontSize="12" fill={INK}>{unit}</text>
      {qc.map((v, i) => {
        const color = groupColor(groups, samples.find((k) => k.name === v.name)?.condition ?? "");
        return (
          <g key={v.name} opacity={hover === null || hover === i ? 1 : 0.45}>
            <text x={left - 8} y={y(i) + 4} textAnchor="end" fontSize="12" fill={INK}>{v.name.length > 15 ? v.name.slice(0, 14) + "…" : v.name}</text>
            {v.quantified > 0 && <>
              <line x1={x(v.low)} x2={x(v.high)} y1={y(i)} y2={y(i)} stroke={color} strokeWidth="2" />
              <rect x={x(v.q1)} y={y(i) - 6} width={Math.max(2, x(v.q3) - x(v.q1))} height="12" rx="3" fill={color} />
              <line x1={x(v.median)} x2={x(v.median)} y1={y(i) - 6} y2={y(i) + 6} stroke="#fff" strokeWidth="2" />
            </>}
          </g>
        );
      })}
    </Frame>
  );
}

const SHAPES = ["圓", "方", "三角"];
function Mark({ shape, x, y, color, active }: { shape: number; x: number; y: number; color: string; active: boolean }) {
  const r = active ? 8 : 6;
  const p = { fill: color, stroke: "#fff", strokeWidth: 2 };
  if (shape === 1) return <rect x={x - r} y={y - r} width={2 * r} height={2 * r} {...p} />;
  if (shape === 2) return <path d={`M${x} ${y - r - 1}l${r + 1} ${2 * r}h${-2 * r - 2}z`} {...p} />;
  return <circle cx={x} cy={y} r={r} {...p} />;
}

export function PcaPlot({ points, explained, samples, groups }: { points: [number, number][]; explained: [number, number]; samples: Sample[]; groups: string[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 560, H = 380, L = 50, B = 44, T = 10, R = 12;
  const span = (k: 0 | 1): [number, number] => {
    const v = points.map((p) => p[k]);
    const a = Math.min(...v), b = Math.max(...v), pad = (b - a) * 0.1 || 1;
    return [a - pad, b + pad];
  };
  const [x0, x1] = span(0), [y0, y1] = span(1);
  const x = (v: number) => L + ((v - x0) / (x1 - x0)) * (W - L - R);
  const y = (v: number) => H - B - ((v - y0) / (y1 - y0)) * (H - B - T);
  const plexes = [...new Set(samples.map((k) => k.plex))];
  const shape = (p: string) => (plexes.length <= 3 ? plexes.indexOf(p) : 0);
  const share = (v: number) => (Number.isFinite(v) ? `（${(v * 100).toFixed(0)}%）` : "");
  const h = hover === null ? null : samples[hover];
  return (
    <>
      <Frame width={W} height={H} label="樣本主成分分析" onLeave={() => setHover(null)}
        onMove={(px, py) => {
          let best = 30, at: number | null = null;
          points.forEach((p, i) => { const d = Math.hypot(x(p[0]) - px, y(p[1]) - py); if (d < best) { best = d; at = i; } });
          setHover(at);
        }}
        tip={h && hover !== null ? { x: x(points[hover][0]), y: y(points[hover][1]), body: <><b>{h.name}</b><span>{h.condition || "未分組"}{h.plex && `，${h.plex}`}</span></> } : null}>
        {ticks(y0, y1).map((t) => <g key={t}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke={GRID} /><text x={L - 7} y={y(t) + 4} textAnchor="end" fontSize="12" fill={INK}>{t}</text></g>)}
        {ticks(x0, x1).map((t) => <text key={t} x={x(t)} y={H - B + 17} textAnchor="middle" fontSize="12" fill={INK}>{t}</text>)}
        <text x={(L + W) / 2} y={H - 6} textAnchor="middle" fontSize="12" fill={INK}>PC1{share(explained[0])}</text>
        <text transform={`translate(13 ${H / 2 - 15}) rotate(-90)`} textAnchor="middle" fontSize="12" fill={INK}>PC2{share(explained[1])}</text>
        {points.map((p, i) => <Mark key={samples[i].name} shape={shape(samples[i].plex)} x={x(p[0])} y={y(p[1])} color={groupColor(groups, samples[i].condition)} active={hover === i} />)}
      </Frame>
      {plexes.length > 1 && plexes.length <= 3 && <p className={s.note}>形狀代表 plex：{plexes.map((p, i) => `${SHAPES[i]}為 ${p || "未標示"}`).join("，")}。</p>}
    </>
  );
}

export function Volcano({ data, a, b, minFc, maxQ, chosen, onChoose }: {
  data: Difference[]; a: string; b: string; minFc: number; maxQ: number; chosen: string | null; onChoose: (index: string) => void;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const pts = data.filter((d) => Number.isFinite(d.p) && Number.isFinite(d.log2fc));
  const W = 640, H = 400, L = 50, B = 44, T = 14, R = 12;
  const m = Math.max(minFc * 1.4, ...pts.map((d) => Math.abs(d.log2fc))) * 1.06;
  const logs = pts.map((d) => -Math.log10(Math.max(d.p, 1e-300)));
  const top = Math.max(2, ...logs) * 1.06;
  const x = (v: number) => L + ((v + m) / (2 * m)) * (W - L - R);
  const y = (v: number) => H - B - (v / top) * (H - B - T);
  const hit = (d: Difference) => d.q < maxQ && Math.abs(d.log2fc) >= minFc;
  const hits = pts.map((d, i) => ({ d, i })).filter(({ d }) => hit(d));
  // 只標最顯著的幾個，並避免文字互相重疊
  const placed: { x: number; y: number }[] = [];
  const labels = hits.slice(0, 14).filter(({ d, i }) => {
    const p = { x: x(d.log2fc), y: y(logs[i]) };
    if (placed.some((k) => Math.abs(k.x - p.x) < 62 && Math.abs(k.y - p.y) < 15)) return false;
    placed.push(p);
    return true;
  }).slice(0, 9);
  const h = hover === null ? null : pts[hover];
  const near = (px: number, py: number) => {
    let best = 16, at: number | null = null;
    pts.forEach((d, i) => { const k = Math.hypot(x(d.log2fc) - px, y(logs[i]) - py); if (k < best) { best = k; at = i; } });
    return at;
  };
  return (
    <div onClick={() => h && onChoose(h.index)}>
      <Frame width={W} height={H} label={`${a} 與 ${b} 的差異火山圖`} onLeave={() => setHover(null)} onMove={(px, py) => setHover(near(px, py))}
        tip={h && hover !== null ? { x: x(h.log2fc), y: y(logs[hover]), body: <><b>{h.gene || h.index}</b><span>log2 差值 {h.log2fc.toFixed(2)}</span><span>校正後 p {pText(h.q)}</span><span>n = {h.nA}、{h.nB}</span></> } : null}>
        {ticks(0, top).map((t) => <g key={t}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke={GRID} /><text x={L - 7} y={y(t) + 4} textAnchor="end" fontSize="12" fill={INK}>{t}</text></g>)}
        {ticks(-m, m, 7).map((t) => <text key={t} x={x(t)} y={H - B + 17} textAnchor="middle" fontSize="12" fill={INK}>{t}</text>)}
        {minFc > 0 && [-minFc, minFc].map((v) => <line key={v} x1={x(v)} x2={x(v)} y1={T} y2={H - B} stroke={INK} strokeWidth="1.5" strokeDasharray="6 4" />)}
        <text x={(L + W) / 2} y={H - 6} textAnchor="middle" fontSize="12" fill={INK}>log2 差值（{a} 減 {b}），虛線為 ±{minFc}</text>
        <text transform={`translate(13 ${H / 2 - 15}) rotate(-90)`} textAnchor="middle" fontSize="12" fill={INK}>−log10 p</text>
        <path d={pts.map((d, i) => (hit(d) ? "" : `M${x(d.log2fc).toFixed(1)} ${y(logs[i]).toFixed(1)}h0`)).join("")} stroke={NEUTRAL} strokeWidth="7" strokeLinecap="round" opacity="0.65" />
        {hits.map(({ d, i }) => <circle key={d.index} cx={x(d.log2fc)} cy={y(logs[i])} r="5" fill={d.log2fc > 0 ? UP : DOWN} stroke="#fff" strokeWidth="1.5" />)}
        {labels.map(({ d, i }) => {
          const right = x(d.log2fc) > W - 80;
          return <text key={d.index} x={x(d.log2fc) + (right ? -9 : 9)} y={y(logs[i]) + 4} textAnchor={right ? "end" : "start"} fontSize="12" fill="#173541">{(d.gene || d.index).slice(0, 14)}</text>;
        })}
        {[h?.index, chosen].map((k, n) => { const i = pts.findIndex((d) => d.index === k); return i < 0 ? null : <circle key={n} cx={x(pts[i].log2fc)} cy={y(logs[i])} r="9" fill="none" stroke="#173541" strokeWidth="2" />; })}
      </Frame>
    </div>
  );
}

export const pText = (p: number) => (!Number.isFinite(p) ? "無法計算" : p < 0.001 ? p.toExponential(1) : p.toFixed(3));
