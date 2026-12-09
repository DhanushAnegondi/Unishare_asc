#!/usr/bin/env node
// Machine profile for stack selection. Node 20+, CommonJS, standard library only.
// Prints JSON (default) or one summary line (--brief). Never throws on a missing tool: it reports null.
// Usage: node machine-profile.js [--brief] [--timeout <ms per probe>]
'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');

const IS_WIN = process.platform === 'win32';
const DEFAULT_TIMEOUT_MS = 3000;
const SLOW_TIMEOUT_MS = 8000; // JVM tools start slowly; still bounded
const GB = 1024 ** 3;
// System tools by full path, so a trimmed PATH cannot hide them (taskkill, cmd).
const WIN_SYS32 = path.join(process.env.SystemRoot || 'C:\\Windows', 'System32');
const winTool = (exe) => path.join(WIN_SYS32, exe);

/** @typedef {{ name: string, cmd: string, args: string[], slow?: boolean, re?: RegExp }} Probe */

/** @type {Probe[]} */
const PROBES = [
  { name: 'node', cmd: 'node', args: ['--version'] },
  { name: 'python', cmd: 'python', args: ['--version'] },
  { name: 'python3', cmd: 'python3', args: ['--version'] },
  { name: 'py', cmd: 'py', args: ['--version'] },
  { name: 'uv', cmd: 'uv', args: ['--version'] },
  { name: 'pip', cmd: 'pip', args: ['--version'] },
  { name: 'docker', cmd: 'docker', args: ['--version'] },
  { name: 'podman', cmd: 'podman', args: ['--version'] },
  { name: 'java', cmd: 'java', args: ['-version'], slow: true, re: /version "([^"]+)"/ },
  { name: 'go', cmd: 'go', args: ['version'] },
  { name: 'rustc', cmd: 'rustc', args: ['--version'] },
  { name: 'cargo', cmd: 'cargo', args: ['--version'] },
  { name: 'bun', cmd: 'bun', args: ['--version'] },
  { name: 'deno', cmd: 'deno', args: ['--version'] },
  { name: 'pnpm', cmd: 'pnpm', args: ['--version'] },
  { name: 'npm', cmd: 'npm', args: ['--version'] },
  { name: 'git', cmd: 'git', args: ['--version'] },
  { name: 'terraform', cmd: 'terraform', args: ['version'] },
  { name: 'tofu', cmd: 'tofu', args: ['--version'] },
  { name: 'kubectl', cmd: 'kubectl', args: ['version', '--client'] },
  { name: 'psql', cmd: 'psql', args: ['--version'] },
  { name: 'duckdb', cmd: 'duckdb', args: ['--version'] },
  { name: 'spark-submit', cmd: 'spark-submit', args: ['--version'], slow: true },
];

const VERSION_RE = /\d+\.\d+(?:\.\d+)?(?:-[0-9A-Za-z.]+)?/;
// JVM tools print JAVA_TOOL_OPTIONS / _JAVA_OPTIONS first; those lines hold IPs and ports, not versions.
const NOISE_RE = /^(?:NOTE: )?Picked up [A-Z_]+:.*$/gm;

/** @param {string} text @param {RegExp} [re] a pattern whose group 1 is the version @returns {string|null} */
function parseVersion(text, re) {
  const clean = String(text || '').replace(NOISE_RE, '');
  if (re) {
    const hit = clean.match(re);
    if (hit && hit[1]) return hit[1];
  }
  const m = clean.match(VERSION_RE);
  return m ? m[0] : null;
}

/** @param {string} file @returns {string} */
function readText(file) {
  try { return fs.readFileSync(file, 'utf8'); } catch { return ''; }
}

/**
 * Run a program with an argument list (never a shell string). Resolves on exit or on timeout,
 * whichever comes first; on timeout it kills the process tree and does not wait for it.
 * @param {string} cmd @param {string[]} args @param {number} timeoutMs
 * @returns {Promise<{ ok: boolean, code: number|null, out: string, timedOut: boolean, error?: string }>}
 */
