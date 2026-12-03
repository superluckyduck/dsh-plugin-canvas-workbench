/* Page 2: Panel Studio (面板生图) */
import { initAppShell } from '/shared/app-shell.js';
import { api, debounce, describeError, errorDetailHtml, esc, fmtTime, prettyTitle, showToast } from '/shared/api.js';
import { mountUpstreamPicker } from '/shared/upstream-picker.js';

initAppShell('panel', { toolbarHtml: '<span class="badge" id="tbStatus">就绪</span>' });

const picker = mountUpstreamPicker(document.getElementById('pnUpstreamMount'));

const $ = (id) => document.getElementById(id);

const els = {
  title: $('pnTitle'),
  copy: $('pnCopy'),
  examples: $('pnCopyExamples'),
  polishBtn: $('pnPolishBtn'),
  splitBtn: $('pnSplitBtn'),
  analyseBtn: $('pnAnalyseBtn'),
  undoBtn: $('pnUndoBtn'),
  analyseModal: $('pnAnalyseModal'),
  analyseClose: $('pnAnalyseClose'),
  analyseLog: $('pnAnalyseLog'),
  analyseInput: $('pnAnalyseInput'),
  analyseSend: $('pnAnalyseSend'),
  analyseReset: $('pnAnalyseReset'),
  mode: $('pnMode'),
  ratio: $('pnRatio'),
  extra: $('pnExtra'),
  refList: $('pnRefList'),
  refCount: $('pnRefCount'),
  refFromLib: $('pnRefFromLib'),
  refUpload: $('pnRefUpload'),
  refFile: $('pnRefFile'),
  count: $('pnCount'),
  generateBtn: $('pnGenerateBtn'),
  configSummary: $('pnConfigSummary'),
  saveDraftBtn: $('pnSaveDraftBtn'),
  promptToggle: $('pnPromptToggle'),
  promptBox: $('pnPromptBox'),
  promptPreview: $('pnPromptPreview'),
  composeBtn: $('pnComposeBtn'),
  copyPrompt: $('pnCopyPrompt'),
  clearResults: $('pnClearResults'),
  zipBtn: $('pnZipBtn'),
  results: $('pnResults'),
  jobBadge: $('pnJobBadge'),
  jobHint: $('pnJobHint'),
  tbStatus: $('tbStatus'),
  // library modal
  libModal: $('pnLibModal'),
  libClose: $('pnLibClose'),
  libTabs: $('pnLibTabs'),
  libSearch: $('pnLibSearch'),
  libCategory: $('pnLibCategory'),
  libTag: $('pnLibTag'),
  libGrid: $('pnLibGrid'),
  libDone: $('pnLibDone'),
  libLoadMore: $('pnLibLoadMore'),
  libSel: $('pnLibSel'),
};

const PICKERS = {
  style: { pick: $('pnStylePick'), panel: $('pnStylePanel'), list: $('pnStyleList'), search: $('pnStyleSearch'), value: $('pnStyleValue'), desc: $('pnStyleDesc'), count: $('pnStyleCount'), field: 'styles', empty: '不指定风格' },
  layout: { pick: $('pnLayoutPick'), panel: $('pnLayoutPanel'), list: $('pnLayoutList'), search: $('pnLayoutSearch'), value: $('pnLayoutValue'), desc: $('pnLayoutDesc'), count: $('pnLayoutCount'), field: 'layouts', empty: '不指定版式' },
  color: { pick: $('pnColorPick'), panel: $('pnColorPanel'), list: $('pnColorList'), search: $('pnColorSearch'), value: $('pnColorValue'), desc: $('pnColorDesc'), count: $('pnColorCount'), field: 'colors', empty: '不指定配色' },
};

const state = {
  catalog: { styles: [], layouts: [], colors: [] },
  pick: { style: '', layout: '', color: '' },
  mode: 'graphic-text',
  ratio: '3:4',
  refs: [],
  composing: false,
  prompt: '',
  promptLocked: false,
  results: [],
  // One shared poller drives every in-flight batch, so a second click never
  // cancels the first batch's progress. Keyed by batch_id.
  batches: new Map(),
  jobsTimer: null,
  submitSeq: 0,
  lib: { open: false, libraryId: '', categoryId: '', tag: '', q: '', offset: 0, items: [], chosen: new Map(), libraries: [], tags: [], loading: false, hasMore: true, requestId: 0 },
  samples: { total: 0, have: 0, missing: 0, running: false },
  samplesTimer: null,
};

/* ================= catalog & pickers ================= */

const MODE_LABEL = { 'graphic-text': '图文卡片', photo: '摄影/插画' };

function catalogItem(kind, id) {
  if (!id) return null;
  return (state.catalog[PICKERS[kind].field] || []).find((it) => it.id === id) || null;
}

function itemTitle(kind, it) {
  if (kind === 'style') return `${it.id} · ${it.name_en || it.id}`;
  if (kind === 'layout') return `${it.id} · ${it.title || it.id}`;
  return `${it.id} · ${it.name || it.id}`;
}

function itemSub(kind, it) {
  if (kind === 'style') return [it.group_name, it.ref].filter(Boolean).join(' · ');
  if (kind === 'layout') return it.group_name || it.group || '';
  return it.group || '';
}

function itemDesc(kind, it) {
  if (kind === 'style') {
    const f = Array.isArray(it.features) ? it.features.join('、') : (it.features || '');
    return [it.group_name, f, it.ref].filter(Boolean).join(' · ').slice(0, 220);
  }
  if (kind === 'layout') return (it.prompt || '').slice(0, 220);
  return (it.prompt || '').slice(0, 220);
}

async function loadCatalog() {
  try {
    const cat = await api.get('/api/catalog');
    state.catalog = { styles: cat.styles || [], layouts: cat.layouts || [], colors: cat.colors || [] };
    Object.entries(PICKERS).forEach(([kind, ui]) => {
      const total = (state.catalog[ui.field] || []).length;
      ui.count.textContent = total ? `${total} 项` : '';
      renderPicker(kind);
    });
    loadSamples();
  } catch (err) {
    showToast(`目录加载失败：${err.message}`, 'err');
  }
}

