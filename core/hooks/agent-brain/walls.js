// PreToolUse hook: ask the user before a shell command that cannot be undone (push, deploy, erase).
// Output shape: Claude Code hooks docs, PreToolUse hookSpecificOutput.permissionDecision = allow|deny|ask.
const fs = require('node:fs');

// git, then any global options (--no-pager, --git-dir=x, -c k=v, -C path), then the subcommand
const GIT = String.raw`\bgit(?:\s+(?:-[Cc]\s+(?:"[^"]*"|'[^']*'|\S+)|--[\w-]+(?:=(?:"[^"]*"|'[^']*'|\S+))?))*\s+`;
const git = (rest, flags = 'i') => new RegExp(GIT + rest, flags);

// [pattern, reason]. Case-insensitive unless noted. Tight on purpose: a false ask costs one click, a miss costs data.
const WALLS = [
  [git(String.raw`push\b`), 'git push publishes commits (also asks for `git push --help`: not worth parsing)'],
  [git(String.raw`reset\b.*--hard\b`), 'git reset --hard discards uncommitted work'],
  [git(String.raw`clean\b.*(?:\s-[a-z]*f|--force)`), 'git clean -f deletes untracked files'],
  [git(String.raw`branch\b.*\s-[a-zA-Z]*D\b`, ''), 'git branch -D deletes an unmerged branch'], // case-sensitive: -d is the safe form
  [git(String.raw`checkout\s+(?:--\s|\.(?:\s|$))`), 'git checkout -- discards working-tree changes'],
  [git(String.raw`restore\b(?!.*--staged\b(?!.*--worktree))`), 'git restore discards working-tree changes'],
  [/\bgh\s+pr\s+merge\b/i, 'gh pr merge merges a pull request'],
  [/\bgh\s+release\s+create\b/i, 'gh release create publishes a release'],
  [/\bnpm\s+publish\b/i, 'npm publish releases a package'],
  [/\buv\s+publish\b/i, 'uv publish releases a package'],
  [/\btwine\s+upload\b/i, 'twine upload releases a package'],
  [/\bterraform\s+(?:apply|destroy)\b/i, 'terraform apply/destroy changes real infrastructure'],
  [/\bkubectl\s+(?:delete|apply)\b/i, 'kubectl delete/apply changes a cluster'],
  [/\bhelm\s+(?:install|upgrade|uninstall)\b/i, 'helm install/upgrade/uninstall changes a cluster'],
  [/\bdocker\s+system\s+prune\b/i, 'docker system prune deletes images, containers and networks'],
  [/\bdocker\s+volume\s+(?:rm|prune)\b/i, 'docker volume rm/prune deletes data'],
  [/\baws\s+s3\s+rm\b/i, 'aws s3 rm deletes objects'],
  [/\bgsutil\s+(?:-\S+\s+)*rm\b/i, 'gsutil rm deletes objects'],
];
// SQL walls apply only when a part of the command runs a DB CLI or engine: a file `truncate -s` or a commit message is not SQL
const SQL_WALLS = [
  [/\bdrop\s+(?:table|schema|database)\b/i, 'SQL DROP deletes data'],
  [/\btruncate\b/i, 'TRUNCATE empties a table'],
];
const DB_CLI = /^\s*(?:sudo\s+)?(?:docker\s+(?:compose\s+)?exec\s+(?:-\S+\s+)*\S+\s+)?(?:uv\s+run\s+)?(?:\S*[\\/])?(?:(?:psql|mysql|mariadb|duckdb|sqlite3|sqlcmd|snowsql|bq|clickhouse-client|spark-sql|trino|beeline)|dbt\s+run-operation|python[\d.]*(?:\.exe)?\s+(?:\S+\s+)*?-c)(?=\s|$)/i;
// per statement (split on ; only, so a multi-line DELETE ... WHERE is one statement)
const DELETE_ALL = /\bdelete\s+from\b(?![^;]*\bwhere\b)/i;

const parts = (command) => command.split(/&&|\|\||[;|\n]/);

// text that is data, not a command: commit messages, --grep values, the pattern argument of a search tool
const Q = String.raw`"[^"]*"|'[^']*'`;
const DATA_ARGS = [
  new RegExp(String.raw`(?<![\w-])-[a-zA-Z]*m\s*(?:${Q})`, 'g'),
  new RegExp(String.raw`--(?:message|grep)(?:=|\s+)(?:${Q}|[^\s;|&]+)`, 'g'),
];
const SEARCH_PATTERN = new RegExp(String.raw`(\b(?:grep|rg|Select-String)\b(?:\s+-\S+)*)\s+(?:${Q}|[^\s;|&]+)`, 'gi');
const stripData = (text) => DATA_ARGS.reduce((t, re) => t.replace(re, ' '), text).replace(SEARCH_PATTERN, '$1 ');

// the reason this command needs a human, or null
function wall(command) {
  const text = stripData(String(command || ''));
  const ps = parts(text);
  for (const part of ps) {
    for (const [re, reason] of WALLS) if (re.test(part)) return reason;
  }
  if (!ps.some((p) => DB_CLI.test(p))) return null;
  for (const part of ps) {
    for (const [re, reason] of SQL_WALLS) if (re.test(part)) return reason;
  }
  return DELETE_ALL.test(text.split(';').find((s) => DELETE_ALL.test(s)) || '') ? 'DELETE FROM without WHERE erases a table' : null;
}
function main() {
  const input = JSON.parse(fs.readFileSync(0, 'utf8').replace(/^\uFEFF/, ''));
  if (process.env.AGENT_BRAIN_GATE === 'off') return;
  if (!/^(Bash|PowerShell)$/.test(input.tool_name || '')) return;
  const reason = wall(input.tool_input && input.tool_input.command);
  if (reason) {
    console.log(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'ask', permissionDecisionReason: `agent-brain wall: ${reason}` } }));
  }
}

// a broken wall must never wedge a session
if (require.main === module) {
  try { main(); } catch (error) { console.error(`agent-brain walls skipped: ${error.message}`); }
}

module.exports = { wall };
