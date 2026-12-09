#!/usr/bin/env node
// Writes one self-contained HTML page (data embedded as JSON, no network) from <project>/.agent-brain/agent-trace.jsonl
// and, when there is one, a live-test results file. Usage: node view.js [project-folder] [--out file.html] [--live results.json]
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { parseJsonl, joinAgents } = require('./trace.js');

const text = (v, max) => (v == null ? null : String(v).slice(0, max));
const count = (v) => (Number.isFinite(v) ? v : null);

// Over budget beats needs_input beats a background launch with no end row; `stopped` and `completed` are the rest.
function stateOf(r) {
  if (r.tool_calls > 60) return 'over'; // 60 steps is the sub-agent budget of the spec
  if (r.status === 'needs_input' || /^\W*(?:status:\s*)?needs[_ ](input|context)/i.test(r.did || '')) return 'needs_input';
  if (r.status === 'async_launched') return 'launched';
  return r.status === 'completed' || r.status === 'done' ? 'done' : 'stopped';
}

// Unknown fields are dropped, a bad value becomes null: a trace kept for months holds rows of older formats.
function readRows(file) {
  let raw = [];
  try { raw = parseJsonl(fs.readFileSync(file, 'utf8')); } catch { /* shortcut: a missing or unreadable trace is the empty state */ }
  const rows = joinAgents(raw.filter((r) => r && typeof r === 'object' && !Array.isArray(r)))
    .map((r, i) => ({ i, ts: text(r.ts, 40), session_id: text(r.session_id, 80) || 'unknown', agent: text(r.agent, 120), why: text(r.why, 300),
      brief_chars: count(r.brief_chars), status: text(r.status, 40), tool_calls: count(r.tool_calls), tokens: count(r.tokens),
      duration_ms: count(r.duration_ms), did: text(r.did, 600) }));
  rows.sort((a, b) => (a.ts && b.ts && a.ts !== b.ts ? (a.ts < b.ts ? -1 : 1) : a.i - b.i));
  return rows.map((r) => ({ ...r, state: stateOf(r) }));
}

function readLive(file) {
  let j;
  try { j = JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, '')); } catch { return null; }
  if (!j || !Array.isArray(j.cases)) return null;
  return { ts: text(j.ts, 40), cases: j.cases.filter((c) => c && typeof c === 'object').map((c) => ({
    id: text(c.id, 80), agent: text(c.agent, 120), kind: text(c.kind, 40), status: text(c.status, 20), prompt_chars: count(c.prompt_chars),
    tool_calls: count(c.tool_calls), tokens: count(c.subagent_total_tokens ?? c.tokens), duration_ms: count(c.duration_ms), report_lines: count(c.report_lines), notes: text(c.notes, 600),
    evidence: (Array.isArray(c.evidence) ? c.evidence : []).slice(0, 20).map((e) => text(e, 300)) })) };
}

// The agent roster is the plugins folder this script ships in: plugins/<plugin>/agents/<agent>.md.
function readRoster(plugins = path.resolve(__dirname, '..', '..', '..', '..')) {
  const out = [];
  try {
    for (const p of fs.readdirSync(plugins).sort()) {
      let names = [];
      try { names = fs.readdirSync(path.join(plugins, p, 'agents')).filter((n) => n.endsWith('.md')).sort(); } catch { /* not a plugin */ }
      for (const n of names) out.push({ key: `${p}:${n.slice(0, -3)}`, plugin: p });
    }
  } catch { /* shortcut: no plugins folder (a copied skill) means only agents seen in the trace are drawn */ }
  return out;
}

// `<` becomes < so "</script>" and "<!--" in a field cannot end the script element; U+2028/2029 break old parsers.
const embed = (data) => JSON.stringify(data).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');

function build(project, { live, roster } = {}) {
  const trace = path.join(project, '.agent-brain', 'agent-trace.jsonl');
  const liveFile = live || path.join(project, 'scratch', 'solid', 'live', 'results.json');
  const data = { rows: readRows(trace), live: readLive(liveFile), roster: roster || readRoster() };
  const html = fs.readFileSync(path.join(__dirname, 'view.template.html'), 'utf8').replace('__DATA__', () => embed(data));
  return { html, data };
}

if (require.main === module) {
  const args = process.argv.slice(2);
  const usage = 'usage: node view.js [project-folder] [--out file.html] [--live results.json]';
  if (args.includes('--help') || args.includes('-h')) { console.log(usage); return; }
  const val = (flag) => { const i = args.indexOf(flag); return i >= 0 ? args[i + 1] : undefined; };
  const flagged = new Set(['--out', '--live'].flatMap((f) => (args.includes(f) ? [args.indexOf(f) + 1] : [])));
  const project = path.resolve(args.find((a, i) => !a.startsWith('--') && !flagged.has(i)) || '.');
  if (!fs.existsSync(project)) { console.error(usage); process.exitCode = 1; return; }
  const out = path.resolve(val('--out') || path.join(os.tmpdir(), 'agent-trace.html'));
  const { html, data } = build(project, { live: val('--live') && path.resolve(val('--live')) });
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, html);
  console.log(`${out}: ${data.rows.length} agent rows${data.live ? `, ${data.live.cases.length} live cases` : ''}`);
}

module.exports = { build, readRows, readLive, readRoster, stateOf, embed };