function renderPicker(kind) {
  const ui = PICKERS[kind];
  const q = (ui.search.value || '').trim().toLowerCase();
  const items = (state.catalog[ui.field] || []).filter((it) => {
    if (!q) return true;
    return `${it.id} ${it.name_en || ''} ${it.name || ''} ${it.title || ''} ${it.group_name || ''} ${it.ref || ''} ${it.prompt || ''}`
      .toLowerCase().includes(q);
  });

  if (!items.length) {
    ui.list.innerHTML = '<div class="pn-picker-empty">没有匹配项</div>';
    return;
  }

  const groups = new Map();
  items.forEach((it) => {
    const g = it.group_name || it.group || '其他';
    if (!groups.has(g)) groups.set(g, []);
    groups.get(g).push(it);
  });

  const html = [];
  groups.forEach((arr, g) => {
    html.push(`<div class="pn-picker-group">${esc(g)} · ${arr.length}</div>`);
    arr.forEach((it) => {
      const on = state.pick[kind] === it.id ? ' on' : '';
      const sub = itemSub(kind, it);
      const thumb = it.img_url
        ? `<img src="${esc(it.img_url)}" alt="" loading="lazy" decoding="async">`
        : '';
      html.push(
        `<button type="button" class="pn-picker-item${on}" data-kind="${kind}" data-id="${esc(it.id)}">`
          + `<span class="pn-picker-thumb">${thumb}</span>`
          + `<span class="pn-picker-text"><b>${esc(itemTitle(kind, it))}</b>`
          + (sub ? `<i>${esc(sub)}</i>` : '')
          + '</span></button>',
      );
    });
  });
  html.push(`<button type="button" class="pn-picker-item pn-picker-none" data-kind="${kind}" data-id="">— ${ui.empty} —</button>`);
  ui.list.innerHTML = html.join('');
}

function closePickers(except = '') {
  Object.entries(PICKERS).forEach(([kind, ui]) => {
    if (kind === except) return;
    ui.panel.hidden = true;
    ui.pick.classList.remove('on');
  });
}

function setPickThumb(ui, it) {
  let box = ui.pick.querySelector('.pn-pick-thumb');
  if (!box) {
    box = document.createElement('span');
    box.className = 'pn-pick-thumb';
    ui.pick.insertBefore(box, ui.pick.firstChild);
  }
  const url = it && it.img_url ? it.img_url : '';
  box.innerHTML = url ? `<img src="${esc(url)}" alt="" loading="lazy" decoding="async">` : '';
  box.classList.toggle('empty', !url);
}

async function loadSamples() {
  try {
    const s = await api.get('/api/catalog/samples');
    state.samples = {
      total: s.total || 0,
      have: s.have || 0,
      missing: s.missing || 0,
      running: !!s.running,
      byKind: s.by_kind || {},
    };
    updateSampleLabels();
    if (state.samples.missing > 0) {
      Object.entries(PICKERS).forEach(([kind, ui]) => {
        if (!ui.panel.hidden) renderPicker(kind);
      });
      clearTimeout(state.samplesTimer);
      state.samplesTimer = setTimeout(loadSamples, 4000);
    }
  } catch (err) {
    /* previews are best-effort; never block the composer */
  }
}

function updateSampleLabels() {
  Object.entries(PICKERS).forEach(([kind, ui]) => {
    const total = (state.catalog[ui.field] || []).length;
    if (!total) {
      ui.count.textContent = '';
      return;
    }
    const k = state.samples.byKind[kind] || {};
    const label = k.total && k.have < k.total ? ` · 图 ${k.have}/${k.total}` : '';
    ui.count.textContent = `${total} 项${label}`;
  });
}

function setPick(kind, id) {
  const ui = PICKERS[kind];
  state.pick[kind] = id || '';
  const it = catalogItem(kind, id);
  ui.value.textContent = it ? itemTitle(kind, it) : ui.empty;
  ui.value.classList.toggle('empty', !it);
  ui.desc.textContent = it ? itemDesc(kind, it) : '';
  setPickThumb(ui, it);
  ui.panel.hidden = true;
  ui.pick.classList.remove('on');
  renderPicker(kind);
  updateSummary();
  composePrompt();
}

Object.entries(PICKERS).forEach(([kind, ui]) => {
  ui.pick.addEventListener('click', () => {
    const willOpen = ui.panel.hidden;
    closePickers(kind);
    ui.panel.hidden = !willOpen;
    ui.pick.classList.toggle('on', willOpen);
    if (willOpen) {
      ui.search.value = '';
      renderPicker(kind);
      loadSamples();
      ui.search.focus();
      ui.panel.scrollIntoView({ block: 'nearest' });
    }
  });
  ui.search.addEventListener('input', () => renderPicker(kind));
  ui.list.addEventListener('click', (e) => {
    const btn = e.target.closest('.pn-picker-item');
    if (!btn) return;
    setPick(btn.dataset.kind, btn.dataset.id);
  });
});

document.addEventListener('click', (e) => {
  if (!e.target.closest('.pn-picker') && !e.target.closest('.pn-pick')) closePickers();
});

/* ================= segmented controls ================= */

els.mode.addEventListener('click', (e) => {
  const btn = e.target.closest('.pn-seg-btn');
  if (!btn) return;
  els.mode.querySelectorAll('.pn-seg-btn').forEach((b) => b.classList.toggle('on', b === btn));
  state.mode = btn.dataset.mode;
  updateSummary();
  composePrompt();
});

els.ratio.addEventListener('click', (e) => {
  const btn = e.target.closest('.pn-seg-btn');
  if (!btn) return;
  els.ratio.querySelectorAll('.pn-seg-btn').forEach((b) => b.classList.toggle('on', b === btn));
  state.ratio = btn.dataset.ratio;
  updateSummary();
  composePrompt();
});

function updateSummary() {
  const bits = [state.ratio, MODE_LABEL[state.mode] || ''];
  const s = catalogItem('style', state.pick.style);
  const l = catalogItem('layout', state.pick.layout);
  const c = catalogItem('color', state.pick.color);
  if (s) bits.push(s.id);
  if (l) bits.push(l.id);
  if (c) bits.push(c.id);
  if (state.refs.length) bits.push(`参考图 ${state.refs.length}`);
  els.configSummary.textContent = bits.filter(Boolean).join(' · ');
}

/* ================= prompt composition ================= */

// 分析回填后锁住提示词：改标题/正文不会冲掉它，只有「重新组合」会解锁重算。
function setPromptLocked(locked) {
  state.promptLocked = locked;
  const box = els.promptBox;
  if (!box) return;
  box.classList.toggle('locked', locked);
  const hint = $('pnPromptLockHint');
  if (hint) hint.hidden = !locked;
  if (els.composeBtn) els.composeBtn.textContent = locked ? '↻ 重新组合（覆盖分析提示词）' : '↻ 重新组合';
}

