// Long-session hooks. PreCompact: what the summary must keep. SessionStart: inject the state file, so no session
// re-reads handoffs; on resume of a 150K+ session, say it is re-sent uncached; drop tmp files of old sessions. PostToolUse: nudge at 300K context,
// warn at 360K (compaction fires at 400K, set by install.py); tell a subagent at 50 and 60 tool calls.
// Stop: once per session, after repeated compactions or a high 5-hour usage, hand off to a fresh session.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { findPstack, CODE } = require('./gate.js');
const { claudeHome } = require('./paths.js');
const notebook = require('../../skills/project-notebook/scripts/notebook.js');

const COMPACTIONS = 2;
const FIVE_HOUR = 85;
const USAGE = path.join(claudeHome(), 'agent-brain-usage.json'); // written by statusline.js
const RULES = path.join(__dirname, '..', 'rules.md');

const NUDGE = 300000;
const WARN = 360000;
const COLD = 150000; // resuming a session this large re-sends it uncached
const CHUNK = 1000000; // PostToolUse reads this much of the transcript end
const DEEP = 32000000; // a resume reads back this far for the last usage entry
const OLD_TMP = 2 * 86400000;
// agent_id is also set for in-process teammates; unverified whether agent_type tells them apart, so both messages carry the hedge
const TEAMMATE = '(a long-lived teammate: ignore this)';
const STEPS = { // tool calls of one subagent; it is told, never blocked
  50: `10 calls left of the 60-call step budget: finish this step and report, or return needs_input with what is left ${TEAMMATE}.`,
  60: `step budget reached: stop, report what is done and what is left ${TEAMMATE}.`,
};
const STATE_CAP = 9000; // hook context is cut at 10,000 characters
const STATE_FILES = ['ledger/STATE.md', 'STATE.md', 'STATUS.md']; // STATUS.md: older projects

const KEEP = 'Keep in the summary: the user goal, decisions and corrections the user made, files changed, the path of '
  + 'STATE.md, open blocking findings and the exact next step with file:line. '
  + 'Drop tool output and file contents that can be read again.';
const RESUME = 'Context was just compacted. Continue from the next: line of the STATE.md below; it is current, the summary may not be.';
const STATE_HELP = 'STATE.md is the only resume file: Status (next: with file:line), Tests, Findings, Waiting on the user, '
  + 'U-turns, Dead ends. Rewrite it in place (8 KB max) at every stage end, not at session end.';
const NUDGES = [null,
  `Context passed 300K. Rewrite STATE.md in place now. ${STATE_HELP} At the next stage end, hand off to a fresh session.`,
  'Context passed 360K; compaction fires at 400K. Finish only the current step, rewrite STATE.md, then hand off to a fresh session.'];

const MORE = /\.(rb|php|cc?|cpp|cs|r|swift|ipynb)$|(^|[\\/])(package\.json|pyproject\.toml|go\.mod|Cargo\.toml|pom\.xml|Gemfile|dbt_project\.yml)$/i;
const NOT_SOURCE = /^(node_modules|\.git|\.venv|venv|__pycache__|scratch|scratchpad|ledger|\.agent-brain|dist|build)$/i;

// shortcut: a folder too big to scan (500 entries) counts as existing, so a project is never mistaken for a new one
function hasSource(dir, depth = 3, seen = { n: 0 }) {
  let names = [];
  try { names = fs.readdirSync(dir, { withFileTypes: true }); } catch { return false; }
  for (const e of names) {
    if (++seen.n > 500) return true;
    if (e.isFile() ? CODE.test(e.name) || MORE.test(e.name) : e.isDirectory() && depth > 0 && !NOT_SOURCE.test(e.name) && hasSource(path.join(dir, e.name), depth - 1, seen)) return true;
  }
  return false;
}

const NEW_PROJECT = 'new project: interrogate first (delivery-loop align). Before you create any file or run a build step, load core:delivery-loop '
  + 'and follow its step 0: send the human ONE message with the fewest questions that decide the build (who uses it and for what; the data, its '
  + 'shape and volume; what done looks like as a passing command; constraints; out of scope), each with the default you will take if unanswered. '
  + 'End your turn with that message and write no code or tests until the answer arrives. Then write the answers to STATE.md under Assumptions and build test-first.';
function readState(cwd) {
  for (const rel of STATE_FILES) {
    let text;
    try { text = fs.readFileSync(path.join(cwd, rel), 'utf8'); } catch { continue; }
    if (text.length > STATE_CAP) text = `${text.slice(0, STATE_CAP)}\n[cut at ${STATE_CAP} characters: shorten it now]`;
    return `${rel} (injected by hook; do not Read it again; never reread old handoffs). ${STATE_HELP}\n\n${text}`;
  }
  return '';
}

