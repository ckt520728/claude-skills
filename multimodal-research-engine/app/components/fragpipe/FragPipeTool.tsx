"use client";

import Link from "next/link";
import { useMemo, useState, type DragEvent } from "react";
import { compare, completeRows, differenceCsv, featureCsv, matrixCsv, sampleQc, type Difference } from "@/lib/fragpipe/analyze";
import { DEMO_REAL_PEPTIDES, demoFiles } from "@/lib/fragpipe/demo";
import { agreement, ASTRAL, DEFAULTS, integrate, PHOSPHO, type Integrated, type Options } from "@/lib/fragpipe/integrate";
import { pca } from "@/lib/fragpipe/math";
import { detect, guess, parseAnnotation, parseExperiment, parsePsm, parseReport } from "@/lib/fragpipe/parse";
import type { Level, Matrix, Norm, PsmTable, Report, Sample } from "@/lib/fragpipe/types";
import { DOWN, groupColor, Legend, PcaPlot, pText, SampleBoxes, UP, Volcano } from "./charts";
import s from "./fragpipe.module.css";

type Loaded = { id: number; name: string } & (
  | { kind: "report"; report: Report }
  | { kind: "psm"; plex: string; table: PsmTable }
  | { kind: "annotation"; plex: string; samples: Sample[] }
  | { kind: "experiment"; samples: Sample[] }
);
type Input = { name: string; path: string; plex?: string; text: string };

const KIND = { report: "TMT-Integrator 報表", psm: "PSM 表", annotation: "通道對照", experiment: "樣本對照" };
const LEVEL: Record<Level, string> = { gene: "基因", protein: "蛋白質", peptide: "胜肽", "modified-peptide": "修飾胜肽", "multi-site": "多點位修飾", "single-site": "單點位修飾" };
const RELEVANT = /(psm\.tsv|annotation\.(txt|tsv)|(abundance|ratio)_[\w-]+\.tsv)$/i;
const SHOWN = 200;

let serial = 0;

