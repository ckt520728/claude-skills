/** 人工合成的示範資料（兩組 TMT10，8 位虛構受試者的腫瘤／正常配對）。數值不是任何研究的實測。 */
export interface DemoFile { name: string; plex: string; text: string }

/** [基因, UniProt accession, 設定的腫瘤減正常 log2 差值] */
export const DEMO_TRUTH: [string, string, number][] = [
  ["CA9", "Q16790", 3], ["VEGFA", "P15692", 2], ["PTX3", "P26022", 1.6], ["SLC2A1", "P11166", 1.8], ["LDHA", "P00338", 1.4],
  ["VIM", "P08670", 1.5], ["PKM", "P14618", 1.3], ["FN1", "P02751", 0],
  ["ALDOB", "P05062", -2.4], ["FBP1", "P09467", -2.1], ["LRP2", "P98164", -1.8],
  ["ALB", "P02768", 0], ["TF", "P02787", 0], ["C3", "P01024", 0], ["ACTB", "P60709", 0], ["GAPDH", "P04406", 0],
  ["HNRNPC", "P07910", 0], ["HSP90AA1", "P07900", 0], ["HSP90AB1", "P08238", 0], ["HSPA8", "P11142", 0], ["HSPD1", "P10809", -1.4],
  ["ATP5F1B", "P06576", -1.5], ["EEF1A1", "P68104", 0], ["EEF2", "P13639", 0], ["FLNA", "P21333", 0], ["YWHAE", "P62258", 0],
  ["YWHAZ", "P63104", 0], ["CFL1", "P23528", 0], ["PFN1", "P07737", 0], ["VCL", "P18206", 0], ["ACTN1", "P12814", 0], ["MSN", "P26038", 0],
];

/** 只有 PTX3 使用真實序列的胰蛋白酶切胜肽，因此示範資料只有它能把胜肽標到 3D 結構上。 */
export const DEMO_REAL_PEPTIDES = "P26022";
const PTX3 =
  "MHLLAILFCALWSAVLAENSDDYDLMYVNLDNEIDNGLHPTEDPTPCACGQEHSEWDKLFIMLENSQMRERMLLQATDDVLRGELQRLREELGRLAESLARPCAPGAPAEARLTSALDELLQATRDAGRRLARMEGAEAQRPEEAGRALAAVLEELRQTRADLHAVQGWAARSWLPAGCETAILFPMRSKKIFGSVHPVRPMRLESFSACIWVKATDVLNKTILFSYGTKRNPYEIQLYLSYQSIVFVVGGEENKLVAEAMVSLGRWTHLCGTWNSEEGLTSLWVNGELAATTVEMATGHIVPEGGILQIGQEKNGCCVGGGFDETLAFSGRLTGFNIWDSVLSNEEIRETGGAESCHIRGNIVGWGVTEIQPHGGAQYVS";

const CHANNELS = ["126", "127N", "127C", "128N", "128C", "129N", "129C", "130N", "130C", "131N"];

function generator(seed: number) {
  let a = seed >>> 0;
  const uniform = () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), a | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const normal = () => Math.sqrt(-2 * Math.log(1 - uniform())) * Math.cos(2 * Math.PI * uniform());
  return { uniform, normal };
}

function digest(sequence: string) {
  const out: { peptide: string; start: number }[] = [];
  let start = 1;
  for (const peptide of sequence.split(/(?<=[KR])(?!P)/)) {
    if (peptide.length >= 7 && peptide.length <= 30) out.push({ peptide, start });
    start += peptide.length;
  }
  return out;
}

