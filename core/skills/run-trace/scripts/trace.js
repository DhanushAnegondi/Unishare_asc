#!/usr/bin/env node
// Reads a Claude Code session transcript (+ its subagent transcripts) and reports what ran.
// Usage: node trace.js <session.jsonl> [--json]  |  node trace.js --agents [project-folder] [--json]
// --agents: one line per subagent, its call row and its end row (SubagentStop) joined by agent id.
const fs = require('node:fs');
const path = require('node:path');

const bump = (o, k, n = 1) => { o[k] = (o[k] || 0) + n; };
const norm = (p) => String(p || '').replace(/\\/g, '/');

function parseJsonl(text) {
  const out = [];
  for (const line of text.split('\n')) {
    if (!line.trim()) continue;
    try { out.push(JSON.parse(line.replace(/^﻿/, ''))); } catch { /* shortcut: a truncated last line of a live session is skipped */ }
  }
  return out;
}

const stable = (v) => (v && typeof v === 'object' && !Array.isArray(v)
  ? `{${Object.keys(v).sort().map((k) => `${k}:${stable(v[k])}`).join(',')}}`
  : Array.isArray(v) ? `[${v.map(stable).join(',')}]` : JSON.stringify(v));

// One transcript -> facts. `scope` is 'main' or the subagent id.
function summarise(records, scope) {
  const s = { scope, tools: {}, skills: {}, agents: [], hooks: {}, hookBlocks: [], stopHooks: { runs: 0, blocked: 0 },
    failed: {}, repeats: {}, usage: {}, times: [] };
  const names = {};
  const calls = {};
  const byMsg = {};
  const seen = new Set(); // a resume or compaction repeats records
  for (const e of records) {
    if (e.timestamp) s.times.push(Date.parse(e.timestamp));
    if (e.type === 'system' && e.subtype === 'stop_hook_summary') {
      s.stopHooks.runs++;
      if (e.preventedContinuation) { s.stopHooks.blocked++; s.hookBlocks.push(`Stop: ${e.stopReason || 'prevented continuation'}`); }
    }
    if (e.type === 'attachment' && e.attachment && /^hook_/.test(e.attachment.type)) {
      const a = e.attachment;
      const name = a.hookName || a.hookEvent || '?';
      bump(s.hooks, name);
      const out = String(a.stdout || a.content || '').replace(/\s/g, '');
      if (/blocking|stopped/.test(a.type) || /"decision":"block"/.test(out) || /"permissionDecision":"(deny|ask)"/.test(out)) s.hookBlocks.push(name);
    }
    if (e.type === 'assistant' && e.message) {
      if (e.message.usage) byMsg[e.message.id || e.uuid] = { model: e.message.model, u: e.message.usage }; // streamed blocks repeat one message id
      for (const c of Array.isArray(e.message.content) ? e.message.content : []) {
        if (c.type !== 'tool_use' || seen.has(c.id)) continue;
        seen.add(c.id);
        const input = c.input || {};
        names[c.id] = c.name;
        bump(s.tools, c.name);
        if (c.name === 'Skill') bump(s.skills, input.skill || '?');
        if (c.name === 'Read' && /\/SKILL\.md$/.test(norm(input.file_path))) bump(s.skills, `read:${norm(input.file_path).split('/').slice(-2, -1)[0]}`);
        if (c.name === 'Agent' || c.name === 'Task') s.agents.push({ type: input.subagent_type || 'general-purpose', model: input.model || 'default', description: input.description || '' });
        bump(calls, `${c.name} ${stable(input)}`);
      }
    }
    if (e.type === 'user' && Array.isArray(e.message && e.message.content)) {
      for (const c of e.message.content) if (c.type === 'tool_result' && c.is_error) bump(s.failed, names[c.tool_use_id] || '?');
    }
  }
  for (const [k, n] of Object.entries(calls)) if (n >= 2) s.repeats[k.length > 160 ? `${k.slice(0, 157)}...` : k] = n;
  for (const { model, u } of Object.values(byMsg)) {
    const m = (s.usage[model || '?'] ||= { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 });
    m.input += u.input_tokens || 0; m.output += u.output_tokens || 0;
    m.cacheRead += u.cache_read_input_tokens || 0; m.cacheWrite += u.cache_creation_input_tokens || 0;
  }
  const cost = records.filter((e) => e.type === 'cost-state').pop();
  s.costUSD = cost ? cost.totalCostUSD : undefined;
  return s;
}

const mergeCounts = (parts, key) => parts.reduce((acc, p) => { for (const [k, n] of Object.entries(p[key])) bump(acc, k, n); return acc; }, {});

