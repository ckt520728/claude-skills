/**
 * 依 TMT-Integrator 官方文件與 Chang 等（Nat Commun 2026）描述的七步驟，在瀏覽器內重做跨 plex 彙整。
 * 這是獨立撰寫的教學與檢核用實作，未使用原始碼，數值不保證與官方程式逐位一致。
 * 正式結果請以 FragPipe 輸出的 tmt-report 為準，並用 agreement() 對照。
 */
import { finite, mean, median, pearson, quantile, weightedMedian } from "./math.ts";
import type { Level, Matrix, Norm, Psm, PsmTable, Row, Sample } from "./types.ts";

export interface Options {
  level: Level;
  reference: "virtual" | "real" | "none";
  /** real 模式：樣本名含此字串者為參考通道 */
  referenceTag: string;
  /** TMTpro 35-plex：通道代號以 D 結尾者另成一個子群組 */
  splitDeuterated: boolean;
  aggregation: "median" | "weighted";
  norm: Norm;
  minProbability: number;
  minPurity: number;
  /** 移除總強度最低的比例，0.05 表示 5% */
  minIntensity: number;
  bestPsm: boolean;
  uniqueOnly: boolean;
  removeOutliers: boolean;
  requireLabel: boolean;
  minResolution: number;
  minSnr: number;
  /** 位點報表用的修飾欄位，例如 STY:79.9663 */
  modification: string;
  minSiteProbability: number;
}

export const DEFAULTS: Options = {
  level: "gene", reference: "virtual", referenceTag: "pool", splitDeuterated: false, aggregation: "median", norm: "MD",
  minProbability: 0.9, minPurity: 0.5, minIntensity: 0.05, bestPsm: true, uniqueOnly: false, removeOutliers: true,
  requireLabel: true, minResolution: 0, minSnr: 0, modification: "", minSiteProbability: 0.75,
};
/** Orbitrap Astral：改以解析度與訊噪比把關 */
export const ASTRAL: Partial<Options> = { bestPsm: false, minIntensity: 0, minResolution: 45000, minSnr: 1000 };
/** 磷酸化富集資料 */
export const PHOSPHO: Partial<Options> = { level: "single-site", minProbability: 0.5, minIntensity: 0.025 };

export interface Step { reason: string; removed: number }
export interface PlexAudit { plex: string; input: number; kept: number; steps: Step[] }
export interface Integrated { ratio: Matrix; abundance: Matrix | null; audit: PlexAudit[]; outliers: number; notes: string[] }

const isSite = (l: Level) => l === "single-site" || l === "multi-site";
const usable = (name: string) => name.trim() !== "" && !/^(na|empty|blank)$/i.test(name.trim());

/** N 端或離胺酸帶有同重標籤（TMT 229、TMTpro 304、iTRAQ 144 以上）。 */
export const isLabeled = (assigned: string) =>
  [...assigned.matchAll(/(N-term|K)\(([\d.]+)\)/g)].some((m) => Number(m[2]) >= 144);

export interface Site { residue: string; position: number; probability: number }
/** 解析 PTMProphet 字串，例如 GS(0.101)DRT(0.899)PER */
export function parseSites(text: string, start: number): Site[] {
  const out: Site[] = [];
  let at = start - 1;
  for (const m of text.matchAll(/([A-Za-z])(?:\(([\d.]+)\))?/g)) {
    at++;
    if (m[2] !== undefined) out.push({ residue: m[1].toUpperCase(), position: at, probability: Number(m[2]) });
  }
  return out;
}

