/* Page 4: Works & Assets (作品与素材) */
import { initAppShell } from '/shared/app-shell.js';
import { api, debounce, esc, fmtBytes, fmtTime, prettyTitle, showToast } from '/shared/api.js';

initAppShell('gallery', {
  toolbarHtml: `
    <span class="badge" id="tbStatus">就绪</span>
  `,
});

const SOURCE_LABEL = { canvas: '画布', panel: '面板', editor: '编辑', gallery: '其他', v1: 'API' };

const els = {
  grid: document.getElementById('ggGrid'),
  gridWrap: document.getElementById('ggGridWrap'),
  empty: document.getElementById('ggEmpty'),
  emptyHint: document.getElementById('ggEmptyHint'),
  total: document.getElementById('ggTotalBadge'),
  search: document.getElementById('ggSearch'),
  sourceFilter: document.getElementById('ggSourceFilter'),
  sort: document.getElementById('ggSort'),
  favOnly: document.getElementById('ggFavOnly'),
  selectMode: document.getElementById('ggSelectMode'),
  batchBar: document.getElementById('ggBatchBar'),
  batchInfo: document.getElementById('ggBatchInfo'),
  loadMore: document.getElementById('ggLoadMore'),
  loadMoreBtn: document.getElementById('ggLoadMoreBtn'),
  libraryGroup: document.getElementById('ggLibraryGroup'),
  libraryList: document.getElementById('ggLibraryList'),
  categoryGroup: document.getElementById('ggCategoryGroup'),
  categoryList: document.getElementById('ggCategoryList'),
  tagGroup: document.getElementById('ggTagGroup'),
  tagCloud: document.getElementById('ggTagCloud'),
  storage: document.getElementById('ggStorage'),
  workCount: document.getElementById('ggWorkCount'),
  assetCount: document.getElementById('ggAssetCount'),
  promptCount: document.getElementById('ggPromptCount'),
  uploadBtn: document.getElementById('ggUploadBtn'),
  uploadFile: document.getElementById('ggUploadFile'),
  importFolder: document.getElementById('ggImportFolder'),
  newLibrary: document.getElementById('ggNewLibrary'),
  newCategory: document.getElementById('ggNewCategory'),
  lightbox: document.getElementById('ggLightbox'),
  lbImage: document.getElementById('ggLbImage'),
  lbTitle: document.getElementById('ggLbTitle'),
  lbPrompt: document.getElementById('ggLbPrompt'),
  lbMeta: document.getElementById('ggLbMeta'),
  picker: document.getElementById('ggLibraryPicker'),
  pickerList: document.getElementById('ggPickerList'),
  tbStatus: document.getElementById('tbStatus'),
};

const state = {
  tab: 'works',           // works | assets | prompts
  libraryId: '',
  categoryId: '',
  tag: '',
  tagExpanded: false,
  q: '',
  sourcePage: '',
  sort: 'new',
  favOnly: false,
  limit: 60,
  offset: 0,
  items: [],
  total: 0,
  libraries: [],
  selectMode: false,
  selected: new Set(),
  activeItem: null,
  prompts: [],
};

/* ---------- Shell tabs ---------- */
document.querySelectorAll('.gg-rail-item[data-tab]').forEach((btn) => {
  btn.addEventListener('click', () => switchTab(btn.dataset.tab));
});

function switchTab(tab) {
  state.tab = tab;
  state.offset = 0;
  state.items = [];
  state.selected.clear();
  document.querySelectorAll('.gg-rail-item[data-tab]').forEach((b) => b.classList.toggle('active', b.dataset.tab === tab));
  els.libraryGroup.hidden = tab !== 'assets';
  els.categoryGroup.hidden = tab !== 'assets' || !state.libraryId;
  els.tagGroup.hidden = tab !== 'assets';
  els.sourceFilter.hidden = tab !== 'works';
  els.importFolder.hidden = tab !== 'assets';
  els.uploadBtn.textContent = tab === 'assets' ? '上传素材' : (tab === 'prompts' ? '新建模板' : '上传素材');
  els.favOnly.hidden = tab === 'prompts';
  els.selectMode.hidden = tab === 'prompts';
  if (tab === 'works') loadWorks();
  else if (tab === 'assets') loadAssets();
  else loadPrompts();
}

