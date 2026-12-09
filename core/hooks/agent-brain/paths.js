// Where Claude Code keeps its config: CLAUDE_CONFIG_DIR when set, else ~/.claude on every OS.
const os = require('node:os');
const path = require('node:path');

const claudeHome = (env = process.env) => (env.CLAUDE_CONFIG_DIR ? path.resolve(env.CLAUDE_CONFIG_DIR) : path.join(os.homedir(), '.claude'));

module.exports = { claudeHome };
