# -*- coding: utf-8 -*-
"""
資料品質檢查（逐試次）。規格 docs/data-schema.md 規定每個試次都有 flags、dropped_frames、response.rt_ms、correct，
因此所有作業都能檢查；只有在沒有 trials 時才退回 summary 欄位。只計正式試次（is_practice = false）。

門檻是實驗室操作慣例，不是文獻標準；正式收案前應寫進預先登記的排除規則。
"""
import math
from pilot_stats import wilson

TIMEOUT_MILD, TIMEOUT_SEVERE = 0.05, 0.15
ANTICIPATION_RATE, DROPPED_RATE, CEILING = 0.05, 0.05, 0.98
MIN_RT_MS = 150
SEVERITY = {'NORMAL': 0, 'NOT_EVALUABLE': 0, 'NO_PRIMARY_DV': 0, 'DESIGN_CEILING': 1, 'OPERATIONAL_DEVIATION': 2,
            'DESIGN_TIMING_ISSUE': 2, 'DESIGN_TOO_DIFFICULT': 3, 'EFFECT_REVERSED': 4}
ACCURACY_UNITS = ('proportion', 'items', 'd′')


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def session_qc(s):
    """單一場次的品質計數。值為 None 代表資料中沒有可檢查的欄位。"""
    trials = [t for t in s.get('trials') or [] if not t.get('is_practice')]
    summ = s.get('summary') or {}
    out = dict(participant_id=s.get('participant_id'), n=len(trials), timeouts=None, anticipations=None, n_rt=0,
               dropped=None, visibility=None, n_scored=0, n_correct=0)
    min_rt = (s.get('config') or {}).get('min_rt_ms')
    min_rt = min_rt if _num(min_rt) else MIN_RT_MS
    if trials:
        flags = [set(t.get('flags') or []) for t in trials]
        resp = [t.get('response') or {} for t in trials]
        out['timeouts'] = sum('timeout' in f or r.get('timedOut') is True for f, r in zip(flags, resp))
        rts = [r.get('rt_ms') for r in resp]
        out['n_rt'] = sum(_num(r) for r in rts)
        out['anticipations'] = sum(any(x.startswith('anticipat') for x in f) or (_num(r) and r < min_rt) for f, r in zip(flags, rts))
        out['dropped'] = sum('dropped_frames' in f or (t.get('dropped_frames') or 0) > 0 for f, t in zip(flags, trials))
        out['visibility'] = sum('visibility_lost' in f for f in flags)
        scored = [t['correct'] for t in trials if isinstance(t.get('correct'), bool)]
        out['n_scored'], out['n_correct'] = len(scored), sum(scored)
    hidden = sum(e.get('type') == 'visibilitychange' and e.get('detail') == 'hidden' for e in s.get('events') or [])
    # summary 計數可能涵蓋試次旗標沒有的情況，取較大者
    for key, names in (('timeouts', ['n_timeouts']), ('dropped', ['n_dropped_frame_trials', 'n_exposure_errors']), ('visibility', ['n_visibility_lost'])):
        vals = [summ[k] for k in names if _num(summ.get(k))]
        if vals:
            out[key] = max(vals + ([out[key]] if out[key] is not None else []))
    if hidden:
        out['visibility'] = max(out['visibility'] or 0, hidden)
    if not out['n']:
        n = summ.get('n_main') or summ.get('n_main_trials')
        out['n'] = n if _num(n) else 0
    return out


