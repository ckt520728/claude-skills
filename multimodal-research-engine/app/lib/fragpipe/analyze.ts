import { adjustBH, finite, mean, median, quantile, tTestP, variance } from "./math.ts";
import type { Matrix, Sample } from "./types.ts";

export interface SampleQc { name: string; quantified: number; missing: number; q1: number; median: number; q3: number; low: number; high: number }

export function sampleQc(m: Matrix): SampleQc[] {
  return m.samples.map((name, c) => {
    const v = finite(m.values.map((r) => r[c]));
    return {
      name, quantified: v.length, missing: 1 - v.length / m.rows.length,
      low: quantile(v, 0.05), q1: quantile(v, 0.25), median: median(v), q3: quantile(v, 0.75), high: quantile(v, 0.95),
    };
  });
}

export const completeRows = (m: Matrix) => m.values.filter((r) => r.every(Number.isFinite)).length;

export interface Difference {
  index: string; gene: string; accession: string; psms: number | null;
  /** 實際進入計算的樣本數；配對時兩者相同 */
  nA: number; nB: number;
  log2fc: number; p: number; q: number;
}

/** 比較 A 減 B。非配對用 Welch t 檢定，配對用同受試者差值的 t 檢定，p 值以 BH 校正。 */
export function compare(m: Matrix, samples: Sample[], a: string, b: string, paired = false, minN = 3): Difference[] {
  if (a === b) throw new Error("請選擇兩個不同的組別。");
  const pick = (g: string) => samples.filter((s) => s.condition === g && m.samples.includes(s.name));
  const A = pick(a), B = pick(b);
  if (!A.length || !B.length) throw new Error("所選組別沒有樣本。");
  const at = (s: Sample) => m.samples.indexOf(s.name);
  let pairs: [number, number][] = [];
  if (paired) {
    for (const g of [A, B]) {
      const ids = g.map((s) => s.subject).filter(Boolean);
      if (new Set(ids).size !== ids.length) throw new Error("配對比較時，同一組內每位受試者只能有一個樣本。");
    }
    pairs = A.flatMap((s) => {
      const t = B.find((x) => s.subject !== "" && x.subject === s.subject);
      return t ? [[at(s), at(t)] as [number, number]] : [];
    });
    if (pairs.length < 2) throw new Error("找不到足夠的配對，請在樣本表填入相同的受試者編號。");
  }
  const out = m.rows.map((row, i): Difference => {
    const v = m.values[i];
    const base = { index: row.index, gene: row.gene, accession: row.accession, psms: row.psms, q: NaN };
    if (paired) {
      const d = finite(pairs.map(([x, y]) => v[x] - v[y]));
      const se = Math.sqrt(variance(d) / d.length);
      const fc = mean(d);
      return { ...base, nA: d.length, nB: d.length, log2fc: fc, p: d.length >= minN && se > 0 ? tTestP(fc / se, d.length - 1) : NaN };
    }
    const x = finite(A.map((s) => v[at(s)]));
    const y = finite(B.map((s) => v[at(s)]));
    const fc = mean(x) - mean(y);
    const ex = variance(x) / x.length, ey = variance(y) / y.length;
    const se = Math.sqrt(ex + ey);
    const df = (ex + ey) ** 2 / (ex ** 2 / (x.length - 1) + ey ** 2 / (y.length - 1));
    return { ...base, nA: x.length, nB: y.length, log2fc: fc, p: x.length >= minN && y.length >= minN && se > 0 ? tTestP(fc / se, df) : NaN };
  });
  adjustBH(out.map((d) => d.p)).forEach((q, i) => (out[i].q = q));
  return out.sort((x, y) => (Number.isFinite(x.p) ? x.p : 2) - (Number.isFinite(y.p) ? y.p : 2));
}

const cell = (v: unknown) => {
  if (v === null || v === undefined || (typeof v === "number" && !Number.isFinite(v))) return "";
  let s = String(v);
  // 避免試算表把文字當公式執行
  if (typeof v === "string" && /^[=+\-@\t]/.test(s)) s = "'" + s;
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};
const csv = (rows: unknown[][]) => "\uFEFF" + rows.map((r) => r.map(cell).join(",")).join("\r\n") + "\r\n";

export const matrixCsv = (m: Matrix) => csv([
  ["index", "gene", "accession", "psms", "max_probability", "log2_reference", ...m.samples],
  ...m.rows.map((r, i) => [r.index, r.gene, r.accession, r.psms, r.maxProb, r.reference, ...m.values[i]]),
]);

export const differenceCsv = (d: Difference[], a: string, b: string) => csv([
  ["index", "gene", "accession", "psms", `n_${a}`, `n_${b}`, `log2fc_${a}_minus_${b}`, "p", "p_adjusted_BH"],
  ...d.map((x) => [x.index, x.gene, x.accession, x.psms, x.nA, x.nB, x.log2fc, x.p, x.q]),
]);

/** 樣本為列、蛋白為欄的特徵表（ID、特徵、Label），供 PineBioML 或引擎的建模步驟使用。保留缺值，不在此插補。 */
export const featureCsv = (m: Matrix, samples: Sample[]) => csv([
  ["ID", ...m.rows.map((r) => r.index), "Label"],
  ...m.samples.map((name, c) => [name, ...m.values.map((r) => r[c]), samples.find((s) => s.name === name)?.condition ?? ""]),
]);
