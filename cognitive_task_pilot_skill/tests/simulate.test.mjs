// node --test tests/simulate.test.mjs — 以最小假專案驗證模擬模板。
import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { runBatterySimulation, seedFor, csvField, createFieldGuard } from '../scripts/simulate_battery_template.mjs';

function project() {
  const root = mkdtempSync(path.join(tmpdir(), 'pilot-'));
  mkdirSync(path.join(root, 'tests/helpers'), { recursive: true }); mkdirSync(path.join(root, 'web/js/core'), { recursive: true });
  writeFileSync(path.join(root, 'package.json'), '{"type":"module"}');
  writeFileSync(path.join(root, 'web/js/core/rng.js'), `export function createRng(seed) { let a = seed >>> 0; return {
    random() { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; },
    fork(k) { return createRng(seed + k.length); } }; }`);
  writeFileSync(path.join(root, 'tests/helpers/validate.mjs'), 'export const validateSession = () => ({ ok: true, errors: [] });');
  writeFileSync(path.join(root, 'tests/helpers/run-task.mjs'), `export async function runTaskHeadless(mod, { participant_id, responder }) {
    const trials = Array.from({ length: 5 }, (_, i) => { const condition = { cue: 'a, "b"' }; const r = responder({}, { condition });
      return { trial_index: i, is_practice: false, condition, response: r, correct: true }; });
    return { participant_id, task_id: mod.meta.id, trials, summary: { m: trials[0].response.rt_ms } }; }`);
  return root;
}
const run = (root, out) => runBatterySimulation({ projectRoot: root, outDir: path.join(root, out), participantCount: 3, taskIds: ['M01', 'A01'],
  taskModules: { M01: { meta: { id: 'M01' } }, A01: { meta: { id: 'A01' } } },
  responders: Object.fromEntries(['M01', 'A01'].map((t) => [t, (q, p, { rng }) => ({ value: 'x', rt_ms: 400 + 200 * rng.random() })])) });

test('reproducible, and tasks with the same number get different random streams', async () => {
  const root = project(); const a = await run(root, 'a'); const b = await run(root, 'b');
  assert.deepEqual(a.sessions, b.sessions);
  const rts = (t) => a.sessions.filter((s) => s.task_id === t).map((s) => s.summary.m);
  assert.notDeepEqual(rts('M01'), rts('A01')); assert.equal(new Set([...rts('M01'), ...rts('A01')]).size, 6);
  assert.ok(a.sessions.every((s) => s.data_source === 'simulation' && s.simulation_provenance.ui_executed === false));
});
test('seeds are unique over the full battery', () => {
  const s = new Set(); for (let i = 1; i <= 30; i++) for (const m of ['M', 'A']) for (let k = 1; k <= 26; k++) s.add(seedFor(2026102100, `SIM${i}`, m + k));
  assert.equal(s.size, 30 * 52);
});
test('CSV quoting follows RFC 4180', async () => {
  assert.equal(csvField('{"a":"b"}'), '"{""a"":""b""}"'); assert.equal(csvField(null), ''); assert.equal(csvField(3), '3');
  const root = project(); await run(root, 'c');
  assert.match(readFileSync(path.join(root, 'c/trials.csv'), 'utf8').split('\n')[1], /""cue""/);
});
test('a responder that reads a missing field fails instead of silently using undefined', async () => {
  const root = project();
  const go = (responder, extra) => runBatterySimulation({ projectRoot: root, outDir: path.join(root, 'd'), participantCount: 1, taskIds: ['M01'],
    taskModules: { M01: { meta: { id: 'M01' } } }, responders: { M01: responder }, ...extra });
  const wrong = (q, p) => ({ value: p.condition.search_type, rt_ms: 400 });
  await assert.rejects(go(wrong), /M01 plan\.condition\.search_type 不存在；可用欄位：cue/);
  await go(wrong, { strictFields: false });
  await go((q, p) => ({ value: 'search_type' in p.condition ? 1 : p.condition.cue, rt_ms: 400 }));
});
test('the guard keeps object identity and leaves the original plan untouched', () => {
  const view = createFieldGuard(); const plan = { condition: { a: 1 }, stimulus: { letters: ['X'] } };
  assert.equal(view(plan, 'T').stimulus, view(plan, 'T').stimulus);
  assert.equal(JSON.stringify(view(plan, 'T')), JSON.stringify(plan)); assert.equal(plan.condition.b, undefined);
});
