# -*- coding: utf-8 -*-
"""python -m unittest discover -s tests（在技能資料夾內執行）。全部使用合成資料，不需要專案檔案。"""
import json, math, subprocess, sys, tempfile, unittest
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import pilot_stats as ps  # noqa: E402
from pilot_common import load_registry, load_sessions  # noqa: E402
from pilot_qc import task_qc  # noqa: E402
from plan_sample_size import dz_ci, n_for_power, power_dz  # noqa: E402
from split_half import split_half  # noqa: E402
from check_calibration import null_rate, recovery  # noqa: E402
from compare_empirical_pilot import run_comparison  # noqa: E402
from analyze_battery_template import run_analysis  # noqa: E402
from export_site_data import build, leaked_ids  # noqa: E402


def trial(rt=500, correct=True, flags=(), practice=False, dropped=0):
    return dict(is_practice=practice, condition={}, response={'kind': 'button', 'value': 'x', 'rt_ms': rt}, correct=correct,
                dropped_frames=dropped, flags=list(flags))


def session(pid, task='A03', summary=None, trials=None, at='2026-10-21T00:00:00Z', sim=False, preset='full', **kw):
    s = dict(session_id=f'{pid}-{task}-{at}-{preset}', participant_id=pid, task_id=task, task_version='1.0.0', platform='web', fidelity='full',
             study_id='S', started_at=at, completion='complete', config={'seed': 1, 'preset': preset},
             summary={'flanker_low': 40.0} if summary is None else summary, trials=[trial() for _ in range(20)] if trials is None else trials, events=[])
    if sim:
        s['data_source'] = 'simulation'
    return {**s, **kw}


class Selection(unittest.TestCase):
    def test_latest_by_time_not_string(self):
        a = session('P1', at='2026-10-21T09:00:00+08:00', summary={'flanker_low': 1})  # 01:00Z
        b = session('P1', at='2026-10-21T02:00:00Z', summary={'flanker_low': 2})
        inc, ex, _ = ps.select_sessions([a, b], 'A03')
        self.assertEqual([s['summary']['flanker_low'] for s in inc], [2]); self.assertEqual(ex['duplicate'], 1)

    def test_missing_metric_falls_back_to_earlier_valid_session(self):
        a = session('P1', at='2026-10-21T00:00:00Z', summary={'flanker_low': 1}); b = session('P1', at='2026-10-22T00:00:00Z', summary={'flanker_low': None})
        inc, ex, _ = ps.select_sessions([a, b], 'A03', metric='flanker_low')
        self.assertEqual(len(inc), 1); self.assertEqual(inc[0]['summary']['flanker_low'], 1); self.assertEqual(ex['missing'], 1)

    def test_cohorts_and_simulation_are_not_pooled(self):
        d = [session(f'P{i}') for i in range(3)] + [session('P9', preset='demo'), session('S1', sim=True)]
        inc, ex, _ = ps.select_sessions(d, 'A03')
        self.assertEqual(len(inc), 3); self.assertEqual((ex['cohort'], ex['source']), (1, 1))


    def test_first_policy_never_uses_a_later_exposure(self):
        early, late = '2026-10-21T00:00:00Z', '2026-10-22T00:00:00Z'
        d = [session('P1', at=late, summary={'m': 0}), session('P1', at=early, summary={'m': 1}),
             session('P2', at=early, summary={'m': None}), session('P2', at=late, summary={'m': 0}),
             session('P3', at=early, completion='partial'), session('P3', at=late, summary={'m': 0}),
             session('P4', at=early, sim=True), session('P4', at=late, summary={'m': 0})]
        inc, ex, _ = ps.select_sessions(d, 'A03', metric='m', policy='first')
        self.assertEqual([(s['participant_id'], s['summary']['m']) for s in inc], [('P1', 1), ('P4', 0)])
        self.assertEqual((ex['duplicate'], ex['missing'], ex['incomplete'], ex['source']), (3, 1, 1, 1))
        with self.assertRaises(ValueError):
            ps.select_sessions(d, 'A03', policy='frist')