function select(t: PsmTable, use: number[], refs: number[], o: Options): { kept: Psm[]; audit: PlexAudit } {
  const steps: Step[] = [];
  let left = t.psms;
  const drop = (reason: string, keep: (p: Psm) => boolean) => {
    const next = left.filter(keep);
    steps.push({ reason, removed: left.length - next.length });
    left = next;
  };
  const total = new Map(t.psms.map((p) => [p, use.reduce((s, i) => s + (p.intensity[i] > 0 ? p.intensity[i] : 0), 0)]));
  const sum = (p: Psm) => total.get(p)!;
  // 百分位門檻以整張 PSM 表計算
  const cut = o.minIntensity > 0 ? quantile(t.psms.map(sum), o.minIntensity) : 0;
  const purity = t.psms.some((p) => Number.isFinite(p.purity));
  drop("汙染蛋白", (p) => !p.contaminant);
  if (o.requireLabel && t.psms.some((p) => p.assigned)) drop("沒有同重標籤", (p) => isLabeled(p.assigned));
  drop(`PSM 機率低於 ${o.minProbability}`, (p) => p.probability >= o.minProbability);
  if (purity && o.minPurity > 0) drop(`離子純度低於 ${o.minPurity}`, (p) => p.purity >= o.minPurity);
  if (refs.length) drop("參考通道無訊號", (p) => refs.every((i) => p.intensity[i] > 0));
  drop(o.minIntensity > 0 ? `總強度在最低 ${+(o.minIntensity * 100).toFixed(2)}%` : "所有通道無訊號", (p) => sum(p) > 0 && sum(p) >= cut);
  if (o.minResolution > 0) drop(`解析度低於 ${o.minResolution}`, (p) =>
    !p.resolution || use.every((i) => !(p.resolution![i] < o.minResolution && (p.snr?.[i] ?? 1) >= 1)));
  if (o.minSnr > 0) drop(`總訊噪比低於 ${o.minSnr}`, (p) => !p.snr || finite(use.map((i) => p.snr![i])).reduce((s, v) => s + v, 0) >= o.minSnr);
  if (o.uniqueOnly) drop("非唯一胜肽", (p) => p.unique);
  if (isSite(o.level)) drop("沒有指定修飾", (p) => parseSites(p.localization[o.modification] ?? "", p.start).length > 0);
  if (o.bestPsm) {
    const best = new Map<string, Psm>();
    for (const p of left) {
      const key = [p.run, p.peptide, p.assigned, p.charge].join("|");
      const b = best.get(key);
      if (!b || sum(p) > sum(b)) best.set(key, p);
    }
    const keep = new Set(best.values());
    drop("同次分析的重複 PSM", (p) => keep.has(p));
  }
  return { kept: left, audit: { plex: t.plex, input: t.psms.length, kept: left.length, steps } };
}

interface Group { row: Row; plex: Map<number, { psms: Psm[]; ratios: number[][] }>; sites: Site[]; count: number }

function identify(p: Psm, o: Options): { index: string; sites: Site[]; count: number } | null {
  if (o.level === "gene") return p.gene ? { index: p.gene, sites: [], count: 0 } : null;
  if (o.level === "protein") return { index: p.accession, sites: [], count: 0 };
  if (o.level === "peptide") return { index: `${p.accession}_${p.peptide}`, sites: [], count: 0 };
  if (o.level === "modified-peptide") return { index: `${p.accession}_${p.modified || p.peptide}`, sites: [], count: 0 };
  const all = parseSites(p.localization[o.modification] ?? "", p.start);
  const count = Math.round(all.reduce((s, x) => s + x.probability, 0));
  const sites = all.filter((x) => x.probability >= o.minSiteProbability);
  const span = `${all[0].position}_${all[all.length - 1].position}`;
  const tail = sites.map((x) => x.residue + x.position).join("");
  return { index: `${p.accession}_${span}_${count}_${sites.length}${tail ? "_" + tail : ""}`, sites, count };
}

