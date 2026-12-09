#!/usr/bin/env node
// Live agent-session viewer: reads a Claude Code transcript and its subagent files, serves a self-updating page on 127.0.0.1.
// Usage: node live.js [session.jsonl | project-folder] [--port N] [--out file.html] [--projects DIR]
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const http = require('node:http');
const { parseJsonl } = require('./trace.js');
const { SECRET } = require('../../project-notebook/scripts/notebook.js');

const slugOf = (p) => String(p).replace(/[^A-Za-z0-9]/g, '-');
const embed = (data) => JSON.stringify(data).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
const clip = (s, n) => { s = String(s == null ? '' : s); return SECRET.test(s) ? '[left out: looks like a credential]' : s.slice(0, n); };
const blocks = (r) => { const c = r.message && r.message.content; return Array.isArray(c) ? c : typeof c === 'string' ? [{ type: 'text', text: c }] : []; };
const textOf = (r) => blocks(r).filter((b) => b.type === 'text').map((b) => b.text).join('\n');
const hasUse = (r) => blocks(r).some((b) => b.type === 'tool_use');
const ASYNC = /async agent launched|running in (the )?background|started in (the )?background/i;

// Parsed files are cached by (size, mtime): a long main transcript is megabytes and only its tail changes.
const cache = new Map();
function read(file) {
  let st;
  try { st = fs.statSync(file); } catch { return []; }
  const c = cache.get(file);
  if (c && c.size === st.size && c.mtimeMs === st.mtimeMs) return c.recs;
  let recs = [];
  try { recs = parseJsonl(fs.readFileSync(file, 'utf8')).filter((r) => r && typeof r === 'object'); } catch { /* shortcut: an unreadable file is empty until the next poll */ }
  cache.set(file, { size: st.size, mtimeMs: st.mtimeMs, recs });
  return recs;
}

function findSession(arg, projects = path.join(os.homedir(), '.claude', 'projects')) {
  if (/\.jsonl$/i.test(arg)) return fs.existsSync(arg) ? path.resolve(arg) : null;
  const dir = path.join(projects, slugOf(path.resolve(arg)));
  try {
    const all = fs.readdirSync(dir).filter((n) => n.endsWith('.jsonl')).map((n) => ({ n, m: fs.statSync(path.join(dir, n)).mtimeMs }));
    return all.length ? path.join(dir, all.sort((a, b) => b.m - a.m)[0].n) : null;
  } catch { return null; }
}

const uses = (recs) => {
  const seen = new Map(); // streamed messages repeat their blocks
  for (const r of recs) if (r.type === 'assistant') for (const b of blocks(r)) if (b.type === 'tool_use' && !seen.has(b.id)) seen.set(b.id, { ...b, ts: r.timestamp });
  return [...seen.values()];
};
const argOf = (i = {}) => {
  const v = ['file_path', 'command', 'pattern', 'description', 'url'].map((k) => i[k]).find((x) => typeof x === 'string') ?? Object.values(i).find((x) => typeof x === 'string') ?? '';
  return clip(v, 4000).split('\n')[0].slice(0, 80);
};

