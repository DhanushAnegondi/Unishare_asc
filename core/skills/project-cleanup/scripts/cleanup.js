// Docker teardown and finished-project cleanup. Also the hook entry for both.
//   node cleanup.js docker-down [--project DIR] [--all]
//   node cleanup.js plan  [--project DIR]
//   node cleanup.js apply [--project DIR] [--volumes] [--check "CMD"]
const { spawnSync } = require('node:child_process');
const crypto = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { isPrompt } = require('../../../hooks/gate.js');
const { claudeHome } = require('../../../hooks/paths.js');

const run = (cmd, args, opts = {}) => {
  const r = spawnSync(cmd, args, { encoding: 'utf8', timeout: 180000, maxBuffer: 32e6, env: { ...process.env, WSL_UTF8: '1' }, ...opts });
  return { ok: r.status === 0, out: (r.stdout || '').trim(), err: (r.stderr || (r.error && r.error.message) || '').trim() };
};
const lines = (text) => text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);

// Docker Desktop reports bind mounts as /run/desktop/mnt/host/d/... on Windows and /host_mnt/Users/... on a Mac.
// Only Windows paths are compared without case: on Linux, Shop and shop are different projects.
const norm = (p) => {
  const windows = process.platform === 'win32';
  const text = windows ? String(p).replace(/^\/(run\/desktop\/mnt\/host|host_mnt)\/([a-z])\//i, '$2:/')
    : String(p).replace(/^\/host_mnt(?=\/)/, '');
  const full = path.resolve(text).replace(/\\/g, '/').replace(/\/$/, '');
  return windows ? full.toLowerCase() : full;
};
const inside = (child, parent) => `${norm(child)}/`.startsWith(`${norm(parent)}/`);
const workDir = (c) => c.Config.Labels && c.Config.Labels['com.docker.compose.project.working_dir'];
const composeName = (c) => c.Config.Labels && c.Config.Labels['com.docker.compose.project'];
const belongs = (c, project) => (workDir(c) ? inside(workDir(c), project)
  : (c.Mounts || []).some((m) => m.Type === 'bind' && inside(m.Source, project)));
const autoRemove = (c) => Boolean(c.HostConfig && c.HostConfig.AutoRemove);
const cname = (c) => c.Name.replace(/^\//, '');

function containers(exec, all) {
  const ps = exec('docker', all ? ['ps', '-aq'] : ['ps', '-q']);
  if (!ps.ok) return null; // engine not reachable
  const ids = lines(ps.out);
  if (!ids.length) return [];
  const inspect = exec('docker', ['inspect', ...ids]);
  return inspect.ok ? JSON.parse(inspect.out) : null;
}

function quitDocker(exec, platform) {
  if (platform !== 'win32' && platform !== 'darwin') return []; // a Linux server has no desktop app to close
  if (!exec('docker', ['desktop', 'stop']).ok) return ['could not stop Docker Desktop; close it by hand'];
  const notes = ['stopped Docker Desktop'];
  if (platform === 'win32') {
    const list = exec('wsl', ['--list', '--running', '--quiet']);
    if (!list.ok) return notes.concat('could not list WSL distros, so WSL was left running');
    const distros = lines(list.out.replace(/\0/g, ''));
    const others = distros.filter((d) => !/^docker-/i.test(d));
    if (!others.length) {
      exec('wsl', ['--shutdown']);
      notes.push('shut down WSL');
    } else {
      for (const d of distros.filter((x) => /^docker-/i.test(x))) exec('wsl', ['--terminate', d]);
      notes.push(`left WSL running for your other distros: ${others.join(', ')}`);
    }
  }
  return notes;
}

// Stops this project's containers (they and their volumes are kept). Docker is closed only when nothing else runs.
function dockerDown(project, { all = false, names = [], quit = true, keepAutoRemove = false, exec = run, platform = process.platform } = {}) {
  const running = containers(exec, false);
  if (!running) return { acted: false, notes: ['Docker engine is not reachable; nothing to stop'] };
  const byFolder = !refuseReason(project);
  const claimed = running.filter((c) => all || (byFolder && belongs(c, project)) || names.includes(cname(c)));
  const disposable = keepAutoRemove ? claimed.filter(autoRemove) : [];
  const mine = claimed.filter((c) => !disposable.includes(c));
  const others = running.filter((c) => !mine.includes(c));
  const notes = disposable.length
    ? [`left running: ${disposable.map(cname).join(', ')} (started with --rm, so stopping deletes it; docker stop it yourself)`] : [];
  if (mine.length) {
    if (!exec('docker', ['stop', ...mine.map((c) => c.Id)]).ok) return { acted: true, notes: ['docker stop failed; containers may still be running'] };
    notes.push(`stopped containers: ${mine.map(cname).join(', ')}`);
  }
  if (others.length) {
    notes.push(`left Docker running; other containers are up: ${others.map(cname).join(', ')}`);
    return { acted: mine.length > 0, notes };
  }
  if (!quit) return { acted: mine.length > 0, notes };
  return { acted: true, notes: notes.concat(quitDocker(exec, platform)) };
}

const DEPS = new Set(['node_modules', '.venv', 'venv', '__pycache__', '.pytest_cache', '.ruff_cache', '.mypy_cache',
  '.next', '.turbo', '.parcel-cache', 'dist', 'build', 'target', 'coverage', 'graphify-out']);
// ignored files under these never block removing a worktree; build/, dist/ and target/ can hold hand-placed data
const REGENERABLE = new Set(['node_modules', '.venv', 'venv', '__pycache__', '.pytest_cache', '.ruff_cache', '.mypy_cache', '.next', '.turbo', '.parcel-cache']);
const SAFE_WITHOUT_GIT = new Set(['node_modules', '.venv', '__pycache__', '.pytest_cache', '.ruff_cache', '.mypy_cache']);
const MARKERS = ['.git', 'package.json', 'pyproject.toml', 'Dockerfile', 'docker-compose.yml', 'docker-compose.yaml', 'compose.yml', 'compose.yaml'];

function refuseReason(project) {
  const dir = norm(project);
  if (!fs.existsSync(project) || !fs.statSync(project).isDirectory()) return 'not a folder';
  if (path.dirname(path.resolve(project)) === path.resolve(project) || inside(os.homedir(), project)) return 'a drive root or your home folder';
  if (!MARKERS.some((m) => fs.existsSync(path.join(project, m)))) return `no project marker (${MARKERS.join(', ')}); point at one project, not a folder of projects`;
  return null;
}

function walk(root, visit) {
  for (const entry of fs.readdirSync(root, { withFileTypes: true })) {
    if (entry.isSymbolicLink() || entry.name === '.git') continue;
    const full = path.join(root, entry.name);
    if (!entry.isDirectory()) { visit(full, entry.name, false); continue; }
    if (fs.existsSync(path.join(full, '.git'))) continue; // a nested repo or worktree is handled on its own
    if (!visit(full, entry.name, true)) walk(full, visit);
  }
}

const holdsRepo = (dir) => fs.readdirSync(dir, { withFileTypes: true })
  .some((e) => e.name === '.git' || (e.isDirectory() && !e.isSymbolicLink() && holdsRepo(path.join(dir, e.name))));

// 1: git worktree remove follows Windows junctions and deletes what they point at
function linksOutside(root, dir = root) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const full = path.join(dir, e.name);
    if (e.isSymbolicLink()) {
      let target;
      try { target = fs.realpathSync(full); } catch { target = path.resolve(dir, fs.readlinkSync(full)); }
      return inside(target, fs.realpathSync(root)) ? [] : [path.relative(root, full).replace(/\\/g, '/')];
    }
    return e.isDirectory() ? linksOutside(root, full) : [];
  });
}

