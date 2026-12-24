// Reusable Cognitive Battery Headless Simulation Runner (Node.js)
// Part of cognitive_task_pilot_skill
//
// 用法（在實驗專案根目錄執行，專案需有 tests/helpers/run-task.mjs 與 web/js/core/rng.js）：
//   import { runBatterySimulation } from '<skill-dir>/scripts/simulate_battery_template.mjs';
//   await runBatterySimulation({ projectRoot: process.cwd(), taskModules: { A01 }, taskIds: ['A01'],
//     responders: { A01: (req, plan, ctx) => ({ value: plan.stimulus.correct_response, rt_ms: 450 }) } });
//
// 規則（2026-10-21 稽核）：
// - responder 簽名是 (req, plan)：條件在 plan.condition、刺激在 plan.stimulus（不是 info.trial）。
// - 每個 RT 加試次層級高斯雜訊（預設 SD 40 ms）；正確率用機率。否則每位 SIM 的 summary 相同，SD = 0。
// - summary 保持 summarize 原樣，不補寫假說指標。
// - responder 讀取 plan.condition／plan.stimulus 中不存在的欄位會直接報錯（strictFields）。以前讀錯欄位只會得到
//   undefined、默默走預設分支，主要指標仍可能顯著。確實可有可無的欄位請先用 'x' in plan.stimulus 判斷。
// - 組間設計用 overrides(i) 分派（例如 i 奇數 misled、偶數 control）。
import { writeFileSync, mkdirSync, existsSync } from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

// 以字串雜湊產生種子：每個「受試者 × 作業」都不同。
// 舊式 baseSeed + i*100 + 題號 會讓 M01 與 A01（同為 1）共用亂數序列。
export function seedFor(...parts) {
  let h = 2166136261;
  for (const ch of parts.join('|')) { h = Math.imul(h ^ ch.codePointAt(0), 16777619); }
  h = Math.imul(h ^ (h >>> 16), 2246822507);
  h = Math.imul(h ^ (h >>> 13), 3266489909);
  return (h ^ (h >>> 16)) >>> 0;
}