function collect(file, live = false) {
  const generated = new Date();
  const dir = path.join(path.dirname(file), path.basename(file, '.jsonl'), 'subagents');
  const main = read(file);
  const ts = [{ id: 'lead', recs: main, meta: {} }];
  let names = [];
  // workflow agents sit one level down: subagents/workflows/<wf_id>/agent-*.jsonl
  try { names = fs.readdirSync(dir, { recursive: true }).filter((n) => /(^|[\\/])agent-[^\\/]+\.jsonl$/.test(n)).sort(); } catch { /* no subagents yet */ }
  for (const n of names) {
    let meta = {};
    try { meta = JSON.parse(fs.readFileSync(path.join(dir, n.replace(/\.jsonl$/, '.meta.json')), 'utf8')); } catch { /* meta is written a moment after the transcript */ }
    ts.push({ id: path.basename(n).slice(6, -6), recs: read(path.join(dir, n)), meta });
  }
  const owner = new Map(), results = new Map();
  for (const x of ts) {
    x.uses = uses(x.recs);
    for (const u of x.uses) owner.set(u.id, x.id);
    for (const r of x.recs) if (r.type === 'user') for (const b of blocks(r)) if (b.type === 'tool_result') results.set(b.tool_use_id, b);
  }
  const lastOf = (recs, ok) => [...recs].reverse().find(ok);
  const ended = (res) => res && !ASYNC.test(textOf({ message: { content: res.content } }).slice(0, 300) || String(res.content).slice(0, 300));
  const agents = ts.map((x) => {
    // bookkeeping records (tools-used, data-flow-records) trail a turn with no time: read state from the last message
    const last = lastOf(x.recs, (r) => r.type === 'user' || r.type === 'assistant'), timed = lastOf(x.recs, (r) => r.timestamp), lead = x.id === 'lead', tid = x.meta.toolUseId, res = results.get(tid);
    const lastAsst = lastOf(x.recs, (r) => r.type === 'assistant');
    const finalText = lastOf(x.recs, (r) => r.type === 'assistant' && textOf(r) && !hasUse(r));
    // a workflow agent ends by calling StructuredOutput; a rejected call is retried, so only an accepted last one ends it
    const so = lastOf(x.uses, (c) => c.name === 'StructuredOutput');
    const soDone = !!(so && last && last.type === 'user' && blocks(last).some((b) => b.type === 'tool_result' && b.tool_use_id === so.id && !b.is_error));
    const done = !lead && (soDone || x.meta.finished || ended(res) || (last && last.type === 'assistant' && textOf(last) && !hasUse(last)));
    const counts = {};
    for (const u of x.uses) counts[u.name] = (counts[u.name] || 0) + 1;
    const lm = (lastAsst && lastAsst.message) || {}, u = lm.usage; // one record without a message must not fail every poll
    const start = (x.recs.find((r) => r.timestamp) || {}).timestamp || null; // a session opens with records that carry no time
    const state = lead ? (timed && generated - Date.parse(timed.timestamp) < 120000 ? 'running' : 'idle') : done ? 'done' : 'running';
    const brief = x.recs.find((r) => r.type === 'user');
    return {
      id: x.id, parent: lead ? null : owner.get(tid) || 'lead', type: lead ? 'lead' : x.meta.agentType || 'general-purpose', description: clip(x.meta.description, 300),
      model: x.meta.model || lm.model || null, phase: x.meta.workflowPhase || null, depth: x.meta.spawnDepth ?? null, background: x.meta.requestShape === 'background',
      start, end: (state === 'done' || state === 'idle') && timed ? timed.timestamp : null, state, brief: lead ? '' : clip(brief ? textOf(brief) : '', 4000), handoff: finalText ? clip(textOf(finalText), 4000) : soDone ? clip(JSON.stringify(so.input), 4000) : '',
      calls: x.uses.length, errors: x.recs.filter((r) => r.type === 'user').flatMap(blocks).filter((b) => b.type === 'tool_result' && b.is_error).length, tools: counts,
      recent: x.uses.slice(-5).map((c) => ({ ts: c.ts, name: c.name, arg: argOf(c.input) })),
      tokens: u ? (u.input_tokens || 0) + (u.cache_creation_input_tokens || 0) + (u.cache_read_input_tokens || 0) + (u.output_tokens || 0) : null,
    };
  });
  const known = new Set(ts.map((x) => x.meta.toolUseId).filter(Boolean));
  for (const x of ts) for (const c of x.uses) {
    if ((c.name !== 'Agent' && c.name !== 'Task') || known.has(c.id)) continue;
    const i = c.input || {};
    agents.push({ id: `pending:${c.id}`, parent: x.id, type: i.subagent_type || 'general-purpose', description: clip(i.description, 300), model: null, phase: null, depth: null, background: !!i.run_in_background,
      start: c.ts || null, end: null, state: !results.has(c.id) || !ended(results.get(c.id)) ? 'running' : results.get(c.id).is_error ? 'failed' : 'done', brief: clip(i.prompt, 4000), handoff: '', calls: 0, errors: 0, tools: {}, recent: [], tokens: null });
  }
  if (agents.some((a) => a.id !== 'lead' && a.state === 'running')) Object.assign(agents[0], { state: 'running', end: null }); // a lead waiting on its agents writes nothing
  const messages = [];
  for (const a of agents.slice(1)) {
    messages.push({ ts: a.start, from: a.parent, to: a.id, kind: 'brief', text: a.brief });
    if (a.state === 'done' && a.handoff) messages.push({ ts: a.end, from: a.id, to: a.parent, kind: 'handoff', text: a.handoff });
  }
  for (const x of ts) for (const c of x.uses) if (c.name === 'SendMessage') {
    const m = (c.input || {}).message;
    messages.push({ ts: c.ts, from: x.id, to: String((c.input || {}).to ?? ''), kind: 'message', text: clip(typeof m === 'string' ? m : JSON.stringify(m), 2000) });
  }
  messages.sort((a, b) => String(a.ts || '').localeCompare(String(b.ts || '')));
  const order = [], kids = (id) => agents.filter((a) => a.parent === id).sort((a, b) => String(a.start || '').localeCompare(String(b.start || '')));
  const walk = (a) => { order.push(a); kids(a.id).forEach(walk); };
  walk(agents[0]);
  const cwd = main.find((r) => r.cwd);
  return { session: path.basename(file, '.jsonl'), project: cwd ? cwd.cwd : path.basename(path.dirname(file)), file, generated: generated.toISOString(), live, agents: order, messages };
}

