/* Page 3: Local Editor (局部编辑) */
import { initAppShell } from '/shared/app-shell.js';
import { api, describeError, errorDetailHtml, esc, fmtTime, showToast } from '/shared/api.js';
import { mountUpstreamPicker } from '/shared/upstream-picker.js';

initAppShell('editor', {
  toolbarHtml: `
    <span class="badge" id="tbStatus">就绪</span>
  `,
});

const picker = mountUpstreamPicker(document.getElementById('edUpstreamMount'));

const els = {
  prompt: document.getElementById('edPrompt'),
  extra: document.getElementById('edExtra'),
  ratio: document.getElementById('edRatio'),
  maskToggle: document.getElementById('edMaskToggle'),
  selMeta: document.getElementById('edSelMeta'),
  selClear: document.getElementById('edSelClear'),
  selUndo: document.getElementById('edSelUndo'),
  exampleChips: document.getElementById('edExampleChips'),
  polishBtn: document.getElementById('edPolishBtn'),
  promptClear: document.getElementById('edPromptClear'),
  generateBtn: document.getElementById('edGenerateBtn'),
  uploadBtn: document.getElementById('edUploadBtn'),
  uploadFile: document.getElementById('edUploadFile'),
  empty: document.getElementById('edEmpty'),
  emptyUpload: document.getElementById('edEmptyUpload'),
  emptyGen: document.getElementById('edEmptyGen'),
  canvasWrap: document.getElementById('edCanvasWrap'),
  frame: document.getElementById('edCanvasFrame'),
  image: document.getElementById('edImage'),
  overlay: document.getElementById('edOverlay'),
  loading: document.getElementById('edLoading'),
  loadingText: document.getElementById('edLoadingText'),
  stageBadge: document.getElementById('edStageBadge'),
  stageSize: document.getElementById('edStageSize'),
  download: document.getElementById('edDownload'),
  zoomFit: document.getElementById('edZoomFit'),
  hint: document.getElementById('edHint'),
  runState: document.getElementById('edRunState'),
  errBox: document.getElementById('edErrBox'),
  versionList: document.getElementById('edVersionList'),
  versionCount: document.getElementById('edVersionCount'),
  tbStatus: document.getElementById('tbStatus'),
};

const EXAMPLES = [
  '把选中的衬衫改成米白色丝绸材质',
  '把选中人物换成短发造型',
  '把选中的包换成黑色皮革',
  '把选中区域的光线改成傍晚夕阳',
  '去掉选中的路人',
  '把选中的背景换成纯灰色',
];

const state = {
  base: null,          // { sha, url, width, height }
  tool: 'none',
  shapes: [],          // rect: {type:'rect',x,y,w,h} | brush: {type:'brush',pts:[]} | polygon:{type:'polygon',pts:[]}
  drawing: null,
  versions: [],
  activeVersion: 0,
  busy: false,
};

/* ---------- Toolbar / examples ---------- */
els.exampleChips.innerHTML = EXAMPLES.map((t) => `<button type="button" class="chip" data-ex="${esc(t)}">${esc(t)}</button>`).join('');
els.exampleChips.querySelectorAll('[data-ex]').forEach((b) => {
  b.addEventListener('click', () => {
    const cur = els.prompt.value.trim();
    els.prompt.value = cur ? `${cur}；${b.dataset.ex}` : b.dataset.ex;
    els.prompt.focus();
  });
});

document.querySelectorAll('.ed-tool').forEach((btn) => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.ed-tool').forEach((b) => b.classList.toggle('active', b === btn));
    state.tool = btn.dataset.tool;
    state.drawing = null;
    els.overlay.classList.toggle('pointer', state.tool === 'none');
    updateHint();
    redraw();
  });
});

function updateHint() {
  const map = {
    none: '指针模式：切换工具后可框选区域。',
    rect: '矩形：在图上按住拖出要修改的范围。',
    brush: '画笔：按住涂抹要修改的区域，可多笔。',
    polygon: '多边形：逐点单击，双击或回车闭合。',
  };
  els.hint.textContent = map[state.tool] || '';
}