// dependency and build folders; inside a git repo only ones git ignores and tracks nothing in
function dependencyDirs(project, exec = run) {
  const isGit = exec('git', ['-C', project, 'rev-parse', '--git-dir']).ok;
  const found = [];
  walk(project, (full, name, isDir) => {
    if (!isDir || !DEPS.has(name)) return false;
    if (/^\.?venv$/.test(name) && !fs.existsSync(path.join(full, 'pyvenv.cfg'))) return false;
    const rel = path.relative(project, full).replace(/\\/g, '/');
    // ls-files is a second guard: current git already refuses to call a folder with tracked files ignored
    const ok = isGit
      ? exec('git', ['-C', project, 'check-ignore', '-q', rel]).ok && !exec('git', ['-C', project, 'ls-files', '--', rel]).out
      : SAFE_WITHOUT_GIT.has(name);
    const nested = ok && !REGENERABLE.has(name) && holdsRepo(full);
    if (ok && !nested) found.push(full);
    return ok;
  });
  return found;
}

function parseWorktrees(text) {
  return text.split(/\r?\n\r?\n/).filter(Boolean).map((block) => {
    const get = (key) => (block.match(new RegExp(`^${key} (.*)$`, 'm')) || [])[1];
    return { path: get('worktree'), head: get('HEAD'), branch: get('branch'), locked: /^locked/m.test(block) };
  });
}