const composePrompt = debounce(async () => {
  if (state.composing) return;
  const copy = els.copy.value.trim();
  const title = els.title.value.trim();
  if (!copy && !title) {
    state.prompt = '';
    els.promptPreview.value = '';
    els.promptPreview.placeholder = '填写左侧内容后自动组合提示词…';
    setPromptLocked(false);
    return;
  }
  // 分析回填的提示词是联网检索后写成的，比模板拼装丰富得多。锁定期间改标题/正文
  // 不覆盖它，只有用户主动点「重新组合」才用左侧内容重算，避免辛苦攒的提示词被冲掉。
  if (state.promptLocked) return;
  state.composing = true;
  try {
    const res = await api.post('/api/panel/compose', {
      copy_text: copy,
      title,
      style_id: state.pick.style,
      layout_id: state.pick.layout,
      color_id: state.pick.color,
      mode: state.mode,
      ratio: state.ratio,
      extra_instructions: els.extra.value.trim(),
      has_reference: state.refs.length > 0,
    });
    state.prompt = res.prompt || '';
    els.promptPreview.value = state.prompt;
    // A previous attempt may have parked its error in the placeholder; clear it
    // so the box does not keep claiming failure after a successful recompose.
    els.promptPreview.placeholder = '填写左侧内容后自动组合提示词…';
  } catch (err) {
    els.promptPreview.placeholder = `提示词组合失败：${err.message}`;
  } finally {
    state.composing = false;
  }
}, 320);

els.examples.addEventListener('click', (e) => {
  const chip = e.target.closest('.pn-chip');
  if (!chip) return;
  pushUndo('套用示例');
  els.copy.value = chip.dataset.ex || '';
  composePrompt();
});

els.polishBtn.addEventListener('click', async () => {
  const text = els.copy.value.trim();
  if (!text) return showToast('请先输入文案', 'err');
  els.polishBtn.disabled = true;
  els.polishBtn.textContent = '润色中…';
  try {
    // 把已选的画风/版式/配色/参考图一起传过去：润色要贴着这张图改，
    // 否则重写出来的文案和画面风格、版式容量都对不上。
    // 文案由 DSH 自己的模型生成（设置 → 全局生成参数里选的模型）。
    const res = await api.post('/api/polish', {
      prompt: text,
      title: els.title.value.trim(),
      style_id: state.pick.style,
      layout_id: state.pick.layout,
      color_id: state.pick.color,
      mode: state.mode,
      ratio: state.ratio,
      extra: els.extra.value.trim(),
      ref_count: state.refs.length,
    });
    pushUndo('润色文案');
    els.copy.value = res.polished;
    composePrompt();
    const used = (res.used_selection || []).length;
    showToast(
      used ? `已按当前画风/版式润色（${used} 项设定），可按 Ctrl+Z 撤回` : '文案已润色，可按 Ctrl+Z 撤回',
      'ok',
    );
  } catch (err) {
    const d = describeError(err);
    showToast(err.shortMessage || d.message, 'err');
  } finally {
    els.polishBtn.disabled = false;
    els.polishBtn.textContent = '✨ 润色文案';
  }
});

els.splitBtn.addEventListener('click', splitAndGenerate);

async function splitAndGenerate() {
  const text = els.copy.value.trim();
  if (!text) return showToast('请先粘贴文案', 'err');
  try {
    const res = await api.post('/api/panel/split', { text, max_cards: 12 });
    const cards = res.cards || [];
    if (!cards.length) return showToast('未能拆分出分镜', 'err');
    const items = [];
    for (const c of cards) {
      const composed = await api.post('/api/panel/compose', {
        copy_text: c.copy,
        title: c.title,
        style_id: state.pick.style,
        layout_id: state.pick.layout,
        color_id: state.pick.color,
        mode: state.mode,
        ratio: state.ratio,
        extra_instructions: els.extra.value.trim(),
        has_reference: state.refs.length > 0,
      });
      items.push({ title: c.title, copy: c.copy, prompt: composed.prompt });
    }
    if (!confirm(`已拆分为 ${items.length} 张卡片，是否立即批量生成？`)) return;
    await generate({ batchItems: items });
  } catch (err) {
    showToast(err.message, 'err');
  }
}

/* ================= undo stack =================
   Anything that overwrites what the user typed pushes a snapshot first, so a
   mis-click on 润色 / 示例 / 分析回填 is one Ctrl+Z (or one button) away. */

const undoStack = [];
const UNDO_MAX = 30;

function snapshot(label) {
  return { label, title: els.title.value, copy: els.copy.value, extra: els.extra.value };
}

function pushUndo(label) {
  undoStack.push(snapshot(label));
  if (undoStack.length > UNDO_MAX) undoStack.shift();
  syncUndoBtn();
}

function syncUndoBtn() {
  const top = undoStack[undoStack.length - 1];
  els.undoBtn.disabled = !top;
  els.undoBtn.title = top ? `撤回「${top.label}」（Ctrl+Z）` : '没有可撤回的操作';
}

function undo() {
  const last = undoStack.pop();
  if (!last) return showToast('没有可撤回的操作', 'err');
  els.title.value = last.title;
  els.copy.value = last.copy;
  els.extra.value = last.extra;
  syncUndoBtn();
  updateSummary();
  composePrompt();
  showToast(`已撤回「${last.label}」`, 'ok');
}

els.undoBtn.addEventListener('click', undo);

document.addEventListener('keydown', (e) => {
  if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== 'z' || e.shiftKey) return;
  const tag = (e.target.tagName || '').toLowerCase();
  // Inside a text field the browser's own per-keystroke undo is the right one.
  if (tag === 'input' || tag === 'textarea') return;
  if (!undoStack.length) return;
  e.preventDefault();
  undo();
});

/* ================= 帮我分析 (conversational) ================= */

const analyse = { messages: [], busy: false };

