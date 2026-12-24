# -*- coding: utf-8 -*-
"""
受試者數 × 試次數規劃（單樣本／配對設計，雙尾 t）。

  python plan_sample_size.py --dz 0.5                                       # 已知標準化效應
  python plan_sample_size.py --effect 30 --sd-between 25 --sd-trial 120     # 以原單位估計，列出試次數取捨
  python plan_sample_size.py --pilot inferential_metrics.csv                # 由真人 pilot 的 dz 信賴下限保守估計
  加 --tests 33：以 alpha/33 規劃（Holm 最嚴格的一步）

每人條件差值的變異 = sd_between² + 2·sd_trial²/k（k = 每條件有效試次數）。
模擬資料的 dz 是反應器設定值，不能用來決定樣本數，因此會被拒絕。
"""
import argparse, math, sys
from scipy import optimize, stats

MAX_N = 100000


def power_dz(dz, n, alpha=0.05):
    df, nc, tc = n - 1, abs(dz) * math.sqrt(n), stats.t.ppf(1 - alpha / 2, n - 1)
    p = stats.nct.sf(tc, df, nc) + stats.nct.cdf(-tc, df, nc)
    return float(p) if math.isfinite(p) else 1.0


def n_for_power(dz, power=0.8, alpha=0.05):
    """達到 power 的最小受試者數；超過 MAX_N 回傳 None。"""
    if not math.isfinite(dz) or abs(dz) < 1e-6:
        return None
    lo, hi = 2, 4
    while power_dz(dz, hi, alpha) < power:
        lo, hi = hi, hi * 2
        if hi > MAX_N:
            return None
    while lo < hi:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if power_dz(dz, mid, alpha) >= power else (mid + 1, hi)
    return lo


def dz_from_components(effect, sd_between, sd_trial, trials):
    return effect / math.sqrt(sd_between ** 2 + 2 * sd_trial ** 2 / trials)


def dz_ci(dz, n, conf=0.8):
    """dz 的非中心 t 信賴區間。"""
    t, df = dz * math.sqrt(n), n - 1

    def solve(q):
        return optimize.brentq(lambda nc: stats.nct.cdf(t, df, nc) - q, t - 10 - abs(t), t + 10 + abs(t)) / math.sqrt(n)
    a = (1 - conf) / 2
    return solve(1 - a), solve(a)


def main():
    ap = argparse.ArgumentParser(description='Sample size and trial count planning')
    ap.add_argument('--dz', type=float)
    ap.add_argument('--effect', type=float); ap.add_argument('--sd-between', type=float); ap.add_argument('--sd-trial', type=float)
    ap.add_argument('--trials', type=int, nargs='+', default=[10, 20, 40, 80, 160])
    ap.add_argument('--pilot', help='analyze_battery_template.py --empirical 產生的 inferential_metrics.csv')
    ap.add_argument('--conf', type=float, default=0.8, help='pilot dz 信賴區間（預設 0.8，取下限）')
    ap.add_argument('--power', type=float, default=0.9); ap.add_argument('--alpha', type=float, default=0.05)
    ap.add_argument('--tests', type=int, default=1, help='Holm 家族大小')
    a = ap.parse_args()
    alpha = a.alpha / a.tests
    show = lambda n: str(n) if n else f'> {MAX_N}'
    print(f'power = {a.power}, alpha = {alpha:.5g}（{a.alpha} / {a.tests}）')
    if a.dz is not None:
        print(f'dz = {a.dz}: N = {show(n_for_power(a.dz, a.power, alpha))}')
    elif a.effect is not None:
        if a.sd_between is None or a.sd_trial is None:
            sys.exit('--effect 需要 --sd-between 與 --sd-trial')
        print('每條件試次\tdz\tN')
        for k in a.trials:
            d = dz_from_components(a.effect, a.sd_between, a.sd_trial, k)
            print(f'{k}\t{d:.3f}\t{show(n_for_power(d, a.power, alpha))}')
    elif a.pilot:
        import pandas as pd
        df = pd.read_csv(a.pilot, encoding='utf-8-sig')
        if 'data_source' not in df or (df['data_source'].dropna() != 'empirical').any() or df['data_source'].dropna().empty:
            sys.exit('拒絕：此檔不是真人資料（data_source 必須為 empirical）。模擬效應量是設定值，不能用來決定樣本數。')
        print('作業\tn\tdz\tdz 下限\tN（以下限規劃）')
        for r in df[(df['design'] == 'one_sample') & df['effect_size'].notna()].itertuples():
            lo = dz_ci(abs(r.effect_size), int(r.n), a.conf)[0]
            print(f"{r.task_id}\t{int(r.n)}\t{r.effect_size:.2f}\t{lo:.2f}\t{show(n_for_power(lo, a.power, alpha)) if lo > 0 else '下限 ≤ 0：pilot 不足以規劃'}")
    else:
        ap.error('需要 --dz、--effect 或 --pilot 其中之一')


if __name__ == '__main__':
    main()
