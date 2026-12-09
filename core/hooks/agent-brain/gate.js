// Hook entry. SubagentStart: tell the agent what it must do. Stop/SubagentStop: block once if code changed without it.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { claudeHome } = require('./paths.js');
const { checkReport } = require('./brief.js');

const CODE = /\.(py|sql|[cm]?[jt]sx?|css|scss|html|vue|svelte|astro|go|rs|java|scala|kt|sh|ps1|tf)$|(^|[\\/])(Dockerfile|Makefile)$/i;
// a data change: SQL or YAML anywhere, or any file under a data-pipeline folder
const DATA = /\.(sql|ya?ml)$|(^|[\\/])(sql|dbt|models|migrations|dags|pipelines|etl|warehouse|lakehouse)[\\/]/i;
const SKIP = /(^|[\\/])(scratch|scratchpad|ledger|node_modules|\.agent-brain)[\\/]/i;
// shortcut: recognises common runners by name; add a project's runner here when the gate misses it.
// A piped runner counts even though the pipe can hide its exit code, because filtering output is routine.
const LEAD = String.raw`^\s*(?:cmd(?:\.exe)?\s+/c\s+"?)?(?:\w+=\S+\s+)*(?:(?:npx|uv run(?:\s+--?\S+(?:\s+[^-\s]\S*)?)*|python3?(?:\s+-[A-Za-z]+)*\s+-m|bundle exec)\s+)*(?:\S*[\\/])?`;
const npm = (scripts) => String.raw`(?:npm|pnpm|yarn)(?:\s+--?\S+(?:\s+[^-\s]\S*)?)*(?:\s+run)?\s+(?:${scripts})`;
const TESTS = String.raw`pytest|unittest|vitest|jest|playwright test|node --test|node \S*test\S*|node "?\S*check\.js"?|(?:cargo|go|dbt) test|make test|${npm('test|t')}`;
const RUNNER = new RegExp(`${LEAD}(?:${TESTS}|tsc|ruff|pyright|mypy|sqlfluff|eslint|(?:cargo|go|dbt) build|make (?:check|build)|${npm('build|lint|check|typecheck')})(?![\\w.-])`);
const TESTER = new RegExp(`${LEAD}(?:${TESTS})(?![\\w.-])(?!.*--version)`);
const shell = (c, re) => /^(Bash|PowerShell)$/.test(c.name) && !c.input.run_in_background
  && (c.input.command || '').split(/&&|\|\||[;|\n]/).some((part) => re.test(part));
const isCheck = (c) => shell(c, RUNNER) || /^mcp__playwright__browser_(snapshot|take_screenshot)$/.test(c.name);
const isTest = (c) => shell(c, TESTER);
// a test file or a stylesheet has no behavior to turn green; the test-first check ignores it
const NO_RED = /(^|[\\/])(tests?|__tests__|spec)[\\/]|[._-](test|spec)\.|(^|[\\/])test_[^\\/]*$|_test\.\w+$|\.(css|scss|html)$/i;const EDITS = /^(Edit|Write|NotebookEdit)$|desktop-commander__(write_file|edit_block)$/;
const REVIEW = /(^|:)(ponytail-review|code-review)$|reviewer$/i;

// inside the project, judge the path from the project root, so a parent folder's name does not hide it
function inProject(cwd, file) {
  const root = `,${(cwd || '').replace(/\\/g, '/')}/`;
  const full = `,${file.replace(/\\/g, '/')}`;
  return cwd && full.toLowerCase().startsWith(root.toLowerCase()) ? full.slice(root.length) : file;
}

function findPstack(root = path.join(claudeHome(), 'plugins', 'cache')) {
  const found = [];
  const list = (dir) => { try { return fs.readdirSync(dir); } catch { return []; } };
  for (const market of list(root)) {
    for (const version of list(path.join(root, market, 'pstack'))) {
      const file = path.join(root, market, 'pstack', version, 'skills', 'poteto-mode', 'SKILL.md');
      if (fs.existsSync(file)) found.push({ version, file });
    }
  }
  found.sort((a, b) => a.version.localeCompare(b.version, undefined, { numeric: true }));
  return found.length ? found[found.length - 1].file : null;
}

const NOTEBOOK = path.join(__dirname, '..', 'skills', 'project-notebook', 'scripts', 'notebook.js');
const CHECK = path.join(__dirname, 'check.js');

