// Hook (PostToolUse Agent|Task, SubagentStop): append JSON lines to <project>/.agent-brain/agent-trace.jsonl, so a run can be
// read afterwards without trusting an agent to write it down. Stores the prompt length, never the prompt.
// PostToolUse (tool_name, tool_input, tool_response) fires when the Agent call returns: at the end of a foreground agent, at the
// launch of a background one. SubagentStop (agent_id, agent_type, agent_transcript_path, last_assistant_message) fires when any
// subagent ends; it carries no counts, so calls, tokens and duration come from the agent's own transcript.
// Both rows carry the agent id (tool_response.agentId = agent_id), which trace.js joins on.
const fs = require('node:fs');
const path = require('node:path');
const { projectRoot, ensureDir, SECRET } = require('../../skills/project-notebook/scripts/notebook.js');

const MARKERS = ['.agent-brain', 'STATE.md', 'ledger/STATE.md']; // a project that already keeps notes; a casual chat litters nothing
const num = (v) => (Number.isFinite(v) ? v : null);
const TOOLS_TAG = /<tools-used-before-summary>[\s\S]*?<\/tools-used-before-summary>/g; // the harness puts it before the summary

function textOf(r) {
  if (typeof r === 'string') return r;
  if (Array.isArray(r)) return r.map((b) => (b && typeof b.text === 'string' ? b.text : '')).join(' ');
  if (!r || typeof r !== 'object') return '';
  const hand = r.handbackReport && r.handbackReport.text; // the report may arrive as a handback; content is then a stub
  return typeof hand === 'string' ? hand : textOf(r.content);
}

const oneLine = (s, max) => { // check 64 characters past max: a credential cut at max would no longer match
  const t = String(s).replace(/\s+/g, ' ').trim();
  return SECRET.test(t.slice(0, max + 64)) ? '[left out: looks like a credential]' : t.slice(0, max);
};

function row(input) {
  const i = input.tool_input || {};
  const r = input.tool_response;
  const o = r && typeof r === 'object' && !Array.isArray(r) ? r : {};
  const did = oneLine(textOf(r).replace(TOOLS_TAG, ''), 300);
  return {
    ts: new Date().toISOString(),
    session_id: input.session_id || null,
    agent_id: typeof o.agentId === 'string' ? o.agentId : null,
    agent: i.subagent_type || null,
    why: i.description ? oneLine(i.description, 200) : null,
    brief_chars: typeof i.prompt === 'string' ? i.prompt.length : 0,
    status: typeof o.status === 'string' ? o.status : null,
    tool_calls: num(o.totalToolUseCount),
    tokens: num(o.totalTokens),
    duration_ms: num(o.totalDurationMs),
    did: did || null,
  };
}

// shortcut: reads the whole agent transcript at its end; a very long agent costs one read, tail it if that ever shows.
function endRow(input) {
  let records = [];
  try { records = fs.readFileSync(input.agent_transcript_path, 'utf8').split('\n').map((l) => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean); } catch { /* no transcript: numbers stay null */ }
  const calls = new Set();
  const times = records.map((e) => Date.parse(e.timestamp)).filter(Number.isFinite);
  let usage = null;
  for (const e of records) {
    if (e.type !== 'assistant' || !e.message) continue;
    if (e.message.usage) usage = e.message.usage; // tokens of the last turn, as the Agent result's totalTokens counts them
    for (const c of Array.isArray(e.message.content) ? e.message.content : []) if (c && c.type === 'tool_use') calls.add(c.id); // a streamed message repeats its blocks
  }
  const did = oneLine(textOf(input.last_assistant_message), 300);
  return {
    ts: new Date().toISOString(),
    session_id: input.session_id || null,
    agent_id: input.agent_id,
    agent: input.agent_type || null,
    event: 'end',
    status: 'stopped', // the event does not say whether the agent finished its task, only that it stopped
    tool_calls: records.length ? calls.size : null,
    tokens: usage ? ['input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens'].reduce((a, k) => a + (num(usage[k]) || 0), 0) : null,
    duration_ms: times.length > 1 ? Math.max(...times) - Math.min(...times) : null,
    did: did || null,
  };
}

function main() {
  const input = JSON.parse(fs.readFileSync(0, 'utf8').replace(/^﻿/, ''));
  if (process.env.AGENT_BRAIN_GATE === 'off' || !input) return;
  const stop = input.hook_event_name === 'SubagentStop';
  // SubagentStop also fires for Claude Code's own agents (prompt suggestions, /btw); they have no agent_type
  if (stop ? typeof input.agent_id !== 'string' || !input.agent_type :input.tool_name !== 'Agent' && input.tool_name !== 'Task') return;
  const cwd = path.resolve(input.cwd || process.cwd());
  const root = [cwd, projectRoot(cwd)].find((d) => MARKERS.some((m) => fs.existsSync(path.join(d, m))));
  if (!root) return;
  fs.appendFileSync(path.join(ensureDir(root), 'agent-trace.jsonl'), `${JSON.stringify(stop ? endRow(input) : row(input))}\n`, 'utf8');
}

if (require.main === module) {
  try { main(); } catch (error) { console.error(`agent-brain agent trace skipped: ${error.message}`); }
}

module.exports = { row, endRow };
