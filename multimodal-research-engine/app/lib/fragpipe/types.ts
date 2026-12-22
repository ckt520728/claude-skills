export type Level = "gene" | "protein" | "peptide" | "modified-peptide" | "multi-site" | "single-site";
export type Norm = "None" | "MD" | "GN";
/** log2 尺度的矩陣。ratio 為相對參考通道的比值，abundance 為比值加回參考強度。 */
export type Scale = "ratio" | "abundance";

export interface Row {
  index: string;
  gene: string;
  accession: string;
  description?: string;
  /** 支持此列定量的 PSM 數 */
  psms: number | null;
  maxProb: number | null;
  /** log2 參考強度 */
  reference: number | null;
}

export interface Matrix {
  level: Level;
  norm: Norm;
  scale: Scale;
  samples: string[];
  rows: Row[];
  /** values[列][樣本]，缺失為 NaN */
  values: number[][];
}

export interface Sample {
  name: string;
  plex: string;
  channel: string;
  condition: string;
  /** 配對用的受試者或重複編號，可空白 */
  subject: string;
}

export interface Report extends Matrix {
  file: string;
  notes: string[];
}

export interface Psm {
  run: string;
  peptide: string;
  modified: string;
  charge: string;
  assigned: string;
  probability: number;
  purity: number;
  ms1: number;
  unique: boolean;
  mappedGenes: boolean;
  contaminant: boolean;
  accession: string;
  gene: string;
  description: string;
  start: number;
  /** 修飾名稱（例 STY:79.9663）→ PTMProphet 定位字串 */
  localization: Record<string, string>;
  intensity: number[];
  resolution: number[] | null;
  snr: number[] | null;
}

export interface PsmTable {
  plex: string;
  file: string;
  /** 報告離子欄名，順序同 Psm.intensity */
  channels: string[];
  psms: Psm[];
  localizations: string[];
  notes: string[];
}
