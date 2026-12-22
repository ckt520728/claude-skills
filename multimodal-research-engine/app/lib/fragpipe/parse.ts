import { median } from "./math.ts";
import type { Level, Norm, Psm, PsmTable, Report, Row, Sample, Scale } from "./types.ts";

export type FileKind = "report" | "psm" | "experiment" | "annotation";

const lines = (text: string) => text.replace(/^\uFEFF/, "").split(/\r?\n/).filter((l) => l.trim());
const unquote = (s: string) => s.trim().replace(/^"(.*)"$/, "$1");
const num = (s: string | undefined) => {
  const t = (s ?? "").trim();
  return t === "" ? NaN : Number(t);
};

/** 由欄位（而非檔名）判斷檔案種類 */
export function detect(text: string): FileKind {
  const head = lines(text.slice(0, 200000))[0] ?? "";
  const cols = head.split("\t").map(unquote);
  if (cols.includes("Index") && cols.includes("ReferenceIntensity")) return "report";
  if (cols.includes("Spectrum") && cols.includes("Peptide")) return "psm";
  if (cols.includes("condition") && (cols.includes("sample") || cols.includes("sample_name"))) return "experiment";
  if (/^(1[1-3]\d[NCD]{0,2})[\s,]+\S/.test(head)) return "annotation";
  throw new Error("無法辨識檔案。可接受 tmt-report 的 abundance_*／ratio_*.tsv、psm.tsv、annotation.txt、experiment_annotation.tsv。");
}

const META = new Set([
  "Index", "NumberPSM", "Gene", "ProteinID", "Protein", "Protein ID", "Entry Name", "Protein Description", "Organism",
  "Indistinguishable Proteins", "Peptide", "Assigned Modification", "Assigned Modifications", "SequenceWindow", "Start", "End",
  "MaxPepProb", "Spectrum Number", "Mapped Genes", "Mapped Proteins", "ReferenceIntensity",
]);

function levelOf(file: string, cols: string[], first: string): Level {
  const m = /(?:abundance|ratio)_(gene|protein|peptide|modified-peptide|multi-site|single-site)_/i.exec(file);
  if (m) return m[1].toLowerCase() as Level;
  if (cols.includes("Assigned Modification")) return "modified-peptide";
  if (cols.includes("Peptide")) {
    if (/_[A-Z]\d+$/.test(first) && !/_\d+_\d+_\d+_\d+_/.test(first)) return "single-site";
    return /_\d+_\d+_\d+_\d+/.test(first) ? "multi-site" : "peptide";
  }
  return cols.includes("ProteinID") ? "gene" : "protein";
}

export function parseReport(text: string, file: string): Report {
  const all = lines(text);
  const cols = all[0].split("\t").map(unquote);
  const at = (n: string) => cols.indexOf(n);
  const sampleAt = cols.map((_, i) => i).filter((i) => cols[i] && !META.has(cols[i]) && !/^RefInt_/i.test(cols[i]));
  if (!sampleAt.length) throw new Error(`${file}：找不到樣本欄。`);
  if (new Set(sampleAt.map((i) => cols[i])).size !== sampleAt.length) throw new Error(`${file}：樣本欄名重複。`);
  const notes: string[] = [];
  const rows: Row[] = [];
  const values: number[][] = [];
  const level = levelOf(file, cols, unquote(all[1]?.split("\t")[at("Index")] ?? ""));
  const seen = new Set<string>();
  let repeated = 0;
  for (const line of all.slice(1)) {
    const c = line.split("\t").map(unquote);
    const index = c[at("Index")];
    if (!index) continue;
    if (seen.has(index)) { repeated++; continue; }
    seen.add(index);
    const get = (...names: string[]) => names.map((n) => c[at(n)]).find(Boolean) ?? "";
    const n = num(get("NumberPSM", "Spectrum Number"));
    const p = num(get("MaxPepProb"));
    const r = num(get("ReferenceIntensity"));
    rows.push({
      index,
      gene: level === "gene" ? index : get("Gene"),
      accession: level === "protein" ? index : get("ProteinID", "Protein ID"),
      description: get("Protein Description"),
      psms: Number.isFinite(n) ? n : null,
      maxProb: Number.isFinite(p) ? p : null,
      reference: Number.isFinite(r) ? r : null,
    });
    values.push(sampleAt.map((i) => num(c[i])));
  }
  if (!rows.length) throw new Error(`${file}：沒有資料列。`);
  if (repeated) notes.push(`有 ${repeated} 列的 Index 重複，只保留第一列。`);

  const flat = values.flat().filter(Number.isFinite);
  const scale: Scale = /abundance/i.test(file) ? "abundance" : /ratio/i.test(file) ? "ratio" : Math.abs(median(flat)) > 5 ? "abundance" : "ratio";
  if (scale === "abundance" && median(flat) > 64) {
    for (const v of values) for (let i = 0; i < v.length; i++) v[i] = v[i] > 0 ? Math.log2(v[i]) : NaN;
    for (const r of rows) r.reference = r.reference && r.reference > 0 ? Math.log2(r.reference) : null;
    notes.push("數值看起來未取 log2（FragPipe 的 Log2 transform 選項可能關閉），已自動轉換。");
  }
  const norm = (/_(None|MD|GN)\.tsv$/i.exec(file)?.[1] ?? "") as string;
  if (!norm) notes.push("檔名沒有標示正規化方式，請自行確認。");
  return {
    file, notes, level, scale, rows, values,
    norm: norm ? (({ none: "None", md: "MD", gn: "GN" } as Record<string, Norm>)[norm.toLowerCase()]) : "None",
    samples: sampleAt.map((i) => cols[i]),
  };
}