export function integrate(tables: PsmTable[], annotation: Sample[], options: Partial<Options> = {}): Integrated {
  const o = { ...DEFAULTS, ...options };
  if (!tables.length) throw new Error("請先匯入 psm.tsv。");
  if (isSite(o.level) && !tables.some((t) => t.localizations.includes(o.modification)))
    throw new Error("位點層級需要 PTM 定位欄（例如 STY:79.9663）。請確認 FragPipe 已啟用 PTM site localization。");
  const notes: string[] = [];
  const samples: string[] = [];
  const groups = new Map<string, Group>();
  const audit: PlexAudit[] = [];
  const width: number[] = [];
  let outliers = 0;

  tables.forEach((t, k) => {
    const info = t.channels.map((c) => annotation.find((s) => s.plex === t.plex && (s.name === c || `Channel ${s.channel}` === c)));
    const names = t.channels.map((c, i) => info[i]?.name ?? c);
    const use = names.map((_, i) => i).filter((i) => usable(names[i]));
    const tag = o.referenceTag.trim().toLowerCase();
    const isRef = (i: number) => o.reference === "real" && tag !== "" && names[i].toLowerCase().includes(tag);
    const deuterated = (i: number) => /D$/.test(info[i]?.channel ?? "");
    if (o.splitDeuterated && !use.some((i) => info[i])) throw new Error(`${t.plex}：拆分氘標記子群組需要 annotation.txt。`);
    const blocks = (o.splitDeuterated ? [use.filter((i) => !deuterated(i)), use.filter(deuterated)] : [use]).filter((b) => b.length);
    const refs = blocks.map((b) => b.filter(isRef));
    if (o.reference === "real" && refs.some((r) => r.length !== 1))
      throw new Error(`${t.plex}：樣本名含「${o.referenceTag}」的參考通道必須剛好一個${o.splitDeuterated ? "（每個子群組）" : ""}。`);
    const report = use.filter((i) => !isRef(i));
    width.push(report.length);
    for (const i of report) {
      if (samples.includes(names[i])) throw new Error(`樣本名「${names[i]}」在多個 plex 或通道重複，請先改成唯一名稱。`);
      samples.push(names[i]);
    }

    // 步驟 1：過濾
    const { kept, audit: a } = select(t, use, refs.flat(), o);
    audit.push(a);
    notes.push(...t.notes.map((n) => `${t.plex}：${n}`));

    for (const p of kept) {
      // 步驟 2：參考比值轉換。虛擬參考為同一（子）群組內有訊號通道的平均強度
      const ratios = t.channels.map(() => NaN);
      blocks.forEach((b, j) => {
        const ref = o.reference === "none" ? 1 : o.reference === "real" ? p.intensity[refs[j][0]] : mean(b.map((i) => p.intensity[i]).filter((v) => v > 0));
        for (const i of b) if (p.intensity[i] > 0 && ref > 0) ratios[i] = Math.log2(p.intensity[i] / ref);
      });
      // 步驟 3：分組
      const id = identify(p, o);
      if (!id) continue;
      let g = groups.get(id.index);
      if (!g) {
        g = {
          row: { index: id.index, gene: p.gene, accession: p.accession, description: p.description, psms: 0, maxProb: 0, reference: null },
          plex: new Map(), sites: id.sites, count: id.count,
        };
        groups.set(id.index, g);
      }
      g.row.psms!++;
      g.row.maxProb = Math.max(g.row.maxProb!, p.probability);
      const part = g.plex.get(k) ?? { psms: [], ratios: [] };
      part.psms.push(p);
      part.ratios.push(report.map((i) => ratios[i]));
      g.plex.set(k, part);
    }
  });

  const offset = width.map((_, k) => width.slice(0, k).reduce((s, v) => s + v, 0));
  let rows: Row[] = [];
  let values: number[][] = [];
  let kinds: Group[] = [];
  for (const g of groups.values()) {
    const v = samples.map(() => NaN);
    const reference: number[] = [];
    for (const [k, { psms, ratios }] of g.plex) {
      for (let c = 0; c < width[k]; c++) {
        let list = ratios.map((r, i) => ({ r: r[c], w: psms[i].ms1 })).filter((x) => Number.isFinite(x.r));
        // 步驟 4：四分位距離群值剔除，該通道至少 4 個 PSM 才執行
        if (o.removeOutliers && list.length >= 4) {
          const q1 = quantile(list.map((x) => x.r), 0.25);
          const q3 = quantile(list.map((x) => x.r), 0.75);
          const pad = 1.5 * (q3 - q1) + 1e-9;
          const inside = list.filter((x) => x.r >= q1 - pad && x.r <= q3 + pad);
          outliers += list.length - inside.length;
          list = inside;
        }
        // 步驟 5：彙整
        v[offset[k] + c] = o.aggregation === "weighted" ? weightedMedian(list.map((x) => x.r), list.map((x) => x.w)) : median(list.map((x) => x.r));
      }
      reference.push(referenceIntensity(psms, tables[k], annotation, o));
    }
    const known = finite(reference).filter((x) => x > 0);
    g.row.reference = known.length ? Math.log2(mean(known)) : null;
    rows.push(g.row);
    values.push(v);
    kinds.push(g);
  }
  if (!rows.length) throw new Error("過濾後沒有剩下任何 PSM，請放寬門檻或確認檔案。");
  if (o.level === "single-site") ({ rows, values } = collapseSites(rows, values, kinds));

  const order = rows.map((_, i) => i).sort((a, b) => (rows[a].index < rows[b].index ? -1 : 1));
  rows = order.map((i) => rows[i]);
  values = order.map((i) => values[i]);

  // 步驟 6：樣本間正規化
  if (o.reference === "none" && o.norm === "MD") {
    // 沒有參考時數值仍是強度尺度，置中後加回整體中位數
    const base = median(samples.map((_, c) => median(values.map((r) => r[c]))));
    values = normalize(values, o.norm).map((r) => r.map((v) => v + base));
  } else values = normalize(values, o.norm);

  const shared = { level: o.level, norm: o.norm, samples };
  const ratio: Matrix = { ...shared, scale: o.reference === "none" ? "abundance" : "ratio", rows, values };
  // 步驟 7：比值加回參考強度
  let abundance: Matrix | null = null;
  if (o.reference !== "none") {
    const floor = Math.min(...finite(rows.map((r) => r.reference ?? NaN)));
    if (Number.isFinite(floor)) {
      const filled = rows.map((r) => ({ ...r, reference: r.reference ?? floor }));
      abundance = { ...shared, scale: "abundance", rows: filled, values: values.map((v, i) => v.map((x) => x + filled[i].reference)) };
    } else notes.push("沒有 MS1 前驅離子強度，無法還原成豐度表，只輸出比值表。");
  }
  return { ratio, abundance, audit, outliers, notes: [...new Set(notes)] };
}

