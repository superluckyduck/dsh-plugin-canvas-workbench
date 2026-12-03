/**
 * host.js — DSH host plugin for dsh-plugin-canvas-workbench
 *
 * Runs the unified FastAPI backend straight from PLUGIN_DIR/server and keeps every
 * runtime byte (SQLite, content-addressed blobs, thumbnails, logs) under
 * ~/.dsh/canvas-workbench (override with DSH_CANVAS_WORKBENCH_HOME).
 *
 * Hard rules this file follows, because a Host plugin can brick DSH startup:
 *   1. apply() never throws and never blocks: every failure is logged and swallowed.
 *   2. No spawnSync / blocking IO during activation — Python detection is async.
 *   3. The backend child never holds DSH's stdio and is unref'd, so DSH exits cleanly.
 *   4. DSH_CANVAS_WORKBENCH_DISABLE=1 disables the whole plugin (spawn + routes).
 */
import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { existsSync, mkdirSync, openSync, closeSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const name = 'canvas-workbench';
export const inject = ['connection'];

const PLUGIN_DIR = dirname(fileURLToPath(import.meta.url));
const SERVER_DIR = join(PLUGIN_DIR, 'server');
const DATA_HOME = process.env.DSH_CANVAS_WORKBENCH_HOME
  ? resolve(process.env.DSH_CANVAS_WORKBENCH_HOME)
  : join(homedir(), '.dsh', 'canvas-workbench');
const VENV_DIR = join(DATA_HOME, '.venv');
const LOG_PATH = join(DATA_HOME, 'server.log');
const CRASH_PATH = join(DATA_HOME, 'crashed.json');
const WIN = process.platform === 'win32';
const DEPS = ['fastapi', 'uvicorn', 'httpx', 'pydantic', 'PIL', 'multipart'];

const STATUS_PATH = '/api/canvas-workbench.status';

// Text-model bridge: the Python backend cannot reach `ctx.llm` (it lives in this
// Host process), so it POSTs here and we run the call on its behalf.
// NOTE: this path must stay OUTSIDE `/api` — every `/api` route is fenced by
// DSH browser auth (connection.admit → 401/403) and the Python child has no cookie.
const LLM_BRIDGE_PATH = '/canvas-workbench/llm';
const LLM_BRIDGE_FILE = join(DATA_HOME, 'llm-bridge.json');
const BRIDGE_TOKEN_HEADER = 'x-canvas-workbench-token';

function sendJson(res, status, payload) {
  let body;
  try {
    body = Buffer.from(JSON.stringify(payload), 'utf8');
  } catch {
    body = Buffer.from('{"ok":false,"error":"response not serializable"}', 'utf8');
    status = 500;
  }
  try {
    res.writeHead(status, {
      'Content-Type': 'application/json; charset=utf-8',
      'Content-Length': String(body.length),
      'Cache-Control': 'no-store',
    });
    res.end(body);
  } catch { /* client went away */ }
}

function readRequestBody(req, limit = 8 * 1024 * 1024) {
  return new Promise((done, fail) => {
    const parts = [];
    let size = 0;
    req.on('data', (chunk) => {
      size += chunk.length;
      if (size > limit) {
        fail(new Error('request body too large'));
        try { req.destroy(); } catch { /* ignore */ }
        return;
      }
      parts.push(chunk);
    });
    req.on('end', () => done(Buffer.concat(parts).toString('utf8')));
    req.on('error', (err) => fail(err));
  });
}

function makeLog(ctx) {
  try {
    const l = ctx && typeof ctx.logger === 'function' ? ctx.logger('canvas-workbench') : null;
    if (l) {
      return {
        info: (m) => { try { l.info(m); } catch { /* ignore */ } },
        warn: (m) => { try { l.warn(m); } catch { /* ignore */ } },
        error: (m) => { try { l.error(m); } catch { /* ignore */ } },
      };
    }
  } catch { /* ignore */ }
  return { info: () => {}, warn: () => {}, error: () => {} };
}

function venvPython() {
  return WIN ? join(VENV_DIR, 'Scripts', 'python.exe') : join(VENV_DIR, 'bin', 'python');
}

/** Run a command with a timeout, resolving { ok, code } — never throws, never blocks the loop. */
function run(cmd, args, timeoutMs = 15000) {
  return new Promise((done) => {
    let settled = false;
    let child;
    const finish = (ok, code) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      done({ ok, code });
    };
    const timer = setTimeout(() => {
      try { child?.kill(); } catch { /* ignore */ }
      finish(false, null);
    }, timeoutMs);
    try {
      child = spawn(cmd, args, { stdio: 'ignore', windowsHide: true });
    } catch {
      finish(false, null);
      return;
    }
    child.on('error', () => finish(false, null));
    child.on('close', (code) => finish(code === 0, code));
  });
}