// null: no usage entry in what was read (the tail may be one huge tool result), which is no reading and not 0
function contextTokens(entries) {
  for (let i = entries.length - 1; i >= 0; i -= 1) {
    const e = entries[i];
    const u = e.type === 'assistant' && !e.isSidechain && e.message && e.message.usage;
    if (u) return (u.input_tokens || 0) + (u.cache_read_input_tokens || 0) + (u.cache_creation_input_tokens || 0);
  }
  return null;
}

function heavy(entries, usage, now) {
  const compactions = entries.filter((e) => e.type === 'system' && e.subtype === 'compact_boundary').length;
  if (compactions >= COMPACTIONS) return `This session has compacted ${compactions} times`;
  const five = usage && usage.five_hour;
  // data from before the window reset is stale
  if (five && five.used_percentage >= FIVE_HOUR && !(five.resets_at && five.resets_at * 1000 <= now)) {
    return `The 5-hour usage limit is at ${Math.round(five.used_percentage)}%`;
  }
  return null;
}

function handoff(why) {
  return `${why}. Hand off to a fresh session now:\n`
    + `1. Rewrite STATE.md. ${STATE_HELP}\n`
    + '2. Tell the user to run: claude --permission-mode auto "Resume from <status file path>". '
    + 'If your host has a thread-launch tool (T3 Code: t3_thread_launch), call it instead with permission mode auto and the same prompt.\n'
    + '3. Do no further work in this session.';
}

// the main session needs this up front: the stop hook is too late to say "read this before editing"
const beforeEditing = (pstack) => (pstack
  ? `Before your first code edit, Read ${pstack} and follow the matching playbook (the Skill tool cannot load it). `
    + 'A stop hook checks this, a passing check after your last edit and a review, for every code change.'
  : '');

// returns { text } for plain stdout, { json } for a JSON reply, or null
function respond(input, entries, usage, now, handedOff, pstack = findPstack()) {
  const event = input.hook_event_name;
  if (event === 'PreCompact') return { text: KEEP };
  if (event === 'SessionStart') {
    const cwd = input.cwd || process.cwd();
    const notes = notebook.show(notebook.projectRoot(cwd), { maxBytes: 2048 });
    // resume and fork send context_tokens and prompt_cache_likely_expired (v2.1.251+); the transcript is the fallback for older versions
    const tokens = (['resume', 'fork'].includes(input.source) && (Number.isFinite(input.context_tokens) ? input.context_tokens : contextTokens(entries))) || 0;
    const cold = tokens >= COLD && input.prompt_cache_likely_expired !== false ?`Resuming re-sends ${tokens} tokens uncached; a fresh session from STATE.md is cheaper.` : '';
    const state = readState(cwd);
    const context = [fs.readFileSync(RULES, 'utf8').trim(), beforeEditing(pstack), notes,
      input.source === 'compact' ? RESUME : '', state, state || hasSource(cwd) ? '' : NEW_PROJECT, cold].filter(Boolean).join('\n\n');
    return { json: { hookSpecificOutput: { hookEventName: 'SessionStart', additionalContext: context } } };
  }
  if (event === 'PostToolUse') {
    if (input.agent_id) {
      const say = STEPS[input.agentCalls];
      return say ? { json: { hookSpecificOutput: { hookEventName: 'PostToolUse', additionalContext: say } } } : null;
    }
    const tokens = contextTokens(entries);
    if (tokens === null) return { level: input.lastLevel || 0 }; // no reading: change nothing
    const level = tokens >= WARN ? 2 : tokens >= NUDGE ? 1 : 0;
    // a lower level after a compaction re-arms the nudge
    return level > (input.lastLevel || 0)
      ? { level, json: { hookSpecificOutput: { hookEventName: 'PostToolUse', additionalContext: NUDGES[level] } } }
      : { level };
  }
  if (event !== 'Stop' || input.stop_hook_active || handedOff) return null;
  const why = heavy(entries, usage, now);
  return why ? { json: { decision: 'block', reason: handoff(why) } } : null;
}

function readJson(file) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return null; }
}

