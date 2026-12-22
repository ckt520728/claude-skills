import assert from "node:assert/strict";
import { test } from "node:test";
import { compare, completeRows, differenceCsv, featureCsv, matrixCsv } from "./analyze.ts";
import { DEMO_TRUTH, demoFiles } from "./demo.ts";
import { agreement, integrate, isLabeled, normalize, parseSites } from "./integrate.ts";
import { adjustBH, pca, quantile, tTestP, weightedMedian } from "./math.ts";
import { detect, parseAnnotation, parseExperiment, parsePsm, parseReport } from "./parse.ts";

const near = (a: number, b: number, e = 1e-9) => assert.ok(Math.abs(a - b) <= e, `${a} 應接近 ${b}`);
const files = demoFiles();
const annotation = files.filter((f) => f.name === "annotation.txt").flatMap((f) => parseAnnotation(f.text, f.plex));
const tables = files.filter((f) => f.name === "psm.tsv").map((f) => parsePsm(f.text, f.name, f.plex));

const HEAD = ["Spectrum", "Peptide", "Charge", "Probability", "Assigned Modifications", "Purity", "Protein Start", "Intensity", "Is Contaminant", "Protein", "Protein ID", "Gene"];
type Tiny = { pep: string; v: number[]; ms1?: number; prob?: number; purity?: number; mods?: string; contam?: boolean; scan?: number; extra?: string };
const tiny = (rows: Tiny[], names: string[], extra: string[] = []) => parsePsm(
  [[...HEAD, ...extra, ...names.map((n) => "Intensity " + n)].join("\t"),
    ...rows.map((r, i) => [`run.${r.scan ?? i}.${r.scan ?? i}.2`, r.pep, 2, r.prob ?? 1, r.mods ?? "N-term(229.1629)", r.purity ?? 1, 10, r.ms1 ?? 100, r.contam ?? false, "sp|P1|X", "P1", "X", ...(r.extra === undefined ? [] : [r.extra]), ...r.v].join("\t"))].join("\n"),
  "psm.tsv", "P");
const open = { minIntensity: 0, norm: "None" as const };

test("統計函數與已知值相符", () => {
  near(quantile([1, 2, 3, 4], 0.25), 1.75);
  near(tTestP(2.2281388519649385, 10), 0.05, 1e-9); // t 分布表 0.975 分位，自由度 10
  near(tTestP(1, 1), 0.5, 1e-12);
  assert.deepEqual(adjustBH([0.01, 0.04, 0.03, NaN]).slice(0, 3).map((x) => +x.toFixed(6)), [0.03, 0.04, 0.04]);
  assert.equal(weightedMedian([1, 2, 10], [1, 1, 5]), 10);
  const p = pca([[1, 1, -1, -1], [2, 2, -2, -2], [0.1, -0.1, 0.1, -0.1]]);
  near(p.explained[0], 20 / 20.04, 1e-9);
});

test("虛擬參考為通道平均，真實參考用指定通道", () => {
  const t = tiny([{ pep: "AAAAAAK", v: [100, 300, 200] }], ["a", "b", "pool"]);
  const virtual = integrate([t], [], open);
  assert.deepEqual(virtual.ratio.samples, ["a", "b", "pool"]);
  near(virtual.ratio.values[0][0], Math.log2(100 / 200));
  const real = integrate([t], [], { ...open, reference: "real" });
  assert.deepEqual(real.ratio.samples, ["a", "b"]);
  near(real.ratio.values[0][1], Math.log2(300 / 200));
  // 參考強度：MS1 100 × 參考通道占比 200/600
  near(real.abundance!.rows[0].reference!, Math.log2(100 / 3));
  near(real.abundance!.values[0][1], Math.log2(1.5) + Math.log2(100 / 3));
  assert.throws(() => integrate([t], [], { ...open, reference: "real", referenceTag: "bridge" }), /剛好一個/);
});

test("步驟 1 各項過濾會逐項計數", () => {
  const t = tiny([
    { pep: "AAAAAAK", v: [10, 10], scan: 1 }, { pep: "AAAAAAK", v: [20, 80], scan: 2 }, { pep: "CCCCCCK", v: [10, 10], prob: 0.5 },
    { pep: "DDDDDDK", v: [10, 10], purity: 0.3 }, { pep: "EEEEEEK", v: [10, 10], mods: "3M(15.9949)" }, { pep: "FFFFFFK", v: [10, 10], contam: true },
  ], ["a", "b"]);
  const r = integrate([t], [], open);
  assert.equal(r.audit[0].kept, 1);
  assert.deepEqual(r.audit[0].steps.map((s) => s.removed), [1, 1, 1, 1, 0, 1]);
  near(r.ratio.values[0][1], Math.log2(80 / 50)); // 保留強度較高的重複 PSM
});