/* ---------- Works ---------- */
async function loadWorks(append = false) {
  try {
    const qs = new URLSearchParams({
      limit: String(state.limit),
      offset: String(state.offset),
    });
    if (state.q) qs.set('q', state.q);
    if (state.sourcePage) qs.set('source_page', state.sourcePage);
    if (state.favOnly) qs.set('favorite', 'true');
    const res = await api.get(`/api/history?${qs}`);
    const items = res.items || [];
    if (state.sort === 'old') items.sort((a, b) => a.created_at - b.created_at);
    state.items = append ? [...state.items, ...items] : items;
    state.total = res.total || 0;
    renderWorks();
    els.loadMore.hidden = state.items.length >= state.total;
  } catch (err) {
    showToast(`加载作品失败：${err.message}`, 'err');
  }
}

function renderWorks() {
  const rows = state.items.filter((it) => it.output_blob_sha);
  els.total.textContent = String(state.total);
  els.workCount.textContent = String(state.total);
  els.empty.hidden = rows.length > 0;
  els.emptyHint.textContent = state.total > 0 && rows.length === 0
    ? `已有 ${state.total} 条生成记录，但都失败了（无输出图）。检查右上角「⚙ 上游与设置」里的渠道配置。`
    : '去任意页面生成一张图，作品会自动出现在这里。';

  els.grid.innerHTML = rows.map((it) => {
    const sel = state.selected.has(it.id);
    return `
      <div class="gg-card ${sel ? 'selected' : ''}" data-id="${esc(it.id)}">
        <img class="gg-card-img" src="${esc(it.thumb_url || it.url)}" alt="" loading="lazy">
        <div class="gg-card-badges">
          <span class="gg-pill">${esc(SOURCE_LABEL[it.source_page] || it.source_page || '')}</span>
          ${it.mode === 'edit' ? '<span class="gg-pill">重绘</span>' : ''}
        </div>
        <button type="button" class="gg-card-fav ${it.favorite ? 'on' : ''}" data-fav="${esc(it.id)}" title="收藏">★</button>
        ${state.selectMode ? `<span class="gg-card-check">${sel ? '✓' : ''}</span>` : ''}
        <div class="gg-card-body">
          <div class="gg-card-title">${esc(it.model || it.upstream_name || '未知模型')}</div>
          <div class="gg-card-sub">${esc(fmtTime(it.created_at))}${it.elapsed_ms ? ` · ${(it.elapsed_ms / 1000).toFixed(1)}s` : ''}</div>
        </div>
      </div>`;
  }).join('');

  bindCards();
}

/* ---------- Assets ---------- */
async function loadLibraries() {
  try {
    const res = await api.get('/api/libraries');
    state.libraries = res.items || [];
    els.assetCount.textContent = String(state.libraries.reduce((a, l) => a + (l.asset_count || 0), 0));
    renderLibraries();
  } catch (err) {
    showToast(`加载素材库失败：${err.message}`, 'err');
  }
}

function renderLibraries() {
  const totalAll = state.libraries.reduce((a, l) => a + (l.asset_count || 0), 0);
  els.libraryList.innerHTML = `
    <button type="button" class="gg-rail-sub ${state.libraryId === '' ? 'active' : ''}" data-lib="">
      <span class="gg-dot"></span><span>全部素材</span>
    </button>` +
    state.libraries.map((l) => `
      <button type="button" class="gg-rail-sub ${state.libraryId === l.id ? 'active' : ''}" data-lib="${esc(l.id)}">
        <span class="gg-dot"></span><span>${esc(l.name)}</span>
        <span class="gg-count" style="margin-left:auto">${l.asset_count || 0}</span>
      </button>`).join('');

  els.libraryList.querySelectorAll('[data-lib]').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.libraryId = btn.dataset.lib;
      state.categoryId = '';
      state.tag = '';
      state.offset = 0;
      renderLibraries();
      renderCategories();
      loadAssets();
    });
  });
  els.assetCount.textContent = String(totalAll);
}

