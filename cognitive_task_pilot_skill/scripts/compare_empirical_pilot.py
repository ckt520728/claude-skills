# -*- coding: utf-8 -*-
"""
Empirical vs Simulation Comparative Diagnostic Engine (Python / SciPy / Matplotlib)
Part of cognitive_task_pilot_skill
朱國大醫師 (Kwo-Ta Chu, MD, PhD) 認知神經科學實驗室規範

新受試者資料進來時：計算描述／推論統計、與模擬基準對照，並執行品質檢查。
規則：
- 實測只收完成、非模擬、同一 cohort 的場次，每位受試者取一場（預設最新；session_policy = first 取最早）；基準只收模擬場次。
- N < 2 或零變異：不可估計（不回報 p = 0）。登錄表 DV 缺失時不自動換指標。
- 「效應反向」只在 N ≥ 2、p < .05 且方向相反時提出；狀態取最嚴重者，不被後續檢查覆寫。
- 模擬效應量是反應器設定值：實測／模擬比率只作附註，不判定「設計缺陷」。
- QC 逐試次計算（pilot_qc.py）；未檢查的項目會列出。
- 附 Holm 校正 p；反向警示用未校正 p，屬於篩檢而非結論。
"""
from pathlib import Path
import math, argparse, sys, html
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pilot_common import load_registry, load_sessions, setup_font, write_json  # noqa: E402
from pilot_qc import SEVERITY, task_qc  # noqa: E402
from pilot_stats import holm, select_sessions, test_hypothesis  # noqa: E402


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def design_diff(emp, base):
    """實測與模擬 cohort 在版本、保真度、preset 上的差異（不同就不能直接比大小）。"""
    if not emp or not base:
        return []
    a, b = emp[0], base[0]
    pairs = [('task_version', a.get('task_version'), b.get('task_version')), ('fidelity', a.get('fidelity'), b.get('fidelity')),
             ('preset', (a.get('config') or {}).get('preset'), (b.get('config') or {}).get('preset'))]
    return [f'{k}: 實測 {x} / 模擬 {y}' for k, x, y in pairs if x != y]