function startContext(pstack) {
  return [
    'Required before you finish any task that changes code (a hook checks this):',
    pstack
      ? `1. Before editing, Read ${pstack} and follow the matching playbook. The Skill tool cannot load it.`
      : '1. pstack is not installed; say so in your report.',
    '2. Apply ponytail: smallest complete change, fix the root cause, no patch on a patch. In your report, name each principle that changed a decision and the choice it changed.',
    '2b. Never block on the human: on a reversible fork, prototype the two best paths in scratch/, prove each, keep the winner instead of asking; log the pick as a decision (item 6). Ask only before no-undo actions.',
    '3. Existing code: first Read its entry instructions and the code you touch; reproduce a bug as a failing test. Work in small units, test-first (core:delivery-loop): write the failing test from done.md and see it fail for the right reason, then the smallest code that passes, run the fast check, look at the result, then commit the unit locally as `type(scope): summary` (never push). Never move on while it fails.',
    '4. Before you hand back, run ponytail:ponytail-review on your own diff and fix what it finds. When a finding is a pattern, fix every instance. Before review, delete comments that restate the code; keep only a why the code cannot show.',
    `5. After your last edit, run node "${CHECK}" <folder you changed> (it runs the project's own lint, format, type and test checks) and report its PASS/FAIL lines.`,
    `6. On a retry or a surprise, record one lesson: node "${NOTEBOOK}" add gotcha|decision|failed|worked "<what happened and what to do next time>" --tag <plugin:skill>.`,
  ].join('\n');
}

// a real prompt from the user, not a tool result or a hook's note
function isPrompt(entry) {
  if (entry.type !== 'user' || entry.isMeta) return false;
  const content = entry.message && entry.message.content;
  return typeof content === 'string' || Boolean(content && content.some((b) => b.type === 'text') && !content.some((b) => b.type === 'tool_result'));
}

// our own agents report in the core:agent-contract handoff shape; a third party's agent (Explore, pstack) is left alone
const OWN_AGENT = /^(core|ai|data-engineering|devops|engineering-components|frontend|qa):/;
const SHAPE_ASK = 'Return the handoff in the core:agent-contract shape, at most 15 lines of at most 300 characters each, one label per line (a label may repeat; cut each item to path:line and why): Status (done, needs_input, blocked), Changed, Checks, Test, Problems noticed, Open.';

const NEW_STATE = 'New project: write STATE.md with Assumptions (the defaults you took), the status and the exact next: step. It is a project note, not code: a request to keep the code small does not cover it.';
const STATE_FILE = /(^|[\\/])(STATE|STATUS)\.md$/i;
const built = (entry) => ((entry.message && entry.message.content) || []).some?.((b) => b.type === 'tool_use' && (/^(Agent|Task)$/.test(b.name) || (EDITS.test(b.name) && CODE.test((b.input && (b.input.file_path || b.input.path)) || ''))));
const stateWritten = (entry) => ((entry.message && entry.message.content) || []).some?.((b) => b.type === 'tool_use' && EDITS.test(b.name) && STATE_FILE.test((b.input && (b.input.file_path || b.input.path)) || ''));

function reportProblems(input, entries) {
  if (input.hook_event_name !== 'SubagentStop' || !OWN_AGENT.test(input.agent_type || '')) return [];
  const last = entries.filter((e) => e.type === 'assistant').pop();
  const content = last && last.message && last.message.content;
  const text = typeof content === 'string' ? content : (content || []).filter((b) => b.type === 'text').map((b) => b.text).join('\n');
  return text.trim() ? checkReport(text) : [];
}