// Combine the main summary with subagent summaries (each has .meta from its .meta.json).
function combine(main, subs) {
  const all = [main, ...subs];
  const times = all.flatMap((p) => p.times).filter(Number.isFinite);
  const usage = {};
  for (const p of all) for (const [m, u] of Object.entries(p.usage)) { const t = (usage[m] ||= { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }); for (const k of Object.keys(t)) t[k] += u[k]; }
  return {
    wallSeconds: times.length ? Math.round((Math.max(...times) - Math.min(...times)) / 1000) : 0,
    toolCalls: { main: main.tools, subagents: mergeCounts(subs, 'tools') },
    skills: mergeCounts(all, 'skills'),
    agents: all.flatMap((p) => p.agents),
    subagents: subs.map((p) => ({ id: p.scope, type: p.meta.agentType, model: p.meta.model, calls: Object.values(p.tools).reduce((a, b) => a + b, 0) })),
    hooks: mergeCounts(all, 'hooks'),
    hookBlocks: all.flatMap((p) => p.hookBlocks),
    stopHooks: { runs: all.reduce((a, p) => a + p.stopHooks.runs, 0), blocked: all.reduce((a, p) => a + p.stopHooks.blocked, 0) },
    failed: mergeCounts(all, 'failed'),
    repeats: all.flatMap((p) => Object.entries(p.repeats).map(([call, count]) => ({ scope: p.scope, call, count }))).sort((a, b) => b.count - a.count),
    usage,
    costUSD: main.costUSD,
  };
}

function traceSession(file) {
  const main = summarise(parseJsonl(fs.readFileSync(file, 'utf8')), 'main');
  const dir = path.join(path.dirname(file), path.basename(file, '.jsonl'), 'subagents');
  const subs = [];
  if (fs.existsSync(dir)) {
    for (const f of fs.readdirSync(dir).filter((n) => n.endsWith('.jsonl')).sort()) {
      const s = summarise(parseJsonl(fs.readFileSync(path.join(dir, f), 'utf8')), f.replace(/^agent-|\.jsonl$/g, ''));
      const metaFile = path.join(dir, f.replace(/\.jsonl$/, '.meta.json'));
      try { s.meta = JSON.parse(fs.readFileSync(metaFile, 'utf8')); } catch { s.meta = {}; }
      subs.push(s);
    }
  }
  return combine(main, subs);
}

