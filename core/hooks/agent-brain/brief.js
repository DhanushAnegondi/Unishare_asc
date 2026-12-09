// Hook (PreToolUse Agent|Task): tell the lead when a brief breaks the shape of core:agent-contract. Informing only: it adds
// context and never a permission decision, so a spawn is never held up. checkReport checks the handoff the same way;
// gate.js (SubagentStop) sends a report that breaks it back once, and the live runner fails a case on it.
// Both return the list of problems; [] means the shape holds.
const fs = require('node:fs');

const MAX_LINE = 300;
const NUMBER = /\d/;
const SHAPES = {
  brief: {
    max: 12,
    required: ['Goal', 'Root', 'Owns', 'Check', 'Context', 'Return', 'Budget'],
    optional: ['Tier'],
    rules: {
      Context: [/\S:\d+/, 'needs path:line'],
      Budget: [NUMBER, 'needs a number'],
    },
    banned: [/\bread (?:the )?(?:whole|entire|all of)\b/i, 'says to read a whole document'],
  },
  report: {
    max: 15,
    required: ['Status', 'Changed', 'Checks', 'Test', 'Problems noticed', 'Open'],
    optional: [],
    rules: {
      Status: [/^(?:done|needs_input|blocked)\b/, 'must be done, needs_input or blocked'],
      Checks: [/^none\b|\bexit \d+/i, 'needs an exit code, or none', true],
      Test: [/^none\b|\bRED\b.*\bGREEN\b/, 'needs RED then GREEN, or none', true],
    },
  },
};

function check(text, { max, required, optional, rules, banned }) {
  if (typeof text !== 'string') return ['not text'];
  const lines = text.split(/\r?\n/).filter((l) => l.trim());
  const problems = [];
  const seen = {};
  if (lines.length > max) problems.push(`${lines.length} lines (max ${max})`);
  lines.forEach((line, i) => {
    const label = [...required, ...optional].find((k) => line.startsWith(`${k}:`));
    if (label) (seen[label] = seen[label] || []).push(line.slice(label.length + 1).trim());
    else if (!/^\s/.test(line)) problems.push(`line ${i + 1} has no label`);
    if (line.length > MAX_LINE) problems.push(`line ${i + 1} is ${line.length} characters (max ${MAX_LINE})`);
  });
  const missing = required.filter((k) => !seen[k]);
  if (missing.length) problems.push(`missing ${missing.join(', ')}`);
  for (const [label, values] of Object.entries(seen)) {
    if (values.includes('')) problems.push(`empty ${label}`);
    const [re, why, one] = rules[label] || [];
    const bad = (v) => v && !re.test(v);
    if (re && (one ? values.every(bad) : values.some(bad))) problems.push(`${label} ${why}`);
  }
  if (banned && banned[0].test(text)) problems.push(banned[1]);
  return problems;
}

const checkBrief = (text) => check(text, SHAPES.brief);
const checkReport = (text) => check(text, SHAPES.report);

function main() {
  const input = JSON.parse(fs.readFileSync(0, 'utf8').replace(/^\uFEFF/, ''));
  if (process.env.AGENT_BRAIN_GATE === 'off') return;
  if (!/^(Agent|Task)$/.test(input.tool_name || '')) return;
  const prompt = input.tool_input && input.tool_input.prompt;
  if (typeof prompt !== 'string') return;
  const problems = checkBrief(prompt);
  if (!problems.length) return;
  const note = `agent-brain: this brief breaks the shape of core:agent-contract (${problems.slice(0, 4).join('; ')}). Shape: ${SHAPES.brief.required.join(', ')}; Context quotes path:line; at most 12 lines. It was sent as written.`;
  console.log(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', additionalContext: note } }));
}

// a broken check must never wedge a session
if (require.main === module) {
  try { main(); } catch (error) { console.error(`agent-brain brief check skipped: ${error.message}`); }
}

module.exports = { checkBrief, checkReport };