function main() {
  const input = JSON.parse(fs.readFileSync(0, 'utf8').replace(/^\uFEFF/, ''));
  if (process.env.AGENT_BRAIN_GATE === 'off') return;
  const marker = path.join(os.tmpdir(), `agent-brain-handoff-${input.session_id}`);
  const marks = [1, 2].map((n) => path.join(os.tmpdir(), `agent-brain-context-${input.session_id}-${n}`)); // one file per level reached
  const event = input.hook_event_name;
  let entries = [];
  if (event === 'Stop') entries = parse(fs.readFileSync(input.transcript_path, 'utf8'));
  if (event === 'PostToolUse' && input.agent_id) {
    const steps = path.join(os.tmpdir(), `agent-brain-steps-${input.session_id}-${input.agent_id}`.replace(/[^\w.-]/g, '_'));
    // hooks of parallel calls run at once: append one byte (never read-then-write) and let 'wx' pick the one that speaks
    fs.appendFileSync(steps, '.');
    const calls = fs.statSync(steps).size;
    const at = calls >= 60 ? 60 : calls >= 50 ? 50 : 0;
    input.agentCalls = at && claim(`${steps}-${at}`) ? at : 0;
  } else if (event === 'PostToolUse') {
    entries = usageTail(input.transcript_path, CHUNK); // runs on every tool call: read only the end
    input.lastLevel = marks.filter((m) => fs.existsSync(m)).length;
  } else if (event === 'SessionStart') {
    sweep(os.tmpdir(), Date.now());
    if (['resume', 'fork'].includes(input.source) && !Number.isFinite(input.context_tokens)) {
      try { entries = usageTail(input.transcript_path, DEEP); } catch { /* no transcript: still inject the rules */ }
    }
  }
  const out = respond(input, entries, readJson(USAGE), Date.now(), fs.existsSync(marker));
  if (!out) return;
  if (event === 'SessionStart' && input.source === 'startup' && out.json.hookSpecificOutput.additionalContext.includes(NEW_PROJECT)) claim(path.join(os.tmpdir(), `agent-brain-newproject-${input.session_id}`));
  if (out.level !== undefined && out.level < input.lastLevel) marks.slice(out.level).forEach((m) => fs.rmSync(m, { force: true })); // compaction: re-arm
  if (out.level > input.lastLevel) { // only the hook that creates the marker of its level speaks
    const said = marks.slice(input.lastLevel, out.level).map(claim);
    if (!said[said.length - 1]) return;
  }
  if (out.json && out.json.decision === 'block') fs.writeFileSync(marker, '');
  if (out.text || out.json) console.log(out.text || JSON.stringify(out.json));
}

// true for the one caller that creates the file
function claim(file) {
  try { fs.writeFileSync(file, '', { flag: 'wx' }); return true; } catch { return false; }
}

const parse = (text) => text.replace(/^﻿/, '').split('\n').flatMap((l) => { try { return [JSON.parse(l)]; } catch { return []; } });

// the entries of the newest CHUNK that holds a usage entry, reading back from the end up to `cap` bytes. Lines are cut on
// the newline byte and parsed only whole, so a line longer than a chunk and a character at a chunk edge both survive.
function usageTail(file, cap) {
  const fd = fs.openSync(file, 'r');
  try {
    let end = fs.fstatSync(fd).size;
    const floor = Math.max(0, end - cap);
    let head = []; // pieces of the line that starts before the chunk being read (no newline in them)
    while (end > floor) {
      const buf = Buffer.alloc(Math.min(CHUNK, end - floor));
      end -= buf.length;
      fs.readSync(fd, buf, 0, buf.length, end);
      const nl = buf.indexOf(10);
      if (nl < 0 && end > 0) { head.unshift(buf); continue; }
      const entries = parse(Buffer.concat([buf.subarray(end > 0 ? nl + 1 : 0), ...head]).toString('utf8')); // from file start: line 1 is whole
      if (contextTokens(entries) !== null) return entries;
      head = [buf.subarray(0, Math.max(nl, 0))];
    }
    return [];
  } finally { fs.closeSync(fd); }
}

// a session start drops the steps, context and handoff files of sessions that ended; a live counter is never that old
function sweep(dir, now) {
  let found = [];
  try { found = fs.readdirSync(dir); } catch { return; }
  for (const name of found) {
    if (!/^agent-brain-(steps|context|handoff|newproject)-/.test(name)) continue;
    // rmSync without recursive refuses a directory, so only files go
    try { const file = path.join(dir, name); if (now - fs.statSync(file).mtimeMs > OLD_TMP) fs.rmSync(file); } catch { /* in use, a directory or gone: leave it */ }
  }
}

// a broken hook must never wedge a session
if (require.main === module) {
  try { main(); } catch (error) { console.error(`agent-brain session hook skipped: ${error.message}`); }
}

module.exports = { respond, heavy, readState, contextTokens, USAGE };