async function pythonHasDeps(py) {
  if (!py) return false;
  const code = `import ${DEPS.join(', ')}`;
  const r = await run(py, ['-c', code], 15000);
  return r.ok;
}

async function firstUsable(candidates) {
  for (const cmd of candidates) {
    const r = await run(cmd, ['--version'], 6000);
    if (r.ok) return cmd;
  }
  return null;
}

let cachedPython = '';

async function resolvePython(log) {
  if (cachedPython) {
    if (await pythonHasDeps(cachedPython)) return cachedPython;
    cachedPython = '';
  }
  const vp = venvPython();
  if (existsSync(vp) && (await pythonHasDeps(vp))) {
    cachedPython = vp;
    return vp;
  }
  const sys = await firstUsable(WIN ? ['python', 'py', 'python3'] : ['python3', 'python']);
  if (sys && (await pythonHasDeps(sys))) {
    cachedPython = sys;
    return sys;
  }
  const made = await ensureVenv(log);
  if (made) {
    cachedPython = made;
    return made;
  }
  return '';
}

async function ensureVenv(log) {
  const sys = await firstUsable(WIN ? ['python', 'py', 'python3'] : ['python3', 'python']);
  if (!sys) return '';
  try {
    mkdirSync(DATA_HOME, { recursive: true });
  } catch {
    return '';
  }
  const vp = venvPython();
  if (!existsSync(vp)) {
    log.info('creating python venv for canvas-workbench...');
    const mk = await run(sys, ['-m', 'venv', VENV_DIR], 180000);
    if (!mk.ok || !existsSync(vp)) return '';
  }
  const req = join(SERVER_DIR, 'requirements.txt');
  if (existsSync(req)) {
    log.info('installing python requirements for canvas-workbench...');
    const pip = await run(vp, ['-m', 'pip', 'install', '-q', '-r', req], 600000);
    if (!pip.ok) return '';
  }
  return (await pythonHasDeps(vp)) ? vp : '';
}

/** Write a crash breadcrumb; the next activation reports it once and clears it. */
function writeCrashMarker(err) {
  try {
    mkdirSync(DATA_HOME, { recursive: true });
    writeFileSync(CRASH_PATH, JSON.stringify({
      at: new Date().toISOString(),
      message: String(err && err.message ? err.message : err),
      stack: String((err && err.stack) || '').split('\n').slice(0, 6).join('\n'),
    }, null, 2), 'utf8');
  } catch { /* diagnostics must never throw */ }
}

/**
 * The previous DSH process was killed with its backend child still alive, so the
 * port answers /health but is not ours. Without this the plugin keeps reporting
 * "already-running" against a zombie server that follows the old checkout.
 */
function reclaimOrphan(port, log) {
  if (WIN) {
    run('powershell.exe', [
      '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command',
      `$c = Get-NetTCPConnection -LocalPort ${port} -State Listen -ErrorAction SilentlyContinue;`
      + ' if ($c) { $c | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue } }',
    ], 8000);
  } else {
    run('sh', ['-c', `fuser -k ${port}/tcp >/dev/null 2>&1 || lsof -ti tcp:${port} | xargs -r kill`], 8000);
  }
  log.warn(`canvas-workbench: reclaimed stale backend on port ${port} left by a previous session`);
}

async function probeHealth(port, timeoutMs = 1500) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const res = await fetch(`http://127.0.0.1:${port}/health`, { signal: ctl.signal });
    if (!res.ok) return { ok: false, data: null };
    const data = await res.json().catch(() => null);
    return { ok: Boolean(data && data.service === 'canvas-workbench'), data };
  } catch {
    return { ok: false, data: null };
  } finally {
    clearTimeout(t);
  }
}

