/* Shared HTTP API client and UI utilities */

export function esc(val) {
  return String(val ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

/** 去掉标题里的文件后缀（导入的素材常带 .png / .webp） */
export function prettyTitle(title) {
  return String(title ?? '')
    .replace(/\.(png|jpe?g|webp|gif|avif)$/i, '')
    .replace(/[-_]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export function fmtTime(ts) {
  if (!ts) return '—';
  const d = new Date(ts > 1e12 ? ts : ts * 1000);
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function fmtBytes(bytes) {
  const n = Number(bytes || 0);
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024 / 1024 / 1024).toFixed(2)} GB`;
}

let toastStack = null;
export function showToast(msg, kind = 'info', duration = 3200) {
  if (!toastStack) {
    toastStack = document.createElement('div');
    toastStack.className = 'cw-toast-stack';
    document.body.appendChild(toastStack);
  }
  const el = document.createElement('div');
  el.className = `cw-toast ${kind}`;
  el.textContent = String(msg || '');
  toastStack.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transition = 'opacity 0.2s';
    setTimeout(() => el.remove(), 220);
  }, duration);
}

async function request(method, path, body, opts = {}) {
  const init = { method, cache: 'no-store', headers: { ...(opts.headers || {}) } };
  if (body instanceof FormData) {
    init.body = body;
  } else if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  const resp = await fetch(path, init);
  if (opts.raw) {
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    return resp;
  }
  const data = await resp.json().catch(() => null);
  if (!resp.ok) {
    // The server may return detail as a plain string (validation errors) or as a
    // structured object carrying the raw upstream response. Keep both: `message`
    // for toasts, `.detail` for the expandable panel in the error card.
    const raw = data?.detail ?? data?.error?.message ?? data?.message ?? `HTTP ${resp.status}`;
    let message = `HTTP ${resp.status}`;
    let detail = null;
    if (typeof raw === 'string') {
      message = raw;
    } else if (raw && typeof raw === 'object') {
      detail = raw;
      message = String(raw.message || raw.hint || `HTTP ${resp.status}`);
    }
    const err = new Error(message);
    err.httpStatus = resp.status;
    err.detail = detail;
    err.hint = detail?.hint || '';
    err.upstreamStatus = detail?.status || 0;
    err.upstreamUrl = detail?.url || '';
    err.upstreamModel = detail?.model || '';
    err.upstreamBody = detail?.body || '';
    // Toasts are 360px wide; a full gateway body would blow the layout out.
    err.shortMessage = message.length > 140 ? `${message.slice(0, 140)}…` : message;
    throw err;
  }
  return data;
}

export const api = {
  get: (path) => request('GET', path),
  post: (path, body, opts) => request('POST', path, body, opts),
  patch: (path, body) => request('PATCH', path, body),
  del: (path) => request('DELETE', path),
  upload: (path, formData) => request('POST', path, formData),
};

export function fileToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result);
    r.onerror = () => reject(new Error('读取图片失败'));
    r.readAsDataURL(file);
  });
}

export function debounce(fn, ms = 220) {
  let t = null;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

/**
 * Turn any thrown error into display pieces.
 * The server keeps the raw upstream response (status / endpoint / body), so the
 * UI can show the message first and the full payload behind a disclosure.
 */
export function describeError(err) {
  const detail = err?.detail && typeof err.detail === 'object' ? err.detail : null;
  const body = err?.upstreamBody || detail?.body || '';
  const bits = [];
  const upStatus = err?.upstreamStatus || detail?.status;
  if (upStatus) bits.push(`上游 HTTP ${upStatus}`);
  if (err?.httpStatus && err.httpStatus !== upStatus) bits.push(`本地 HTTP ${err.httpStatus}`);
  const model = err?.upstreamModel || detail?.model;
  if (model) bits.push(model);
  const url = err?.upstreamUrl || detail?.url;
  if (url) bits.push(url);
  const message = String(err?.message || '生成失败');
  // The hint is often already spliced into the message; showing it twice just
  // makes the card noisy, so only surface it when it adds new information.
  const hint = String(err?.hint || detail?.hint || '');
  return {
    message,
    hint: hint && !message.includes(hint) ? hint : '',
    meta: bits.join(' · '),
    body: String(body || ''),
    kind: detail?.kind || '',
  };
}

/** Copy-to-clipboard block for a raw upstream response (used by error cards). */
export function errorDetailHtml(err) {
  const d = describeError(err);
  const head = [d.meta, d.hint].filter(Boolean).map((s) => `<div class="cw-err-meta">${esc(s)}</div>`).join('');
  if (!d.body) return head;
  return `${head}
    <details class="cw-err-detail">
      <summary>查看上游原始响应</summary>
      <pre>${esc(d.body)}</pre>
    </details>`;
}