class Stats(unittest.TestCase):
    def test_one_sample_reference_values(self):
        inc = [session(f'P{i}', summary={'d': v}) for i, v in enumerate([10, 20, 30, 40, 50])]
        r = ps.test_hypothesis(inc, {'dvKey': 'd'})
        self.assertAlmostEqual(r['t'], 4.2426, 3); self.assertAlmostEqual(r['p'], 0.0132, 4)
        self.assertAlmostEqual(r['ci95_low'], 10.368, 3); self.assertAlmostEqual(r['p_permutation'], 2 / 32)

    def test_not_estimable(self):
        for vals in ([5], [5, 5, 5]):
            r = ps.test_hypothesis([session(f'P{i}', summary={'d': v}) for i, v in enumerate(vals)], {'dvKey': 'd'})
            self.assertFalse(r['estimable']); self.assertTrue(math.isnan(r['p']))

    def test_floating_point_noise_is_zero_variance(self):
        noisy = [0.1 + 0.2, 0.3, 0.3, 0.1 + 0.2]
        self.assertGreater(np.std(noisy, ddof=1), 0)
        r = ps.test_hypothesis([session(f'P{i}', summary={'d': v}) for i, v in enumerate(noisy)], {'dvKey': 'd'})
        self.assertFalse(r['estimable']); self.assertTrue(math.isnan(r['p']))
        r = ps.test_hypothesis([session(f'P{i}', summary={'d': v * 1e6, 'group': 'ab'[i // 2]}) for i, v in enumerate(noisy)],
                               {'dvKey': 'd', 'design': 'between', 'groups': ['a', 'b']})
        self.assertFalse(r['estimable'])

    def test_calibration_flags_a_worst_of_two_metric(self):
        rng = np.random.default_rng(3); base, a, b = rng.normal(0, 1, (3, 4000))
        self.assertLess(null_rate(base - (a + b) / 2)['ci'][0], 0.05); self.assertGreater(null_rate(base - np.minimum(a, b))['ci'][0], 0.05)
        x = rng.normal(4.7, 1, 200); self.assertTrue(recovery(x, 4.7)['covers']); self.assertFalse(recovery(x, 6.85)['covers'])

    def test_estimate_design_has_ci_but_no_p(self):
        r = ps.test_hypothesis([session(f'P{i}', summary={'d': v}) for i, v in enumerate([7, 8, 9])], {'dvKey': 'd', 'design': 'estimate'})
        self.assertTrue(math.isfinite(r['ci95_low'])); self.assertTrue(math.isnan(r['p'])); self.assertFalse(r['estimable'])

    def test_holm(self):
        p, m = ps.holm([0.01, 0.04, float('nan'), 0.03], [True, True, False, True])
        self.assertEqual(m, 3); np.testing.assert_allclose(p[[0, 1, 3]], [0.03, 0.06, 0.06])


class QC(unittest.TestCase):
    def test_anticipation_found_without_summary_field(self):
        q = task_qc([session('P1', trials=[trial(rt=40)] * 10 + [trial()] * 10)], {'unit': 'ms'})
        self.assertEqual(q['status'], 'OPERATIONAL_DEVIATION'); self.assertIn('搶按', q['alerts'][0]); self.assertEqual(q['participants'][0]['participant_id'], 'P1')

    def test_practice_trials_ignored(self):
        q = task_qc([session('P1', trials=[trial(rt=10, practice=True)] * 20 + [trial()] * 20)], {'unit': 'ms'})
        self.assertEqual(q['status'], 'NORMAL')

    def test_chance_level_performance(self):
        half = [trial(correct=i % 2 == 0) for i in range(60)]
        self.assertEqual(task_qc([session('P1', trials=half)], {'unit': 'ms', 'chance': 0.5})['status'], 'DESIGN_TOO_DIFFICULT')
        self.assertEqual(task_qc([session('P1', trials=half)], {'unit': 'proportion', 'chance': 0.25})['status'], 'NORMAL')

    def test_ceiling_only_for_accuracy_dv(self):
        self.assertEqual(task_qc([session('P1')], {'unit': 'ms'})['status'], 'NORMAL')
        self.assertEqual(task_qc([session('P1')], {'unit': 'proportion'})['status'], 'DESIGN_CEILING')
        self.assertEqual(task_qc([session('P1')], {'unit': 'proportion', 'trial_accuracy': 'secondary'})['status'], 'NORMAL')

    def test_rare_dropped_frames_are_a_note(self):
        q = task_qc([session('P1', trials=[trial(dropped=1)] + [trial()] * 39)], {'unit': 'ms'})
        self.assertEqual(q['status'], 'NORMAL'); self.assertTrue(any('掉格' in n for n in q['notes']))


class Planning(unittest.TestCase):
    def test_known_sample_sizes(self):  # G*Power：dz = .5 雙尾 .05
        self.assertEqual(n_for_power(0.5, 0.8), 34); self.assertEqual(n_for_power(0.5, 0.9), 44)

    def test_power_by_simulation(self):
        x = np.random.default_rng(1).normal(0.5, 1, (20000, 20)); t = x.mean(1) / (x.std(1, ddof=1) / math.sqrt(20))
        self.assertAlmostEqual(np.mean(abs(t) > 2.0930), power_dz(0.5, 20), delta=0.012)

    def test_dz_ci_brackets_estimate(self):
        lo, hi = dz_ci(0.8, 10); self.assertTrue(0 < lo < 0.8 < hi)

    def test_split_half_recovers_true_reliability(self):
        rng = np.random.default_rng(2); k = 40
        pairs = [(rng.normal(d, 100, k), rng.normal(0, 100, k)) for d in rng.normal(50, 30, 400)]
        self.assertAlmostEqual(split_half(pairs, 300)[0], 30 ** 2 / (30 ** 2 + 2 * 100 ** 2 / k), delta=0.08)


class EndToEnd(unittest.TestCase):
    def run_compare(self, emp, base):
        d = Path(tempfile.mkdtemp())
        (d / 'e.json').write_text(json.dumps(emp)); (d / 'b.json').write_text(json.dumps(base))
        comp = run_comparison(d / 'e.json', d / 'b.json', d / 'out')
        text = (d / 'out' / 'diagnostic_alerts.json').read_text(encoding='utf-8')

        def bad(x):
            raise ValueError(x)
        return comp, json.loads(text, parse_constant=bad)

    def test_single_participant_is_not_a_design_flaw_and_json_is_valid(self):
        comp, diag = self.run_compare([session('P1', summary={'flanker_low': -30})], [session(f'S{i}', sim=True, summary={'flanker_low': 60 + i}) for i in range(5)])
        self.assertEqual(diag[0]['status'], 'NOT_EVALUABLE'); self.assertIsNone(diag[0]['welch_p'])

    def test_significant_reversal(self):
        comp, diag = self.run_compare([session(f'P{i}', summary={'flanker_low': -40 - i}) for i in range(6)], [session(f'S{i}', sim=True, preset='demo') for i in range(3)])
        self.assertEqual(diag[0]['status'], 'EFFECT_REVERSED'); self.assertTrue(any('preset' in n for n in diag[0]['notes']))
        self.assertIn('p_holm_emp', comp)

    def test_missing_dv_not_replaced(self):
        _, diag = self.run_compare([session('P1', summary={'other': 3})], [])
        self.assertEqual(diag[0]['status'], 'NO_PRIMARY_DV')

    def test_simulated_metrics_refused_for_planning(self):
        d = Path(tempfile.mkdtemp())
        (d / 'sessions.json').write_text(json.dumps([session(f'S{i}', sim=True, summary={'flanker_low': 50 + 5 * i}) for i in range(6)]))
        run_analysis(d)
        r = subprocess.run([sys.executable, SCRIPTS / 'plan_sample_size.py', '--pilot', d / 'inferential_metrics.csv'], capture_output=True)
        self.assertNotEqual(r.returncode, 0)

    def test_site_export_is_group_level_only(self):
        d = Path(tempfile.mkdtemp())
        sess = [session(f'SUBJ-{i:03d}', summary={'flanker_low': 40 + 5 * i}) for i in range(6)]
        (d / 'sessions.json').write_text(json.dumps(sess))
        run_analysis(d, simulation=False)
        site = build(d, 'T'); by = {t['id']: t for t in site['tasks']}
        self.assertEqual(len(by), 35); self.assertIsNone(by['A05']['result']); self.assertTrue(by['A12']['oneShot'])
        self.assertEqual((by['A03']['result']['n'], by['A03']['result']['simulated'], site['familySize']), (6, False, 1))
        self.assertAlmostEqual(by['A03']['result']['estimate'], 52.5); self.assertEqual(leaked_ids(site, sess), [])
        by['A03']['result']['note'] = '排除 SUBJ-003'
        self.assertEqual(leaked_ids(site, sess), ['SUBJ-003'])

    def test_sessions_without_id_are_kept(self):
        d = Path(tempfile.mkdtemp()); a, b = session('P1'), session('P2'); del a['session_id'], b['session_id']
        (d / 's.jsonl').write_text('\n'.join(map(json.dumps, [a, b])))
        self.assertEqual(len(load_sessions(d)), 2)


class Registry(unittest.TestCase):
    def test_shape(self):
        r = load_registry(); self.assertEqual(len(r), 35)
        for k, h in r.items():
            self.assertEqual(h['id'], k); self.assertIn(h.get('design', 'one_sample'), ('one_sample', 'between', 'proportion', 'estimate'))
            self.assertIn(h['expectedDirection'], ('greater_than_zero', 'less_than_zero')); self.assertTrue(h['dvKey'])
            self.assertIn(h['benchmark_check']['status'], ('unverified', 'consistent', 'conflict', 'different_metric'))
            self.assertIn(h.get('session_policy', 'latest'), ('latest', 'first'))
            if h['benchmark_check']['status'] != 'unverified':
                self.assertTrue(h['benchmark_check']['source'].startswith('https://'))

    def test_one_shot_and_biased_measures(self):
        r = load_registry(); self.assertEqual(r['A12']['session_policy'], 'first'); self.assertEqual(r['A21']['design'], 'estimate')


if __name__ == '__main__':
    unittest.main()