export function demoFiles(): DemoFile[] {
  const { uniform, normal } = generator(20261222);
  const amino = "ADEFGHILNPQSTVY";
  const invent = () => Array.from({ length: 8 + Math.floor(uniform() * 6) }, () => amino[Math.floor(uniform() * amino.length)]).join("") + (uniform() < 0.5 ? "K" : "R");
  const proteins = DEMO_TRUTH.map(([gene, accession, effect]) => ({
    gene, accession, effect, level: 15 + 2 * normal(), subject: Array.from({ length: 8 }, () => 0.25 * normal()),
    peptides: accession === DEMO_REAL_PEPTIDES ? digest(PTX3).slice(2, 9) : Array.from({ length: 3 + Math.floor(uniform() * 5) }, (_, i) => ({ peptide: invent(), start: 20 + 25 * i })),
  }));
  const header = [
    "Spectrum", "Peptide", "Modified Peptide", "Charge", "Retention", "Probability", "Assigned Modifications", "Purity", "Protein Start", "Intensity",
    "Is Unique", "Is Decoy", "Is Contaminant", "Protein", "Protein ID", "Gene", "Protein Description", "Mapped Genes", "STY:79.9663",
  ];
  const files: DemoFile[] = [];
  for (let k = 0; k < 2; k++) {
    const plex = "Plex_" + "AB"[k];
    const people = [1, 2, 3, 4].map((i) => i + 4 * k);
    const names = [...people.flatMap((i) => ["Tumor_" + i, "Normal_" + i]), "NA", "pool" + (k + 1)];
    const loading = names.map(() => 0.35 * normal());
    const lines = [[...header, ...names.map((n) => "Intensity " + n)].join("\t")];
    let scan = 1000;
    for (const p of proteins) {
      // 同一蛋白在兩個 plex 的整體訊號不同，這就是參考通道要消除的批次效應
      const batch = 1.5 * normal();
      for (const { peptide, start } of p.peptides) {
        const flight = 1.2 * normal();
        const at = peptide.search(/[STY]/);
        const phospho = at >= 0 && uniform() < 0.15;
        for (let n = 1 + Math.floor(uniform() * 3); n > 0; n--) {
          scan += 1 + Math.floor(uniform() * 9);
          const depth = p.level + batch + flight + 0.4 * normal();
          const signal = names.map((name, c) => {
            if (name === "NA") return 0;
            const person = Number(/\d+$/.exec(name)![0]) - 1;
            const biology = name.startsWith("pool") ? p.effect / 2 : p.subject[person] + (name.startsWith("Tumor") ? p.effect : 0);
            const spike = uniform() < 0.008 ? 3 : 0;
            return uniform() < 0.004 ? 0 : 2 ** (depth + biology + loading[c] + 0.15 * normal() + spike);
          });
          const purity = uniform() < 0.08 ? 0.2 + 0.25 * uniform() : 0.7 + 0.3 * uniform();
          const probability = uniform() < 0.06 ? 0.55 + 0.3 * uniform() : 0.95 + 0.05 * uniform();
          const mods = ["N-term(229.1629)", ...(peptide.endsWith("K") ? [`${peptide.length}K(229.1629)`] : []), ...(phospho ? [`${at + 1}${peptide[at]}(79.9663)`] : [])];
          lines.push([
            `demo_${plex}.${scan}.${scan}.2`, peptide, phospho ? `${peptide.slice(0, at + 1)}[80]${peptide.slice(at + 1)}` : "", "2", (scan * 0.9).toFixed(1), probability.toFixed(4),
            mods.join(", "), purity.toFixed(3), start, Math.round(2 ** (depth + 6)), "true", "false", "false",
            `sp|${p.accession}|${p.gene}_HUMAN`, p.accession, p.gene, "合成示範資料", "",
            phospho ? `${peptide.slice(0, at + 1)}(0.980)${peptide.slice(at + 1)}` : "", ...signal.map((x) => Math.round(x)),
          ].join("\t"));
        }
      }
    }
    lines.push([
      `demo_${plex}.9999.9999.2`, "SYNTHETICK", "", "2", "9000", "0.99", "N-term(229.1629), 10K(229.1629)", "0.95", "1", "90000", "true", "false", "true",
      "contam_sp|DEMO|KERATIN", "DEMO", "KERATIN", "合成汙染蛋白", "", "", ...names.map((n) => (n === "NA" ? 0 : 40000)),
    ].join("\t"));
    files.push({ name: "psm.tsv", plex, text: lines.join("\n") + "\n" });
    files.push({ name: "annotation.txt", plex, text: CHANNELS.map((c, i) => `${c} ${names[i]}`).join("\n") + "\n" });
  }
  return files;
}
