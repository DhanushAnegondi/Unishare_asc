// The project's own checks, run the same way whoever runs them: node check.js [dir]
// Finds the project that holds dir (nearest pyproject.toml or package.json), runs every check that project
// declares, prints one line per check and exits 1 when any fails. The model does not choose which checks run.
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const MARKERS = ['pyproject.toml', 'package.json'];

function projectRoot(start) {
  let dir = path.resolve(start);
  if (fs.existsSync(dir) && fs.statSync(dir).isFile()) dir = path.dirname(dir);
  for (;;) {
    if (MARKERS.some((m) => fs.existsSync(path.join(dir, m)))) return dir;
    const parent = path.dirname(dir);
    if (parent === dir) return null;
    dir = parent;
  }
}

// one check: a label and the argv to run, or a failure found without running anything
const run = (label, argv) => ({ label, argv });
const fail = (label, why) => ({ label, why });

function pythonChecks(root) {
  const pyproject = fs.readFileSync(path.join(root, 'pyproject.toml'), 'utf8');
  if (!fs.existsSync(path.join(root, 'uv.lock'))) return [fail('uv.lock', 'missing: run `uv lock` and commit uv.lock')];
  const checks = [
    run('uv sync --locked', ['uv', 'sync', '--locked']),
    run('ruff check', ['uv', 'run', 'ruff', 'check']),
    run('ruff format --check', ['uv', 'run', 'ruff', 'format', '--check']),
  ];
  if (/^\[tool\.mypy\]/m.test(pyproject)) checks.push(run('mypy', ['uv', 'run', 'mypy', '.']));
  else checks.push(fail('mypy', 'no [tool.mypy] in pyproject.toml: add it with strict = true'));
  if (/^\[tool\.pytest/m.test(pyproject) || fs.existsSync(path.join(root, 'tests'))) checks.push(run('pytest', ['uv', 'run', 'pytest', '-q']));
  else checks.push(fail('pytest', 'no tests/ folder and no [tool.pytest] config'));
  return checks;
}

function nodeChecks(root) {
  const scripts = JSON.parse(fs.readFileSync(path.join(root, 'package.json'), 'utf8')).scripts || {};
  const npm = process.platform === 'win32' ? 'npm.cmd' : 'npm';
  const checks = ['lint', 'typecheck', 'build'].filter((s) => scripts[s]).map((s) => run(`npm run ${s}`, [npm, 'run', s]));
  checks.push(scripts.test ? run('npm test', [npm, 'test']) : fail('npm test', 'no "test" script in package.json'));
  return checks;
}

function plan(root) {
  const checks = [];
  if (fs.existsSync(path.join(root, 'pyproject.toml'))) checks.push(...pythonChecks(root));
  if (fs.existsSync(path.join(root, 'package.json'))) checks.push(...nodeChecks(root));
  return checks;
}

function main(argv) {
  const root = projectRoot(argv[0] || process.cwd());
  if (!root) {
    console.log('check: no pyproject.toml or package.json at or above this folder; run the project\'s own test command');
    return 1;
  }
  console.log(`check: ${root}`);
  let failed = 0;
  for (const c of plan(root)) {
    if (c.why) { failed += 1; console.log(`FAIL ${c.label}: ${c.why}`); continue; }
    // Windows runs npm.cmd only through a shell (spawn refuses .cmd with EINVAL); the argv is fixed text, never input
    const r = spawnSync(c.argv[0], c.argv.slice(1), { cwd: root, encoding: 'utf8', shell: process.platform === 'win32' });
    if (r.status === 0) { console.log(`PASS ${c.label}`); continue; }
    failed += 1;
    const out = `${r.stdout || ''}${r.stderr || ''}`.trim().split('\n').slice(-25).join('\n');
    console.log(`FAIL ${c.label} (exit ${r.status ?? r.error?.code})\n${out}`);
  }
  console.log(failed ? `check: ${failed} failed` : 'check: all passed');
  return failed ? 1 : 0;
}

if (require.main === module) process.exitCode = main(process.argv.slice(2));

module.exports = { projectRoot, plan };
