export const finite = (x: number[]) => x.filter(Number.isFinite);

export function quantile(x: number[], p: number): number {
  const a = finite(x).sort((m, n) => m - n);
  if (!a.length) return NaN;
  const h = (a.length - 1) * p;
  const lo = Math.floor(h);
  return a[lo] + (h - lo) * ((a[lo + 1] ?? a[lo]) - a[lo]);
}
export const median = (x: number[]) => quantile(x, 0.5);

export function mean(x: number[]): number {
  const a = finite(x);
  return a.length ? a.reduce((s, v) => s + v, 0) / a.length : NaN;
}

export function variance(x: number[]): number {
  const a = finite(x);
  if (a.length < 2) return NaN;
  const m = mean(a);
  return a.reduce((s, v) => s + (v - m) ** 2, 0) / (a.length - 1);
}

/** 依權重取中位數：累積權重首次超過一半時的值。 */
export function weightedMedian(x: number[], w: number[]): number {
  const a = x.map((v, i) => [v, w[i]]).filter(([v, k]) => Number.isFinite(v) && k > 0);
  if (!a.length) return median(x);
  a.sort((m, n) => m[0] - n[0]);
  const total = a.reduce((s, [, k]) => s + k, 0);
  let seen = 0;
  for (const [v, k] of a) {
    seen += k;
    if (seen > total / 2) return v;
  }
  return a[a.length - 1][0];
}

function logGamma(z: number): number {
  const c = [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, 1.208650973866179e-3, -5.395239384953e-6];
  let s = 1.000000000190015;
  for (let i = 0; i < 6; i++) s += c[i] / (z + 1 + i);
  return -(z + 5.5) + (z + 0.5) * Math.log(z + 5.5) + Math.log((2.5066282746310005 * s) / z);
}

/** 正則化不完全 beta 函數（連分數展開） */
function betaInc(x: number, a: number, b: number): number {
  if (x <= 0) return 0;
  if (x >= 1) return 1;
  if (x > (a + 1) / (a + b + 2)) return 1 - betaInc(1 - x, b, a);
  const front = Math.exp(logGamma(a + b) - logGamma(a) - logGamma(b) + a * Math.log(x) + b * Math.log(1 - x)) / a;
  const tiny = 1e-300;
  const guard = (v: number) => (Math.abs(v) < tiny ? tiny : v);
  let c = 1;
  let d = 1 / guard(1 - ((a + b) * x) / (a + 1));
  let f = d;
  for (let m = 1; m <= 500; m++) {
    let k = (m * (b - m) * x) / ((a + 2 * m - 1) * (a + 2 * m));
    d = 1 / guard(1 + k * d);
    c = guard(1 + k / c);
    f *= d * c;
    k = (-(a + m) * (a + b + m) * x) / ((a + 2 * m) * (a + 2 * m + 1));
    d = 1 / guard(1 + k * d);
    c = guard(1 + k / c);
    const step = d * c;
    f *= step;
    if (Math.abs(step - 1) < 1e-14) break;
  }
  return front * f;
}

/** t 分布雙尾 p 值 */
export const tTestP = (t: number, df: number) => betaInc(df / (df + t * t), df / 2, 0.5);

/** Benjamini–Hochberg 校正，NaN 不列入檢定數 */
export function adjustBH(p: number[]): number[] {
  const order = p.map((v, i) => i).filter((i) => Number.isFinite(p[i])).sort((a, b) => p[b] - p[a]);
  const out = p.map(() => NaN);
  let last = 1;
  order.forEach((i, k) => {
    last = Math.min(last, (p[i] * order.length) / (order.length - k));
    out[i] = last;
  });
  return out;
}

export function pearson(x: number[], y: number[]): number {
  const keep = x.map((_, i) => i).filter((i) => Number.isFinite(x[i]) && Number.isFinite(y[i]));
  if (keep.length < 3) return NaN;
  const mx = mean(keep.map((i) => x[i]));
  const my = mean(keep.map((i) => y[i]));
  let xy = 0, xx = 0, yy = 0;
  for (const i of keep) {
    xy += (x[i] - mx) * (y[i] - my);
    xx += (x[i] - mx) ** 2;
    yy += (y[i] - my) ** 2;
  }
  return xy / Math.sqrt(xx * yy);
}

/** 樣本主成分分析。只用無缺失的列，逐列置中，取前兩個成分。 */
export function pca(values: number[][]): { points: [number, number][]; explained: [number, number]; rows: number } {
  const full = values.filter((r) => r.every(Number.isFinite));
  const n = values[0]?.length ?? 0;
  if (n < 3 || full.length < 2) return { points: [], explained: [NaN, NaN], rows: full.length };
  const g = Array.from({ length: n }, () => new Array<number>(n).fill(0));
  for (const r of full) {
    const m = mean(r);
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) g[i][j] += (r[i] - m) * (r[j] - m);
  }
  const trace = g.reduce((s, r, i) => s + r[i], 0);
  const axes: number[][] = [];
  const share: number[] = [];
  for (let k = 0; k < 2; k++) {
    let v = Array.from({ length: n }, (_, i) => Math.sin(i * 1.7 + k + 1));
    let size = 0;
    for (let it = 0; it < 1000; it++) {
      const w = g.map((r) => r.reduce((s, a, j) => s + a * v[j], 0));
      size = Math.hypot(...w);
      if (size < 1e-12) break;
      const next = w.map((a) => a / size);
      const moved = Math.hypot(...next.map((a, i) => a - v[i]));
      v = next;
      if (moved < 1e-10) break;
    }
    axes.push(v.map((a) => a * Math.sqrt(size)));
    share.push(trace > 0 ? size / trace : NaN);
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) g[i][j] -= size * v[i] * v[j];
  }
  return { points: axes[0].map((a, i) => [a, axes[1][i]]), explained: [share[0], share[1]], rows: full.length };
}