function run(cmd, args, timeoutMs) {
  return new Promise((resolve) => {
    let out = '';
    let done = false;
    let child;
    const finish = (result) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      if (child) {
        if (child.stdout) child.stdout.destroy();
        if (child.stderr) child.stderr.destroy();
        child.unref();
      }
      resolve(result);
    };
    const env = { ...process.env, CHECKPOINT_DISABLE: '1', NO_COLOR: '1' }; // terraform: no update check
    try {
      child = spawn(cmd, args, { env, windowsHide: true, shell: false, detached: !IS_WIN, stdio: ['ignore', 'pipe', 'pipe'] });
    } catch (e) {
      resolve({ ok: false, code: null, out: '', timedOut: false, error: String(e.message || e) });
      return;
    }
    const timer = setTimeout(() => {
      killTree(child);
      finish({ ok: false, code: null, out, timedOut: true });
    }, timeoutMs);
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', (d) => { out += d; });
    child.stderr.on('data', (d) => { out += d; });
    child.on('error', (e) => finish({ ok: false, code: null, out, timedOut: false, error: e.code || e.message }));
    child.on('exit', (code) => finish({ ok: code === 0, code, out, timedOut: false }));
  });
}

/** Kill a probe and anything it started (spark-submit and java wrappers fork a JVM). */
function killTree(child) {
  if (!child || !child.pid) return;
  try {
    if (IS_WIN) spawn(winTool('taskkill.exe'), ['/pid', String(child.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' }).unref();
    else process.kill(-child.pid, 'SIGKILL'); // detached: the child leads its own process group
  } catch { try { child.kill('SIGKILL'); } catch { /* already gone */ } }
}

/**
 * Find a command on PATH by scanning it in-process, so a slow machine cannot time the lookup out.
 * Windows tries each PATHEXT extension in order, as the shell does.
 * @param {string} cmd @returns {Promise<string|null>}
 */
async function findOnPath(cmd) {
  const exts = IS_WIN ? String(process.env.PATHEXT || '.COM;.EXE;.BAT;.CMD').split(';').filter(Boolean) : [''];
  for (const dir of String(process.env.PATH || '').split(path.delimiter).filter(Boolean)) {
    for (const ext of exts) {
      const full = path.join(dir.replace(/^"|"$/g, ''), cmd + ext);
      try {
        if (!IS_WIN) fs.accessSync(full, fs.constants.X_OK);
        if (fs.statSync(full).isFile()) return full;
      } catch { /* not here */ }
    }
  }
  return null;
}

/**
 * Probe one tool. Missing -> version null. Present but no readable version -> version "unknown" with a reason.
 * @param {Probe} probe @param {number} timeoutMs
 * @returns {Promise<{ version: string|null, path: string|null, note?: string }>}
 */
async function probeTool(probe, timeoutMs) {
  const found = await findOnPath(probe.cmd);
  if (!found) return { version: null, path: null };
  // Windows Store "python" aliases exist on PATH but only open the Store.
  if (IS_WIN && /[\\/]WindowsApps[\\/]/i.test(found) && /^python3?$/.test(probe.cmd)) {
    const r = await run(found, probe.args, timeoutMs);
    const v = parseVersion(r.out);
    if (!v) return { version: null, path: found, note: 'Microsoft Store alias, no interpreter installed' };
    return { version: v, path: found };
  }
  // .cmd/.bat shims (npm, pnpm) cannot be spawned without a shell on Windows; cmd.exe gets an argument list.
  const viaCmd = IS_WIN && /\.(cmd|bat)$/i.test(found);
  const r = viaCmd
    ? await run(process.env.ComSpec || winTool('cmd.exe'), ['/d', '/c', found, ...probe.args], timeoutMs)
    : await run(found, probe.args, timeoutMs);
  const version = parseVersion(r.out, probe.re);
  if (version) return r.timedOut ? { version, path: found, note: `printed a version, then timed out after ${timeoutMs} ms` } : { version, path: found };
  const note = r.timedOut ? `timed out after ${timeoutMs} ms` : (r.error || `exit ${r.code}, no version in output`);
  return { version: 'unknown', path: found, note };
}

/** @returns {{ wsl: boolean, wslVersion: number|null, container: string|null, virtualMachine: boolean|null }} */
function detectEnvironment() {
  const release = os.release();
  const wsl = process.platform === 'linux' && (/microsoft/i.test(release) || Boolean(process.env.WSL_DISTRO_NAME));
  const wslVersion = wsl ? (/microsoft-standard|WSL2/i.test(release) ? 2 : 1) : null;
  let container = null;
  if (process.platform === 'linux') {
    const cgroup = readText('/proc/1/cgroup');
    if (fs.existsSync('/.dockerenv')) container = 'docker';
    else if (fs.existsSync('/run/.containerenv')) container = 'podman';
    else if (process.env.KUBERNETES_SERVICE_HOST) container = 'kubernetes';
    else if (/docker|kubepods|containerd|lxc|libpod/.test(cgroup)) container = 'cgroup';
    else if (process.env.container) container = String(process.env.container);
  }
  // Linux only: the CPU "hypervisor" flag is set inside a VM (WSL2, cloud instances, microVMs).
  const virtualMachine = process.platform === 'linux' ? /^flags\s*:.*\bhypervisor\b/m.test(readText('/proc/cpuinfo')) : null;
  return { wsl, wslVersion, container, virtualMachine };
}

/** cgroup v2 then v1 memory limit; null when unlimited or not Linux. @returns {number|null} */
function cgroupMemoryLimit() {
  if (process.platform !== 'linux') return null;
  for (const f of ['/sys/fs/cgroup/memory.max', '/sys/fs/cgroup/memory/memory.limit_in_bytes']) {
    const raw = readText(f).trim();
    if (!raw || raw === 'max') continue;
    const n = Number(raw);
    if (Number.isFinite(n) && n > 0 && n < os.totalmem()) return n;
  }
  return null;
}

/** @param {string} dir @returns {{ path: string, freeGB: number|null, totalGB: number|null }} */
function diskFor(dir) {
  try {
    const s = fs.statfsSync(dir);
    return { path: dir, freeGB: round((s.bavail * s.bsize) / GB), totalGB: round((s.blocks * s.bsize) / GB) };
  } catch {
    return { path: dir, freeGB: null, totalGB: null };
  }
}

/** @returns {Promise<string>} */
async function osVersion(timeoutMs) {
  if (process.platform === 'linux') {
    const m = readText('/etc/os-release').match(/^PRETTY_NAME="?([^"\n]+)"?/m);
    if (m) return m[1];
  }
  if (process.platform === 'darwin') {
    const r = await run('sw_vers', ['-productVersion'], timeoutMs);
    if (r.ok) return `macOS ${r.out.trim()}`;
  }
  return typeof os.version === 'function' ? os.version() : os.release();
}

/** @returns {Promise<{ nvidiaSmi: boolean, nvidia: string[]|null, appleSilicon: boolean, rosetta: boolean }>} */
async function gpuHint(timeoutMs) {
  const appleSilicon = process.platform === 'darwin' && (os.cpus()[0] || {}).model?.startsWith('Apple') === true;
  let rosetta = false;
  if (process.platform === 'darwin' && process.arch === 'x64') {
    const r = await run('sysctl', ['-n', 'sysctl.proc_translated'], timeoutMs);
    rosetta = r.ok && r.out.trim() === '1';
  }
  const smi = await findOnPath('nvidia-smi');
  let nvidia = null;
  if (smi) {
    const r = await run(smi, ['--query-gpu=name,memory.total', '--format=csv,noheader'], timeoutMs);
    nvidia = r.ok ? r.out.split(/\r?\n/).map((s) => s.trim()).filter(Boolean) : [];
  }
  return { nvidiaSmi: Boolean(smi), nvidia, appleSilicon: appleSilicon || rosetta, rosetta };
}

function round(n) { return Math.round(n * 10) / 10; }

/** @param {{ timeoutMs?: number }} [opts] */
async function profile(opts = {}) {
  const t = opts.timeoutMs || DEFAULT_TIMEOUT_MS;
  const cpus = os.cpus();
  const [version, gpu, results] = await Promise.all([
    osVersion(t),
    gpuHint(t),
    Promise.all(PROBES.map((p) => probeTool(p, p.slow ? Math.max(t, SLOW_TIMEOUT_MS) : t))),
  ]);
  const tools = {};
  const toolDetails = {};
  PROBES.forEach((p, i) => {
    tools[p.name] = results[i].version;
    if (results[i].path) toolDetails[p.name] = results[i];
  });
  const limit = cgroupMemoryLimit();
  return {
    generatedAt: new Date().toISOString(),
    os: { platform: process.platform, type: os.type(), release: os.release(), version },
    arch: process.arch,
    cpu: { model: (cpus[0] && cpus[0].model.trim()) || null, count: os.availableParallelism ? os.availableParallelism() : cpus.length },
    memory: { totalGB: round(os.totalmem() / GB), freeGB: round(os.freemem() / GB), cgroupLimitGB: limit ? round(limit / GB) : null },
    disk: diskFor(process.cwd()),
    environment: detectEnvironment(),
    gpu,
    tools,
    toolDetails,
  };
}

/** One line, no newline inside. */
function brief(p) {
  const e = p.environment;
  const env = [e.wsl ? `WSL${e.wslVersion}` : null, e.container ? `container:${e.container}` : null, e.virtualMachine ? 'vm' : null].filter(Boolean);
  const gpu = p.gpu.nvidia && p.gpu.nvidia.length ? `gpu:${p.gpu.nvidia[0]}` : p.gpu.appleSilicon ? 'gpu:apple-silicon' : 'gpu:none';
  const have = Object.entries(p.tools).filter(([, v]) => v).map(([k, v]) => `${k} ${v}`);
  const missing = Object.entries(p.tools).filter(([, v]) => !v).map(([k]) => k);
  const ram = `ram ${p.memory.freeGB}/${p.memory.totalGB}GB free${p.memory.cgroupLimitGB ? ` (limit ${p.memory.cgroupLimitGB}GB)` : ''}`;
  const parts = [
    `${p.os.platform} ${p.os.version} ${p.arch}`,
    `${p.cpu.count} cpu`,
    ram,
    `disk ${p.disk.freeGB === null ? '?' : p.disk.freeGB}GB free`,
    env.length ? env.join(',') : 'no-container',
    gpu,
    `tools: ${have.join(', ') || 'none'}`,
    `missing: ${missing.join(', ') || 'none'}`,
  ];
  return parts.join(' | ').replace(/[\r\n]+/g, ' ');
}

/** @param {string[]} argv */
function parseArgs(argv) {
  const opts = { brief: false, timeoutMs: DEFAULT_TIMEOUT_MS };
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === '--brief') opts.brief = true;
    else if (argv[i] === '--timeout') {
      const n = Number(argv[i + 1]);
      if (!Number.isFinite(n) || n <= 0) throw new Error('--timeout needs a positive number of milliseconds');
      opts.timeoutMs = n;
      i += 1;
    } else if (argv[i] === '--help' || argv[i] === '-h') opts.help = true;
    else throw new Error(`unknown argument: ${argv[i]}`);
  }
  return opts;
}

async function main() {
  let opts;
  try { opts = parseArgs(process.argv.slice(2)); } catch (e) {
    process.stderr.write(`${e.message}\nusage: node machine-profile.js [--brief] [--timeout <ms>]\n`);
    process.exit(2);
  }
  if (opts.help) { process.stdout.write('usage: node machine-profile.js [--brief] [--timeout <ms>]\n'); return; }
  const p = await profile(opts);
  const text = opts.brief ? `${brief(p)}\n` : `${JSON.stringify(p, null, 2)}\n`;
  // Exit explicitly so a probe that ignored its kill cannot keep the process alive; flush first.
  process.stdout.write(text, () => process.exit(0));
}

module.exports = { PROBES, parseVersion, findOnPath, probeTool, profile, brief, parseArgs };

if (require.main === module) main();
