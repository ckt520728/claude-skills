# -*- coding: utf-8 -*-
"""
主要指標的校準檢查（cognitive-task-pilot）：用大量模擬受試者回答兩個只看「顯著」看不出來的問題。

- null：responder 拿掉條件效應後，每 k 人當一個研究，未校正 p < .05 的比例應約 5%。
  明顯偏高表示指標本身有偏誤（常見於取最小值、最大值或比值的指標）。
- recovery：responder 保留效應時，大樣本平均應等於程式設定的效應。不等表示 responder 或計分有錯。

用法：
  python check_calibration.py null     <無效應 sessions.json> --task A21 [--metric blink_depth_mean] [--per-study 10]
  python check_calibration.py recovery <有效應 sessions.json> --task A02 --expected 4.7

只接受模擬資料。結束碼：0 通過、1 需檢查、2 資料不足。
"""
import argparse, math, sys
from pathlib import Path
import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pilot_common import load_registry, load_sessions  # noqa: E402
from pilot_stats import EPS, select_sessions, wilson  # noqa: E402


def null_rate(values, per_study=10, alpha=0.05):
    """回傳 dict(studies, hits, rate, ci)。零變異的研究不可檢定，不計入。"""
    x = np.asarray(values, float)
    hits = studies = 0
    for i in range(0, len(x) - per_study + 1, per_study):
        g = x[i:i + per_study]
        if g.std(ddof=1) <= EPS * max(1.0, abs(g.mean())):
            continue
        studies += 1; hits += stats.ttest_1samp(g, 0).pvalue < alpha
    return dict(studies=studies, hits=int(hits), rate=hits / studies if studies else math.nan, ci=wilson(int(hits), studies))


def recovery(values, expected):
    """大樣本平均、95% CI，以及設定值是否落在 CI 內。"""
    x = np.asarray(values, float); m = float(x.mean()); se = float(x.std(ddof=1)) / math.sqrt(len(x))
    h = float(stats.t.ppf(0.975, len(x) - 1)) * se
    return dict(n=len(x), mean=m, ci=(m - h, m + h), covers=m - h <= expected <= m + h)


def main():
    ap = argparse.ArgumentParser(description='Null false-positive rate and effect recovery of a primary DV')
    ap.add_argument('mode', choices=['null', 'recovery']); ap.add_argument('sessions'); ap.add_argument('--task', required=True)
    ap.add_argument('--metric', help='預設為登錄表的 dvKey'); ap.add_argument('--registry')
    ap.add_argument('--per-study', type=int, default=10); ap.add_argument('--expected', type=float)
    a = ap.parse_args()
    hyp = load_registry(a.registry).get(a.task, {}); metric = a.metric or hyp.get('dvKey')
    if not metric:
        ap.error('登錄表沒有這項作業，請用 --metric 指定指標')
    if a.per_study < 2:
        ap.error('--per-study 至少為 2')
    if hyp.get('design') in ('between', 'proportion') and not a.metric:
        ap.error(f"{hyp['design']} 設計不適用本工具（只檢查受試者內差值的單樣本 t）")
    inc, _, _ = select_sessions(load_sessions(a.sessions), a.task, simulation=True, metric=metric, policy=hyp.get('session_policy'))
    x = [s['summary'][metric] for s in inc]
    print(f'{a.task} {metric}：{len(x)} 位模擬受試者有數值')
    if a.mode == 'recovery':
        if a.expected is None:
            ap.error('recovery 需要 --expected（responder 設定的效應，原單位）')
        if len(x) < 30:
            print('少於 30 人，平均太不穩定，無法判斷。'); return 2
        r = recovery(x, a.expected)
        print(f"平均 {r['mean']:.4g}，95% CI [{r['ci'][0]:.4g}, {r['ci'][1]:.4g}]；設定值 {a.expected:g}")
        print('設定值在 CI 內。' if r['covers'] else '設定值不在 CI 內：檢查 responder 讀的欄位與計分。差距很小時，也可能是人數多或指標本身的輕微偏誤。')
        return 0 if r['covers'] else 1
    r = null_rate(x, a.per_study)
    if r['studies'] < 100:
        print(f"只有 {r['studies']} 個可檢定的研究，至少需要 100 個（{100 * a.per_study} 人）。"); return 2
    lo, hi = r['ci']
    print(f"p < .05：{r['hits']}/{r['studies']} = {r['rate']:.1%}（Wilson 95% CI {lo:.1%}–{hi:.1%}）")
    if lo > 0.05:
        print('高於 5%：先換亂數種子並加大研究數重跑；仍偏高就代表指標有偏誤，不可直接對 0 檢定。'); return 1
    print('沒有偵測到誤判率偏高。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