// worktrees may go only when the default branch is on GitHub, current, clean and passing the given check
function worktreePlan(project, { check, exec = run, runCheck, fetch = true, platform = process.platform } = {}) {
  const git = (dir, ...args) => exec('git', ['-C', dir, ...args]);
  const status = (dir, ...extra) => git(dir, 'status', '--porcelain', '--untracked-files=normal', ...extra);
  const dirty = (dir) => { const s = status(dir); return !s.ok || Boolean(s.out); };
  const list = git(project, 'worktree', 'list', '--porcelain');
  if (!list.ok) return { blockers: [], remove: [], keep: [] };
  const [main, ...linked] = parseWorktrees(list.out);
  if (!linked.length) return { blockers: [], remove: [], keep: [] };
  const blockers = [];
  if (!/github\.com[:/]/i.test(git(main.path, 'config', '--get', 'remote.origin.url').out)) blockers.push('origin is not a GitHub repository');
  else if (fetch && !git(main.path, 'fetch', 'origin').ok) blockers.push('git fetch origin failed, so GitHub cannot be compared');
  const upstream = git(main.path, 'symbolic-ref', '--short', 'refs/remotes/origin/HEAD').out || 'origin/main';
  const branch = upstream.replace(/^origin\//, '');
  const local = git(main.path, 'rev-parse', branch).out;
  if (!local || local !== git(main.path, 'rev-parse', upstream).out) blockers.push(`${branch} is not the same as ${upstream}; push or pull first`);
  if (main.branch !== `refs/heads/${branch}`) blockers.push(`the main folder is not on ${branch}`);
  if (dirty(main.path)) blockers.push('the main folder has uncommitted or untracked files');
  if (!check) blockers.push('no --check command given to prove the code on main works');
  else if (!blockers.length && runCheck && !runCheck(check, main.path)) blockers.push(`check failed on ${branch}: ${check}`);

  const remove = [];
  const keep = [];
  for (const tree of linked) {
    const reasons = [];
    if (tree.locked) reasons.push('locked');
    if (dirty(tree.path)) reasons.push('uncommitted or untracked files, or status could not be read');
    if (!git(main.path, 'merge-base', '--is-ancestor', tree.head, upstream).ok) reasons.push(`has commits that are not in ${upstream}`);
    const ignored = status(tree.path, '--ignored');
    if (!ignored.ok) reasons.push('ignored files could not be listed');
    const precious = lines(ignored.out).filter((l) => l.startsWith('!! '))
      .map((l) => l.slice(3).replace(/"/g, '')).filter((p) => !p.split('/').some((part) => REGENERABLE.has(part)));
    if (precious.length) reasons.push(`ignored files that would be lost: ${precious.slice(0, 5).join(', ')}`);
    // elsewhere git removes a link itself, and a .venv always links to the system Python
    let outside = [];
    try { if (platform === 'win32') outside = linksOutside(tree.path); } catch { outside = ['(could not be scanned)']; }
    if (outside.length) reasons.push(`links to files outside it, which removal would delete: ${outside.slice(0, 3).join(', ')}`);
    if (reasons.length) keep.push({ path: tree.path, reasons });
    else remove.push(tree.path);
  }
  return { blockers, remove, keep };
}

// containers, networks, volumes and images of the compose projects that live in this folder
function dockerPlan(project, exec = run) {
  const all = containers(exec, true);
  if (!all) return { reachable: false };
  const mine = all.filter((c) => belongs(c, project));
  const names = new Set(mine.map(composeName).filter(Boolean));
  const images = new Set(mine.map((c) => c.Config.Image));
  const guessedNames = new Set(); // read from compose files only; another folder may own the same name
  const guessedImages = new Set();
  walk(project, (full, name, isDir) => {
    if (isDir) return DEPS.has(name);
    if (!/^(docker-)?compose[\w.-]*\.ya?ml$/i.test(name)) return false;
    const config = exec('docker', ['compose', '-f', full, 'config', '--format', 'json']);
    if (!config.ok) return false;
    const parsed = JSON.parse(config.out);
    guessedNames.add(parsed.name);
    for (const [service, spec] of Object.entries(parsed.services || {})) guessedImages.add(spec.image || `${parsed.name}-${service}`);
    return false;
  });
  const warnings = [];
  for (const name of new Set([...names, ...guessedNames])) { // two folders can share a compose name; never touch the other one
    if (all.some((c) => composeName(c) === name && workDir(c) && !inside(workDir(c), project))) {
      names.delete(name);
      guessedNames.delete(name);
      warnings.push(`compose name "${name}" is also used by another folder; its volumes and networks are left`);
    }
  }
  const byLabel = (kind, of) => [...of].flatMap((n) => lines(exec('docker', [kind, 'ls', '-q', '--filter', `label=com.docker.compose.project=${n}`]).out));
  const unprovenNames = [...guessedNames].filter((n) => !names.has(n));
  const removable = (i) => !usedElsewhere.has(i) && exec('docker', ['image', 'inspect', i]).ok;
  const usedElsewhere = new Set(all.filter((c) => !mine.includes(c)).map((c) => c.Config.Image));
  return {
    reachable: true,
    containers: mine.map((c) => c.Id),
    containerNames: mine.map(cname),
    networks: byLabel('network', names),
    volumes: byLabel('volume', names),
    images: [...images].filter(removable),
    unproven: {
      networks: byLabel('network', unprovenNames),
      volumes: byLabel('volume', unprovenNames),
      images: [...guessedImages].filter((i) => !images.has(i)).filter(removable),
    },
    warnings,
  };
}

const INSTALLS = [
  [/\bnpm\s+(?:i|install|add)\b(?=.*(?:\s-g\b|\s--global\b))/, 'npm uninstall -g'],
  [/\b(?:pnpm|bun)\s+(?:add|install|i)\b(?=.*(?:\s-g\b|\s--global\b))/, 'pnpm remove -g'],
  [/\byarn\s+global\s+add\b/, 'yarn global remove'],
  [/\buv\s+tool\s+install\b/, 'uv tool uninstall'],
  [/\bpipx\s+install\b/, 'pipx uninstall'],
  [/\bpip3?\s+install\b/, 'pip uninstall (already gone if it went into a project venv)'],
  [/\bwinget\s+install\b/, 'winget uninstall'],
  [/\bchoco\s+install\b/, 'choco uninstall'],
  [/\bscoop\s+install\b/, 'scoop uninstall'],
  [/\bbrew\s+install\b/, 'brew uninstall'],
  [/\bapt(?:-get)?\s+install\b/, 'sudo apt-get remove'],
  [/\bcargo\s+install\b/, 'cargo uninstall'],
];
const installsIn = (command) => command.split(/&&|\|\||[;|\n]/).map((s) => s.trim())
  .flatMap((part) => { const hit = INSTALLS.find(([re]) => re.test(part)); return hit ? [{ command: part, undo: hit[1] }] : []; });

// kept outside the project so it never dirties the repository
const installLog = (project) => path.join(claudeHome(), 'agent-brain', 'installs',
  `${path.basename(path.resolve(project))}-${crypto.createHash('sha1').update(norm(project)).digest('hex').slice(0, 8)}.log`);

function sizeOf(dir) {
  let total = 0;
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, e.name);
    if (e.isDirectory() && !e.isSymbolicLink()) total += sizeOf(full);
    else if (e.isFile()) total += fs.statSync(full).size;
  }
  return total;
}

function cleanup(project, { apply = false, volumes = false, unproven = false, check } = {}) {
  const refused = refuseReason(project);
  if (refused) { console.log(`refused: ${project} is ${refused}`); return 1; }
  console.log(`${apply ? 'APPLYING' : 'PLAN (nothing is changed)'} for ${path.resolve(project)}\n`);
  let failed = 0;
  const act = (label, ok) => { console.log(`  ${ok ? 'removed' : 'FAILED '} ${label}`); if (!ok) failed += 1; };

  // worktrees first: the check needs the dependencies that are deleted afterwards
  const trees = worktreePlan(project, {
    check, runCheck: apply ? (cmd, cwd) => spawnSync(cmd, { cwd, shell: true, stdio: 'inherit' }).status === 0 : undefined,
  });
  console.log('Git worktrees');
  for (const t of trees.keep) console.log(`  keep   ${t.path}: ${t.reasons.join('; ')}`);
  if (trees.blockers.length) {
    for (const b of trees.blockers) console.log(`  blocked: ${b}`);
    for (const t of trees.remove) console.log(`  keep   ${t}`);
  } else {
    for (const t of trees.remove) {
      if (apply) act(t, run('git', ['-C', project, 'worktree', 'remove', t]).ok);
      else console.log(`  remove ${t}${check ? ` (after "${check}" passes on main)` : ''}`);
    }
  }

  console.log('\nDocker');
  const docker = dockerPlan(project);
  if (!docker.reachable) console.log('  engine not reachable: start Docker Desktop to include containers, images and volumes');
  else {
    for (const w of docker.warnings) console.log(`  note: ${w}`);
    const extra = (kind) => (unproven ? docker.unproven[kind] : []);
    if (!unproven) {
      for (const [kind, items] of Object.entries(docker.unproven)) {
        for (const item of items) console.log(`  keep   ${kind.slice(0, -1)} ${item} (named by a compose file, no container proves it is yours; --include-unproven after checking)`);
      }
    }
    const steps = [['container', docker.containers, ['rm', '-f']], ['network', [...docker.networks, ...extra('networks')], ['network', 'rm']],
      ['volume', [...docker.volumes, ...extra('volumes')], ['volume', 'rm']], ['image', [...docker.images, ...extra('images')], ['rmi']]];
    for (const [kind, items, args] of steps) {
      for (const item of items) {
        if (kind === 'volume' && !volumes) console.log(`  keep   volume ${item} (holds data; add --volumes to delete)`);
        else if (apply) act(`${kind} ${item}`, run('docker', [...args, item]).ok);
        else console.log(`  remove ${kind} ${item}`);
      }
    }
  }

  console.log('\nDependency and build folders');
  for (const dir of dependencyDirs(project)) {
    const mb = `${(sizeOf(dir) / 1e6).toFixed(1)} MB`;
    if (!apply) { console.log(`  remove ${path.relative(project, dir)} (${mb})`); continue; }
    try { fs.rmSync(dir, { recursive: true, force: true }); act(`${path.relative(project, dir)} (${mb})`, true); }
    catch { act(path.relative(project, dir), false); }
  }

  console.log('\nGlobal installs recorded for this project (never removed automatically; other projects may use them)');
  const log = installLog(project);
  const recorded = fs.existsSync(log) ? [...new Set(lines(fs.readFileSync(log, 'utf8')))] : [];
  for (const line of recorded) console.log(`  ${line}`);
  if (!recorded.length) console.log('  none recorded');
  if (apply && docker.reachable) console.log(`\n${dockerDown(project).notes.join('\n')}`);
  return failed ? 1 : 0;
}

// does a shell command actually run docker (not merely mention it, as in a commit message)?
const runsDocker = (command) => command.split(/&&|\|\||[;|&\n]/)
  .some((part) => /^\s*(?:\w+=\S+\s+)*(?:sudo\s+)?docker(?:-compose)?\b.*?\s(?:up|run|start|build|exec)(?![\w-])/.test(part));

// shell commands since the user's last prompt
function turnCommands(file) {
  let commands = [];
  for (const line of lines(fs.readFileSync(file, 'utf8'))) {
    let entry;
    try { entry = JSON.parse(line); } catch { continue; }
    if (isPrompt(entry)) commands = [];
    const content = entry.message && entry.message.content;
    for (const b of Array.isArray(content) ? content : []) {
      if (b.type === 'tool_use' && b.input && b.input.command) commands.push(b.input.command);
    }
  }
  return commands;
}

function hook(input, { exec = run, platform = process.platform, keep = process.env.AGENT_BRAIN_DOCKER === 'keep' } = {}) {
  const cwd = input.cwd || process.cwd();
  if (input.hook_event_name === 'PostToolUse') {
    const found = installsIn((input.tool_input && input.tool_input.command) || '');
    if (!found.length) return;
    const log = installLog(cwd);
    fs.mkdirSync(path.dirname(log), { recursive: true });
    fs.appendFileSync(log, found.map((f) => `${f.command}  ->  undo: ${f.undo}\n`).join(''));
    return;
  }
  // Stop: leave Docker alone while background work may still be using it
  if (input.hook_event_name !== 'Stop' || keep || (input.background_tasks || []).length) return;
  let commands = [];
  try { commands = turnCommands(input.transcript_path); }
  catch { /* no transcript: only the project's own containers are considered */ }
  const usedDocker = commands.some(runsDocker);
  const names = commands.flatMap((c) => [...c.matchAll(/\bdocker\s+run\b[^\n;|&]*?--name[= ]([\w.-]+)/g)].map((m) => m[1]));
  const running = containers(exec, false);
  if (!running || (!usedDocker && (refuseReason(cwd) || !running.some((c) => belongs(c, cwd))))) return;
  const result = dockerDown(cwd, { names, keepAutoRemove: true, exec, platform });
  if (result.acted) console.log(JSON.stringify({ systemMessage: `agent-brain: ${result.notes.join('; ')}` }));
}

// returns the parsed flags, or null when anything is unknown or a value is missing
function parseArgs(rest) {
  const flags = {};
  const booleans = { '--all': 'all', '--volumes': 'volumes', '--include-unproven': 'unproven' };
  const values = { '--project': 'project', '--check': 'check' };
  for (let i = 0; i < rest.length; i += 1) {
    if (booleans[rest[i]]) flags[booleans[rest[i]]] = true;
    else if (values[rest[i]] && rest[i + 1] && !rest[i + 1].startsWith('--')) { flags[values[rest[i]]] = rest[i + 1]; i += 1; }
    else return null;
  }
  return flags;
}

function main(argv) {
  const [command, ...rest] = argv;
  if (command === 'hook') {
    // a broken hook must never wedge a session
    try { hook(JSON.parse(fs.readFileSync(0, 'utf8').replace(/^﻿/, ''))); }
    catch (error) { console.error(`agent-brain cleanup hook skipped: ${error.message}`); }
    return 0;
  }
  const flags = parseArgs(rest);
  if (flags) {
    const project = flags.project || process.cwd();
    if (command === 'docker-down') { console.log(dockerDown(project, { all: flags.all }).notes.join('\n') || 'nothing to do'); return 0; }
    if (command === 'plan' || command === 'apply') {
      return cleanup(project, { apply: command === 'apply', volumes: flags.volumes, unproven: flags.unproven, check: flags.check });
    }
  }
  console.log('usage: cleanup.js docker-down|plan|apply [--project DIR] [--all] [--volumes] [--include-unproven] [--check "CMD"]');
  return 2;
}

if (require.main === module) process.exitCode = main(process.argv.slice(2));

module.exports = { hook, parseArgs, runsDocker, linksOutside, dockerDown, dependencyDirs, worktreePlan, dockerPlan, installsIn, refuseReason, installLog };