// RFC 4180：欄位內的雙引號要寫成兩個（JSON.stringify 的 \" 會讓 pandas／Excel 切錯欄）。
export function csvField(v) {
  const s = v === null || v === undefined ? '' : String(v);
  return /[",\r\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
}

// 讓讀錯欄位名稱立即失敗。同一物件永遠回傳同一個 proxy，responder 仍可用 === 判斷是否換了刺激。
export function createFieldGuard() {
  const seen = new WeakMap();
  const guard = (obj, label) => {
    if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return obj;
    if (!seen.has(obj)) {
      seen.set(obj, new Proxy(obj, {
        get(target, key, receiver) {
          if (typeof key === 'string' && key !== 'toJSON' && !(key in target)) {
            throw new Error(`${label}.${key} 不存在；可用欄位：${Object.keys(target).join(', ')}`);
          }
          return Reflect.get(target, key, receiver);
        },
      }));
    }
    return seen.get(obj);
  };
  const plans = new WeakMap();
  return (plan, taskId) => {
    if (!plan || typeof plan !== 'object') return plan;
    if (!plans.has(plan)) {
      plans.set(plan, { ...plan, condition: guard(plan.condition, `${taskId} plan.condition`), stimulus: guard(plan.stimulus, `${taskId} plan.stimulus`) });
    }
    return plans.get(plan);
  };
}

export async function runBatterySimulation({
  projectRoot = process.cwd(),
  taskModules = {},
  taskIds = [],
  responders = {},          // { [taskId]: (req, plan, { rng, ability, gain }) => answer | undefined }
  overrides = {},           // { [taskId]: object | (i) => object }
  presets = {},             // { [taskId]: 'demo' | 'full' }
  participantCount = 10,
  outDir = 'output/battery-pilot-10',
  preset = 'demo',
  baseSeed = 2026102100,
  rtNoiseSd = 40,
  strictFields = true,
}) {
  const imp = (p) => import(pathToFileURL(path.join(projectRoot, p)).href);
  const { runTaskHeadless } = await imp('tests/helpers/run-task.mjs');
  const { validateSession } = await imp('tests/helpers/validate.mjs');
  const { createRng } = await imp('web/js/core/rng.js');
  if (!existsSync(outDir)) mkdirSync(outDir, { recursive: true });

  const allSessions = [], allTrials = [], executionAudit = [];
  for (let i = 1; i <= participantCount; i++) {
    const pid = `SIM${String(i).padStart(2, '0')}`;
    const personRng = createRng(seedFor(baseSeed, pid));
    const ability = (personRng.random() - 0.5) * 0.16;
    const gain = 0.8 + personRng.random() * 0.4;
    const participantSessions = [];

    for (const tid of taskIds) {
      const mod = taskModules[tid];
      if (!mod) { console.warn(`Module for task ${tid} not provided, skipping.`); continue; }
      const rng = createRng(seedFor(baseSeed, pid, tid));
      const noise = rng.fork('rt-noise');
      const custom = responders[tid];
      const view = strictFields ? createFieldGuard() : (p) => p;
      const responder = (req, plan) => {
        const r = custom ? custom(req, view(plan, tid), { rng, ability, gain }) : undefined;
        if (r && Number.isFinite(r.rt_ms) && !r.timedOut) {
          const z = Math.sqrt(-2 * Math.log(1 - noise.random())) * Math.cos(2 * Math.PI * noise.random());
          r.rt_ms = Math.max(150, r.rt_ms + rtNoiseSd * z);
        }
        return r; // undefined → 執行器的預設作答
      };
      const ov = typeof overrides[tid] === 'function' ? overrides[tid](i) : (overrides[tid] || {});
      const session = await runTaskHeadless(mod, { preset: presets[tid] || preset, seed: i, participant_id: pid, responder, overrides: ov });
      Object.assign(session, { session_id: `pilot-${pid}-${tid}`, data_source: 'simulation' });
      session.simulation_provenance = { runner: 'cognitive_task_pilot_skill', base_seed: baseSeed, ability, gain, rt_noise_sd: rtNoiseSd, ui_executed: false };
      const val = validateSession(session);
      if (!val.ok) throw new Error(`Session validation failed for ${pid} ${tid}: ${JSON.stringify(val.errors)}`);

      participantSessions.push(session);
      allSessions.push(session);
      for (const t of session.trials || []) {
        allTrials.push({
          participant_id: pid, task_id: tid, trial_index: t.trial_index, is_practice: t.is_practice,
          condition: JSON.stringify(t.condition || {}), response: JSON.stringify(t.response?.value ?? null),
          rt_ms: t.response?.rt_ms ?? null, correct: t.correct ?? null,
        });
      }
      executionAudit.push({ participant_id: pid, task_id: tid, schema_valid: val.ok, trials: session.trials?.length || 0 });
    }
    writeFileSync(path.join(outDir, `${pid}.json`), JSON.stringify(participantSessions, null, 2), 'utf-8');
    console.log(`[OK] ${pid}: ${participantSessions.length} tasks.`);
  }

  writeFileSync(path.join(outDir, 'sessions.json'), JSON.stringify(allSessions), 'utf-8');
  writeFileSync(path.join(outDir, 'execution-audit.json'), JSON.stringify(executionAudit, null, 2), 'utf-8');
  if (allTrials.length) {
    const headers = Object.keys(allTrials[0]);
    writeFileSync(path.join(outDir, 'trials.csv'), [headers.join(','), ...allTrials.map((r) => headers.map((h) => csvField(r[h])).join(','))].join('\n'), 'utf-8');
  }
  console.log(`Simulation complete: ${allSessions.length} sessions, ${allTrials.length} trials -> ${outDir}`);
  return { sessions: allSessions, audit: executionAudit };
}