function download(name: string, text: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

/** 從資料夾或檔名推測 plex 名稱，例如 Plex_A/psm.tsv 或 Plex_A_psm.tsv */
function plexOf(path: string): string {
  const parts = path.split("/");
  const own = /^(.+?)[_-](?:psm\.tsv|annotation\.txt)$/i.exec(parts[parts.length - 1])?.[1];
  return own ?? (parts.length > 2 ? parts[parts.length - 2] : "");
}

export default function FragPipeTool() {
  const [files, setFiles] = useState<Loaded[]>([]);
  const [demo, setDemo] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [options, setOptions] = useState<Options>(DEFAULTS);
  const [result, setResult] = useState<{ value: Integrated; options: Options; files: Loaded[] } | null>(null);
  const [source, setSource] = useState<number | "psm">("psm");
  const [edits, setEdits] = useState<Record<string, Partial<Pick<Sample, "condition" | "subject">>>>({});
  const [groupA, setA] = useState("");
  const [groupB, setB] = useState("");
  const [paired, setPaired] = useState(false);
  const [minFc, setMinFc] = useState(1);
  const [maxQ, setMaxQ] = useState(0.05);
  const [query, setQuery] = useState("");
  const [chosen, setChosen] = useState<string | null>(null);

  const reports = files.filter((f) => f.kind === "report");
  const psms = files.filter((f) => f.kind === "psm");

  function run(list: Loaded[], o: Options) {
    try {
      const tables = list.filter((f) => f.kind === "psm").map((f) => ({ ...f.table, plex: f.plex }));
      if (new Set(tables.map((t) => t.plex)).size !== tables.length) throw new Error("每個 psm.tsv 的 plex 名稱必須不同，請在檔案清單修改。");
      const annotation = list.filter((f) => f.kind === "annotation").flatMap((f) => f.samples.map((x) => ({ ...x, plex: f.plex })));
      setResult({ value: integrate(tables, annotation, o), options: o, files: list });
      setSource("psm");
      setChosen(null);
      setErrors([]);
    } catch (e) {
      setResult(null);
      setErrors([(e as Error).message]);
    }
  }

  function add(inputs: Input[], base: Loaded[], o: Options) {
    const problems: string[] = [];
    const next = [...base];
    const kinds = inputs.flatMap((f) => {
      try { return [{ ...f, kind: detect(f.text) }]; } catch (e) { problems.push(`${f.name}：${(e as Error).message}`); return []; }
    });
    // 先讀通道對照，舊版 psm.tsv 要靠它找出報告離子欄
    kinds.sort((a, b) => Number(b.kind === "annotation") - Number(a.kind === "annotation"));
    for (const f of kinds) {
      const id = ++serial;
      const plex = f.plex ?? (plexOf(f.path) || `Plex_${next.filter((k) => k.kind === f.kind).length + 1}`);
      try {
        if (f.kind === "report") next.push({ id, name: f.name, kind: "report", report: parseReport(f.text, f.name) });
        else if (f.kind === "experiment") next.push({ id, name: f.name, kind: "experiment", samples: parseExperiment(f.text) });
        else if (f.kind === "annotation") next.push({ id, name: f.name, kind: "annotation", plex, samples: parseAnnotation(f.text, plex) });
        else {
          const names = next.filter((k) => k.kind === "annotation" && k.plex === plex).flatMap((k) => (k.kind === "annotation" ? k.samples.map((x) => x.name) : []));
          next.push({ id, name: f.name, kind: "psm", plex, table: parsePsm(f.text, f.name, plex, names) });
        }
      } catch (e) { problems.push(`${f.name}：${(e as Error).message}`); }
    }
    setFiles(next);
    setResult(null);
    const first = next.find((f) => f.kind === "report");
    if (first) setSource(first.id);
    else if (next.some((f) => f.kind === "psm")) run(next, o);
    if (problems.length) setErrors(problems);
    else if (first) setErrors([]);
  }

  async function read(list: File[]) {
    setBusy(true);
    try {
      const wanted = list.some((f) => f.webkitRelativePath) ? list.filter((f) => RELEVANT.test(f.name)) : list;
      if (!wanted.length) return setErrors(["資料夾內沒有可用的檔案（tmt-report 報表、psm.tsv 或 annotation.txt）。"]);
      const big = wanted.filter((f) => f.size > 400e6);
      if (big.length) return setErrors([`${big.map((f) => f.name).join("、")} 超過 400 MB，瀏覽器無法處理。請改用 tmt-report 內的報表。`]);
      const inputs = await Promise.all(wanted.map(async (f) => ({ name: f.name, path: f.webkitRelativePath || f.name, text: await f.text() })));
      setDemo(false);
      add(inputs, demo ? [] : files, options);
    } finally {
      setBusy(false);
    }
  }

  function loadDemo() {
    const o = { ...DEFAULTS, reference: "real" as const };
    setDemo(true);
    setOptions(o);
    setEdits({});
    setA("Tumor");
    setB("Normal");
    setPaired(true);
    add(demoFiles().map((f) => ({ ...f, path: f.name })), [], o);
  }

  function renamePlex(id: number, plex: string) {
    setFiles(files.map((f) => (f.id === id && (f.kind === "psm" || f.kind === "annotation") ? { ...f, plex } : f)));
  }

  const set = <K extends keyof Options>(k: K, v: Options[K]) => setOptions({ ...options, [k]: v });
  const report = source === "psm" ? null : reports.find((r) => r.id === source)?.report ?? null;
  const matrix: Matrix | null = report ?? result?.value.ratio ?? null;
  const modifications = [...new Set(psms.flatMap((p) => p.table.localizations))];
  const stale = result !== null && (JSON.stringify(result.options) !== JSON.stringify(options) || result.files !== files);

  const samples = useMemo<Sample[]>(() => {
    if (!matrix) return [];
    const known = [
      ...files.filter((f) => f.kind === "experiment").flatMap((f) => f.samples),
      ...files.filter((f) => f.kind === "annotation").flatMap((f) => f.samples.map((x) => ({ ...x, plex: f.plex }))),
    ];
    const plexOfSample = (n: string) => files.find((f) => f.kind === "psm" && f.table.channels.includes(n));
    return matrix.samples.map((name) => {
      const host = plexOfSample(name);
      const base = known.find((k) => k.name === name) ?? guess({ name, plex: host?.kind === "psm" ? host.plex : "", channel: "" });
      return { ...base, ...edits[name] };
    });
  }, [matrix, files, edits]);

  const groups = [...new Set(samples.map((x) => x.condition).filter(Boolean))];
  const a = groups.includes(groupA) ? groupA : groups[0] ?? "";
  const b = groups.includes(groupB) && groupB !== a ? groupB : groups.find((g) => g !== a) ?? "";
  const qc = useMemo(() => (matrix ? sampleQc(matrix) : []), [matrix]);
  const components = useMemo(() => (matrix ? pca(matrix.values) : null), [matrix]);

  const comparison = useMemo<{ data: Difference[]; error: string }>(() => {
    if (!matrix || !a || !b) return { data: [], error: "" };
    try { return { data: compare(matrix, samples, a, b, paired), error: "" }; } catch (e) { return { data: [], error: (e as Error).message }; }
  }, [matrix, samples, a, b, paired]);
  const hit = (d: Difference) => d.q < maxQ && Math.abs(d.log2fc) >= minFc;
  const up = comparison.data.filter((d) => hit(d) && d.log2fc > 0).length;
  const down = comparison.data.filter((d) => hit(d) && d.log2fc < 0).length;
  const q = query.trim().toLowerCase();
  const listed = comparison.data.filter((d) => !q || `${d.index} ${d.gene} ${d.accession}`.toLowerCase().includes(q));

  const same = useMemo(() => {
    if (!result) return null;
    const r = files.flatMap((f) => (f.kind === "report" && f.report.level === result.options.level && f.report.norm === result.options.norm ? [f.report] : []))
      .map((x) => ({ report: x, mine: x.scale === "ratio" ? result.value.ratio : result.value.abundance }))
      .find((x) => x.mine && x.mine.scale === x.report.scale);
    if (!r?.mine) return null;
    const v = agreement(r.mine, r.report);
    return v.rows && v.samples ? { ...v, file: r.report.file } : null;
  }, [result, files]);

  function structureLink(accession: string) {
    const seen = demo && accession !== DEMO_REAL_PEPTIDES ? [] : psms.flatMap((f) => f.table.psms.filter((p) => p.accession === accession).map((p) => p.peptide));
    const peptides = [...new Set(seen)].slice(0, 40);
    return `/structures?acc=${encodeURIComponent(accession)}${peptides.length ? `&peptides=${peptides.join(",")}` : ""}`;
  }

  const number = (k: "minProbability" | "minPurity" | "minIntensity" | "minResolution" | "minSnr" | "minSiteProbability", label: string, step: number, max: number, help?: string) => (
    <label>{label}<input type="number" min={0} max={max} step={step} value={options[k]} onChange={(e) => set(k, Math.min(max, Math.max(0, Number(e.target.value))))} />{help && <small>{help}</small>}</label>
  );
  const unit = matrix?.scale === "ratio" ? "log2 比值" : "log2 豐度";
  const stem = matrix ? `${matrix.level}_${matrix.norm}` : "";

  return (
    <div className={s.tool}>
      <section className={s.panel} aria-labelledby="fp-files">
        <h2 id="fp-files">1. 匯入 FragPipe 結果</h2>
        <p>選擇 <code>tmt-report</code> 內的報表，或各 plex 的 <code>psm.tsv</code>。檔案只在這台電腦的瀏覽器內計算，不會上傳。</p>
        <div className={over ? s.over : s.drop}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
          onDrop={(e: DragEvent) => { e.preventDefault(); setOver(false); void read([...e.dataTransfer.files]); }}>
          <div className={s.actions} style={{ margin: 0 }}>
            <label className={s.button}>選擇檔案<input type="file" multiple accept=".tsv,.txt" onChange={(e) => { void read([...(e.target.files ?? [])]); e.target.value = ""; }} /></label>
            <label className={s.button}>選擇整個結果資料夾<input type="file" multiple {...{ webkitdirectory: "" }} onChange={(e) => { void read([...(e.target.files ?? [])]); e.target.value = ""; }} /></label>
            <button type="button" className={s.primary} onClick={loadDemo}>載入示範資料</button>
            {demo && <button type="button" className={s.button} onClick={() => demoFiles().forEach((f, i) => setTimeout(() => download(`${f.plex}_${f.name}`, f.text), i * 300))}>下載示範檔案</button>}
          </div>
          <p className={s.note} style={{ margin: "10px 0 0" }}>也可以把檔案拖曳到這裡。</p>
        </div>
        {busy && <p role="status">讀取中…</p>}
        {errors.length > 0 && <p className={s.error} role="alert">{errors.join("\n")}</p>}
        {demo && <p className={s.warn}>目前是人工合成的示範資料：兩組 TMT10、8 位虛構受試者的腫瘤與正常配對。數值不是研究結果。</p>}
        {files.length > 0 && (
          <ul className={s.files}>{files.map((f) => (
            <li key={f.id}>
              <span><b>{f.name}</b>　{KIND[f.kind]}{f.kind === "psm" && `，${f.table.psms.length.toLocaleString()} 筆`}{f.kind === "report" && `，${LEVEL[f.report.level]}層級 ${f.report.rows.length.toLocaleString()} 列`}</span>
              {(f.kind === "psm" || f.kind === "annotation") && <label>plex<input value={f.plex} onChange={(e) => renamePlex(f.id, e.target.value)} /></label>}
              <button type="button" className={s.remove} onClick={() => setFiles(files.filter((x) => x.id !== f.id))}>移除</button>
            </li>
          ))}</ul>
        )}
        {reports.length + Math.min(1, psms.length) > 1 && (
          <div className={s.inline}><label>要分析的資料
            <select value={source} onChange={(e) => { setSource(e.target.value === "psm" ? "psm" : Number(e.target.value)); setChosen(null); }}>
              {reports.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              {psms.length > 0 && <option value="psm">由 psm.tsv 重新彙整</option>}
            </select></label></div>
        )}
        {report?.notes.map((n) => <p key={n} className={s.warn}>{n}</p>)}
      </section>

      {source === "psm" && psms.length > 0 && (
        <section className={s.panel} aria-labelledby="fp-steps">
          <h2 id="fp-steps">2. TMT-Integrator 七步驟彙整</h2>
          <p>依官方文件與論文重寫的教學版，用來理解參數的影響。正式分析請使用 FragPipe 輸出的報表；兩者都匯入時，下方會顯示一致程度。</p>
          <div className={s.actions}>
            <span>快速設定</span>
            <button type="button" className={s.button} onClick={() => setOptions({ ...options, ...DEFAULTS, reference: options.reference, referenceTag: options.referenceTag })}>一般蛋白質體</button>
            <button type="button" className={s.button} onClick={() => setOptions({ ...options, ...ASTRAL })}>Orbitrap Astral</button>
            <button type="button" className={s.button} disabled={!modifications.length} title={modifications.length ? undefined : "psm.tsv 沒有位點定位欄"} onClick={() => setOptions({ ...options, ...PHOSPHO, modification: modifications.find((m) => /79\.96/.test(m)) ?? modifications[0] })}>磷酸化位點</button>
          </div>
          <div className={s.fields}>
            <label>彙整層級<select value={options.level} onChange={(e) => { const level = e.target.value as Level; setOptions({ ...options, level, modification: options.modification || modifications[0] || "" }); }}>
              {(Object.keys(LEVEL) as Level[]).map((l) => <option key={l} value={l} disabled={l.endsWith("site") && !modifications.length}>{LEVEL[l]}</option>)}</select></label>
            <label>參考通道<select value={options.reference} onChange={(e) => set("reference", e.target.value as Options["reference"])}>
              <option value="virtual">虛擬參考（通道平均）</option><option value="real">真實參考（橋接樣本）</option><option value="none">不使用（觀察批次效應）</option></select></label>
            {options.reference === "real" && <label>參考樣本名稱包含<input value={options.referenceTag} onChange={(e) => set("referenceTag", e.target.value)} /><small>每個 plex 只能有一個</small></label>}
            <label>彙整方法<select value={options.aggregation} onChange={(e) => set("aggregation", e.target.value as Options["aggregation"])}><option value="median">中位數比值</option><option value="weighted">加權中位數比值</option></select><small>差異超過 20 倍時可選加權</small></label>
            <label>樣本間正規化<select value={options.norm} onChange={(e) => set("norm", e.target.value as Norm)}><option value="MD">中位數置中（MD）</option><option value="GN">全域正規化（GN）</option><option value="None">不處理</option></select></label>
            {options.level.endsWith("site") && <label>修飾<select value={options.modification} onChange={(e) => set("modification", e.target.value)}>{modifications.map((m) => <option key={m}>{m}</option>)}</select></label>}
            {options.level.endsWith("site") && number("minSiteProbability", "位點定位機率下限", 0.05, 1)}
          </div>
          <details><summary>品質門檻與進階選項</summary>
            <div className={s.fields}>
              {number("minProbability", "PSM 機率下限", 0.05, 1)}
              {number("minPurity", "離子純度下限", 0.05, 1, "降低共碎裂造成的比值壓縮")}
              {number("minIntensity", "移除最低強度比例", 0.005, 0.5, "0.05 表示最低 5%")}
              {number("minResolution", "解析度下限", 5000, 1e6, "Astral 建議 45000")}
              {number("minSnr", "總訊噪比下限", 100, 1e6, "Astral 建議 1000")}
              {([["bestPsm", "同次分析只留最強的 PSM"], ["uniqueOnly", "只用唯一胜肽"], ["removeOutliers", "剔除四分位距離群值"], ["requireLabel", "只用帶有標籤的胜肽"], ["splitDeuterated", "35-plex 拆分氘標記子群組"]] as const).map(([k, label]) => (
                <label key={k} className={s.check}><input type="checkbox" checked={options[k]} onChange={(e) => set(k, e.target.checked)} />{label}</label>
              ))}
            </div>
          </details>
          <div className={s.actions}>
            <button type="button" className={s.primary} onClick={() => run(files, options)}>執行彙整</button>
            {stale && <span className={s.warn}>設定或檔案已變更，下方仍是先前的結果。</span>}
          </div>
          {result && (
            <>
              <div className={s.table}><table><thead><tr><th>過濾項目</th>{result.value.audit.map((x) => <th key={x.plex} className={s.num}>{x.plex}</th>)}</tr></thead>
                <tbody>
                  <tr><td>匯入的 PSM</td>{result.value.audit.map((x) => <td key={x.plex} className={s.num}>{x.input.toLocaleString()}</td>)}</tr>
                  {[...new Set(result.value.audit.flatMap((x) => x.steps.map((k) => k.reason)))].map((r) => (
                    <tr key={r}><td>{r}</td>{result.value.audit.map((x) => <td key={x.plex} className={s.num}>{(-(x.steps.find((k) => k.reason === r)?.removed ?? 0) || 0).toLocaleString()}</td>)}</tr>
                  ))}
                  <tr><td><b>保留</b></td>{result.value.audit.map((x) => <td key={x.plex} className={s.num}><b>{x.kept.toLocaleString()}</b></td>)}</tr>
                </tbody></table></div>
              <p className={s.note}>另外在彙整時剔除 {result.value.outliers.toLocaleString()} 個離群比值。</p>
              {result.value.notes.map((n) => <p key={n} className={s.warn}>{n}</p>)}
              {same && <p className={s.warn}>與 {same.file} 對照：共同 {same.rows.toLocaleString()} 列、{same.samples} 個樣本，相關係數 {Number.isFinite(same.r) ? same.r.toFixed(4) : "無法計算"}，絕對差中位數 {same.medianAbsoluteDifference.toFixed(3)}（log2）。</p>}
            </>
          )}
        </section>
      )}

      {matrix && (
        <>
          <section className={s.panel} aria-labelledby="fp-qc">
            <h2 id="fp-qc">3. 樣本與品質</h2>
            <div className={s.metrics}>
              <div><strong>{matrix.rows.length.toLocaleString()}</strong>{LEVEL[matrix.level]}</div>
              <div><strong>{matrix.samples.length}</strong>樣本</div>
              <div><strong>{((completeRows(matrix) / matrix.rows.length) * 100).toFixed(1)}%</strong>所有樣本都有數值</div>
            </div>
            <details><summary>設定組別與配對（{groups.length ? groups.join("、") : "尚未分組"}）</summary>
              <p className={s.note}>系統先由樣本名稱推測。配對比較時，同一位受試者的樣本請填相同編號。請勿填入姓名或病歷號。</p>
              <div className={s.table}><table><thead><tr><th>樣本</th><th>plex</th><th>組別</th><th>受試者</th></tr></thead><tbody>
                {samples.map((x) => (
                  <tr key={x.name}><td>{x.name}</td><td>{x.plex || "未標示"}</td>
                    {(["condition", "subject"] as const).map((k) => <td key={k}><input aria-label={`${x.name} 的${k === "condition" ? "組別" : "受試者"}`} value={x[k]} onChange={(e) => setEdits({ ...edits, [x.name]: { ...edits[x.name], [k]: e.target.value } })} /></td>)}
                  </tr>
                ))}</tbody></table></div>
            </details>
            <Legend items={[...groups.slice(0, 3).map((g) => ({ color: groupColor(groups, g), label: g })), ...(groups.length > 3 || samples.some((x) => !x.condition) ? [{ color: groupColor(groups, ""), label: "其他" }] : [])]} />
            <div className={s.charts}>
              <div><h3>各樣本分布</h3><p className={s.note}>中位數應大致對齊。盒為四分位，細線為 5 至 95 百分位。</p><SampleBoxes qc={qc} samples={samples} groups={groups} unit={unit} /></div>
              <div><h3>主成分分析</h3><p className={s.note}>若樣本依 plex 而非組別分開，表示仍有批次效應。</p>
                {components && components.points.length ? <PcaPlot points={components.points} explained={components.explained} samples={samples} groups={groups} /> : <p>至少需要 3 個樣本與 2 列無缺失的資料。</p>}</div>
            </div>
          </section>

          <section className={s.panel} aria-labelledby="fp-diff">
            <h2 id="fp-diff">4. 兩組比較</h2>
            {groups.length < 2 ? <p>請先在上方設定至少兩個組別。</p> : (
              <>
                <div className={s.inline}>
                  <label>組別 A<select value={a} onChange={(e) => { setA(e.target.value); if (e.target.value === b) setB(a); }}>{groups.map((g) => <option key={g}>{g}</option>)}</select></label>
                  <label>組別 B<select value={b} onChange={(e) => { setB(e.target.value); if (e.target.value === a) setA(b); }}>{groups.map((g) => <option key={g}>{g}</option>)}</select></label>
                  <label>log2 差值門檻<input type="number" min={0} step={0.1} value={minFc} onChange={(e) => setMinFc(Math.max(0, Number(e.target.value)))} /></label>
                  <label>校正後 p 上限<input type="number" min={0} max={1} step={0.01} value={maxQ} onChange={(e) => setMaxQ(Number(e.target.value))} /></label>
                  <label className={s.check}><input type="checkbox" checked={paired} onChange={(e) => setPaired(e.target.checked)} />同一受試者配對</label>
                </div>
                {comparison.error ? <p className={s.error} role="alert">{comparison.error}</p> : (
                  <>
                    <Legend items={[{ color: UP, label: `${a} 較高 ${up}` }, { color: DOWN, label: `${a} 較低 ${down}` }, { color: "#a9b7b5", label: "未達門檻" }]} />
                    <Volcano data={comparison.data} a={a} b={b} minFc={minFc} maxQ={maxQ} chosen={chosen} onChoose={setChosen} />
                    <p className={s.note}>{paired ? "配對 t 檢定" : "Welch t 檢定"}，以 Benjamini–Hochberg 校正，每組至少 3 個數值才檢定。中位數置中假設多數蛋白沒有改變；若改變的方向明顯偏向一側，差值會略為偏移。</p>
                    <div className={s.actions}>
                      <button type="button" className={s.button} onClick={() => download(`compare_${stem}_${a}_vs_${b}.csv`, differenceCsv(comparison.data, a, b))}>下載比較結果</button>
                      <button type="button" className={s.button} onClick={() => download(`${matrix.scale}_${stem}.csv`, matrixCsv(matrix))}>下載{matrix.scale === "ratio" ? "比值" : "豐度"}表</button>
                      {!report && result?.value.abundance && <button type="button" className={s.button} onClick={() => download(`abundance_${stem}.csv`, matrixCsv(result.value.abundance!))}>下載豐度表</button>}
                      <button type="button" className={s.button} onClick={() => download(`features_${stem}.csv`, featureCsv(matrix, samples))}>下載建模用特徵表</button>
                    </div>
                    <div className={s.inline}><label>搜尋基因或 accession<input type="search" value={query} onChange={(e) => setQuery(e.target.value)} /></label></div>
                    <div className={s.table}><table><thead><tr><th>{LEVEL[matrix.level]}</th>{matrix.level !== "gene" && <th>基因</th>}<th className={s.num}>log2 差值</th><th className={s.num}>p</th><th className={s.num}>校正後 p</th><th className={s.num}>n（A、B）</th><th className={s.num}>PSM</th><th>3D 結構</th></tr></thead>
                      <tbody>{[...listed.filter((d) => d.index === chosen), ...listed.filter((d) => d.index !== chosen)].slice(0, SHOWN).map((d) => (
                        <tr key={d.index} className={d.index === chosen ? s.chosen : undefined}>
                          <td>{d.index}</td>{matrix.level !== "gene" && <td>{d.gene}</td>}
                          <td className={s.num}>{Number.isFinite(d.log2fc) ? d.log2fc.toFixed(2) : "無"}</td><td className={s.num}>{pText(d.p)}</td><td className={s.num}>{pText(d.q)}</td>
                          <td className={s.num}>{d.nA}、{d.nB}</td><td className={s.num}>{d.psms ?? "無"}</td>
                          <td>{d.accession ? <Link prefetch={false} href={structureLink(d.accession)}>{d.accession}</Link> : "無"}</td>
                        </tr>
                      ))}</tbody></table></div>
                    {listed.length > SHOWN && <p className={s.note}>顯示前 {SHOWN} 列，共 {listed.length.toLocaleString()} 列。下載檔包含全部。</p>}
                  </>
                )}
              </>
            )}
          </section>
        </>
      )}
    </div>
  );
}