def task_qc(included, hyp=None):
    """回傳 dict(status, alerts, notes, checks, participants)。participants 列出每位受試者的排除候選理由。"""
    hyp = hyp or {}
    rows = [session_qc(s) for s in included]
    res = dict(status='NORMAL', alerts=[], notes=[], checks=[], participants=[])
    if not rows:
        res['status'] = 'NOT_EVALUABLE'
        return res

    def raise_(status):
        if SEVERITY[status] > SEVERITY[res['status']]:
            res['status'] = status

    def rate(key, denom='n'):
        ok = [r for r in rows if r[key] is not None and r[denom]]
        return (sum(r[key] for r in ok) / sum(r[denom] for r in ok), sum(r[key] for r in ok)) if ok else (None, 0)

    reasons = {r['participant_id']: [] for r in rows}
    to, _ = rate('timeouts')
    if to is not None:
        res['checks'].append('超時率')
        if to > TIMEOUT_MILD:
            res['alerts'].append(f"【{'嚴重' if to > TIMEOUT_SEVERE else '輕度'}漏答】超時率 {to:.1%}"); raise_('OPERATIONAL_DEVIATION')
    an, _ = rate('anticipations', 'n_rt')
    if an is not None:
        res['checks'].append('搶按')
        if an > ANTICIPATION_RATE:
            res['alerts'].append(f'【搶按】{an:.1%} 的反應快於最短合理反應時間'); raise_('OPERATIONAL_DEVIATION')
    dr, k = rate('dropped')
    if dr is not None:
        res['checks'].append('掉格')
        if dr > DROPPED_RATE:
            res['alerts'].append(f'【硬體掉格】{dr:.1%} 的試次刺激幀數與預定不符'); raise_('DESIGN_TIMING_ISSUE')
        elif k:
            res['notes'].append(f'{k:g} 個試次掉格（{dr:.1%}）：分析時剔除這些試次')
    if any(r['visibility'] is not None for r in rows):
        res['checks'].append('切頁')
        v = sum(r['visibility'] or 0 for r in rows)
        if v:
            res['alerts'].append(f'【視窗切頁】{v:g} 次'); raise_('OPERATIONAL_DEVIATION')
    for r in rows:
        why = reasons[r['participant_id']]
        for key, denom, lim, label in (('timeouts', 'n', TIMEOUT_SEVERE, '超時'), ('anticipations', 'n_rt', ANTICIPATION_RATE, '搶按'), ('dropped', 'n', DROPPED_RATE, '掉格')):
            if r[key] is not None and r[denom] and r[key] / r[denom] > lim:
                why.append(f'{label} {r[key] / r[denom]:.0%}')

    scored = [r for r in rows if r['n_scored']]
    chance = hyp.get('chance')
    if scored and chance is not None:
        res['checks'].append('正確率地板')
        n, c = sum(r['n_scored'] for r in scored), sum(r['n_correct'] for r in scored)
        # Wilson 95% CI 下限沒有高於猜測水準 → 無法排除猜答
        if wilson(c, n)[0] <= chance:
            res['alerts'].append(f'【地板效應】正確率 {c / n:.1%}，未高於猜測水準 {chance:.0%}'); raise_('DESIGN_TOO_DIFFICULT')
        for r in scored:
            if r['n_scored'] >= 20 and wilson(r['n_correct'], r['n_scored'])[0] <= chance:
                reasons[r['participant_id']].append(f"正確率 {r['n_correct'] / r['n_scored']:.0%} 未高於猜測")
    # trial_accuracy = 'secondary'：試次的 correct 屬於次要作業（A06、A12），不代表主要 DV
    if scored and hyp.get('trial_accuracy') != 'secondary' and str(hyp.get('unit', '')).startswith(ACCURACY_UNITS):
        res['checks'].append('正確率天花板')
        acc = sum(r['n_correct'] / r['n_scored'] for r in scored) / len(scored)
        if acc > CEILING:
            res['alerts'].append(f'【天花板效應】平均正確率 {acc:.1%}；主要指標以正確率計算，條件差異會被壓縮'); raise_('DESIGN_CEILING')
    unchecked = [c for c in ('超時率', '搶按', '掉格', '切頁', '正確率地板') if c not in res['checks']]
    if unchecked:
        res['notes'].append('未檢查：' + '、'.join(unchecked) + ('（登錄表沒有 chance）' if '正確率地板' in unchecked and scored else ''))
    res['participants'] = [dict(participant_id=p, reasons=w) for p, w in reasons.items() if w]
    return res