/** 單一 plex 的參考強度：MS1 強度最高的三個胜肽離子，乘上參考通道占全部報告離子的比例後加總。 */
function referenceIntensity(psms: Psm[], t: PsmTable, annotation: Sample[], o: Options): number {
  const tag = o.referenceTag.trim().toLowerCase();
  const name = (c: string) => annotation.find((s) => s.plex === t.plex && `Channel ${s.channel}` === c)?.name ?? c;
  const keep = t.channels.map((c, i) => i).filter((i) => usable(name(t.channels[i])));
  const ref = keep.filter((i) => o.reference === "real" && name(t.channels[i]).toLowerCase().includes(tag));
  const ions = new Map<string, number>();
  for (const p of psms) {
    const on = keep.map((i) => p.intensity[i]).filter((x) => x > 0);
    const total = on.reduce((s, x) => s + x, 0);
    const share = (ref.length ? mean(ref.map((i) => p.intensity[i])) : mean(on)) / total;
    const v = p.ms1 * share;
    const key = `${p.peptide}|${p.assigned}|${p.charge}`;
    if (v > (ions.get(key) ?? 0)) ions.set(key, v);
  }
  return [...ions.values()].sort((a, b) => b - a).slice(0, 3).reduce((s, v) => s + v, 0);
}

/** 單點位：優先採用只帶一個修飾的列，否則取含該點位各列的中位數。 */
function collapseSites(rows: Row[], values: number[][], kinds: Group[]) {
  const by = new Map<string, number[]>();
  kinds.forEach((g, i) => g.sites.forEach((s) => {
    const key = `${rows[i].accession}_${s.residue}${s.position}`;
    by.set(key, [...(by.get(key) ?? []), i]);
  }));
  const out = { rows: [] as Row[], values: [] as number[][] };
  for (const [index, members] of by) {
    const single = members.filter((i) => kinds[i].count === 1);
    const from = single.length ? single : members;
    const refs = finite(from.map((i) => rows[i].reference ?? NaN));
    out.rows.push({
      ...rows[from[0]], index,
      psms: from.reduce((s, i) => s + rows[i].psms!, 0),
      maxProb: Math.max(...from.map((i) => rows[i].maxProb!)),
      reference: refs.length ? median(refs) : null,
    });
    out.values.push(values[0].map((_, c) => median(from.map((i) => values[i][c]))));
  }
  if (!out.rows.length) throw new Error("沒有達到定位機率門檻的修飾位點。");
  return out;
}

export function normalize(values: number[][], norm: Norm): number[][] {
  if (norm === "None") return values;
  const cols = values[0].map((_, c) => values.map((r) => r[c]));
  const mid = cols.map(median);
  const centered = values.map((r) => r.map((v, c) => v - mid[c]));
  if (norm === "MD") return centered;
  const mad = cols.map((_, c) => median(centered.map((r) => Math.abs(r[c]))));
  const target = median(mad);
  return centered.map((r) => r.map((v, c) => (mad[c] > 0 ? (v / mad[c]) * target : v)));
}

export interface Agreement { rows: number; samples: number; r: number; medianAbsoluteDifference: number }
/** 本頁重算結果與官方 tmt-report 的一致程度（只比對共同的 Index 與樣本） */
export function agreement(a: Matrix, b: Matrix): Agreement {
  const cols = a.samples.map((s, i) => [i, b.samples.indexOf(s)]).filter(([, j]) => j >= 0);
  const at = new Map(b.rows.map((r, i) => [r.index, i]));
  const x: number[] = [];
  const y: number[] = [];
  let rows = 0;
  a.rows.forEach((r, i) => {
    const j = at.get(r.index);
    if (j === undefined) return;
    rows++;
    for (const [m, n] of cols) if (Number.isFinite(a.values[i][m]) && Number.isFinite(b.values[j][n])) {
      x.push(a.values[i][m]);
      y.push(b.values[j][n]);
    }
  });
  return { rows, samples: cols.length, r: pearson(x, y), medianAbsoluteDifference: median(x.map((v, i) => Math.abs(v - y[i]))) };
}