function renderCategories() {
  const lib = state.libraries.find((l) => l.id === state.libraryId);
  const cats = lib?.categories || [];
  els.categoryGroup.hidden = state.tab !== 'assets' || !state.libraryId;
  if (!lib) { els.categoryList.innerHTML = ''; return; }
  els.categoryList.innerHTML = `
    <button type="button" class="gg-rail-sub ${state.categoryId === '' ? 'active' : ''}" data-cat="">
      <span class="gg-dot"></span><span>全部</span>
    </button>` +
    cats.map((c) => `
      <button type="button" class="gg-rail-sub ${state.categoryId === c.id ? 'active' : ''}" data-cat="${esc(c.id)}">
        <span class="gg-dot"></span><span>${esc(c.name)}</span>
        <span class="gg-count" style="margin-left:auto">${c.count || 0}</span>
      </button>`).join('');
  els.categoryList.querySelectorAll('[data-cat]').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.categoryId = btn.dataset.cat;
      state.offset = 0;
      renderCategories();
      loadAssets();
    });
  });
}

const TAG_LIMIT = 24;

async function loadTags() {
  try {
    const res = await api.get('/api/tags?limit=160');
    const tags = res.items || [];
    let shown = state.tagExpanded ? tags : tags.slice(0, TAG_LIMIT);
    if (state.tag && !shown.some((t) => t.name === state.tag)) {
      const cur = tags.find((t) => t.name === state.tag);
      if (cur) shown = [cur, ...shown];
    }
    const rest = tags.length - shown.length;
    const moreBtn = (rest > 0 || state.tagExpanded)
      ? `<button type="button" class="gg-tag-chip more" data-tag-more>${state.tagExpanded ? '收起' : `+${rest}`}</button>`
      : '';
    els.tagCloud.innerHTML = shown.map((t) => `
      <button type="button" class="gg-tag-chip ${state.tag === t.name ? 'active' : ''}" data-tag="${esc(t.name)}">${esc(t.name)} <span style="opacity:.6">${t.count ?? ''}</span></button>`).join('') + moreBtn;
    els.tagCloud.querySelectorAll('[data-tag]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.tag = state.tag === btn.dataset.tag ? '' : btn.dataset.tag;
        state.offset = 0;
        loadTags();
        loadAssets();
      });
    });
    els.tagCloud.querySelector('[data-tag-more]')?.addEventListener('click', () => {
      state.tagExpanded = !state.tagExpanded;
      loadTags();
    });
  } catch (_) {}
}

async function loadAssets(append = false) {
  if (!state.libraries.length) await loadLibraries();
  try {
    const qs = new URLSearchParams({ limit: String(state.limit), offset: String(state.offset) });
    if (state.libraryId) qs.set('library_id', state.libraryId);
    if (state.categoryId) qs.set('category_id', state.categoryId);
    if (state.tag) qs.set('tag', state.tag);
    if (state.q) qs.set('q', state.q);
    const res = await api.get(`/api/assets?${qs}`);
    const items = res.items || [];
    state.items = append ? [...state.items, ...items] : items;
    state.total = res.total || 0;
    renderAssets();
    els.loadMore.hidden = state.items.length >= state.total;
    loadTags();
  } catch (err) {
    showToast(`加载素材失败：${err.message}`, 'err');
  }
}

const FACET_LABEL = {
  garment: '服装', pose: '姿势', person: '人物', scene: '场景',
  prop: '道具 / 贴纸', prompt: '提示词', general: '通用',
};