const NEEDED = ["Spectrum", "Peptide", "Charge", "Probability", "Protein ID"];

/** 解析單一 plex 的 psm.tsv。channelNames 可帶入 annotation 的樣本名，用於舊版無「Intensity 」前綴的欄位。 */
export function parsePsm(text: string, file: string, plex: string, channelNames: string[] = []): PsmTable {
  const all = lines(text);
  const cols = all[0].split("\t").map(unquote);
  const missing = NEEDED.filter((c) => !cols.includes(c));
  if (missing.length) throw new Error(`${file}：缺少欄位 ${missing.join("、")}。`);
  const at = new Map(cols.map((c, i) => [c, i]));
  let prefix = "Intensity ";
  let channels = cols.filter((c) => c.startsWith(prefix)).map((c) => c.slice(prefix.length));
  if (!channels.length) {
    prefix = "";
    channels = cols.filter((c) => channelNames.includes(c) || /^Channel \d+/.test(c));
  }
  if (channels.length < 2) throw new Error(`${file}：找不到報告離子強度欄。請確認已執行 TMT 定量，或同時提供 annotation.txt。`);
  const series = (c: string[], p: string) => channels.map((n) => num(c[at.get(p + n) ?? -1]));
  const localizations = cols.filter((c) => /^[A-Zn^c]+:-?[\d.]+$/.test(c));
  const notes: string[] = [];
  if (!at.has("Purity")) notes.push("沒有 Purity 欄，無法套用純度門檻。");
  const hasResolution = channels.every((n) => at.has("Resolution " + n));
  const hasSnr = channels.every((n) => at.has("SNR " + n));
  const psms: Psm[] = [];
  for (const line of all.slice(1)) {
    const c = line.split("\t").map(unquote);
    const get = (n: string) => c[at.get(n) ?? -1] ?? "";
    if (/^true$/i.test(get("Is Decoy"))) continue;
    psms.push({
      run: get("Spectrum").replace(/\.\d+\.\d+\.\d+$/, ""),
      peptide: get("Peptide"),
      modified: get("Modified Peptide"),
      charge: get("Charge"),
      assigned: get("Assigned Modifications"),
      probability: num(get("Probability")),
      purity: num(get("Purity")),
      ms1: num(get("Intensity")),
      unique: !/^false$/i.test(get("Is Unique")),
      mappedGenes: get("Mapped Genes") !== "",
      contaminant: /^true$/i.test(get("Is Contaminant")) || /^contam_/i.test(get("Protein")),
      accession: get("Protein ID"),
      gene: get("Gene"),
      description: get("Protein Description"),
      start: num(get("Protein Start")),
      localization: Object.fromEntries(localizations.map((l) => [l, get(l)])),
      intensity: series(c, prefix),
      resolution: hasResolution ? series(c, "Resolution ") : null,
      snr: hasSnr ? series(c, "SNR ") : null,
    });
  }
  if (!psms.length) throw new Error(`${file}：沒有資料列。`);
  return { plex, file, channels, psms, localizations, notes };
}

/** annotation.txt：每行「通道 樣本名」 */
export function parseAnnotation(text: string, plex: string): Sample[] {
  const out = lines(text).map((l) => {
    const m = /^\s*(\S+?)[\s,]+(.+?)\s*$/.exec(l);
    if (!m) throw new Error(`annotation 格式錯誤：「${l}」。每行應為通道、空白、樣本名。`);
    return guess({ name: m[2], channel: m[1], plex });
  });
  if (new Set(out.map((s) => s.channel)).size !== out.length) throw new Error("annotation 有重複通道。");
  return out;
}

/** experiment_annotation.tsv：FragPipe-Analyst 使用的樣本對照表 */
export function parseExperiment(text: string): Sample[] {
  const all = lines(text);
  const cols = all[0].split("\t").map(unquote);
  return all.slice(1).map((l) => {
    const c = l.split("\t").map(unquote);
    const get = (n: string) => c[cols.indexOf(n)] ?? "";
    return {
      name: get("sample") || get("sample_name"),
      plex: get("plex"), channel: get("channel"), condition: get("condition"), subject: get("replicate"),
    };
  });
}

/** 由樣本名推測分組，例如 Tumor_3 → 組別 Tumor、受試者 3。使用者可在介面上修改。 */
export function guess(s: { name: string; plex: string; channel: string }): Sample {
  const m = /^(.*?[A-Za-z])[_\-. ]*(\d+)$/.exec(s.name);
  return { ...s, condition: m ? m[1] : "", subject: m ? m[2] : "" };
}
