/**
 * client.js — DSH Web UI entry for dsh-plugin-canvas-workbench
 *
 * Loaded by DSH's browser module loader as a CLASSIC script: it must call
 * window.__ModuleLoader__.load({ id, factory }) and must not use ESM import.
 * React comes from the loader's require('react').
 *
 * Registers one sidebar entry + one main panel containing exactly 4 pages:
 *   canvas  -> /pages/canvas/   无限画布
 *   panel   -> /pages/panel/    面板生图
 *   editor  -> /pages/editor/   局部编辑
 *   gallery -> /pages/gallery/  作品与素材
 */
window.__ModuleLoader__.load({
  id: 'dsh-plugin-canvas-workbench',
  factory(require) {
    const { createElement: h, useState, useEffect, useRef, useCallback } = require('react');

    const PANEL = 'canvas-workbench';
    const CONF_NS = 'dsh-plugin-canvas-workbench';
    const STATUS_API = '/api/canvas-workbench.status';
    const TAB_KEY = 'dsh_canvas_workbench_active_tab';
    const DEFAULT_BASE = 'http://127.0.0.1:8192';

    const PAGES = [
      { id: 'canvas', label: '无限画布', path: '/pages/canvas/' },
      { id: 'panel', label: '面板生图', path: '/pages/panel/' },
      { id: 'editor', label: '局部编辑', path: '/pages/editor/' },
      { id: 'gallery', label: '作品与素材', path: '/pages/gallery/' },
    ];

    const DICT = {
      zh: { title: '画布工作台', panel: '画布生图工作台', online: '服务在线', starting: '启动中…', offline: '服务离线' },
      en: { title: 'Canvas', panel: 'Canvas Workbench', online: 'Online', starting: 'Starting…', offline: 'Offline' },
    };

    const CSS = `
.cw-shell{display:flex;flex-direction:column;width:100%;height:100%;min-height:0;overflow:hidden}
.cw-bar{display:flex;align-items:center;gap:8px;padding:8px 14px;border-bottom:1px solid var(--dsw-alias-border-l1,rgba(127,127,127,.22));flex:0 0 auto;flex-wrap:wrap}
.cw-brand{font-weight:700;font-size:14px;margin-right:6px}
.cw-tabs{display:flex;gap:4px;flex-wrap:wrap}
.cw-tab{padding:6px 13px;border-radius:8px;border:1px solid transparent;background:transparent;color:inherit;cursor:pointer;font-size:13px;font-family:inherit}
.cw-tab:hover{background:rgba(127,127,127,.12)}
.cw-tab.active{background:var(--dsw-alias-accent,#c46a3b);border-color:var(--dsw-alias-accent,#c46a3b);color:#fff;font-weight:600}
.cw-spacer{flex:1}
.cw-state{display:inline-flex;align-items:center;gap:6px;font-size:12px;opacity:.85;margin-right:4px}
.cw-dot{width:8px;height:8px;border-radius:50%}
.cw-act{padding:5px 11px;border-radius:8px;border:1px solid rgba(127,127,127,.3);background:transparent;color:inherit;cursor:pointer;font-size:12px;font-family:inherit;text-decoration:none;line-height:1.5}
.cw-act:hover{background:rgba(127,127,127,.12)}
.cw-frame{flex:1;width:100%;border:0;display:block;min-height:0;background:transparent}
.cw-empty{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:24px;text-align:center}
.cw-empty-title{font-size:16px;font-weight:600}
.cw-empty-hint{font-size:13px;opacity:.8;max-width:540px}
`;

    let styleInjected = false;
    function ensureCss() {
      if (styleInjected || typeof document === 'undefined') return;
      styleInjected = true;
      try {
        const el = document.createElement('style');
        el.setAttribute('data-cw-style', '1');
        el.textContent = CSS;
        document.head.appendChild(el);
      } catch { /* ignore */ }
    }

    function detectDshTheme() {
      try {
        const html = document.documentElement;
        const explicit = html.dataset.theme || html.getAttribute('data-color-scheme');
        if (explicit === 'dark' || explicit === 'light') return explicit;
        if (html.classList.contains('dark')) return 'dark';
        const bg = getComputedStyle(document.body).backgroundColor || '';
        const m = bg.match(/\d+/g);
        if (m && m.length >= 3) {
          const lum = 0.299 * Number(m[0]) + 0.587 * Number(m[1]) + 0.114 * Number(m[2]);
          return lum < 128 ? 'dark' : 'light';
        }
      } catch { /* ignore */ }
      return 'light';
    }

    /**
     * `sidebar.panellist` 的 owner 会把图标放进按钮里，并在下面渲染入口名称，
     * 所以这里只画一个不带文字的图形；名称由 `label` 提供（见 apply）。
     */
    function HeaderIcon({ size = 18 }) {
      return h(
        'svg',
        { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round' },
        h('rect', { x: 3, y: 3, width: 18, height: 18, rx: 4 }),
        h('circle', { cx: 8.5, cy: 8.5, r: 1.6 }),
        h('path', { d: 'M21 15l-5-5L5 21' }),
      );
    }

    /** 侧栏入口缩略图（设置页「插件」列表里显示），同样只画图形。 */
    function PanelThumb() {
      return h(HeaderIcon, { size: 44 });
    }

    function WorkbenchPanel() {
      ensureCss();
      const [status, setStatus] = useState({ loading: true, ok: false, url: DEFAULT_BASE });
      const [activeTab, setActiveTab] = useState(() => {
        try {
          const saved = localStorage.getItem(TAB_KEY);
          if (PAGES.some((p) => p.id === saved)) return saved;
        } catch { /* ignore */ }
        return 'canvas';
      });
      const [theme, setTheme] = useState(() => detectDshTheme());
      const [extraQuery, setExtraQuery] = useState('');
      const [reloadTick, setReloadTick] = useState(0);
      const iframeRefs = useRef({});

      const fetchStatus = useCallback(async () => {
        try {
          const res = await fetch(STATUS_API, { cache: 'no-store' });
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          const data = await res.json();
          setStatus({ loading: false, ...data });
        } catch (err) {
          setStatus((prev) => ({ ...prev, loading: false, ok: false, error: String((err && err.message) || err) }));
        }
      }, []);

      const callAction = useCallback(async (action) => {
        setStatus((prev) => ({ ...prev, loading: true }));
        try {
          const res = await fetch(STATUS_API, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action }),
          });
          const data = await res.json();
          setStatus({ loading: false, ...data });
          if (action === 'restart' || action === 'start') setReloadTick((n) => n + 1);
        } catch (err) {
          setStatus((prev) => ({ ...prev, loading: false, error: String((err && err.message) || err) }));
        }
      }, []);

      useEffect(() => {
        fetchStatus();
        const id = setInterval(fetchStatus, 8000);
        return () => clearInterval(id);
      }, [fetchStatus]);

      useEffect(() => {
        const sync = () => setTheme(detectDshTheme());
        let obs = null;
        try {
          obs = new MutationObserver(sync);
          obs.observe(document.documentElement, { attributes: true, attributeFilter: ['class', 'data-theme', 'data-color-scheme', 'style'] });
        } catch { /* ignore */ }
        return () => { try { obs && obs.disconnect(); } catch { /* ignore */ } };
      }, []);

      const selectTab = useCallback((id, query) => {
        setActiveTab(id);
        setExtraQuery(query || '');
        try { localStorage.setItem(TAB_KEY, id); } catch { /* ignore */ }
      }, []);

      useEffect(() => {
        const onMsg = (ev) => {
          const d = ev && ev.data;
          if (!d || typeof d !== 'object') return;
          if (d.type === 'cw-navigate' && PAGES.some((p) => p.id === d.page)) selectTab(d.page, d.query || '');
        };
        window.addEventListener('message', onMsg);
        return () => window.removeEventListener('message', onMsg);
      }, [selectTab]);

      const postToFrame = useCallback((payload) => {
        try {
          const frame = iframeRefs.current[activeTab];
          const win = frame && frame.contentWindow;
          if (win) win.postMessage(payload, '*');
        } catch { /* ignore */ }
      }, [activeTab]);

      useEffect(() => { postToFrame({ type: 'dsh-theme', theme }); }, [theme, postToFrame]);

      const page = PAGES.find((p) => p.id === activeTab) || PAGES[0];
      const baseUrl = String(status.url || DEFAULT_BASE).replace(/\/+$/, '');
      const sep = extraQuery ? '&' + String(extraQuery).replace(/^[?&]+/, '') : '';

      const stateText = status.ok ? 'online' : status.loading ? 'starting' : 'offline';
      const dotColor = status.ok ? '#16a34a' : status.loading ? '#d97706' : '#dc2626';

      return h(
        'div',
        { className: 'cw-shell' },
        h(
          'div',
          { className: 'cw-bar' },
          h('span', { className: 'cw-brand' }, '画布生图工作台'),
          h(
            'div',
            { className: 'cw-tabs' },
            ...PAGES.map((p) =>
              h('button', {
                key: p.id,
                type: 'button',
                className: 'cw-tab' + (p.id === activeTab ? ' active' : ''),
                onClick: () => selectTab(p.id),
              }, p.label),
            ),
          ),
          h('div', { className: 'cw-spacer' }),
          h(
            'span',
            { className: 'cw-state' },
            h('span', { className: 'cw-dot', style: { background: dotColor } }),
            stateText === 'online' ? '服务在线' : stateText === 'starting' ? '启动中…' : '服务离线',
          ),
          h('button', { type: 'button', className: 'cw-act', title: '管理上游渠道与全局配置', onClick: () => postToFrame({ type: 'dsh-open-settings' }) }, '⚙ 上游与设置'),
          h('button', { type: 'button', className: 'cw-act', title: '刷新当前页', onClick: () => setReloadTick((n) => n + 1) }, '↻'),
          h('a', { className: 'cw-act', href: `${baseUrl}${page.path}`, target: '_blank', rel: 'noopener' }, '新窗口 ↗'),
        ),
        status.ok
          ? PAGES.map((p) => h('iframe', {
              key: p.id,
              ref: (el) => { iframeRefs.current[p.id] = el; },
              className: 'cw-frame',
              src: `${baseUrl}${p.path}?embed=1&theme=${encodeURIComponent(theme)}${p.id === activeTab ? sep : ''}&_r=${reloadTick}`,
              title: p.label,
              style: { display: p.id === activeTab ? 'block' : 'none' },
              onLoad: () => {
                const frame = iframeRefs.current[p.id];
                if (frame && frame.contentWindow) frame.contentWindow.postMessage({ type: 'dsh-theme', theme }, '*');
              },
            }))
          : h(
              'div',
              { className: 'cw-empty' },
              h('div', { className: 'cw-empty-title' }, status.loading ? '正在启动画布生图工作台服务…' : '画布生图工作台后端未就绪'),
              status.error ? h('div', { className: 'cw-empty-hint' }, String(status.error)) : null,
              h('button', { type: 'button', className: 'cw-tab active', onClick: () => callAction('restart') }, '启动 / 重试服务'),
            ),
      );
    }

    function apply(ctx) {
      ensureCss();
      const slots = ctx && ctx.slots;
      if (!slots || typeof slots.inject !== 'function') return;

      const disposers = [];
      try {
        if (ctx.locale && typeof ctx.locale.register === 'function') {
          const off = ctx.locale.register(CONF_NS, { zh: { title: DICT.zh.title }, en: { title: DICT.en.title } });
          if (typeof off === 'function') disposers.push(off);
        }
      } catch { /* ignore */ }

      const label = () => {
        try {
          const value = ctx.locale && ctx.locale.t ? ctx.locale.t(CONF_NS + '.title') : '';
          if (typeof value === 'string' && value && value !== CONF_NS + '.title') return value;
        } catch { /* ignore */ }
        return DICT.zh.title;
      };

      try {
        disposers.push(slots.inject('sidebar.panellist', () => slots.register(
          {
            name: 'sidebar.panellist',
            id: PANEL,
            order: 73,
            // 官方契约：label 可为 string | (() => string)，thunk 每次投影重读，
            // 所以切语言不需要重新注册。
            label,
            locale: CONF_NS,
            // 设置页「插件」列表的缩略图；不写这一项时页面会退回默认图标。
            icon: PanelThumb,
          },
          HeaderIcon,
        )));
      } catch { /* ignore */ }

      try {
        disposers.push(slots.inject('main', () => slots.register(
          { name: 'main', key: PANEL, locale: CONF_NS },
          () => h(WorkbenchPanel, { host: ctx }),
        )));
      } catch { /* ignore */ }

      return () => {
        for (const fn of disposers.reverse()) {
          try { if (typeof fn === 'function') fn(); } catch { /* ignore */ }
        }
      };
    }

    return { name: PANEL, inject: ['slots', 'locale'], apply };
  },
});