export function apply(ctx, config = {}) {
  const log = makeLog(ctx);

  if (String(process.env.DSH_CANVAS_WORKBENCH_DISABLE || '') === '1') {
    log.info('canvas-workbench disabled by DSH_CANVAS_WORKBENCH_DISABLE=1');
    return;
  }

  const port = Number(config.port || 8192) || 8192;
  const autoStart = config.autoStart !== false;
  const watchdog = config.watchdog !== false;
  const watchdogMs = Math.max(5000, Number(config.watchdogIntervalMs || 15000));

  let child = null;
  /** True when we attached to a backend a previous DSH process left running. */
  let adopted = false;
  let starting = false;
  let lastError = null;
  let disposed = false;
  let timer = null;
  /** Set while an action requested a restart, so its effect teardown keeps the backend. */
  let keepChild = false;
  if (existsSync(CRASH_PATH)) {
    try {
      const mark = JSON.parse(readFileSync(CRASH_PATH, 'utf8'));
      log.warn(`canvas-workbench: previous activation crashed (${mark.at}): ${mark.message}`);
    } catch { /* unreadable marker */ }
    try { rmSync(CRASH_PATH, { force: true }); } catch { /* ignore */ }
  }

  async function startServer() {
    if (starting || disposed) return { started: false, reason: 'busy' };
    starting = true;
    try {
      const h = await probeHealth(port);
      if (h.ok) {
        // Our own previous spawn still serving — keep it. Anything else on this
        // port is a leftover from a session that died without cleanup: take the
        // port back, otherwise a stale backend answers with the old plugin code.
        if (!child && !adopted) {
          adopted = true;
          log.info(`canvas-workbench: adopting backend already on port ${port}`);
        } else if (!child) {
          reclaimOrphan(port, log);
          await new Promise((r) => setTimeout(r, 1200));
        }
        lastError = null;
        return { started: false, reason: 'already-running' };
      }
      const py = await resolvePython(log);
      if (!py) {
        lastError = '未找到可用的 Python 3 环境（需要 fastapi / uvicorn / httpx / pillow / python-multipart）';
        log.warn(lastError);
        return { started: false, reason: 'no-python' };
      }
      try {
        mkdirSync(DATA_HOME, { recursive: true });
      } catch { /* proceed; uvicorn will report */ }

      const logFd = openSync(LOG_PATH, 'a');
      let proc;
      try {
        proc = spawn(
          py,
          ['-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', String(port)],
          {
            cwd: SERVER_DIR,
            env: {
              ...process.env,
              PYTHONUNBUFFERED: '1',
              PYTHONIOENCODING: 'utf-8',
              DSH_CANVAS_WORKBENCH_HOME: DATA_HOME,
              DSH_CANVAS_WORKBENCH_PORT: String(port),
              ...bridgeEnv(),
            },
            windowsHide: true,
            stdio: ['ignore', logFd, logFd],
          },
        );
      } finally {
        try { closeSync(logFd); } catch { /* ignore */ }
      }

      child = proc;
      lastError = null;
      // Detach from DSH's lifecycle: an unref'd child never blocks host shutdown.
      try { proc.unref(); } catch { /* ignore */ }
      proc.on('error', (err) => {
        lastError = String(err && err.message ? err.message : err);
        log.error(`canvas-workbench spawn error: ${lastError}`);
      });
      proc.on('exit', (code, signal) => {
        if (child === proc) child = null;
        if (!disposed) log.warn(`canvas-workbench server exited (code=${code}, signal=${signal})`);
      });
      log.info(`started canvas-workbench server (pid=${proc.pid}) on http://127.0.0.1:${port}`);

      // Best-effort readiness probe, bounded and never awaited by apply().
      for (let i = 0; i < 20 && !disposed; i++) {
        await new Promise((r) => setTimeout(r, 300));
        const check = await probeHealth(port);
        if (check.ok) return { started: true, pid: proc.pid };
        if (!child) break;
      }
      return { started: true, pid: proc.pid, healthy: false };
    } catch (err) {
      lastError = String(err && err.message ? err.message : err);
      log.error(`canvas-workbench start failed: ${lastError}`);
      return { started: false, reason: lastError };
    } finally {
      starting = false;
    }
  }

  function stopServer() {
    const proc = child;
    child = null;
    adopted = false;
    if (!proc) return;
    try { proc.kill(); } catch { /* ignore */ }
  }

  async function snapshot() {
    const h = await probeHealth(port);
    return {
      ok: h.ok,
      service: 'canvas-workbench',
      url: `http://127.0.0.1:${port}`,
      port,
      pid: child ? child.pid : null,
      adopted,
      dataHome: DATA_HOME,
      serverDir: SERVER_DIR,
      starting,
      error: h.ok ? null : lastError,
      health: h.data,
    };
  }

  // ---- Text-model bridge -------------------------------------------------
  // Python owns the UI/DB; DSH owns the LLM. This section lets the former call
  // the latter without the browser auth cookie that fences every `/api` route.
  const bridgeToken = randomBytes(24).toString('hex');
  let bridgePort = null;

  /** Persist the bridge descriptor so the Python child can find it without env. */
  function publishBridge() {
    if (!bridgePort) return;
    const payload = {
      url: `http://127.0.0.1:${bridgePort}${LLM_BRIDGE_PATH}`,
      token: bridgeToken,
      pid: process.pid,
    };
    try {
      mkdirSync(DATA_HOME, { recursive: true });
      writeFileSync(LLM_BRIDGE_FILE, JSON.stringify(payload, null, 2), 'utf8');
    } catch (err) {
      log.warn(`canvas-workbench bridge descriptor not written: ${err && err.message ? err.message : err}`);
    }
  }

  function bridgeEnv() {
    if (!bridgePort) return {};
    return {
      DSH_CANVAS_WORKBENCH_LLM_URL: `http://127.0.0.1:${bridgePort}${LLM_BRIDGE_PATH}`,
      DSH_CANVAS_WORKBENCH_LLM_TOKEN: bridgeToken,
    };
  }

  /** Resolve a DSH service without declaring it in `inject` (cordis reflect). */
  function svc(name) {
    try {
      if (ctx && typeof ctx.get === 'function') {
        const v = ctx.get(name, false);
        if (v) return v;
      }
    } catch { /* not provided yet */ }
    try {
      if (ctx && ctx.reflect && typeof ctx.reflect.get === 'function') {
        return ctx.reflect.get(name, false) || null;
      }
    } catch { /* not provided yet */ }
    return null;
  }

  function defaultSelection() {
    const adm = svc('agentDefaultModel');
    if (!adm || typeof adm.currentSelection !== 'function') return null;
    try {
      const sel = adm.currentSelection();
      if (sel && sel.provider && sel.model) return { provider: sel.provider, model: sel.model };
    } catch { /* ignore */ }
    return null;
  }

  async function listBridgeModels() {
    const llm = svc('llm');
    if (!llm) return { ok: false, error: 'DSH 的 llm 服务尚未就绪，请稍后重试', providers: [], default: defaultSelection() };
    const providers = [];
    let infos = [];
    try {
      infos = typeof llm.listProviders === 'function' ? llm.listProviders() : [];
    } catch { infos = []; }
    for (const info of infos) {
      const models = [];
      try {
        const list = await llm.listModels(info.id);
        for (const m of list || []) models.push({ id: m.id, name: m.name || m.id });
      } catch { /* provider unavailable */ }
      providers.push({ id: info.id, name: info.name || info.id, models });
    }
    return { ok: true, providers, default: defaultSelection() };
  }

  /** One-shot DSH LLM call. Mirrors dsh-session-title-llm's call sequence. */
  async function runBridgeChat(body) {
    const llm = svc('llm');
    if (!llm || typeof llm.prepareCall !== 'function') {
      return { status: 503, payload: { ok: false, error: 'DSH 的 llm 服务尚未就绪，请稍后重试' } };
    }

    const sel = defaultSelection() || {};
    const provider = String(body.provider || sel.provider || '');
    const model = String(body.model || sel.model || '');
    if (!provider || !model) {
      return { status: 400, payload: { ok: false, error: '未指定 DSH 模型，且没有可用的默认模型' } };
    }

    const messages = [];
    for (const m of Array.isArray(body.messages) ? body.messages : []) {
      const role = m && m.role;
      const text = m && typeof m.content === 'string' ? m.content : '';
      if (!text) continue;
      if (role === 'assistant') {
        messages.push({ role: 'assistant', content: [{ type: 'text', text }], source: { kind: 'model', provider, model } });
      } else {
        messages.push({ role: 'user', content: [{ type: 'text', text }] });
      }
    }
    if (!messages.length) {
      return { status: 400, payload: { ok: false, error: '对话内容为空' } };
    }

    const controls = { provider, model };
    const temperature = Number(body.temperature);
    if (Number.isFinite(temperature)) controls.temperature = temperature;
    const maxTokens = Number(body.maxTokens);
    if (Number.isFinite(maxTokens) && maxTokens > 0) controls.maxTokens = Math.floor(maxTokens);

    const timeoutMs = Math.max(5000, Number(body.timeoutMs) || 180000);
    const ctl = new AbortController();
    const killer = setTimeout(() => ctl.abort(), timeoutMs);
    if (typeof killer.unref === 'function') killer.unref();

    try {
      const call = await llm.prepareCall(controls, ctl.signal);
      // `call.config` MUST be spread in: prepareCall validates that the dispatch
      // options still equal the resolved config (callConfigEquals).
      const options = { ...call.config, messages };
      const system = typeof body.system === 'string' ? body.system : '';
      if (system) options.system = system;
      options.signal = ctl.signal;

      let text = '';
      let failure = null;
      let finishKind = '';
      for await (const chunk of call.stream(options)) {
        if (!chunk || typeof chunk !== 'object') continue;
        if (chunk.type === 'text-delta') {
          text += chunk.text || '';
        } else if (chunk.type === 'finish') {
          const reason = chunk.reason || {};
          finishKind = String(reason.kind || '');
          if (reason.failure) failure = reason.failure;
        }
      }

      if (failure && !text.trim()) {
        const code = String(failure.code || '');
        const status = Number(failure.status) || 502;
        return {
          status: status >= 400 && status < 600 ? status : 502,
          payload: {
            ok: false,
            error: String(failure.message || '模型没有返回内容'),
            code,
            upstreamStatus: Number(failure.status) || 0,
            provider,
            model,
          },
        };
      }
      return {
        status: 200,
        payload: { ok: true, text, provider, model, finish: finishKind, ...(failure ? { warning: String(failure.message || '') } : {}) },
      };
    } catch (err) {
      const message = String(err && err.message ? err.message : err);
      const aborted = ctl.signal.aborted;
      return {
        status: aborted ? 504 : 502,
        payload: { ok: false, error: aborted ? `模型调用超时（${Math.round(timeoutMs / 1000)} 秒）` : message, provider, model },
      };
    } finally {
      clearTimeout(killer);
    }
  }

  function makeBridgeHandler() {
    return async (req, res) => {
      try {
        if (req.method !== 'POST') {
          sendJson(res, 405, { ok: false, error: 'method not allowed' });
          return;
        }
        const token = String(req.headers[BRIDGE_TOKEN_HEADER] || '');
        if (token !== bridgeToken) {
          sendJson(res, 403, { ok: false, error: 'forbidden' });
          return;
        }
        const raw = await readRequestBody(req);
        let body = {};
        try {
          body = raw ? JSON.parse(raw) : {};
        } catch {
          sendJson(res, 400, { ok: false, error: '请求不是合法 JSON' });
          return;
        }
        const op = String(body.op || 'chat');
        if (op === 'models') {
          sendJson(res, 200, await listBridgeModels());
          return;
        }
        if (op === 'default') {
          sendJson(res, 200, { ok: true, default: defaultSelection() });
          return;
        }
        if (op !== 'chat') {
          sendJson(res, 400, { ok: false, error: `未知操作：${op}` });
          return;
        }
        const result = await runBridgeChat(body);
        sendJson(res, result.status, result.payload);
      } catch (err) {
        sendJson(res, 500, { ok: false, error: String(err && err.message ? err.message : err) });
      }
    };
  }

  const route = {
    path: STATUS_PATH,
    methods: ['GET', 'POST'],
    requestBody: 'buffered',
    async fetch(request) {
      try {
        let action = '';
        if (request.method === 'POST' && request.body) {
          try {
            action = JSON.parse(new TextDecoder().decode(request.body)).action || '';
          } catch { /* empty body */ }
        }
        if (action === 'restart' || action === 'start') {
          stopServer();
          adopted = false;
          const r = await startServer();
          return Response.json({ ...(await snapshot()), action, result: r }, { headers: { 'Cache-Control': 'no-store' } });
        }
        if (action === 'stop') {
          stopServer();
          return Response.json({ ...(await snapshot()), stopped: true }, { headers: { 'Cache-Control': 'no-store' } });
        }
        return Response.json(await snapshot(), { headers: { 'Cache-Control': 'no-store' } });
      } catch (err) {
        return Response.json(
          { ok: false, service: 'canvas-workbench', error: String(err && err.message ? err.message : err) },
          { status: 500, headers: { 'Cache-Control': 'no-store' } },
        );
      }
    },
  };

  // Everything below is defensive: a Host plugin must never take DSH startup down.
  try {
    // The bridge needs the raw webserver (POST + no browser-auth fence).
    // It is declared through a nested inject so `inject` above can stay minimal.
    try {
      ctx.inject(['webServer'], (webCtx) => {
        try {
          webCtx.effect(() => {
            const handler = makeBridgeHandler();
            const disposeRoute = webCtx.webServer.register({
              kind: 'exact',
              path: LLM_BRIDGE_PATH,
              handler,
            });
            const syncPort = () => {
              try {
                const p = webCtx.webServer.port;
                if (typeof p === 'number' && p > 0) {
                  if (bridgePort !== p) {
                    bridgePort = p;
                    publishBridge();
                    log.info(`canvas-workbench text-model bridge on http://127.0.0.1:${p}${LLM_BRIDGE_PATH}`);
                  }
                  return true;
                }
              } catch { /* not listening yet */ }
              return false;
            };
            syncPort();
            // The listener may bind after this effect runs; poll briefly, then stop.
            let tries = 0;
            const poll = setInterval(() => {
              if (syncPort() || ++tries > 100) clearInterval(poll);
            }, 200);
            try { poll.unref?.(); } catch { /* ignore */ }
            return () => {
              clearInterval(poll);
              try { disposeRoute(); } catch { /* ignore */ }
            };
          }, 'canvas-workbench: text-model bridge');
        } catch (err) {
          log.warn(`canvas-workbench bridge route failed: ${err && err.message ? err.message : err}`);
        }
      });
    } catch (err) {
      log.warn(`canvas-workbench bridge unavailable: ${err && err.message ? err.message : err}`);
    }

    ctx.effect(() => {
      let cleanup = null;
      try {
        const reg = ctx.connection && ctx.connection.fetch;
        if (reg && typeof reg.register === 'function') {
          const ret = reg.register(route);
          cleanup = typeof ret === 'function' ? ret : null;
        } else {
          log.warn('connection.fetch unavailable; status route not registered');
        }
      } catch (err) {
        log.warn(`canvas-workbench route registration failed: ${err && err.message ? err.message : err}`);
      }
      return () => {
        disposed = true;
        if (timer) clearInterval(timer);
        // A page switch disposes this effect and must not cancel in-flight jobs:
        // the backend outlives the effect and is re-adopted by the next activation.
        if (!keepChild) stopServer();
        if (cleanup) {
          try { cleanup(); } catch { /* ignore */ }
        }
      };
    }, 'canvas-workbench: status route');

    // Activation runs inside croner; a throw here escapes as an unhandled rejection
    // and can take DSH down. Record it for the next run instead of dying silently.
    const onUnhandled = (err) => {
      writeCrashMarker(err);
      log.error(`canvas-workbench: activation crashed: ${err && err.message ? err.message : err}`);
    };
    if (typeof process.on === 'function') process.on('unhandledRejection', onUnhandled);

    if (autoStart) {
      setTimeout(() => { startServer().catch(onUnhandled); }, 0);
    }

    if (watchdog) {
      timer = setInterval(() => {
        if (disposed || starting) return;
        probeHealth(port)
          .then((h) => {
            if (!h.ok && !disposed && !starting) return startServer();
            return null;
          })
          .catch(() => {});
      }, watchdogMs);
      try { timer.unref?.(); } catch { /* ignore */ }
    }
  } catch (err) {
    writeCrashMarker(err);
    log.error(`canvas-workbench activation failed: ${err && err.message ? err.message : err}`);
  }
}