function renderAnalyse() {
  const rows = analyse.messages.map((m) => {
    if (m.role === 'user') {
      return `<div class="pn-msg user"><span class="pn-msg-role">你</span>
        <div class="pn-msg-body">${esc(m.content)}</div></div>`;
    }
    const note = (m.searches || []).map((s) => `
      <div class="pn-search-note">🔍 已联网检索：${esc(s.queries.join(' / '))}
        ${s.count ? `（${s.count} 条资料）` : '（无结果）'}</div>`).join('');
    const plan = m.result ? `
      <div class="pn-plan">
        <div class="pn-plan-title">${esc(m.result.title || '未命名方案')}</div>
        ${m.result.copy ? `<div class="pn-plan-row"><b>文案</b><br>${esc(m.result.copy)}</div>` : ''}
        <div class="pn-plan-prompt">${esc(m.result.prompt)}</div>
        ${m.result.notes ? `<div class="pn-plan-row">${esc(m.result.notes)}</div>` : ''}
        <div class="pn-plan-actions">
          <button type="button" class="btn sm primary" data-apply="${m.id}">填回左侧</button>
          <button type="button" class="btn sm" data-copy-plan="${m.id}">复制提示词</button>
        </div>
      </div>` : '';
    return `<div class="pn-msg ai"><span class="pn-msg-role">分析</span>${note}
      <div class="pn-msg-body">${esc(m.content)}</div>${plan}</div>`;
  });
  if (analyse.busy) {
    rows.push('<div class="pn-msg ai"><span class="pn-msg-role">分析</span>'
      + '<div class="pn-msg-body busy">正在思考 / 检索资料…</div></div>');
  }
  els.analyseLog.innerHTML = rows.join('');
  els.analyseLog.scrollTop = els.analyseLog.scrollHeight;
}

function openAnalyse() {
  els.analyseModal.hidden = false;
  if (!analyse.messages.length) {
    els.analyseLog.innerHTML = '<div class="pn-msg ai"><span class="pn-msg-role">分析</span>'
      + '<div class="pn-msg-body">说说你想做什么图。信息不全我会追问，需要真实资料我会联网查，'
      + '最后给你标题、文案和可直接出图的提示词。</div></div>';
  } else {
    renderAnalyse();
  }
  els.analyseInput.focus();
}

function closeAnalyse() { els.analyseModal.hidden = true; }

async function sendAnalyse() {
  const text = els.analyseInput.value.trim();
  if (!text || analyse.busy) return;
  analyse.messages.push({ role: 'user', content: text });
  els.analyseInput.value = '';
  analyse.busy = true;
  renderAnalyse();
  els.analyseSend.disabled = true;
  try {
    // 分析同样走 DSH 自己的模型，不再绑定生图上游。
    const res = await api.post('/api/panel/analyse', {
      messages: analyse.messages.map((m) => ({ role: m.role, content: m.content })),
    });
    analyse.messages.push({
      id: `p${Date.now()}`,
      role: 'assistant',
      content: res.reply || '（模型没有返回内容）',
      searches: res.searches || [],
      result: res.result || null,
    });
  } catch (err) {
    analyse.messages.push({ role: 'assistant', content: `出错了：${err.message}` });
  } finally {
    analyse.busy = false;
    els.analyseSend.disabled = false;
    renderAnalyse();
  }
}

function applyPlan(id) {
  const msg = analyse.messages.find((m) => m.id === id);
  if (!msg || !msg.result) return;
  pushUndo('分析回填');
  els.title.value = msg.result.title || '';
  els.copy.value = msg.result.copy || msg.result.prompt || '';
  // notes 是分析给出的「设计取舍」，落进「补充要求」才不会丢；已有的用户输入追加保留。
  if (msg.result.notes) {
    const prev = els.extra.value.trim();
    els.extra.value = prev ? `${prev}\n${msg.result.notes}` : msg.result.notes;
  }
  if (msg.result.prompt) {
    state.prompt = msg.result.prompt;
    els.promptPreview.value = msg.result.prompt;
    els.promptBox.hidden = false;
    els.promptToggle.classList.add('primary');
  }
  updateSummary();
  // 分析产出的提示词比模板拼装丰富得多，回填后上锁：改标题/正文不再重算覆盖它，
  // 想回到模板拼装就点「重新组合」。这样检索来的方案不会在改个错字时被冲掉。
  setPromptLocked(true);
  closeAnalyse();
  showToast('方案已填回左侧，可直接生成', 'ok');
}

els.analyseBtn.addEventListener('click', openAnalyse);
els.analyseClose.addEventListener('click', closeAnalyse);
els.analyseModal.addEventListener('click', (e) => {
  if (e.target === els.analyseModal) closeAnalyse();
});
els.analyseSend.addEventListener('click', sendAnalyse);
els.analyseInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    sendAnalyse();
  }
});
els.analyseReset.addEventListener('click', () => {
  analyse.messages = [];
  analyse.busy = false;
  els.analyseSend.disabled = false;
  els.analyseLog.innerHTML = '';
  openAnalyse();
});
els.analyseLog.addEventListener('click', async (e) => {
  const apply = e.target.closest('[data-apply]');
  if (apply) return applyPlan(apply.dataset.apply);
  const copy = e.target.closest('[data-copy-plan]');
  if (!copy) return;
  const msg = analyse.messages.find((m) => m.id === copy.dataset.copyPlan);
  if (!msg || !msg.result) return;
  try {
    await navigator.clipboard.writeText(msg.result.prompt);
    showToast('提示词已复制', 'ok');
  } catch (_) { showToast('复制失败', 'err'); }
});

/* ================= step collapse ================= */

document.querySelectorAll('.pn-step').forEach((step) => {
  const head = step.querySelector('.pn-step-head');
  if (!head) return;
  head.addEventListener('click', (e) => {
    if (e.target.closest('button, input, select, a')) return;
    step.classList.toggle('collapsed');
  });
});

/* ================= reference images ================= */

function renderRefs() {
  els.refList.innerHTML = state.refs.map((r, i) => `
    <div class="pn-ref" title="${esc(r.title || '')}">
      <img src="${esc(r.thumb_url || r.url)}" alt="">
      <button type="button" class="pn-ref-x" data-del-ref="${i}">✕</button>
    </div>`).join('');
  els.refCount.textContent = `${state.refs.length} 张`;
  els.refList.querySelectorAll('[data-del-ref]').forEach((b) => {
    b.addEventListener('click', () => {
      state.refs.splice(Number(b.dataset.delRef), 1);
      renderRefs();
      updateSummary();
      composePrompt();
    });
  });
}

els.refUpload.addEventListener('click', () => els.refFile.click());
els.refFile.addEventListener('change', async (e) => {
  const files = Array.from(e.target.files || []);
  e.target.value = '';
  for (const f of files) {
    const fd = new FormData();
    fd.append('file', f);
    try {
      const res = await api.upload('/api/blobs', fd);
      state.refs.push({ sha: res.blob.sha256, thumb_url: res.blob.thumb_url, url: res.blob.url, title: f.name });
    } catch (err) {
      showToast(err.message, 'err');
    }
  }
  renderRefs();
  updateSummary();
  composePrompt();
});