/** 纯文本素材（场景描述、贴纸提示词等）用「提示词卡」呈现，而不是把长文本直接铺满 */
function promptCardMedia(it) {
  const raw = String(it.text_content || '').replace(/\s+/g, ' ').trim();
  const isEn = raw.length > 0 && !/[\u4e00-\u9fa5]/.test(raw.slice(0, 120));
  const snippet = raw.length > 210 ? `${raw.slice(0, 210).trim()}…` : raw;
  return `
    <div class="gg-card-img prompt">
      <div class="gg-prompt-kicker">
        <span class="gg-prompt-badge">提示词</span>
        <span>${esc(FACET_LABEL[it.facet] || '文本')}</span>
      </div>
      <p class="gg-prompt-text${isEn ? ' en' : ''}">${esc(snippet || '（空提示词）')}</p>
      <span class="gg-prompt-more">点击查看全文</span>
    </div>`;
}

function renderAssets() {
  els.total.textContent = String(state.total);
  els.empty.hidden = state.items.length > 0;
  els.emptyHint.textContent = '上传图片，或从本机目录批量导入素材。';

  els.grid.innerHTML = state.items.map((it) => {
    const sel = state.selected.has(it.id);
    const isText = it.kind === 'text';
    const media = isText ? promptCardMedia(it) : `<img class="gg-card-img" src="${esc(it.thumb_url || it.url)}" alt="" loading="lazy">`;
    // 分类优先；没有分类时退回 facet 的中文名（facet 是英文枚举，直接显示对用户没意义）
    const cats = (it.category_names || []).filter(Boolean);
    const badges = (cats.length ? cats : [FACET_LABEL[it.facet] || '']).filter(Boolean).slice(0, 2)
      .map((b) => `<span class="gg-pill">${esc(b)}</span>`).join('');
    return `
      <div class="gg-card ${sel ? 'selected' : ''}" data-id="${esc(it.id)}">
        ${media}
        <div class="gg-card-badges">${badges}</div>
        ${state.selectMode ? `<span class="gg-card-check">${sel ? '✓' : ''}</span>` : ''}
        <div class="gg-card-body">
          <div class="gg-card-title">${esc(prettyTitle(it.title) || '未命名')}</div>
          <div class="gg-card-sub">${esc(it.library_name || '')}${it.tags?.length ? ` · ${esc(it.tags.slice(0, 3).join(' '))}` : ''}</div>
        </div>
      </div>`;
  }).join('');

  bindCards();
}

/* ---------- Prompts ---------- */
async function loadPrompts() {
  try {
    const res = await api.get('/api/prompts?limit=200');
    state.prompts = res.items || [];
    els.promptCount.textContent = String(state.prompts.length);
    els.total.textContent = String(state.prompts.length);
    els.empty.hidden = state.prompts.length > 0;
    els.emptyHint.textContent = '新建一条提示词模板，在画布与面板里可直接复用。';
    els.grid.innerHTML = state.prompts.map((p) => `
      <div class="gg-card" data-prompt="${esc(p.id)}">
        <div class="gg-card-img text">${esc((p.body || '').slice(0, 260))}</div>
        <div class="gg-card-badges">
          <span class="gg-pill">${esc(p.kind || 'image')}</span>
          ${p.category ? `<span class="gg-pill">${esc(p.category)}</span>` : ''}
        </div>
        <div class="gg-card-body">
          <div class="gg-card-title">${esc(p.title || '未命名模板')}</div>
          <div class="gg-card-sub">${esc(fmtTime(p.updated_at || p.created_at))}</div>
        </div>
      </div>`).join('');
    els.grid.querySelectorAll('[data-prompt]').forEach((card) => {
      card.addEventListener('click', () => openPromptEditor(card.dataset.prompt));
    });
    els.loadMore.hidden = true;
  } catch (err) {
    showToast(`加载模板失败：${err.message}`, 'err');
  }
}

