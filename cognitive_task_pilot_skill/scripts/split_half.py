# -*- coding: utf-8 -*-
"""
條件差值的分半信度（隨機分半 × Spearman-Brown）。

群體效應穩健不代表能分辨個體差異；若要拿作業指標做相關、分組或臨床判讀，先看這個值。

  python split_half.py sessions.json --task A03 --factor compat --levels incompatible compatible --where load=low
  --dv rt（預設，只取答對試次）或 --dv correct
"""
import argparse, json, sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pilot_common import load_sessions  # noqa: E402
from pilot_stats import select_sessions  # noqa: E402


def trial_values(session, factor, level, where, dv, min_rt):
    out = []
    for t in session.get('trials') or []:
        c = t.get('condition') or {}
        if t.get('is_practice') or str(c.get(factor)) != level or any(str(c.get(k)) != v for k, v in where.items()):
            continue
        if set(t.get('flags') or []) & {'timeout', 'dropped_frames', 'visibility_lost'}:
            continue
        if dv == 'correct':
            if isinstance(t.get('correct'), bool):
                out.append(float(t['correct']))
        else:
            rt = (t.get('response') or {}).get('rt_ms')
            if t.get('correct') is not False and rt is not None and rt >= min_rt:
                out.append(float(rt))
    return np.array(out)


def split_half(pairs, splits=2000, seed=1):
    """pairs：[(a 條件試次, b 條件試次), ...]。回傳 (SB 校正信度中位數, 2.5%, 97.5%)，為分半間的分布，不是抽樣 CI。"""
    rng = np.random.default_rng(seed)

    def halves(x):
        idx = np.argsort(rng.random((splits, len(x))), axis=1); h = len(x) // 2
        return x[idx[:, :h]].mean(axis=1), x[idx[:, h:]].mean(axis=1)
    h1, h2 = [], []
    for a, b in pairs:
        a1, a2 = halves(a); b1, b2 = halves(b)
        h1.append(a1 - b1); h2.append(a2 - b2)
    h1, h2 = np.array(h1), np.array(h2)
    z1, z2 = h1 - h1.mean(axis=0), h2 - h2.mean(axis=0)
    den = np.sqrt((z1 ** 2).sum(axis=0) * (z2 ** 2).sum(axis=0))
    r = np.divide((z1 * z2).sum(axis=0), den, out=np.full(splits, np.nan), where=den > 1e-12)
    r = r[np.isfinite(r) & (r > -1)]
    if not len(r):
        return (np.nan,) * 3
    sb = 2 * r / (1 + r)
    return float(np.median(sb)), float(np.quantile(sb, 0.025)), float(np.quantile(sb, 0.975))


def main():
    ap = argparse.ArgumentParser(description='Split-half reliability of a condition difference')
    ap.add_argument('sessions'); ap.add_argument('--task', required=True); ap.add_argument('--factor', required=True)
    ap.add_argument('--levels', nargs=2, required=True, help='a b：計算 a − b')
    ap.add_argument('--where', nargs='*', default=[], help='其他條件限制，例如 load=low')
    ap.add_argument('--dv', choices=['rt', 'correct'], default='rt'); ap.add_argument('--min-rt', type=float, default=150)
    ap.add_argument('--splits', type=int, default=2000); ap.add_argument('--simulation', action='store_true')
    a = ap.parse_args()
    where = dict(w.split('=', 1) for w in a.where)
    inc, _, _ = select_sessions(load_sessions(a.sessions), a.task, simulation=a.simulation)
    pairs = [[trial_values(s, a.factor, lv, where, a.dv, a.min_rt) for lv in a.levels] for s in inc]
    kept = [p for p in pairs if min(len(p[0]), len(p[1])) >= 4]
    if len(kept) < 3:
        conds = sorted({json.dumps(t.get('condition'), ensure_ascii=False) for s in inc[:1] for t in s.get('trials') or []})[:4]
        sys.exit(f'可用受試者只有 {len(kept)} 位（需 ≥ 3 位且每條件 ≥ 4 試次）。條件欄位範例：{conds}')
    m, lo, hi = split_half(kept, a.splits)
    print(f'{a.task} {a.levels[0]} − {a.levels[1]}（{a.dv}）：N = {len(kept)}，排除 {len(pairs) - len(kept)}，每條件試次中位數 {np.median([len(x) for p in kept for x in p]):g}')
    if m > 0:
        print(f'分半信度（Spearman-Brown）= {m:.2f}，分半範圍 [{max(lo, -1):.2f}, {hi:.2f}]')
    else:
        print('分半信度 ≤ 0：在目前的試次數下，偵測不到穩定的個體差異')
    if len(kept) < 30:
        print('注意：N < 30 時信度估計很不穩定，只能當初步參考。')


if __name__ == '__main__':
    main()