/* ---------- library picker modal ---------- */
els.refFromLib.addEventListener('click', openLibModal);
els.libClose.addEventListener('click', closeLibModal);
els.libModal.addEventListener('click', (e) => { if (e.target === els.libModal) closeLibModal(); });
els.libDone.addEventListener('click', async () => {
  const chosen = Array.from(state.lib.chosen.values());
  if (!chosen.length) return closeLibModal();
  state.refs = chosen.map((it) => ({
    sha: it.blob_sha,
    thumb_url: it.thumb_url || it.url,
    url: it.url,
    title: it.title,
  }));
  renderRefs();
  updateSummary();
  composePrompt();
  closeLibModal();
});
els.libSearch.addEventListener('input', debounce(() => {
  state.lib.q = (els.libSearch.value || '').trim();
  state.lib.offset = 0;
  state.lib.hasMore = true;
  loadLibItems(true);
}, 260));
els.libCategory.addEventListener('change', () => {
  state.lib.categoryId = els.libCategory.value;
  state.lib.offset = 0;
  state.lib.hasMore = true;
  loadLibItems(true);
});
els.libTag.addEventListener('change', () => {
  state.lib.tag = els.libTag.value;
  state.lib.offset = 0;
  state.lib.hasMore = true;
  loadLibItems(true);
});
els.libLoadMore.addEventListener('click', () => loadLibItems(false));

function closeLibModal() {
  els.libModal.hidden = true;
  state.lib.open = false;
}

async function openLibModal() {
  els.libModal.hidden = false;
  state.lib.open = true;
  state.lib.chosen = new Map();
  updateLibSelText();
  if (!els.libTabs.dataset.loaded) {
    try {
      const [res, tagRes] = await Promise.all([api.get('/api/libraries'), api.get('/api/tags?limit=160')]);
      const libs = (res.items || []).filter((l) => l.facet !== 'prompt');
      state.lib.libraries = libs;
      state.lib.tags = tagRes.items || [];
      els.libTabs.innerHTML = libs.map((l) => `<button type="button" class="pn-lib-tab" data-lib="${esc(l.id)}">${esc(l.name)}</button>`).join('');
      els.libTabs.dataset.loaded = '1';
      els.libTabs.addEventListener('click', (e) => {
        const btn = e.target.closest('.pn-lib-tab');
        if (!btn) return;
        state.lib.libraryId = btn.dataset.lib;
        state.lib.categoryId = '';
        state.lib.tag = '';
        state.lib.offset = 0;
        state.lib.hasMore = true;
        els.libTabs.querySelectorAll('.pn-lib-tab').forEach((b) => b.classList.toggle('on', b === btn));
        renderLibFilters();
        loadLibItems(true);
      });
      const first = els.libTabs.querySelector('.pn-lib-tab');
      if (first) {
        state.lib.libraryId = first.dataset.lib;
        first.classList.add('on');
      }
    } catch (err) {
      showToast(err.message, 'err');
    }
  }
  state.lib.offset = 0;
  state.lib.q = (els.libSearch.value || '').trim();
  state.lib.hasMore = true;
  renderLibFilters();
  loadLibItems(true);
}

function renderLibFilters() {
  const lib = state.lib.libraries.find((item) => item.id === state.lib.libraryId);
  const cats = lib?.categories || [];
  if (!cats.some((item) => item.id === state.lib.categoryId)) state.lib.categoryId = '';
  els.libCategory.innerHTML = '<option value="">全部分类</option>' + cats.map((item) =>
    `<option value="${esc(item.id)}">${esc(item.name)}${item.count ? ` (${item.count})` : ''}</option>`).join('');
  els.libCategory.value = state.lib.categoryId;
  els.libTag.innerHTML = '<option value="">全部标签</option>' + state.lib.tags.map((item) =>
    `<option value="${esc(item.name)}">${esc(item.name)} (${item.count || 0})</option>`).join('');
  els.libTag.value = state.lib.tag;
}

function updateLibSelText() {
  els.libSel.textContent = `已选 ${state.lib.chosen.size} 张`;
}

async function loadLibItems(reset) {
  if (!state.lib.libraryId || state.lib.loading || (!reset && !state.lib.hasMore)) return;
  const requestId = ++state.lib.requestId;
  state.lib.loading = true;
  els.libLoadMore.disabled = true;
  const params = new URLSearchParams({
    library_id: state.lib.libraryId,
    kind: 'image',
    limit: '48',
    offset: String(state.lib.offset || 0),
  });
  if (state.lib.q) params.set('q', state.lib.q);
  if (state.lib.categoryId) params.set('category_id', state.lib.categoryId);
  if (state.lib.tag) params.set('tag', state.lib.tag);
  try {
    const res = await api.get(`/api/assets?${params.toString()}`);
    if (requestId !== state.lib.requestId) return;
    const items = res.items || [];
    if (reset) {
      state.lib.items = items;
    } else {
      const seen = new Set(state.lib.items.map((it) => it.id));
      state.lib.items = state.lib.items.concat(items.filter((it) => !seen.has(it.id)));
    }
    state.lib.offset = (state.lib.offset || 0) + items.length;
    state.lib.hasMore = items.length === 48;
    renderLibGrid();
  } catch (err) {
    if (requestId === state.lib.requestId) showToast(err.message, 'err');
  } finally {
    if (requestId === state.lib.requestId) {
      state.lib.loading = false;
      els.libLoadMore.disabled = !state.lib.hasMore;
    }
  }
}