function decide(input, entries, hasPstack) {
  if (input.stop_hook_active) return null;
  const shape = reportProblems(input, entries);
  const shapeItem = `Your report breaks the handoff shape (${shape.slice(0, 4).join('; ')}). ${SHAPE_ASK}`;
  const stateItem = input.hook_event_name === 'Stop' && input.newProject && entries.some(built) && !entries.some(stateWritten) ? [NEW_STATE] : [];
  const failed = new Set();
  const calls = [];
  let typed = '';
  let turn = 0; // index of the first tool call made after the latest prompt
  for (const entry of entries) {
    const content = entry.message && entry.message.content;
    if (isPrompt(entry)) turn = calls.length;
    if (typeof content === 'string') { if (entry.type === 'user' && !entry.isMeta) typed += content; continue; }
    for (const block of content || []) {
      if (block.type === 'tool_use') calls.push(block);
      else if (block.type === 'tool_result' && block.is_error) failed.add(block.tool_use_id);
      else if (block.type === 'text' && entry.type === 'user') typed += block.text;
    }
  }
  const pathOf = (c) => c.input.file_path || c.input.notebook_path || c.input.path;
  const edits = calls.flatMap((c, i) => {
    const file = c.input && pathOf(c);
    const counts = i >= turn && EDITS.test(c.name) && file && CODE.test(file) && !SKIP.test(inProject(input.cwd, file)) && !failed.has(c.id);
    return counts ? [i] : [];
  });
  if (!edits.length) {
    const early = [...stateItem, ...(shape.length ? [shapeItem] : [])];
    return early.length ? `Before you finish:\n- ${early.join('\n- ')}\nThen give your whole report again: only your last reply is read.` : null;
  }
  const lastEdit = edits[edits.length - 1];

  const after = calls.slice(lastEdit + 1).filter((c) => !failed.has(c.id));
  const missing = [];
  const readPstack = calls.some((c) => c.name === 'Read' && /poteto-mode[\\/]SKILL\.md$/.test(c.input.file_path || ''))
    || /<command-name>\/?(pstack:)?poteto-mode/.test(typed);
  if (hasPstack && !readPstack) missing.push('Read the pstack poteto-mode SKILL.md and follow its playbook.');
  const checked = after.some(isCheck);
  const lastFile = pathOf(calls[lastEdit]);
  if (!checked) missing.push(`Run the test, build or lint that covers your last edit and get it to pass: node "${CHECK}" "${path.dirname(lastFile)}"`);
  // test-first: a test run failed before the last source edit and a test run passed after it
  const source = edits.map((i) => pathOf(calls[i])).filter((f) => !NO_RED.test(inProject(input.cwd, f)));
  const seenRed = calls.some((c, i) => i >= turn && i < lastEdit && failed.has(c.id) && isTest(c));
  if (source.length && !(seenRed && after.some(isTest))) {
    const ran = calls.filter(isTest).pop();
    const command = ran ? ran.input.command.trim().slice(0, 200) : `node "${CHECK}" "${path.dirname(lastFile)}"`;
    missing.push(`Test-first: no test run seen failing before your last edit and passing after it. Write the test for the behavior, run it and see it fail for the right reason, then make it pass; run: ${command}`);
  }  // a review before a follow-up fix still counts
  const reviewed = calls.slice(edits[0] + 1).some((c) => !failed.has(c.id) && REVIEW.test(c.input.skill || c.input.subagent_type || ''));
  if (!reviewed) missing.push('Run ponytail-review on the change and fix what it finds.');
  const statusSaved = after.some((c) => EDITS.test(c.name) && /(^|[\\/])(STATE|STATUS|handoff)\.md$/i.test(c.input.file_path || c.input.path || ''));
  if (input.hook_event_name === 'Stop' && input.hasStatus && !statusSaved) missing.push('Rewrite STATE.md in place with the status, the exact next: step, findings and dead ends.');
  // design gate: a data change this wide needs a cost-model design first; main session only
  const files = new Set(edits.map((i) => pathOf(calls[i])));
  // YAML is not in CODE, so scan every successful edit of this turn for the data signal
  const data = calls.some((c, i) => i >= turn && EDITS.test(c.name) && !failed.has(c.id) && pathOf(c) && DATA.test(inProject(input.cwd, pathOf(c))) && !SKIP.test(inProject(input.cwd, pathOf(c))));
  const architect = calls.some((c) => /data-architect/.test((c.input && c.input.subagent_type) || ''));
  if (input.hook_event_name === 'Stop' && files.size >= 3 && data && !architect && !input.hasDesign) {
    missing.push('Spawn data-engineering:data-architect for the design gate (core:delivery-loop step 2), or say why this change needs none.');
  }
  missing.push(...stateItem);
  if (shape.length) missing.push(shapeItem);
  if (!missing.length) return null;
  return `Code changed but these are missing:\n- ${missing.join('\n- ')}\nIf one cannot be done, say which and why. Then give your whole report again (what was built, how it was checked, what is open): only your last reply is read.`;
}

function main() {
  const input = JSON.parse(fs.readFileSync(0, 'utf8').replace(/^\uFEFF/, ''));
  if (process.env.AGENT_BRAIN_GATE === 'off') return;
  if (input.hook_event_name === 'SubagentStart') {
    if (/^(Explore|Plan|web-fetch|claude-code-guide|statusline-setup)$/.test(input.agent_type || '')) return;
    const { show, projectRoot } = require(NOTEBOOK);
    const agent = String(input.agent_type || '');
    const notes = show(projectRoot(input.cwd || process.cwd()), { maxBytes: 1536, prefer: [agent, agent.split(':').pop()] });
    const additionalContext = [startContext(findPstack()), notes].filter(Boolean).join('\n\n');
    console.log(JSON.stringify({ hookSpecificOutput: { hookEventName: 'SubagentStart', additionalContext } }));
    return;
  }
  const file = input.hook_event_name === 'SubagentStop' ? input.agent_transcript_path : input.transcript_path;
  const entries = fs.readFileSync(file, 'utf8').split('\n').flatMap((line) => {
    try { return [JSON.parse(line)]; } catch { return []; }
  });
  const cwd = input.cwd || process.cwd();
  const root = require(NOTEBOOK).projectRoot(cwd);
  input.hasStatus = ['STATE.md', 'STATUS.md', 'ledger'].some((f) => fs.existsSync(path.join(cwd, f)));
  // the session start leaves this marker in a folder with no source and no state file; a first commit does not end a new project
  input.newProject = input.hook_event_name === 'Stop' && !input.hasStatus && fs.existsSync(path.join(os.tmpdir(), `agent-brain-newproject-${input.session_id}`));
  const doneMd = path.join(root, 'done.md');
  input.hasDesign = ['design.md', path.join('docs', 'design.md')].some((f) => fs.existsSync(path.join(root, f)))
    || (fs.existsSync(doneMd) && /^## Design\b/m.test(fs.readFileSync(doneMd, 'utf8')));
  const reason = decide(input, entries, Boolean(findPstack()));
  if (reason) console.log(JSON.stringify({ decision: 'block', reason }));
}

// a broken gate must never wedge a session
if (require.main === module) {
  try { main(); } catch (error) { console.error(`agent-brain gate skipped: ${error.message}`); }
}

module.exports = { decide, startContext, findPstack, isPrompt, CODE };