def run_comparison(empirical_input, baseline_input, out_dir_str, registry_path_str=None):
    out_dir = Path(out_dir_str); fig_dir = out_dir / 'figures'; fig_dir.mkdir(parents=True, exist_ok=True)
    emp_all = load_sessions(empirical_input)
    base_all = load_sessions(baseline_input) if baseline_input else []
    registry = load_registry(registry_path_str)
    emp_tasks = sorted({s.get('task_id') for s in emp_all if s.get('task_id')})
    nan = math.nan

    rows, diag_out, emp_pids = [], [], set()
    for tid in emp_tasks:
        hyp = registry.get(tid, {})
        dv, policy = hyp.get('dvKey'), hyp.get('session_policy')
        qc_inc, ex, key = select_sessions(emp_all, tid, simulation=False, policy=policy)
        included = select_sessions(emp_all, tid, simulation=False, cohort=key, metric=dv, policy=policy)[0] if dv and qc_inc else []
        base_inc, _, _ = select_sessions(base_all, tid, simulation=True, metric=dv, policy=policy)
        emp_pids.update(s['participant_id'] for s in qc_inc)
        state = task_qc(qc_inc, hyp)
        alerts, notes, checks = state['alerts'], state['notes'], state['checks']

        def raise_(s):
            if SEVERITY[s] > SEVERITY[state['status']]:
                state['status'] = s
        if not qc_inc:
            notes.append('沒有完成、非模擬的場次')
        if ex['cohort']:
            notes.append(f"另有 {ex['cohort']} 場屬於其他 cohort（版本、設定或平台不同），未納入")
        empty = dict(metric=dv, design=hyp.get('design') or 'one_sample', n=0, estimate=nan, p=nan, ci95_low=nan, ci95_high=nan,
                     estimable=False, t=nan, effect_size=nan, sd=nan, note='')
        if not included:
            if qc_inc:
                notes.append(f'summary 沒有有效的主要 DV（{dv}）；不自動改用其他欄位')
            e, b = empty, dict(empty)
            if state['status'] == 'NORMAL':
                state['status'] = 'NO_PRIMARY_DV'
        else:
            if len(included) < len(qc_inc):
                notes.append(f'{len(qc_inc) - len(included)}/{len(qc_inc)} 人沒有有效的主要 DV；估計只代表有數值者')
            e = test_hypothesis(included, hyp)
            b = test_hypothesis(base_inc, hyp) if base_inc else dict(empty)
            direction = -1 if hyp.get('expectedDirection') == 'less_than_zero' else 1
            checks.append('效應方向')
            if e['design'] == 'proportion':
                notes.append('比例型假說：描述比例與 Wilson CI，不做方向檢定')
            elif e['design'] == 'estimate':
                notes.append(e['note'])
            elif not e['estimable']:
                notes.append(f"無法檢定方向：{e['note']}")
            elif e['estimate'] * direction < 0 and e['p'] < 0.05:
                alerts.append(f"【效應顯著反向】估計 {e['estimate']:.4g}、p = {e['p']:.4f}；請核對條件標籤、按鍵對應與計分")
                raise_('EFFECT_REVERSED')
            if num(b['estimate']) and abs(b['estimate']) > 1e-9 and num(e['estimate']):
                notes.append(f"實測／模擬比率 {e['estimate'] / b['estimate'] * 100:.1f}%（模擬效應為設定值，僅供參考）")
            diff = design_diff(included, base_inc)
            if diff:
                notes.append('實測與模擬設定不同，大小不可直接比較：' + '；'.join(diff))
            if e['n'] < 2 and state['status'] == 'NORMAL':
                state['status'] = 'NOT_EVALUABLE'
        welch_t = welch_p = nan
        if e.get('design') in ('one_sample', 'estimate') and dv:
            xe = np.array([s['summary'][dv] for s in included if num(s.get('summary', {}).get(dv))])
            xb = np.array([s['summary'][dv] for s in base_inc if num(s.get('summary', {}).get(dv))])
            if len(xe) >= 2 and len(xb) >= 2 and xe.var(ddof=1) + xb.var(ddof=1) > 1e-12:
                w = stats.ttest_ind(xe, xb, equal_var=False); welch_t, welch_p = float(w.statistic), float(w.pvalue)
        status = state['status']
        diag_out.append({'task_id': tid, 'metric': dv, 'status': status, 'alerts': alerts, 'notes': notes, 'exclusion_candidates': state['participants'], 'excluded': ex,
                         'empirical_estimate': e['estimate'], 'baseline_estimate': b['estimate'], 'welch_p': welch_p})
        rows.append({'task_id': tid, 'label': hyp.get('name', {}).get('zh-TW', tid), 'metric': dv, 'unit': hyp.get('unit', ''),
                     'design': e.get('design'), 'n_emp': e['n'], 'estimate_emp': e['estimate'], 'sd_emp': e.get('sd'),
                     'ci95_low_emp': e['ci95_low'], 'ci95_high_emp': e['ci95_high'], 't_emp': e.get('t'), 'p_emp': e['p'],
                     'effect_size_emp': e.get('effect_size'), 'estimable_emp': e['estimable'], 'n_base': b['n'],
                     'estimate_base': b['estimate'], 'sd_base': b.get('sd'), 'welch_t': welch_t, 'welch_p': welch_p,
                     'diagnostic_status': status, 'alert_count': len(alerts),
                     'excluded_duplicate': ex['duplicate'], 'excluded_cohort': ex['cohort'], 'excluded_incomplete': ex['incomplete']})

    comp = pd.DataFrame(rows)
    if len(comp):
        comp.insert(comp.columns.get_loc('p_emp') + 1, 'p_holm_emp', holm(comp['p_emp'], comp['estimable_emp'])[0])
    comp.to_csv(out_dir / 'comparison_metrics.csv', index=False, encoding='utf-8-sig')
    write_json(out_dir / 'diagnostic_alerts.json', diag_out)

    # 每種單位一個子圖：ms 與比例畫在同一條軸上時，比例會小到看不見
    L = setup_font(plt)
    groups = [(u or '—', g) for u, g in comp.groupby('unit', sort=False)] if len(comp) else []
    fig, axes = plt.subplots(max(1, len(groups)), 1, figsize=(12, max(3, sum(1.2 + 0.5 * len(g) for _, g in groups))), squeeze=False,
                             gridspec_kw={'height_ratios': [1 + len(g) for _, g in groups] or [1]})
    for ax, (unit, g) in zip(axes[:, 0], groups):
        y = np.arange(len(g)); me = g['estimate_emp'].to_numpy(float); mb = g['estimate_base'].to_numpy(float)
        lo, hi = g['ci95_low_emp'].to_numpy(float), g['ci95_high_emp'].to_numpy(float)
        ci = np.isfinite(lo) & np.isfinite(hi) & np.isfinite(me)
        ax.errorbar(me[ci], y[ci], xerr=[np.maximum(0, me[ci] - lo[ci]), np.maximum(0, hi[ci] - me[ci])], fmt='none', color='#202124', capsize=4, zorder=2)
        colors = ['#d93025' if s == 'EFFECT_REVERSED' else '#f2994a' if SEVERITY.get(s, 0) >= 1 else '#1a73e8' for s in g['diagnostic_status']]
        ax.scatter(me, y, c=colors, s=55, zorder=3, label=L('實測估計 ± 95% CI', 'Empirical ± 95% CI'))
        if np.isfinite(mb).any():
            ax.scatter(mb, y, marker='D', facecolors='none', edgecolors='#5f6368', s=45, zorder=3, label=L('模擬（設定值）', 'Simulation (preset)'))
        ax.set_yticks(y); ax.set_yticklabels([f'{r.task_id}: {str(r.metric)[:32]}' for r in g.itertuples()], fontsize=9)
        ax.set_ylim(len(g) - 0.5, -0.5); ax.axvline(0, color='gray', linestyle='--', linewidth=1); ax.set_xlabel(unit)
    if groups:
        axes[0, 0].legend(loc='best', fontsize=8)
    axes[0, 0].set_title(L(f'實測（N={len(emp_pids)} 人）vs 模擬基準', f'Empirical (N={len(emp_pids)}) vs simulation'), fontsize=13, fontweight='bold')
    fig.tight_layout(); fig.savefig(fig_dir / 'fig_empirical_vs_simulation.png', dpi=200); plt.close(fig)

    def block(a):
        items = ''.join(f'<li>{html.escape(m)}</li>' for m in a['alerts'])
        notes = ''.join(f'<li class="muted">{html.escape(m)}</li>' for m in a['notes'])
        notes += ''.join(f"<li><strong>排除候選</strong> {html.escape(str(c['participant_id']))}：{html.escape('、'.join(c['reasons']))}</li>" for c in a['exclusion_candidates'])
        return f"<div class='card'><strong>[{html.escape(a['task_id'])}] {html.escape(str(a['metric']))}</strong>：{html.escape(a['status'])}<ul>{items}{notes}</ul></div>"

    any_alert = any(a['alerts'] for a in diag_out)
    head = '' if any_alert else '<p>未觸發任何已實作的檢查。這不代表結果符合理論；請看各作業的附註（未檢查項目、N、可估計性）。</p>'
    table = comp.to_html(index=False, float_format=lambda x: f'{x:.3g}', border=0, na_rep='—')
    (out_dir / 'comparative_report.html').write_text(f"""<!doctype html>
<html lang="zh-TW"><head><meta charset="utf-8"><title>實測與模擬基準對照報告</title>
<style>body{{font-family:-apple-system,"Segoe UI","Microsoft JhengHei",sans-serif;max-width:1400px;margin:30px auto;padding:25px;line-height:1.7;color:#202124;background:#fafafa}}
.card{{background:#fff;border-radius:8px;padding:14px 18px;margin-bottom:12px;box-shadow:0 1px 3px rgba(0,0,0,.12)}}.muted{{color:#5f6368}}
table{{width:100%;border-collapse:collapse;font-size:12px}}th,td{{padding:6px 8px;border-bottom:1px solid #e0e0e0;text-align:right}}img{{max-width:100%}}</style></head>
<body><h1>實測資料與模擬基準對照報告</h1>
<div class="card"><strong>研究主持人：</strong>朱國大醫師 (Kwo-Ta Chu, MD, PhD)<br>
實測受試者 {len(emp_pids)} 位（每人每作業取最新一場有效完成資料）；作業 {len(emp_tasks)} 項。<br>
模擬基準的效應量是反應器設定值，只作流程對照，不是實徵常模。</div>
<h2>1. 品質與方向檢查</h2>{head}{''.join(block(a) for a in diag_out)}
<h2>2. 對照圖</h2><img src="figures/fig_empirical_vs_simulation.png" alt="對照圖">
<h2>3. 統計表</h2>{table}</body></html>""", encoding='utf-8')

    md = '\n'.join(f"- **[{a['task_id']}] {a['metric']}**（{a['status']}）：" + '；'.join(a['alerts'] + a['notes'] + [f"排除候選 {c['participant_id']}（{'、'.join(c['reasons'])}）" for c in a['exclusion_candidates']]) for a in diag_out)
    (out_dir / 'comparative_report.md').write_text(f"# 實測與模擬基準對照\n\n實測受試者 {len(emp_pids)} 位。模擬效應為設定值，僅供流程對照。\n\n{md}\n", encoding='utf-8')
    print(f'Comparative report generated in {out_dir}')
    return comp


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Empirical vs Simulation Pilot Comparison')
    parser.add_argument('--empirical', required=True, help='Path to empirical sessions.json or directory')
    parser.add_argument('--baseline', default='output/battery-pilot-10/sessions.json', help='Path to baseline simulation sessions.json')
    parser.add_argument('--out', default='output/empirical-comparison', help='Output directory')
    parser.add_argument('--registry', default=None, help='Hypotheses registry path')
    args = parser.parse_args()
    run_comparison(args.empirical, args.baseline, args.out, args.registry)