function renderLibGrid() {
  if (!state.lib.items.length) {
    const filtered = Boolean(state.lib.q || state.lib.categoryId || state.lib.tag);
    els.libGrid.innerHTML = filtered
      ? '<div class="pn-picker-empty">没有符合当前筛选条件的素材 <button type="button" class="pn-link-btn" data-clear-lib-filters>清除筛选</button></div>'
      : '<div class="pn-picker-empty">这个库还没有图片素材</div>';
    els.libGrid.querySelector('[data-clear-lib-filters]')?.addEventListener('click', () => {
      state.lib.q = '';
      state.lib.categoryId = '';
      state.lib.tag = '';
      state.lib.offset = 0;
      state.lib.hasMore = true;
      els.libSearch.value = '';
      renderLibFilters();
      loadLibItems(true);
    });
    return;
  }
  els.libGrid.innerHTML = state.lib.items.map((it) => {
    const on = state.lib.chosen.has(it.id) ? ' on' : '';
    const img = it.thumb_url || it.preview_url || it.url || '';
    const meta = [...(it.category_names || []), ...(it.tags || [])].slice(0, 2).join(' · ');
    return `<button type="button" class="pn-lib-item${on}" data-asset="${esc(it.id)}" title="${esc(meta)}">
      <img src="${esc(img)}" alt="" loading="lazy">
      ${meta ? `<span class="pn-lib-item-meta">${esc(meta)}</span>` : ''}
      <span class="pn-lib-item-name">${esc(prettyTitle(it.title) || '')}</span>
    </button>`;
  }).join('');
  els.libGrid.querySelectorAll('[data-asset]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const id = btn.dataset.asset;
      const item = state.lib.items.find((x) => x.id === id);
      if (!item) return;
      if (state.lib.chosen.has(id)) {
        state.lib.chosen.delete(id);
      } else {
        state.lib.chosen.set(id, item);
      }
      btn.classList.toggle('on', state.lib.chosen.has(id));
      updateSelText();
    });
  });
}

function updateSelText() {
  updateLibSelText();
}

/* ================= results ================= */

function emptyHtml() {
  return `<div class="pn-empty">
    <div class="pn-empty-icon">🖼</div>
    <p class="pn-empty-title">还没有作品</p>
    <p class="pn-empty-sub">左侧写一段内容 → 选风格 → 点「开始生成」。<br>结果会出现在这里，也可以从「作品与素材」翻历史。</p>
  </div>`;
}

function cardHtml(r, idx) {
  if (r.status === 'pending') {
    return `<article class="pn-card">
      <div class="pn-card-media state">
        <div class="pn-spinner"></div>
        <div class="pn-card-state-text">${esc(r.label || '生成中…')}</div>
      </div>
      <div class="pn-card-body"><div class="pn-card-title">${esc((r.title || r.prompt || '').slice(0, 90))}</div></div>
    </article>`;
  }
  if (r.status === 'error') {
    // Show what the upstream actually said: the one-line reason stays visible,
    // the raw gateway body hides behind a disclosure instead of being dropped.
    const d = r.err
      ? describeError(r.err)
      : { message: r.error || '生成失败', hint: '', meta: '', body: '' };
    const extra = [d.meta, d.hint].filter(Boolean)
      .map((s) => `<div class="pn-card-meta">${esc(s)}</div>`).join('');
    const bodyBlock = d.body
      ? `<details class="cw-err-detail"><summary>查看上游原始响应</summary><pre>${esc(d.body)}</pre></details>`
      : '';
    return `<article class="pn-card pn-card-err">
      <div class="pn-card-media state">
        <div class="pn-card-state-text">⚠ ${esc(d.message)}</div>
      </div>
      <div class="pn-card-body">
        <div class="pn-card-title">${esc((r.title || r.prompt || '').slice(0, 90))}</div>
        ${extra}${bodyBlock}
      </div>
    </article>`;
  }
  const img = r.preview_url || r.url;
  return `<article class="pn-card" data-idx="${idx}">
    <div class="pn-card-media"><img src="${esc(img)}" alt="" data-zoom="${esc(r.url)}" loading="lazy"></div>
    <div class="pn-card-body">
      <div class="pn-card-title">${esc((r.title || '(无标题)').slice(0, 90))}</div>
      <div class="pn-card-meta">${esc(r.model || '')} · ${esc(fmtTime(r.created_at))}${r.elapsed ? ` · ${esc(r.elapsed)}` : ''}</div>
      <div class="pn-card-actions">
        <button type="button" class="btn sm" data-act="promote" data-idx="${idx}">存入素材库</button>
        <a class="btn sm" href="${esc(r.url)}" download target="_blank" rel="noopener">下载</a>
        <button type="button" class="btn sm" data-act="edit" data-idx="${idx}">局部编辑</button>
        <button type="button" class="btn sm" data-act="canvas" data-idx="${idx}">送画布</button>
      </div>
    </div>
  </article>`;
}

function renderResults() {
  const rows = state.results;
  if (!rows.length) {
    els.results.classList.add('is-empty');
    els.results.innerHTML = emptyHtml();
    return;
  }
  els.results.classList.remove('is-empty');
  els.results.innerHTML = rows.map((r, i) => cardHtml(r, i)).join('');

  els.results.querySelectorAll('[data-zoom]').forEach((img) => {
    img.addEventListener('click', () => openLightbox(img.dataset.zoom));
  });
  els.results.querySelectorAll('[data-act]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const r = state.results[Number(btn.dataset.idx)];
      if (!r) return;
      const act = btn.dataset.act;
      if (act === 'promote') return promoteToLibrary(r);
      if (act === 'edit') {
        const q = r.blob_sha ? `?blob=${encodeURIComponent(r.blob_sha)}` : (r.history_id ? `?history=${encodeURIComponent(r.history_id)}` : '');
        location.href = `/pages/editor/${q}`;
      }
      if (act === 'canvas') {
        if (!r.blob_sha) return showToast('缺少图片引用', 'err');
        location.href = `/pages/canvas/?blob=${encodeURIComponent(r.blob_sha)}`;
      }
    });
  });
}

function openLightbox(url) {
  const box = document.createElement('div');
  box.className = 'pn-lightbox';
  box.innerHTML = `<img src="${esc(url)}" alt="">`;
  box.addEventListener('click', () => box.remove());
  document.body.appendChild(box);
}

async function promoteToLibrary(r) {
  try {
    const res = await api.get('/api/libraries');
    const libs = (res.items || []).filter((l) => l.facet !== 'prompt');
    if (!libs.length) return showToast('请先在「作品与素材」创建素材库', 'err');
    const lib = await chooseLibrary(libs);
    if (!lib) return;
    await api.post(`/api/history/${r.history_id}/promote`, { library_id: lib.id, title: r.title || '' });
    showToast(`已存入「${lib.name}」`, 'ok');
  } catch (err) {
    showToast(err.message, 'err');
  }
}