async function openPromptEditor(promptId) {
  const isNew = !promptId;
  const cur = isNew ? { title: '', body: '', kind: 'image', category: '', tags: [] } : state.prompts.find((p) => p.id === promptId);
  if (!cur) return;
  const title = window.prompt('模板标题：', cur.title || '');
  if (title === null) return;
  const body = window.prompt('模板正文（支持 {{变量|默认值}}）：', cur.body || '');
  if (body === null) return;
  const category = window.prompt('分类（可留空）：', cur.category || '') ?? cur.category;
  try {
    if (isNew) {
      await api.post('/api/prompts', { title: title || '未命名模板', body, kind: cur.kind, category });
      showToast('模板已创建', 'ok');
    } else {
      await api.patch(`/api/prompts/${promptId}`, { title: title || cur.title, body, category });
      showToast('模板已保存', 'ok');
    }
    loadPrompts();
  } catch (err) {
    showToast(err.message, 'err');
  }
}

/* ---------- Card binding ---------- */
function bindCards() {
  els.grid.querySelectorAll('.gg-card').forEach((card) => {
    const id = card.dataset.id;
    if (!id) return;
    card.addEventListener('click', (evt) => {
      if (evt.target.closest('[data-fav]')) return;
      if (state.selectMode) {
        toggleSelect(id);
        return;
      }
      const item = state.items.find((x) => x.id === id);
      if (item) openLightbox(item);
    });
  });
  els.grid.querySelectorAll('[data-fav]').forEach((btn) => {
    btn.addEventListener('click', async (evt) => {
      evt.stopPropagation();
      try {
        await api.post(`/api/history/${btn.dataset.fav}/favorite`, {});
        const it = state.items.find((x) => x.id === btn.dataset.fav);
        if (it) it.favorite = !it.favorite;
        btn.classList.toggle('on', !!it?.favorite);
      } catch (err) {
        showToast(err.message, 'err');
      }
    });
  });
}

function toggleSelect(id) {
  if (state.selected.has(id)) state.selected.delete(id);
  else state.selected.add(id);
  els.batchInfo.textContent = `已选 ${state.selected.size} 项`;
  if (state.tab === 'works') renderWorks(); else renderAssets();
}

/* ---------- Lightbox ---------- */
function openLightbox(item) {
  state.activeItem = item;
  const isHistory = state.tab === 'works';
  const isText = item.kind === 'text';

  if (isText) {
    els.lbImage.src = '';
    els.lbImage.style.display = 'none';
    els.lbPrompt.textContent = item.text_content || '';
  } else {
    els.lbImage.src = item.preview_url || item.url || '';
    els.lbImage.style.display = '';
    els.lbPrompt.textContent = item.prompt || item.description || '';
  }
  els.lbTitle.textContent = prettyTitle(item.title) || item.model || (isHistory ? '生成作品' : '素材');
  const rows = [];
  if (isHistory) {
    rows.push(['来源', SOURCE_LABEL[item.source_page] || item.source_page || '—']);
    rows.push(['上游', item.upstream_name || '—']);
    rows.push(['模型', item.model || '—']);
    rows.push(['模式', item.mode === 'edit' ? '图生图' : '文生图']);
    rows.push(['尺寸', item.size || '—']);
    rows.push(['比例', item.ratio || '—']);
    if (item.elapsed_ms) rows.push(['耗时', `${(item.elapsed_ms / 1000).toFixed(1)} s`]);
    rows.push(['时间', fmtTime(item.created_at)]);
  } else {
    rows.push(['素材库', item.library_name || '—']);
    rows.push(['分类', (item.category_names || []).join('、') || '—']);
    rows.push(['标签', (item.tags || []).join('、') || '—']);
    rows.push(['类型', item.kind || 'image']);
    if (item.blob_bytes) rows.push(['大小', fmtBytes(item.blob_bytes)]);
    rows.push(['时间', fmtTime(item.created_at)]);
  }
  els.lbMeta.innerHTML = rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('');

  const lb = {
    toCanvas: document.getElementById('ggLbToCanvas'),
    toEditor: document.getElementById('ggLbToEditor'),
    promote: document.getElementById('ggLbPromote'),
    organize: document.getElementById('ggLbOrganize'),
    download: document.getElementById('ggLbDownload'),
    fav: document.getElementById('ggLbFav'),
    del: document.getElementById('ggLbDelete'),
  };
  const sha = isHistory ? item.output_blob_sha : item.blob_sha;
  const url = isHistory ? item.url : (item.url || '');
  lb.toCanvas.hidden = !sha;
  lb.toEditor.hidden = !sha;
  lb.promote.hidden = !isHistory;
  lb.organize.hidden = isHistory;
  lb.fav.hidden = !isHistory;
  lb.download.href = url || '#';
  lb.download.hidden = !url;

  lb.toCanvas.onclick = () => { location.href = `/pages/canvas/?blob=${encodeURIComponent(sha)}`; };
  lb.toEditor.onclick = () => { location.href = `/pages/editor/?blob=${encodeURIComponent(sha)}`; };
  lb.promote.onclick = () => pickLibrary((libId) => promote(item.id, libId));
  lb.organize.onclick = () => organizeAsset(item);
  lb.fav.onclick = async () => {
    try {
      const res = await api.post(`/api/history/${item.id}/favorite`, {});
      item.favorite = res.item.favorite;
      lb.fav.textContent = item.favorite ? '★ 已收藏' : '⭐ 收藏';
      loadWorks();
    } catch (err) { showToast(err.message, 'err'); }
  };
  lb.fav.textContent = item.favorite ? '★ 已收藏' : '⭐ 收藏';
  lb.del.onclick = async () => {
    if (!confirm('确定删除该条目？')) return;
    try {
      if (isHistory) await api.del(`/api/history/${item.id}`);
      else await api.post('/api/assets/delete', { ids: [item.id] });
      closeLightbox();
      if (isHistory) loadWorks(); else loadAssets();
      showToast('已删除', 'ok');
    } catch (err) { showToast(err.message, 'err'); }
  };

  els.lightbox.hidden = false;
}