test("離群 PSM 被剔除，加權彙整依 MS1 強度", () => {
  const rows = [1, 1.02, 0.98, 1.01, 40].map((x, i) => ({ pep: "AAAAAA" + "CDEFG"[i] + "K", v: [100, 100 * x], ms1: i === 1 ? 1e6 : 1 }));
  const r = integrate([tiny(rows, ["a", "b"])], [], open);
  assert.equal(r.outliers, 2);
  assert.ok(Math.abs(r.ratio.values[0][1]) < 0.02);
  const w = integrate([tiny(rows.slice(0, 3), ["a", "b"])], [], { ...open, aggregation: "weighted" });
  near(w.ratio.values[0][1], Math.log2(102 / 101));
});

test("35-plex 依通道代號拆成兩個子群組各自計算參考", () => {
  const ann = parseAnnotation("126 a\n127N b\n127D c\n128ND d", "P");
  const r = integrate([tiny([{ pep: "AAAAAAK", v: [100, 300, 1000, 3000] }], ["a", "b", "c", "d"])], ann, { ...open, splitDeuterated: true });
  near(r.ratio.values[0][0], -1);
  near(r.ratio.values[0][2], -1);
});

test("位點解析與單點位彙整", () => {
  assert.deepEqual(parseSites("GS(0.101)DRT(0.899)PER", 10).map((s) => s.residue + s.position), ["S11", "T14"]);
  assert.ok(isLabeled("K(343.2059)") && !isLabeled("5K(114.0429)"));
  const t = tiny([
    { pep: "AASAAAK", v: [100, 300], extra: "AAS(0.99)AAAK" }, { pep: "AASAATK", v: [100, 100], extra: "AAS(1.0)AAT(1.0)K" }, { pep: "AAAAAAK", v: [1, 1], extra: "" },
  ], ["a", "b"], ["STY:79.9663"]);
  const r = integrate([t], [], { ...open, level: "single-site", modification: "STY:79.9663" });
  assert.deepEqual(r.ratio.rows.map((x) => x.index), ["P1_S12", "P1_T15"]);
  near(r.ratio.values[0][1], Math.log2(1.5)); // S12 有單一修飾的列，不採用雙修飾列
  const multi = integrate([t], [], { ...open, level: "multi-site", modification: "STY:79.9663" });
  assert.ok(multi.ratio.rows.some((x) => x.index === "P1_12_15_2_2_S12T15"));
});

test("MD 與 GN 正規化", () => {
  const md = normalize([[1, 5], [2, 7], [3, 9]], "MD");
  assert.deepEqual(md, [[-1, -2], [0, 0], [1, 2]]);
  assert.deepEqual(normalize([[1, 5], [2, 7], [3, 9]], "GN"), [[-1.5, -1.5], [0, 0], [1.5, 1.5]]);
});

test("示範資料能還原設定的差異，參考通道能消除批次效應", () => {
  const sampleOf = annotation.filter((s) => /^(Tumor|Normal)/.test(s.name));
  for (const o of [{ reference: "real" as const }, { reference: "virtual" as const }, { reference: "real" as const, aggregation: "weighted" as const }]) {
    const r = integrate(tables, annotation, o);
    const d = compare(r.ratio, sampleOf, "Tumor", "Normal", true);
    for (const [gene, , effect] of DEMO_TRUTH) near(d.find((x) => x.gene === gene)!.log2fc, effect, 0.35);
    const hits = d.filter((x) => x.q < 0.05 && Math.abs(x.log2fc) >= 1).map((x) => x.gene).sort();
    assert.deepEqual(hits, DEMO_TRUTH.filter((x) => Math.abs(x[2]) >= 1).map((x) => x[0]).sort());
  }
  const gap = (m: { samples: string[]; values: number[][] }) => {
    const c = m.samples.map((_, i) => i).filter((i) => /^(Tumor|Normal)/.test(m.samples[i]));
    const { points } = pca(m.values.map((r) => c.map((i) => r[i])));
    const plexA = points.filter((_, i) => Number(/\d+$/.exec(m.samples[c[i]])![0]) <= 4).map((p) => p[0]);
    const all = points.map((p) => p[0]);
    return Math.abs(plexA.reduce((s, v) => s + v, 0) / plexA.length) / Math.sqrt(all.reduce((s, v) => s + v * v, 0) / all.length);
  };
  assert.ok(gap(integrate(tables, annotation, { reference: "none" }).ratio) > 0.8);
  assert.ok(gap(integrate(tables, annotation, { reference: "real" }).ratio) < 0.3);
});