function chooseLibrary(libs) {
  return new Promise((resolve) => {
    const box = document.createElement('div');
    box.className = 'pn-modal';
    box.innerHTML = `<div class="pn-modal-card" style="height:auto;max-height:70vh;width:min(420px,92vw)">
      <header class="pn-modal-head"><strong>存入哪个素材库</strong><button type="button" class="btn sm" data-x>✕</button></header>
      <div class="pn-lib-grid" style="grid-template-columns:1fr;padding:10px">
        ${libs.map((l) => `<button type="button" class="btn" data-lib="${esc(l.id)}" style="justify-content:flex-start">${esc(l.name)} <span class="pn-hint" style="margin-left:6px">${l.asset_count ?? ''}</span></button>`).join('')}
      </div>
    </div>`;
    const done = (val) => { box.remove(); resolve(val); };
    box.addEventListener('click', (e) => {
      if (e.target === box || e.target.closest('[data-x]')) return done(null);
      const b = e.target.closest('[data-lib]');
      if (b) done(libs.find((l) => l.id === b.dataset.lib) || null);
    });
    document.body.appendChild(box);
  });
}

/* ================= generation ================= */

function setJobState(text, hint = '', kind = '') {
  els.jobBadge.textContent = text;
  els.jobBadge.className = `badge ${kind}`;
  els.jobHint.textContent = hint;
  if (els.tbStatus) els.tbStatus.textContent = text;
}

function readPrompt() {
  const edited = els.promptPreview.value.trim();
  return edited || state.prompt;
}

function cardTitle() {
  const t = els.title.value.trim();
  if (t) return t;
  const first = els.copy.value.trim().split(/\n+/)[0] || '';
  return first.slice(0, 42) || '未命名';
}

async function generate({ batchItems } = {}) {
  const up = picker.getValue();
  if (!up.hasUpstream) {
    window.dispatchEvent(new CustomEvent('cw:open-settings', { detail: { tab: 'upstreams', openAdd: true } }));
    return showToast('请先添加一个上游渠道', 'err');
  }

  const ratio = state.ratio;
  const blobShas = state.refs.map((r) => r.sha);

  // Build the payload for one submission. A single click and a storyboard split
  // are the same shape: a list of items handed to the server-side job queue.
  let items;
  if (batchItems && batchItems.length) {
    items = batchItems.map((it, i) => ({
      title: it.title || `分镜 ${i + 1}`,
      prompt: it.prompt,
      upstream_id: up.upstream_id,
      model: up.model,
      ratio,
      blob_shas: blobShas,
      n: 1,
    }));
  } else {
    const prompt = readPrompt();
    if (!prompt) return showToast('请先填写内容，或展开「提示词」手动输入', 'err');
    items = [{
      title: cardTitle(),
      prompt,
      upstream_id: up.upstream_id,
      model: up.model,
      ratio,
      blob_shas: blobShas,
      n: Number(els.count.value || 1),
    }];
  }

  // Never block the next click: every submission becomes its own queued batch,
  // previous batches keep running, and the button stays enabled throughout.
  const tokens = items.map((it) => {
    const token = `tmp-${Date.now()}-${++state.submitSeq}`;
    state.results.unshift({
      status: 'pending',
      label: items.length > 1 ? `${it.title} 排队中…` : '排队中…',
      title: it.title,
      prompt: it.prompt,
      tmpId: token,
    });
    return token;
  });
  renderResults();
  setJobState(
    items.length > 1 ? `批量 ${items.length} 张` : '已提交',
    '已进入队列，可继续提交新的生成…',
    'warn',
  );

  try {
    const res = await api.post('/api/generate/batch', { source_page: 'panel', items });
    registerBatch(res.batch_id, res.jobs || [], tokens);
  } catch (err) {
    // Submission itself failed: turn the placeholders into error cards so the
    // upstream detail is not lost with the toast.
    const pending = state.results.filter((r) => tokens.includes(r.tmpId));
    state.results = state.results.filter((r) => !tokens.includes(r.tmpId));
    const d = describeError(err);
    for (const p of pending) {
      state.results.unshift({ status: 'error', error: d.message, err, title: p.title, prompt: p.prompt });
    }
    renderResults();
    setJobState('失败', err.shortMessage || err.message, 'err');
    showToast(err.shortMessage || err.message, 'err');
  }
}

const BATCH_TIMEOUT_MS = 30 * 60 * 1000;
const POLL_INTERVAL_MS = 1500;

function registerBatch(batchId, jobs, tokens) {
  const rows = jobs.length ? jobs : tokens.map((_, i) => ({ id: '', title: '', index: i }));
  state.batches.set(batchId, {
    startedAt: Date.now(),
    total: rows.length,
    settled: 0,
    errors: 0,
    jobs: rows.map((j, i) => ({ id: j.id || '', title: j.title || '', tmpId: tokens[i], settled: false })),
  });
  startPoller();
}

function startPoller() {
  if (state.jobsTimer) return;
  state.jobsTimer = setInterval(pollTick, POLL_INTERVAL_MS);
}

function stopPoller() {
  clearInterval(state.jobsTimer);
  state.jobsTimer = null;
}

let pollBusy = false;

async function pollTick() {
  if (!state.batches.size) return stopPoller();
  // One tick at a time: with several batches in flight the loop awaits a
  // request per batch, which can outlast the interval on a slow upstream.
  if (pollBusy) return;
  pollBusy = true;
  try {
    await pollBatches();
  } finally {
    pollBusy = false;
  }
}

async function pollBatches() {
  for (const batchId of [...state.batches.keys()]) {
    const b = state.batches.get(batchId);
    if (!b) continue;
    if (Date.now() - b.startedAt > BATCH_TIMEOUT_MS) {
      failBatch(batchId, b, '任务超过 30 分钟仍未完成');
      continue;
    }
    let jobs = [];
    try {
      const res = await api.get(`/api/jobs?batch_id=${encodeURIComponent(batchId)}`);
      jobs = res.items || [];
    } catch (_) {
      continue;  // transient error: keep the batch, retry next tick
    }
    applyBatchJobs(batchId, b, jobs);
  }
  refreshBatchBadge();
}