async function organizeAsset(item) {
  const categories = window.prompt('分类（多个用逗号分隔，可留空）：', (item.category_names || []).join(', '));
  if (categories === null) return;
  const tags = window.prompt('标签（多个用逗号分隔，可留空）：', (item.tags || []).join(', '));
  if (tags === null) return;
  const split = (value) => value.split(/[,，]/).map((part) => part.trim()).filter(Boolean);
  try {
    const res = await api.patch(`/api/assets/${item.id}`, { categories: split(categories), tags: split(tags) });
    Object.assign(item, res.item);
    openLightbox(item);
    loadLibraries();
    loadTags();
    loadAssets();
    showToast('分类和标签已保存', 'ok');
  } catch (err) { showToast(err.message, 'err'); }
}

function closeLightbox() {
  els.lightbox.hidden = true;
  state.activeItem = null;
}

document.getElementById('ggLbClose').addEventListener('click', closeLightbox);
els.lightbox.addEventListener('click', (e) => { if (e.target === els.lightbox) closeLightbox(); });
window.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !els.lightbox.hidden) closeLightbox(); });

/* ---------- Library picker ---------- */
function pickLibrary(onPick) {
  if (!state.libraries.length) {
    showToast('请先新建一个素材库', 'err');
    return;
  }
  els.pickerList.innerHTML = state.libraries.map((l) => `
    <div class="gg-picker-item" data-lib="${esc(l.id)}">
      <span>📚</span><span>${esc(l.name)}</span>
      <span style="margin-left:auto;color:var(--ink-3);font-size:11px">${l.asset_count || 0}</span>
    </div>`).join('');
  els.pickerList.querySelectorAll('[data-lib]').forEach((row) => {
    row.addEventListener('click', () => {
      els.picker.hidden = true;
      onPick(row.dataset.lib);
    });
  });
  els.picker.hidden = false;
}
document.getElementById('ggPickerCancel').addEventListener('click', () => { els.picker.hidden = true; });