/* ---------- Image loading ---------- */
function setBase(sha, url, width, height) {
  state.base = { sha, url, width, height };
  state.shapes = [];
  state.drawing = null;
  els.empty.hidden = true;
  els.canvasWrap.hidden = false;
  els.image.onload = () => {
    resizeOverlay();
    redraw();
  };
  els.image.src = url;
  els.stageBadge.textContent = `${width || '?'}×${height || '?'}`;
  els.stageBadge.className = 'badge ok';
  els.stageSize.textContent = sha ? `#${sha.slice(0, 10)}` : '';
  els.download.disabled = false;
  els.download.onclick = () => window.open(url, '_blank');
  updateSelMeta();
}

function resizeOverlay() {
  const rect = els.image.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  els.overlay.width = Math.max(1, Math.round(rect.width * dpr));
  els.overlay.height = Math.max(1, Math.round(rect.height * dpr));
  els.overlay.style.width = `${rect.width}px`;
  els.overlay.style.height = `${rect.height}px`;
  const ctx = els.overlay.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

window.addEventListener('resize', () => {
  if (!state.base) return;
  resizeOverlay();
  redraw();
});

/* ---------- Selection drawing ---------- */
function localPoint(evt) {
  const rect = els.overlay.getBoundingClientRect();
  return { x: evt.clientX - rect.left, y: evt.clientY - rect.top };
}

function redraw() {
  const ctx = els.overlay.getContext('2d');
  const w = els.overlay.width / (window.devicePixelRatio || 1);
  const h = els.overlay.height / (window.devicePixelRatio || 1);
  ctx.clearRect(0, 0, w, h);
  ctx.save();
  ctx.fillStyle = 'rgba(232, 74, 64, 0.26)';
  ctx.strokeStyle = 'rgba(232, 74, 64, 0.95)';
  ctx.lineWidth = 1.6;
  ctx.setLineDash([5, 4]);

  const all = state.drawing ? [...state.shapes, state.drawing] : state.shapes;
  for (const s of all) {
    if (s.type === 'rect') {
      ctx.beginPath();
      ctx.rect(s.x, s.y, s.w, s.h);
      ctx.fill();
      ctx.stroke();
    } else if (s.type === 'brush') {
      ctx.setLineDash([]);
      ctx.lineWidth = 20;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      ctx.strokeStyle = 'rgba(232, 74, 64, 0.35)';
      ctx.beginPath();
      s.pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
      ctx.stroke();
      ctx.strokeStyle = 'rgba(232, 74, 64, 0.95)';
      ctx.lineWidth = 1.2;
      ctx.setLineDash([5, 4]);
    } else if (s.type === 'polygon') {
      if (!s.pts.length) continue;
      ctx.beginPath();
      s.pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
      if (s.closed) ctx.closePath();
      ctx.fill();
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = 'rgba(232, 74, 64, 0.95)';
      s.pts.forEach((p) => {
        ctx.beginPath();
        ctx.arc(p.x, p.y, 3, 0, Math.PI * 2);
        ctx.fill();
      });
      ctx.fillStyle = 'rgba(232, 74, 64, 0.26)';
      ctx.setLineDash([5, 4]);
    }
  }
  ctx.restore();
  updateSelMeta();
}

function updateSelMeta() {
  const n = state.shapes.length;
  els.selUndo.disabled = n === 0;
  if (!state.base) {
    els.selMeta.textContent = '未选择区域。先加载一张图片。';
    return;
  }
  if (!n) {
    els.selMeta.textContent = '未选择区域。用矩形或画笔框出要修改的对象。';
    return;
  }
  const kinds = { rect: '矩形', brush: '画笔', polygon: '多边形' };
  const summary = state.shapes.map((s) => kinds[s.type]).join(' + ');
  els.selMeta.textContent = `已选择 ${n} 个区域（${summary}）。生成时会一并发送标注图。`;
}

els.overlay.addEventListener('pointerdown', (evt) => {
  if (!state.base || state.tool === 'none') return;
  els.overlay.setPointerCapture(evt.pointerId);
  const p = localPoint(evt);
  if (state.tool === 'rect') {
    state.drawing = { type: 'rect', x: p.x, y: p.y, w: 0, h: 0, ox: p.x, oy: p.y };
  } else if (state.tool === 'brush') {
    state.drawing = { type: 'brush', pts: [p] };
  } else if (state.tool === 'polygon') {
    if (state.drawing && state.drawing.type === 'polygon' && !state.drawing.closed) {
      state.drawing.pts.push(p);
    } else {
      state.drawing = { type: 'polygon', pts: [p], closed: false };
    }
  }
  redraw();
});

els.overlay.addEventListener('pointermove', (evt) => {
  if (!state.drawing) return;
  const p = localPoint(evt);
  if (state.drawing.type === 'rect') {
    state.drawing.x = Math.min(state.drawing.ox, p.x);
    state.drawing.y = Math.min(state.drawing.oy, p.y);
    state.drawing.w = Math.abs(p.x - state.drawing.ox);
    state.drawing.h = Math.abs(p.y - state.drawing.oy);
  } else if (state.drawing.type === 'brush') {
    state.drawing.pts.push(p);
  } else if (state.drawing.type === 'polygon') {
    // live preview handled by redraw with the tentative point
  }
  redraw();
});

function finishShape() {
  const d = state.drawing;
  if (!d) return;
  if (d.type === 'rect') {
    if (d.w > 4 && d.h > 4) {
      delete d.ox; delete d.oy;
      state.shapes.push(d);
    }
  } else if (d.type === 'brush') {
    if (d.pts.length > 1) state.shapes.push(d);
  } else if (d.type === 'polygon') {
    if (d.pts.length >= 3) {
      d.closed = true;
      state.shapes.push(d);
    }
  }
  state.drawing = null;
  redraw();
}

els.overlay.addEventListener('pointerup', () => {
  if (!state.drawing) return;
  if (state.drawing.type === 'polygon') return; // polygon closes on dblclick / enter
  finishShape();
});

els.overlay.addEventListener('dblclick', () => {
  if (state.tool !== 'polygon') return;
  finishShape();
});

window.addEventListener('keydown', (evt) => {
  if (evt.key === 'Enter' && state.tool === 'polygon' && state.drawing) {
    finishShape();
  }
  if (evt.key === 'Escape') {
    state.drawing = null;
    redraw();
  }
});

els.selClear.addEventListener('click', () => {
  state.shapes = [];
  state.drawing = null;
  redraw();
});

els.selUndo.addEventListener('click', () => {
  state.shapes.pop();
  redraw();
});

/* ---------- Mask export ---------- */
async function buildAnnotatedDataUrl() {
  if (!state.shapes.length) return '';
  const img = els.image;
  const w = img.naturalWidth || img.width;
  const h = img.naturalHeight || img.height;
  const scaleX = w / (els.overlay.width / (window.devicePixelRatio || 1));
  const scaleY = h / (els.overlay.height / (window.devicePixelRatio || 1));

  const cv = document.createElement('canvas');
  cv.width = w;
  cv.height = h;
  const ctx = cv.getContext('2d');
  ctx.drawImage(img, 0, 0, w, h);
  ctx.save();
  ctx.scale(scaleX, scaleY);
  ctx.fillStyle = 'rgba(232, 74, 64, 0.34)';
  ctx.strokeStyle = 'rgba(232, 74, 64, 1)';
  ctx.lineWidth = 2.4;
  for (const s of state.shapes) {
    if (s.type === 'rect') {
      ctx.fillRect(s.x, s.y, s.w, s.h);
      ctx.strokeRect(s.x, s.y, s.w, s.h);
    } else if (s.type === 'brush') {
      ctx.strokeStyle = 'rgba(232, 74, 64, 0.42)';
      ctx.lineWidth = 20;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      ctx.beginPath();
      s.pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
      ctx.stroke();
      ctx.strokeStyle = 'rgba(232, 74, 64, 1)';
      ctx.lineWidth = 2.4;
    } else if (s.type === 'polygon') {
      ctx.beginPath();
      s.pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
  }
  ctx.restore();
  return cv.toDataURL('image/png');
}

/* ---------- Upload ---------- */
function pickFile() { els.uploadFile.click(); }
els.uploadBtn.addEventListener('click', pickFile);
els.emptyUpload.addEventListener('click', pickFile);

els.uploadFile.addEventListener('change', async (e) => {
  const f = (e.target.files || [])[0];
  e.target.value = '';
  if (!f) return;
  try {
    const fd = new FormData();
    fd.append('file', f);
    const res = await api.upload('/api/blobs', fd);
    setBase(res.blob.sha256, res.blob.url, res.blob.width, res.blob.height);
    pushVersion({ sha: res.blob.sha256, url: res.blob.url, preview_url: res.blob.preview_url, label: '原图', prompt: '' });
    showToast('图片已加载', 'ok');
  } catch (err) {
    showToast(err.message, 'err');
  }
});

els.emptyGen.addEventListener('click', () => {
  const p = els.prompt.value.trim();
  if (!p) {
    showToast('请先在左侧输入要生成的画面描述', 'err');
    els.prompt.focus();
    return;
  }
  runGenerate({ mode: 'generate' });
});

/* ---------- Versions ---------- */
function pushVersion(v) {
  state.versions.unshift({ ...v, at: Date.now() });
  state.activeVersion = 0;
  renderVersions();
}

function renderVersions() {
  els.versionCount.textContent = String(state.versions.length);
  if (!state.versions.length) {
    els.versionList.innerHTML = '<div class="ed-version-empty">每次生成都会成为一个版本。<br>点选任意版本可回到该状态。</div>';
    return;
  }
  els.versionList.innerHTML = state.versions.map((v, i) => `
    <div class="ed-version-card ${i === state.activeVersion ? 'active' : ''}" data-idx="${i}">
      <img src="${esc(v.preview_url || v.url)}" alt="" loading="lazy">
      <div class="ed-version-meta">${esc(v.label || '版本')} · ${esc(fmtTime(v.at / 1000))}</div>
    </div>`).join('');
  els.versionList.querySelectorAll('[data-idx]').forEach((card) => {
    card.addEventListener('click', () => {
      const idx = Number(card.dataset.idx);
      const v = state.versions[idx];
      state.activeVersion = idx;
      setBase(v.sha, v.url, v.width, v.height);
      renderVersions();
    });
  });
}

/* ---------- Generate ---------- */
function setErrBox(err) {
  if (!els.errBox) return;
  if (!err) {
    els.errBox.hidden = true;
    els.errBox.innerHTML = '';
    return;
  }
  const d = describeError(err);
  els.errBox.innerHTML = `<div class="ed-err-msg">⚠ ${esc(d.message)}</div>${errorDetailHtml(err)}`;
  els.errBox.hidden = false;
}

function setBusy(on, text = '') {
  state.busy = on;
  els.generateBtn.disabled = on;
  els.loading.hidden = !on;
  if (text) els.loadingText.textContent = text;
  els.runState.textContent = on ? text || '处理中…' : '就绪';
  els.tbStatus.textContent = on ? '生成中' : '就绪';
  els.tbStatus.className = `badge ${on ? 'warn' : ''}`;
}

async function runGenerate({ mode } = {}) {
  if (state.busy) return;
  const up = picker.getValue();
  if (!up.hasUpstream) {
    window.dispatchEvent(new CustomEvent('cw:open-settings', { detail: { tab: 'upstreams', openAdd: true } }));
    return showToast('请先添加一个上游渠道', 'err');
  }
  const instruction = els.prompt.value.trim();
  if (!instruction) {
    showToast('请先填写修改指令', 'err');
    els.prompt.focus();
    return;
  }

  const isEdit = mode !== 'generate' && state.base;
  const extra = els.extra.value.trim();

  let prompt = instruction;
  const dataUrls = [];
  const blobShas = [];

  if (isEdit) {
    blobShas.push(state.base.sha);
    if (state.shapes.length && els.maskToggle.checked) {
      try {
        const annotated = await buildAnnotatedDataUrl();
        if (annotated) {
          dataUrls.push(annotated);
          prompt = `${instruction}\n\n第二张图是在原图上标注了需要修改区域的示意图：图中红色半透明覆盖处即为「要修改的对象」。请只替换该区域内被框选/涂抹的内容，保持未框选区域的构图、人物、文字、背景、光影和色调完全不变。`;
        }
      } catch (err) {
        const d2 = describeError(err);
        showToast(`标注图生成失败：${err.shortMessage || d2.message}`, 'err');
      }
    }
  }
  if (extra) prompt = `${prompt}\n\n补充要求：${extra}`;

  setBusy(true, isEdit ? '正在局部重绘…' : '正在生成…');
  setErrBox(null);
  const t0 = Date.now();
  try {
    const res = await api.post('/api/generate', {
      prompt,
      upstream_id: up.upstream_id,
      model: up.model,
      ratio: els.ratio.value,
      blob_shas: blobShas,
      data_urls: dataUrls,
      mode: isEdit ? 'edit' : 'generate',
      source_page: 'editor',
      meta: { mask_areas: state.shapes.length, mask_sent: dataUrls.length > 0 },
    });
    const out = (res.outputs || [])[0];
    if (!out) throw new Error('上游未返回图像');
    setBase(out.blob.sha256, out.blob.url, out.blob.width, out.blob.height);
    pushVersion({
      sha: out.blob.sha256,
      url: out.blob.url,
      preview_url: out.blob.preview_url,
      width: out.blob.width,
      height: out.blob.height,
      label: isEdit ? '局部重绘' : '生成',
      prompt,
      history_id: out.history?.id,
    });
    showToast(`完成（${((Date.now() - t0) / 1000).toFixed(1)}s）`, 'ok');
    els.runState.textContent = `完成 · ${((Date.now() - t0) / 1000).toFixed(1)}s`;
    state.shapes = [];
    redraw();
  } catch (err) {
    const d = describeError(err);
    showToast(err.shortMessage || d.message, 'err');
    els.runState.textContent = `失败：${err.shortMessage || d.message}`;
    setErrBox(err);
  } finally {
    setBusy(false);
  }
}

els.generateBtn.addEventListener('click', () => runGenerate({}));

/* ---------- Polish ---------- */
els.polishBtn.addEventListener('click', async () => {
  const text = els.prompt.value.trim();
  if (!text) return showToast('请先输入修改指令', 'err');
  els.polishBtn.disabled = true;
  try {
    // 指令润色由 DSH 自己的模型完成，与所选生图上游无关。
    const res = await api.post('/api/polish', {
      prompt: text,
      instruction: '你是图像局部重绘指令专家。请把用户的修改意图扩写为一条精确的中文编辑指令，明确「改什么、改成什么、必须保持什么不变」。直接输出指令，不加解释。',
    });
    els.prompt.value = res.polished;
    showToast('指令已润色', 'ok');
  } catch (err) {
    showToast(err.message, 'err');
  } finally {
    els.polishBtn.disabled = false;
  }
});

els.promptClear.addEventListener('click', () => {
  els.prompt.value = '';
  els.prompt.focus();
});

els.zoomFit.addEventListener('click', () => {
  if (!state.base) return;
  resizeOverlay();
  redraw();
});

/* ---------- Init ---------- */
(async () => {
  updateHint();
  renderVersions();
  const qs = new URLSearchParams(location.search);
  const sha = qs.get('blob');
  if (sha) {
    try {
      const res = await api.get(`/api/blobs/${sha}/meta`);
      const b = res.blob;
      setBase(b.sha256, b.url, b.width, b.height);
      pushVersion({ sha: b.sha256, url: b.url, preview_url: b.preview_url, width: b.width, height: b.height, label: '来自画布', prompt: '' });
    } catch (err) {
      showToast(`加载图片失败：${err.message}`, 'err');
    }
  } else if (qs.get('history')) {
    try {
      const res = await api.get(`/api/history/${qs.get('history')}`);
      const h = res.item;
      if (h && h.output_blob_sha) {
        setBase(h.output_blob_sha, h.url, h.width, h.height);
        pushVersion({ sha: h.output_blob_sha, url: h.url, preview_url: h.preview_url, width: h.width, height: h.height, label: '来自作品', prompt: h.prompt || '' });
        if (h.prompt) els.prompt.value = h.prompt;
      }
    } catch (err) {
      showToast(`加载作品失败：${err.message}`, 'err');
    }
  }
})();