function applyBatchJobs(batchId, b, jobs) {
  const byId = new Map(jobs.map((j) => [j.id, j]));
  let changed = false;
  for (const row of b.jobs) {
    if (row.settled) continue;
    const job = row.id ? byId.get(row.id) : jobs.find((j) => j.title === row.title);
    if (!job) continue;

    const pend = state.results.find((r) => r.tmpId === row.tmpId);
    if (job.status === 'queued') continue;
    if (job.status === 'running') {
      if (pend && pend.label !== '生成中…') {
        pend.label = '生成中…';
        changed = true;
      }
      continue;
    }

    row.settled = true;
    b.settled += 1;
    changed = true;
    const pendIdx = state.results.findIndex((r) => r.tmpId === row.tmpId);
    if (pendIdx >= 0) state.results.splice(pendIdx, 1);
    const title = job.title || pend?.title || '';
    const prompt = job.prompt || pend?.prompt || '';

    if (job.status === 'done' && job.outputs?.length) {
      const ms = job.finished_at ? Math.max(0, (job.finished_at - job.created_at) * 1000) : 0;
      const elapsed = ms ? `${(ms / 1000).toFixed(1)}s` : '';
      job.outputs.forEach((o) => {
        state.results.unshift({
          status: 'done',
          blob_sha: o.blob.sha256,
          url: o.blob.url,
          thumb_url: o.blob.thumb_url,
          preview_url: o.blob.preview_url,
          history_id: o.history?.id,
          model: job.model,
          title,
          prompt,
          created_at: o.history?.created_at,
          elapsed,
        });
      });
    } else {
      b.errors += 1;
      const msg = job.status === 'cancelled' ? '任务已取消' : (job.error || '上游没有返回图片');
      state.results.unshift({
        status: 'error',
        error: msg,
        // The job record carries the structured upstream detail; keep it so the
        // card can expand the raw response instead of showing only this line.
        err: job.error_detail && job.error_detail.message
          ? { message: msg, detail: job.error_detail, upstreamBody: job.error_detail.body || '',
              upstreamStatus: job.error_detail.status || 0, upstreamUrl: job.error_detail.url || '',
              upstreamModel: job.error_detail.model || '', hint: job.error_detail.hint || '' }
          : null,
        title,
        prompt,
      });
    }
  }
  if (changed) renderResults();
  if (b.settled >= b.total) finishBatch(batchId, b);
}

function finishBatch(batchId, b) {
  state.batches.delete(batchId);
  if (!state.batches.size) stopPoller();
  const left = [...state.batches.values()];
  if (!left.length) {
    setJobState(b.errors ? '完成（有失败）' : '完成', b.errors ? `${b.errors} 个任务失败` : '', b.errors ? 'err' : 'ok');
    return;
  }
  refreshBatchBadge();
}

function failBatch(batchId, b, message) {
  for (const row of b.jobs) {
    if (row.settled) continue;
    row.settled = true;
    b.errors += 1;
    const pendIdx = state.results.findIndex((r) => r.tmpId === row.tmpId);
    const pend = pendIdx >= 0 ? state.results[pendIdx] : null;
    if (pendIdx >= 0) state.results.splice(pendIdx, 1);
    state.results.unshift({ status: 'error', error: message, title: pend?.title || row.title, prompt: pend?.prompt || '' });
  }
  b.settled = b.total;
  renderResults();
  finishBatch(batchId, b);
}

function refreshBatchBadge() {
  const rows = [...state.batches.values()];
  if (!rows.length) return;
  const remaining = rows.reduce((n, b) => n + Math.max(0, b.total - b.settled), 0);
  const head = rows.length > 1 ? `并发 ${rows.length} 批` : '生成中';
  setJobState(head, `剩余 ${remaining} 个任务 · 可继续提交`, 'warn');
}

/* ================= misc actions ================= */

els.generateBtn.addEventListener('click', () => generate({}));
els.composeBtn.addEventListener('click', () => {
  setPromptLocked(false);  // 用户明确要求重算，才放弃分析产出的提示词
  composePrompt();
});
els.copyPrompt.addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(readPrompt());
    showToast('提示词已复制', 'ok');
  } catch (_) { showToast('复制失败', 'err'); }
});
els.promptToggle.addEventListener('click', () => {
  els.promptBox.hidden = !els.promptBox.hidden;
  els.promptToggle.classList.toggle('primary', !els.promptBox.hidden);
  if (!els.promptBox.hidden && !els.promptPreview.value) els.promptPreview.value = state.prompt;
});
els.clearResults.addEventListener('click', () => {
  // Dropping the tracked batches stops the poller, so cleared placeholders do
  // not reappear when their jobs land later.
  state.batches.clear();
  stopPoller();
  state.results = [];
  renderResults();
  setJobState('就绪', '', '');
});
els.zipBtn.addEventListener('click', async () => {
  const shas = state.results.filter((r) => r.status === 'done' && r.blob_sha).map((r) => r.blob_sha);
  if (!shas.length) return showToast('没有可打包的图片', 'err');
  try {
    const resp = await api.post('/api/history/zip', { blob_shas: shas }, { raw: true });
    const blob = await resp.blob();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'panel-results.zip';
    a.click();
    URL.revokeObjectURL(a.href);
  } catch (err) {
    showToast(err.message, 'err');
  }
});
els.saveDraftBtn.addEventListener('click', async () => {
  const title = prompt('草稿名称：', els.title.value.trim() || '未命名草稿');
  if (!title) return;
  try {
    await api.post('/api/drafts', {
      title,
      payload: {
        title: els.title.value,
        copy: els.copy.value,
        mode: state.mode,
        style_id: state.pick.style,
        layout_id: state.pick.layout,
        color_id: state.pick.color,
        ratio: state.ratio,
        extra: els.extra.value,
        refs: state.refs,
      },
    });
    showToast('草稿已保存', 'ok');
  } catch (err) {
    showToast(err.message, 'err');
  }
});

[els.title, els.copy, els.extra].forEach((el) => el.addEventListener('input', () => { updateSummary(); composePrompt(); }));

/* ================= init ================= */

(async () => {
  await loadCatalog();
  renderRefs();
  updateSummary();
  renderResults();
  setJobState('就绪');
  syncUndoBtn();

  const qs = new URLSearchParams(location.search);
  const draftId = qs.get('draft');
  if (draftId) {
    try {
      const res = await api.get(`/api/drafts/${draftId}`);
      const p = res.item.payload || {};
      els.title.value = p.title || '';
      els.copy.value = p.copy || '';
      els.extra.value = p.extra || '';
      state.refs = p.refs || [];
      renderRefs();
      state.mode = p.mode || 'graphic-text';
      state.ratio = p.ratio || '3:4';
      els.mode.querySelectorAll('.pn-seg-btn').forEach((b) => b.classList.toggle('on', b.dataset.mode === state.mode));
      els.ratio.querySelectorAll('.pn-seg-btn').forEach((b) => b.classList.toggle('on', b.dataset.ratio === state.ratio));
      setPick('style', p.style_id || '');
      setPick('layout', p.layout_id || '');
      setPick('color', p.color_id || '');
      updateSummary();
      composePrompt();
    } catch (_) { /* ignore */ }
  }
})();