async function promote(historyId, libraryId) {
  try {
    await api.post(`/api/history/${historyId}/promote`, { library_id: libraryId });
    showToast('已存入素材库', 'ok');
    closeLightbox();
    loadLibraries();
  } catch (err) {
    showToast(err.message, 'err');
  }
}

/* ---------- Toolbar wiring ---------- */
els.search.addEventListener('input', debounce(() => {
  state.q = els.search.value.trim();
  state.offset = 0;
  if (state.tab === 'works') loadWorks();
  else if (state.tab === 'assets') loadAssets();
}, 300));

els.sourceFilter.addEventListener('change', () => {
  state.sourcePage = els.sourceFilter.value;
  state.offset = 0;
  loadWorks();
});

els.sort.addEventListener('change', () => {
  state.sort = els.sort.value;
  state.offset = 0;
  if (state.tab === 'works') loadWorks();
});

els.favOnly.addEventListener('click', () => {
  state.favOnly = !state.favOnly;
  els.favOnly.classList.toggle('primary', state.favOnly);
  els.favOnly.textContent = state.favOnly ? '★ 仅收藏' : '⭐ 仅收藏';
  state.offset = 0;
  loadWorks();
});

els.selectMode.addEventListener('click', () => {
  state.selectMode = !state.selectMode;
  state.selected.clear();
  els.selectMode.classList.toggle('primary', state.selectMode);
  els.batchBar.hidden = !state.selectMode;
  els.batchInfo.textContent = '已选 0 项';
  if (state.tab === 'works') renderWorks(); else renderAssets();
});

document.getElementById('ggBatchCancel').addEventListener('click', () => {
  state.selectMode = false;
  state.selected.clear();
  els.selectMode.classList.remove('primary');
  els.batchBar.hidden = true;
  if (state.tab === 'works') renderWorks(); else renderAssets();
});

document.getElementById('ggBatchZip').addEventListener('click', async () => {
  const ids = [...state.selected];
  if (!ids.length) return showToast('请先选择项目', 'err');
  try {
    let shas = [];
    if (state.tab === 'works') {
      shas = ids.map((id) => state.items.find((x) => x.id === id)?.output_blob_sha).filter(Boolean);
    } else {
      shas = ids.map((id) => state.items.find((x) => x.id === id)?.blob_sha).filter(Boolean);
    }
    const resp = await api.post('/api/history/zip', { blob_shas: shas }, { raw: true });
    const blob = await resp.blob();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'canvas-workbench-export.zip';
    a.click();
    URL.revokeObjectURL(a.href);
  } catch (err) {
    showToast(err.message, 'err');
  }
});

document.getElementById('ggBatchDelete').addEventListener('click', async () => {
  const ids = [...state.selected];
  if (!ids.length) return showToast('请先选择项目', 'err');
  if (!confirm(`确定删除选中的 ${ids.length} 项？`)) return;
  try {
    if (state.tab === 'works') {
      for (const id of ids) await api.del(`/api/history/${id}`);
    } else {
      await api.post('/api/assets/delete', { ids });
    }
    state.selected.clear();
    els.batchInfo.textContent = '已选 0 项';
    if (state.tab === 'works') loadWorks(); else loadAssets();
    showToast('已删除', 'ok');
  } catch (err) {
    showToast(err.message, 'err');
  }
});

els.loadMoreBtn.addEventListener('click', () => {
  state.offset += state.limit;
  if (state.tab === 'works') loadWorks(true);
  else if (state.tab === 'assets') loadAssets(true);
});

els.uploadBtn.addEventListener('click', () => {
  if (state.tab === 'prompts') { openPromptEditor(null); return; }
  els.uploadFile.click();
});