const list = (o) => Object.entries(o).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} ${n}`).join(', ') || 'none';

function format(r) {
  const sum = (o) => Object.values(o).reduce((a, b) => a + b, 0);
  const L = [];
  L.push(`Wall time: ${Math.floor(r.wallSeconds / 60)} min ${r.wallSeconds % 60} s${r.costUSD != null ? `, cost $${r.costUSD.toFixed(2)}` : ''}`);
  L.push(`Tool calls: main ${sum(r.toolCalls.main)} (${list(r.toolCalls.main)})`);
  L.push(`            subagents ${sum(r.toolCalls.subagents)} (${list(r.toolCalls.subagents)})`);
  L.push(`Skills: ${list(r.skills)}`);
  L.push(`Agents spawned: ${r.agents.length ? r.agents.map((a) => `${a.type} [${a.model}]`).join(', ') : 'none'}`);
  L.push(`Hooks: ${list(r.hooks)}`);
  L.push(`Stop hook: ${r.stopHooks.runs} runs, ${r.stopHooks.blocked} blocked`);
  L.push(`Hook blocks: ${r.hookBlocks.length ? r.hookBlocks.join('; ') : 'none'}`);
  L.push(`Failed tool calls: ${list(r.failed)}`);
  L.push('Repeated identical calls:');
  if (!r.repeats.length) L.push('  none');
  for (const x of r.repeats.slice(0, 15)) L.push(`  x${x.count} [${x.scope}] ${x.call}`);
  if (r.repeats.length > 15) L.push(`  ... ${r.repeats.length - 15} more`);
  for (const [m, u] of Object.entries(r.usage)) L.push(`Tokens ${m}: in ${u.input}, out ${u.output}, cache read ${u.cacheRead}, cache write ${u.cacheWrite}`);
  return L.join('\n');
}

// Agent trace: the rows hooks/agents.js appends to <project>/.agent-brain/agent-trace.jsonl: one when the Agent call returns
// (a background agent: async_launched, at launch) and one `end` row from SubagentStop. They share the agent id and join into one line.
const readAgentTrace = (file) => parseJsonl(fs.readFileSync(file, 'utf8'));
const who = (r) => `${r.agent || 'general-purpose'} "${r.why || '-'}"`;

// One line per agent. The Agent result wins where it has a value; the end row fills the rest (a background agent's numbers, status).
// An end row without a launch row (or a row without an id) stays a line of its own; of several end rows the last wins.
// A background launch takes the end rows that follow it, up to the next row of that id (a resumed agent has launch, end, launch, end).
// A foreground end row can come before its Agent row, so those pair by id alone.
function joinAgents(rows) {
  const ends = new Map();
  const claimed = new Map(); // background launch row -> its last end row
  const open = new Map(); // id -> the background launch row still waiting for an end
  const launched = new Set();
  for (const r of rows) {
    if (!r.agent_id) continue;
    if (r.event !== 'end') { launched.add(r.agent_id); open.delete(r.agent_id); if (r.status === 'async_launched') open.set(r.agent_id, r); } else if (open.has(r.agent_id)) claimed.set(open.get(r.agent_id), r); else ends.set(r.agent_id, r);
  }
  const out = [];
  for (const r of rows) {
    if (r.event === 'end' && r.agent_id) { if (!launched.has(r.agent_id) && ends.get(r.agent_id) === r) out.push(r); continue; }
    const background = r.status === 'async_launched';
    const e = background ? claimed.get(r) : ends.get(r.agent_id);
    if (!background) ends.delete(r.agent_id);
    const pick = (k) => (r[k] ?? e[k] ?? null);
    out.push(e ? { ...r, status: r.status && r.status !== 'async_launched' ? r.status : e.status, tool_calls: pick('tool_calls'), tokens: pick('tokens'), duration_ms: pick('duration_ms'), did: pick('did') } : r);
  }
  return out;
}

function agentChecks(rows) {
  rows = joinAgents(rows);
  const groups = {};
  for (const r of rows) bump(groups, who(r));
  return {
    over60: rows.filter((r) => r.tool_calls > 60).map((r) => `${who(r)} ${r.tool_calls} calls`), // 60 steps is the sub-agent budget of the spec
    repeated: Object.entries(groups).filter(([, n]) => n >= 3).map(([k, n]) => `${k} x${n}`),
    noStatus: rows.filter((r) => !r.status).map(who),
    background: rows.filter((r) => r.status === 'async_launched').map(who), // the hook runs when the call returns: at launch, never at the end
  };
}

const cell = (v, max = 80) => {
  const t = v == null || v === '' ? '-' : String(v).replace(/\|/g, '\\|');
  return t.length > max ? `${t.slice(0, max - 3)}...` : t;
};

function formatAgents(rows) {
  rows = joinAgents(rows);
  const L =['| agent | why | calls | tokens | min | status | what it did |', '|---|---|---|---|---|---|---|'];
  for (const r of rows) {
    const min = Number.isFinite(r.duration_ms) ? (r.duration_ms / 60000).toFixed(1) : null;
    L.push(`| ${[cell(r.agent || 'general-purpose'), cell(r.why, 60), cell(r.tool_calls), cell(r.tokens), cell(min), cell(r.status), cell(r.did)].join(' | ')} |`);
  }
  const c = agentChecks(rows);
  const line = (label, list) => `${label}: ${list.join('; ') || 'none'}`;
  L.push('', line('Over 60 tool calls', c.over60), line('Same agent and reason 3 or more times', c.repeated), line('Ended without a status', c.noStatus), line('Launched in the background, end not recorded', c.background));
  return L.join('\n');
}

if (require.main === module) {
  const args = process.argv.slice(2);
  const file = args.find((a) => !a.startsWith('--'));
  const json = args.includes('--json');
  const trace = path.join(path.resolve(file || '.'), '.agent-brain', 'agent-trace.jsonl');
  if (args.includes('--agents') && !fs.existsSync(trace)) {
    console.error(`no agent trace at ${trace}: the core agents hook writes it, at each subagent call and end, in a project that has .agent-brain or STATE.md`); process.exitCode = 1;
  } else if (args.includes('--agents')) {
    const rows = readAgentTrace(trace);
    console.log(json ? JSON.stringify({ rows: joinAgents(rows), checks: agentChecks(rows) }) : formatAgents(rows));
  } else if (!file || !fs.existsSync(file)) {
    console.error('usage: node trace.js <session.jsonl> [--json] | node trace.js --agents [project-folder] [--json]'); process.exitCode = 1;
  } else {
    const r = traceSession(file);
    console.log(json ? JSON.stringify(r) : format(r));
  }
}

module.exports = { parseJsonl, summarise, combine, traceSession, format, readAgentTrace, joinAgents, agentChecks, formatAgents };
