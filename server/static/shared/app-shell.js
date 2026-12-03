/* Shared 4-page shell: theme sync, standalone nav, DSH postMessage bridge, settings trigger */
import { openSettingsModal } from '/shared/settings-modal.js';

const PAGES = [
  { id: 'canvas', label: '无限画布', href: '/pages/canvas/' },
  { id: 'panel', label: '面板生图', href: '/pages/panel/' },
  { id: 'editor', label: '局部编辑', href: '/pages/editor/' },
  { id: 'gallery', label: '作品与素材', href: '/pages/gallery/' },
];

export function initTheme() {
  const qs = new URLSearchParams(location.search);
  const qt = qs.get('theme');
  const saved = localStorage.getItem('cw_theme');
  const dark = qt ? qt === 'dark' : (saved ? saved === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches);
  applyTheme(dark ? 'dark' : 'light');
}

export function applyTheme(theme) {
  const t = theme === 'dark' ? 'dark' : 'light';
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem('cw_theme', t); } catch (_) {}
}

export function isEmbeddedInDsh() {
  const qs = new URLSearchParams(location.search);
  return qs.get('embed') === '1' || window.self !== window.top;
}

export function navigateToPage(pageId, queryParams = {}) {
  const target = PAGES.find((p) => p.id === pageId);
  if (!target) return;
  const qs = new URLSearchParams(queryParams);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  if (isEmbeddedInDsh() && !suffix) {
    try {
      window.parent.postMessage({ type: 'cw-navigate', page: pageId }, '*');
      return;
    } catch (_) {}
  }
  if (isEmbeddedInDsh()) {
    qs.set('embed', '1');
    qs.set('theme', document.documentElement.dataset.theme || 'light');
    location.href = `${target.href}?${qs.toString()}`;
    return;
  }
  location.href = `${target.href}${suffix}`;
}

export function initAppShell(pageId, { toolbarHtml = '' } = {}) {
  initTheme();
  if (isEmbeddedInDsh()) {
    document.body.classList.add('in-dsh');
  }

  let header = document.querySelector('.cw-topbar');
  if (!header) {
    header = document.createElement('header');
    header.className = 'cw-topbar';
    document.body.prepend(header);
  }

  header.innerHTML = `
    <a class="cw-topbar-brand" href="/pages/canvas/">
      <span class="dot">✦</span>
      <span>Canvas Workbench</span>
    </a>
    <nav class="cw-topbar-nav" aria-label="主导航">
      ${PAGES.map((p) => `<a class="cw-nav-link ${p.id === pageId ? 'active' : ''}" href="${p.href}">${p.label}</a>`).join('')}
    </nav>
    <div class="cw-topbar-slot" id="cwPageToolbar">${toolbarHtml}</div>
    ${!isEmbeddedInDsh() ? `
      <button type="button" class="btn sm ghost" id="cwThemeToggle" title="切换明暗主题">◐</button>
      <button type="button" class="btn sm" id="cwOpenSettings" title="上游渠道与设置">⚙ 上游与设置</button>
    ` : ''}
  `;

  header.querySelector('#cwThemeToggle')?.addEventListener('click', () => {
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    applyTheme(next);
  });
  header.querySelector('#cwOpenSettings')?.addEventListener('click', () => {
    openSettingsModal({ tab: 'upstreams' });
  });

  window.addEventListener('message', (e) => {
    const d = e.data;
    if (!d || typeof d !== 'object') return;
    if (d.type === 'dsh-theme') applyTheme(d.theme);
    if (d.type === 'dsh-open-settings') openSettingsModal({ tab: d.tab || 'upstreams' });
  });

  return {
    toolbarEl: header.querySelector('#cwPageToolbar'),
    openSettings: openSettingsModal,
    navigateToPage,
  };
}
