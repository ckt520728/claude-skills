import 'server-only';
import data from '@/data/site.json';

export type Task = {
  id: string; name: string; statement: string; metric: string; unit: string; design: string; oneShot: boolean;
  dvNote: string | null; benchmark: string | null; benchmarkStatus: string;
  result: null | {
    simulated: boolean; n: number; estimate: number | null; ciLow: number | null; ciHigh: number | null;
    p: number | null; pHolm: number | null; note: string; qcStatus: string;
  };
};

export const site = data as { title: string; familySize: number | null; tasks: Task[] };
export const taskById = new Map(site.tasks.map((task) => [task.id, task]));

const number = new Intl.NumberFormat('zh-TW', { maximumSignificantDigits: 3 });
export const show = (value: number | null) => (value === null ? '—' : number.format(value));
export const showP = (value: number | null) => (value === null ? '—' : value < 0.001 ? '< .001' : value.toFixed(3));

/** Plain-language reading of a result. A non-significant result is never called "no effect". */
export function reading({ design, result }: Task): string {
  if (!result) return '還沒有資料。';
  const source = result.simulated ? '這是模擬資料，效應由程式設定，不能當作證據。' : '';
  if (design === 'estimate') return `${source}這個指標只給估計值，不做檢定。`;
  if (design === 'proportion') return `${source}這是描述性的比例，不做檢定。`;
  if (result.pHolm === null) return `${source}目前無法計算檢定（人數不足或沒有變異）。`;
  return result.pHolm < 0.05
    ? `${source}校正後達統計顯著。請一併確認方向與資料品質。`
    : `${source}校正後未達統計顯著。這不等於沒有效應，也可能是人數或試次不足。`;
}
