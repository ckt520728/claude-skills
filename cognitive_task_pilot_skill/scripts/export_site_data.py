# -*- coding: utf-8 -*-
"""
把群體分析結果轉成分享網站用的 data/site.json（cognitive-task-pilot）。

用法：python export_site_data.py --analysis <analyze_battery_template.py 的輸出資料夾> --title "作業庫名稱" --out <網站>/data/site.json

只輸出登錄表的公開說明與群體層級的統計。受試者層級的 CSV、場次與試次不會輸出；
輸出前再用 sessions.json 的 participant_id 與 session_id 比對結果欄位，出現任何一個就中止。
"""
import argparse, json, math, sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pilot_common import load_registry, load_sessions, write_json  # noqa: E402


def build(analysis, title, registry=None):
    analysis = Path(analysis); registry = registry or load_registry()
    res = pd.read_csv(analysis / 'inferential_metrics.csv', encoding='utf-8-sig')
    qc = json.loads((analysis / 'qc_report.json').read_text(encoding='utf-8'))
    unknown = sorted(set(res['task_id']) - set(registry))
    if unknown:
        raise SystemExit(f"登錄表沒有這些作業：{', '.join(unknown)}。請先補登錄表再匯出。")

    def num(row, key):
        v = row.get(key)
        return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else None

    rows = {r['task_id']: r for r in res.to_dict('records')}
    tasks = []
    for tid, h in registry.items():
        r = rows.get(tid); n = num(r, 'n') if r else None
        text = lambda k: (h.get(k) or {}).get('zh-TW') or (h.get(k) or {}).get('en') or ''  # noqa: E731
        tasks.append({
            'id': tid, 'name': text('name') or tid, 'statement': text('statement'), 'metric': h['dvKey'], 'unit': h.get('unit', ''),
            'design': h.get('design', 'one_sample'), 'oneShot': h.get('session_policy') == 'first', 'dvNote': h.get('dv_note'),
            'benchmark': h.get('benchmark'), 'benchmarkStatus': (h.get('benchmark_check') or {}).get('status', 'unverified'),
            'result': None if not n else {
                'simulated': r['data_source'] != 'empirical', 'n': int(n), 'estimate': num(r, 'estimate'),
                'ciLow': num(r, 'ci95_low'), 'ciHigh': num(r, 'ci95_high'), 'p': num(r, 'p'), 'pHolm': num(r, 'p_holm'),
                'note': r['note'] if isinstance(r.get('note'), str) else '', 'qcStatus': (qc.get(tid) or {}).get('status', 'NOT_EVALUABLE')}})
    m = num(res.iloc[0].to_dict(), 'holm_family_size') if len(res) else None
    return {'title': title, 'familySize': int(m) if m is not None else None, 'tasks': tasks}


def leaked_ids(data, sessions):
    """結果欄位中出現的受試者或場次代碼。登錄表文字不比對：短代碼（P1）會撞上 ERP「P1/N1」這類術語。"""
    text = json.dumps([t['result'] for t in data['tasks']], ensure_ascii=False)
    ids = {str(s[k]) for s in sessions for k in ('participant_id', 'session_id') if s.get(k)}
    return sorted(i for i in ids if i in text)


def main():
    ap = argparse.ArgumentParser(description='Export group-level results for the shareable website')
    ap.add_argument('--analysis', required=True); ap.add_argument('--title', required=True)
    ap.add_argument('--out', required=True); ap.add_argument('--registry')
    a = ap.parse_args()
    data = build(a.analysis, a.title, load_registry(a.registry))
    found = leaked_ids(data, load_sessions(Path(a.analysis) / 'sessions.json'))
    if found:
        raise SystemExit(f'輸出含有受試者或場次代碼，已中止（{len(found)} 個）。請檢查 note 欄。')
    write_json(Path(a.out), data)
    done = [t for t in data['tasks'] if t['result']]
    print(f"{len(data['tasks'])} 項作業，{len(done)} 項有結果，其中 {sum(t['result']['simulated'] for t in done)} 項是模擬資料 -> {a.out}")


if __name__ == '__main__':
    main()