test("官方報表格式匯入後與重算結果可對照", () => {
  const r = integrate(tables, annotation, { reference: "real" });
  const m = r.abundance!;
  const text = [["Index", "NumberPSM", "ProteinID", "MaxPepProb", "ReferenceIntensity", ...m.samples].join("\t"),
    ...m.rows.map((x, i) => [x.index, x.psms, x.accession, x.maxProb, x.reference, ...m.values[i].map((v) => (Number.isFinite(v) ? v : ""))].join("\t"))].join("\r\n");
  assert.equal(detect("\uFEFF" + text), "report");
  const back = parseReport(text, "abundance_gene_MD.tsv");
  assert.deepEqual([back.level, back.norm, back.scale, back.samples.length], ["gene", "MD", "abundance", 16]);
  const a = agreement(m, back);
  assert.equal(a.rows, m.rows.length);
  near(a.r, 1, 1e-12);
  near(a.medianAbsoluteDifference, 0, 1e-12);
  assert.equal(completeRows(back), completeRows(m));
});

test("其他檔案格式與錯誤訊息", () => {
  assert.equal(detect(files[0].text), "psm");
  assert.equal(detect(files[1].text), "annotation");
  const e = "plex\tchannel\tsample\tsample_name\tcondition\treplicate\n1\t126\ts1\tS 1\tTumor\t1\n";
  assert.equal(detect(e), "experiment");
  assert.deepEqual(parseExperiment(e)[0], { name: "s1", plex: "1", channel: "126", condition: "Tumor", subject: "1" });
  assert.throws(() => detect("a,b\n1,2"), /無法辨識/);
  assert.throws(() => parsePsm("Spectrum\tPeptide\nx\ty", "psm.tsv", "P"), /缺少欄位/);
  assert.throws(() => parseAnnotation("126 a\n126 b", "P"), /重複通道/);
  const old = parsePsm([[...HEAD, "s1", "s2"].join("\t"), ["r.1.1.2", "AAAAAAK", 2, 1, "N-term(229.1629)", 1, 1, 5, "false", "p", "P1", "X", 7, 9].join("\t")].join("\n"), "psm.tsv", "P", ["s1", "s2"]);
  assert.deepEqual(old.psms[0].intensity, [7, 9]);
  const linear = parseReport("Index\tProteinID\tReferenceIntensity\ta\tb\nX\tP1\t1024\t1024\t2048", "abundance_gene_MD.tsv");
  assert.deepEqual(linear.values[0], [10, 11]);
  assert.ok(linear.notes.length);
});

test("組間比較與匯出", () => {
  const m = { level: "gene" as const, norm: "MD" as const, scale: "ratio" as const, samples: ["a", "b", "c", "d", "e", "f"], rows: [{ index: "=X", gene: "X", accession: "P1", psms: 3, maxProb: 1, reference: null }], values: [[1, 2, 3, 4, 6, 8]] };
  const s = m.samples.map((name, i) => ({ name, plex: "", channel: "", condition: i < 3 ? "A" : "B", subject: String(i % 3) }));
  const w = compare(m, s, "B", "A")[0];
  near(w.log2fc, 4);
  near(w.p, 0.0547867660, 1e-9); // scipy.stats.ttest_ind(equal_var=False)
  near(compare(m, s, "B", "A", true)[0].p, tTestP(4 / Math.sqrt(1 / 3), 2));
  assert.throws(() => compare(m, s, "A", "A"), /不同/);
  assert.match(differenceCsv([w], "B", "A"), /'=X/);
  assert.match(matrixCsv(m), /log2_reference,a,b/);
  assert.match(featureCsv(m, s), /ID,'=X,Label\r\na,1,A/);
});