els.uploadFile.addEventListener('change', async (e) => {
  const files = Array.from(e.target.files || []);
  e.target.value = '';
  if (!files.length) return;
  if (!state.libraries.length) {
    showToast('请先新建一个素材库', 'err');
    return;
  }
  const doUpload = async (libId) => {
    let ok = 0;
    for (const f of files) {
      try {
        const fd = new FormData();
        fd.append('file', f);
        fd.append('library_id', libId);
        fd.append('title', f.name.replace(/\.[^.]+$/, ''));
        if (state.categoryId) {
          const lib = state.libraries.find((l) => l.id === libId);
          const cat = lib?.categories?.find((c) => c.id === state.categoryId);
          if (cat) fd.append('categories', cat.name);
        }
        await api.upload('/api/assets/upload', fd);
        ok += 1;
      } catch (err) {
        showToast(`${f.name}: ${err.message}`, 'err');
      }
    }
    showToast(`已上传 ${ok}/${files.length} 个素材`, 'ok');
    loadLibraries();
    loadAssets();
  };
  if (state.libraryId) doUpload(state.libraryId);
  else pickLibrary(doUpload);
});

els.importFolder.addEventListener('click', async () => {
  if (!state.libraries.length) return showToast('请先新建一个素材库', 'err');
  const run = async (libId) => {
    const folder = window.prompt('输入本机目录的绝对路径（子文件夹名会自动作为分类名）：', '');
    if (!folder) return;
    try {
      const res = await api.post(`/api/libraries/${libId}/import-folder`, {
        folder_path: folder,
        category_from_subfolder: true,
        extra_tags: [],
        max_files: 2000,
      });
      showToast(`导入完成：新增 ${res.imported}，跳过 ${res.skipped}`, 'ok');
      loadLibraries();
      loadAssets();
    } catch (err) {
      showToast(err.message, 'err');
    }
  };
  if (state.libraryId) run(state.libraryId);
  else pickLibrary(run);
});

els.newLibrary.addEventListener('click', async () => {
  const name = window.prompt('新素材库名称：', '');
  if (!name) return;
  const facet = window.prompt('类型（general / costume / pose / prop / scene / prompt）：', 'general') || 'general';
  try {
    await api.post('/api/libraries', { name, facet });
    showToast('素材库已创建', 'ok');
    loadLibraries();
  } catch (err) {
    showToast(err.message, 'err');
  }
});

els.newCategory.addEventListener('click', async () => {
  if (!state.libraryId) return showToast('请先选择一个素材库', 'err');
  const name = window.prompt('新分类名称：', '');
  if (!name) return;
  try {
    await api.post(`/api/libraries/${state.libraryId}/categories`, { name });
    showToast('分类已创建', 'ok');
    loadLibraries().then(renderCategories);
  } catch (err) {
    showToast(err.message, 'err');
  }
});

document.getElementById('ggOpenSettings').addEventListener('click', () => {
  window.dispatchEvent(new CustomEvent('cw:open-settings', { detail: { tab: 'storage' } }));
});

/* ---------- Storage stats ---------- */
async function loadStorage() {
  try {
    const s = await api.get('/api/storage/stats');
    els.storage.innerHTML = `
      <div>图片 ${s.blob_count} 张 · ${fmtBytes(s.blob_bytes)}</div>
      <div>素材 ${s.assets_count} · 作品 ${s.history_count}</div>
      <div>数据库 ${fmtBytes(s.db_bytes)}</div>
      <div title="${esc(s.db_path)}">${esc(s.data_home)}</div>`;
  } catch (err) {
    els.storage.textContent = `统计不可用：${err.message}`;
  }
}

/* ---------- Init ---------- */
(async () => {
  const qs = new URLSearchParams(location.search);
  const deepLib = qs.get('library') || '';
  if (deepLib) {
    state.libraryId = deepLib;
    state.categoryId = '';
    state.offset = 0;
  }
  await loadLibraries();
  if (deepLib) renderCategories();
  await loadStorage();
  // fill the rail prompt counter without switching tabs
  api.get('/api/prompts?limit=200')
    .then((res) => { els.promptCount.textContent = String((res.items || []).length); })
    .catch(() => {});
  switchTab(qs.get('tab') || (deepLib ? 'assets' : 'works'));
  window.addEventListener('cw:storage-changed', loadStorage);
})();