const page = (data) => fs.readFileSync(path.join(__dirname, 'live.template.html'), 'utf8').replace('__DATA__', () => embed(data));
const build = (file, { live = false } = {}) => { const data = collect(file, live); return { html: page(data), data }; };

function serve(file, port = 4477) {
  const server = http.createServer((req, res) => {
    const url = req.url.split('?')[0];
    const own = server.address() && server.address().port; // DNS rebinding: a page on another origin can resolve its name to 127.0.0.1
    if (![`127.0.0.1:${own}`, `localhost:${own}`].includes(req.headers.host)) { res.writeHead(403); res.end('forbidden host'); return; }
    try {
      const head = { 'cache-control': 'no-store' }; // body is built before the head so a build error can still be a 500
      if (url === '/') { const body = build(file, { live: true }).html; res.writeHead(200, { ...head, 'content-type': 'text/html; charset=utf-8' }); res.end(body); }
      else if (url === '/data.json') { const body = JSON.stringify(collect(file, true)); res.writeHead(200, { ...head, 'content-type': 'application/json' }); res.end(body); }
      else { res.writeHead(404); res.end('not found'); }
    } catch (e) { res.writeHead(500); res.end(String(e && e.message)); }
  });
  return server.listen(port, '127.0.0.1');
}

if (require.main === module) {
  const args = process.argv.slice(2);
  const usage = 'usage: node live.js [session.jsonl | project-folder] [--port N] [--out file.html] [--projects DIR]';
  if (args.includes('--help') || args.includes('-h')) { console.log(usage); return; }
  const val = (flag) => { const i = args.indexOf(flag); return i >= 0 ? args[i + 1] : undefined; };
  const flagged = new Set(['--port', '--out', '--projects'].flatMap((f) => (args.includes(f) ? [args.indexOf(f) + 1] : [])));
  const file = findSession(args.find((a, i) => !a.startsWith('--') && !flagged.has(i)) || '.', val('--projects') && path.resolve(val('--projects')));
  if (!file) { console.error(usage); process.exitCode = 1; return; }
  if (val('--out')) {
    const out = path.resolve(val('--out'));
    fs.mkdirSync(path.dirname(out), { recursive: true });
    fs.writeFileSync(out, build(file).html);
    console.log(out);
  } else {
    const server = serve(file, val('--port') == null ? 4477 : Number(val('--port')));
    server.on('listening', () => console.log(`http://127.0.0.1:${server.address().port}/  (session ${path.basename(file, '.jsonl')})`));
    server.on('error', (e) => { console.error(e.message); process.exitCode = 1; });
  }
}

module.exports = { build, collect, slugOf, findSession, serve };
