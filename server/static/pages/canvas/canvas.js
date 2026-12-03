/* Page 1: Infinite Node Canvas (无限画布) */
import { initAppShell, navigateToPage } from '/shared/app-shell.js';
import { api, debounce, describeError, errorDetailHtml, esc, fmtTime, showToast } from '/shared/api.js';
import { mountUpstreamPicker } from '/shared/upstream-picker.js';

const shell = initAppShell('canvas', {
  toolbarHtml: `
    <button type="button" class="btn sm" id="tbAddImage">＋ 图片节点</button>
    <button type="button" class="btn sm" id="tbAddText">＋ 提示词</button>
    <button type="button" class="btn sm primary" id="tbAddGen">＋ 生成器</button>
    <span style="width:1px;height:18px;background:var(--border)"></span>
    <button type="button" class="btn sm" id="tbUndo" title="撤销 (Ctrl+Z)" disabled>↶</button>
    <button type="button" class="btn sm" id="tbRedo" title="重做 (Ctrl+Shift+Z)" disabled>↷</button>
    <span class="cw-spacer"></span>
    <span class="badge" id="tbBoardTitle">未保存画布</span>
    <button type="button" class="btn sm" id="tbSaveBoard">保存存档</button>
    <button type="button" class="btn sm" id="tbOpenBoards">打开存档</button>
  `,
});

const upstreamPicker = mountUpstreamPicker(document.getElementById('cvUpstreamMount'), { compact: true });

/* ---------- Canvas State ---------- */
const state = {
  boardId: null,
  boardTitle: '未命名画布',
  nodes: [],
  edges: [],
  selectedId: null,
  connectingFrom: null,
  pan: { x: 80, y: 60 },
  zoom: 1,
  undoStack: [],
  redoStack: [],
  libraries: [],
  prompts: [],
  activeLibId: '',
  activeCatId: '',
  assetOffset: 0,
  assetTotal: 0,
  assets: [],
};

const els = {
  stage: document.getElementById('cvStage'),
  viewport: document.getElementById('cvViewport'),
  edgesSvg: document.getElementById('cvEdges'),
  nodesWrap: document.getElementById('cvNodes'),
  emptyHint: document.getElementById('cvEmptyHint'),
  zoomLabel: document.getElementById('cvZoomLabel'),
  inspBody: document.getElementById('cvInspBody'),
  libPills: document.getElementById('cvLibPills'),
  catPills: document.getElementById('cvCatPills'),
  assetGrid: document.getElementById('cvAssetGrid'),
  assetMore: document.getElementById('cvAssetMore'),
  assetSearch: document.getElementById('cvAssetSearch'),
  histGrid: document.getElementById('cvHistGrid'),
  histSearch: document.getElementById('cvHistSearch'),
  boardsModal: document.getElementById('cvBoardsModal'),
  boardsList: document.getElementById('cvBoardsList'),
  tbBoardTitle: document.getElementById('tbBoardTitle'),
  tbUndo: document.getElementById('tbUndo'),
  tbRedo: document.getElementById('tbRedo'),
};

function uid(prefix = 'n') {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
}

function pushUndo() {
  state.undoStack.push(JSON.stringify({ nodes: state.nodes, edges: state.edges }));
  if (state.undoStack.length > 40) state.undoStack.shift();
  state.redoStack = [];
  updateUndoButtons();
}

function updateUndoButtons() {
  els.tbUndo.disabled = !state.undoStack.length;
  els.tbRedo.disabled = !state.redoStack.length;
}

function undo() {
  if (!state.undoStack.length) return;
  state.redoStack.push(JSON.stringify({ nodes: state.nodes, edges: state.edges }));
  const snap = JSON.parse(state.undoStack.pop());
  state.nodes = snap.nodes;
  state.edges = snap.edges;
  updateUndoButtons();
  renderAll();
}

function redo() {
  if (!state.redoStack.length) return;
  state.undoStack.push(JSON.stringify({ nodes: state.nodes, edges: state.edges }));
  const snap = JSON.parse(state.redoStack.pop());
  state.nodes = snap.nodes;
  state.edges = snap.edges;
  updateUndoButtons();
  renderAll();
}

function stageCenterWorld() {
  const rect = els.stage.getBoundingClientRect();
  return {
    x: Math.round((rect.width / 2 - state.pan.x) / state.zoom - 130 + (Math.random() * 40 - 20)),
    y: Math.round((rect.height / 2 - state.pan.y) / state.zoom - 90 + (Math.random() * 40 - 20)),
  };
}

function addNode(type, extra = {}) {
  pushUndo();
  const pos = extra.x !== undefined ? { x: extra.x, y: extra.y } : stageCenterWorld();
  const base = {
    id: uid(type[0]),
    type,
    x: pos.x,
    y: pos.y,
    title: extra.title || (type === 'image' ? '图片节点' : type === 'text' ? '提示词' : '图像生成器'),
  };
  if (type === 'image') {
    Object.assign(base, {
      blob_sha: extra.blob_sha || '',
      url: extra.url || '',
      thumb_url: extra.thumb_url || '',
      role: extra.role || '参考图',
    });
  } else if (type === 'text') {
    Object.assign(base, { text: extra.text || '' });
  } else if (type === 'generator') {
    Object.assign(base, {
      prompt: extra.prompt || '',
      ratio: extra.ratio || '3:4',
      size: extra.size || '1024x1536',
      busy: false,
      lastError: '',
      lastErrorHtml: '',
    });
  }
  state.nodes.push(base);
  state.selectedId = base.id;
  renderAll();
  return base;
}

function deleteNode(nodeId) {
  pushUndo();
  state.nodes = state.nodes.filter((n) => n.id !== nodeId);
  state.edges = state.edges.filter((e) => e.from !== nodeId && e.to !== nodeId);
  if (state.selectedId === nodeId) state.selectedId = null;
  renderAll();
}

function connectNodes(fromId, toId) {
  if (!fromId || !toId || fromId === toId) return;
  const target = state.nodes.find((n) => n.id === toId);
  if (!target || target.type !== 'generator') {
    showToast('连线终点必须是「生成器节点」', 'err');
    return;
  }
  if (state.edges.some((e) => e.from === fromId && e.to === toId)) return;
  pushUndo();
  state.edges.push({ id: uid('e'), from: fromId, to: toId });
  renderAll();
}

function updateViewportTransform() {
  els.viewport.style.transform = `translate(${state.pan.x}px, ${state.pan.y}px) scale(${state.zoom})`;
  els.zoomLabel.textContent = `${Math.round(state.zoom * 100)}%`;
}

function fitView() {
  if (!state.nodes.length) {
    state.pan = { x: 80, y: 60 };
    state.zoom = 1;
    updateViewportTransform();
    return;
  }
  const rect = els.stage.getBoundingClientRect();
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const n of state.nodes) {
    minX = Math.min(minX, n.x);
    minY = Math.min(minY, n.y);
    maxX = Math.max(maxX, n.x + (n.type === 'generator' ? 300 : 260));
    maxY = Math.max(maxY, n.y + 260);
  }
  const w = Math.max(200, maxX - minX);
  const h = Math.max(200, maxY - minY);
  const z = Math.max(0.35, Math.min(1.15, Math.min((rect.width - 80) / w, (rect.height - 80) / h)));
  state.zoom = z;
  state.pan.x = (rect.width - w * z) / 2 - minX * z;
  state.pan.y = (rect.height - h * z) / 2 - minY * z;
  updateViewportTransform();
}

/* ---------- Rendering ---------- */
function renderAll() {
  updateViewportTransform();
  els.emptyHint.hidden = state.nodes.length > 0;
  els.tbBoardTitle.textContent = state.boardTitle || '未保存画布';
  renderNodes();
  renderEdges();
  renderInspector();
}

function renderNodes() {
  els.nodesWrap.innerHTML = state.nodes.map((n) => {
    const sel = n.id === state.selectedId ? 'selected' : '';
    const connOut = state.connectingFrom === n.id ? 'connecting' : '';
    let bodyHtml = '';
    if (n.type === 'image') {
      bodyHtml = n.blob_sha
        ? `<img class="cv-node-img" src="${esc(n.thumb_url || `/api/blobs/${n.blob_sha}/thumb`)}" alt="${esc(n.title)}" draggable="false">`
        : `<div style="padding:24px;text-align:center;color:var(--ink-3);font-size:12px">未载入图片<br>请在右侧上传或从左侧选择</div>`;
    } else if (n.type === 'text') {
      bodyHtml = `<div class="cv-node-text">${esc(n.text || '（空提示词，点击右侧编辑）')}</div>`;
    } else {
      const inputs = state.edges.filter((e) => e.to === n.id).map((e) => state.nodes.find((x) => x.id === e.from)).filter(Boolean);
      bodyHtml = `
        <div class="cv-linked-chips">
          ${inputs.length
            ? inputs.map((i) => `<span class="badge accent">${i.type === 'image' ? '🖼' : '📝'} ${esc(i.title.slice(0, 12))}</span>`).join('')
            : '<span class="badge">无连线输入（纯文生图）</span>'}
        </div>
        <div class="cv-node-text" style="margin-bottom:8px">${esc(n.prompt || '在右侧输入提示词或连入提示词节点')}</div>
        ${n.lastError ? `<div class="cv-node-err"><div>⚠ ${esc(n.lastError)}</div>${n.lastErrorHtml || ''}</div>` : ''}
        <button type="button" class="btn sm primary wide" data-run-gen="${esc(n.id)}" ${n.busy ? 'disabled' : ''}>
          ${n.busy ? '⏳ 正在生成…' : '▶ 运行生成'}
        </button>`;
    }

    const typeLabel = n.type === 'image' ? (n.role || '图片') : n.type === 'text' ? '提示词' : `生成器 · ${n.ratio}`;
    return `
      <div class="cv-node type-${n.type} ${sel}" data-node-id="${esc(n.id)}" style="left:${n.x}px;top:${n.y}px">
        ${n.type === 'generator' ? `<span class="cv-port in" data-port-in="${esc(n.id)}" title="点击完成连线输入"></span>` : ''}
        ${n.type !== 'generator' ? `<span class="cv-port out ${connOut}" data-port-out="${esc(n.id)}" title="点击连线到生成器"></span>` : ''}
        <div class="cv-node-head" data-drag-handle="${esc(n.id)}">
          <span class="badge">${esc(typeLabel)}</span>
          <span class="title">${esc(n.title)}</span>
          <button type="button" class="btn sm ghost" data-del-node="${esc(n.id)}" title="删除" style="padding:0 4px;height:20px">✕</button>
        </div>
        <div class="cv-node-body">${bodyHtml}</div>
      </div>`;
  }).join('');

  els.nodesWrap.querySelectorAll('[data-node-id]').forEach((el) => {
    const id = el.dataset.nodeId;
    el.addEventListener('pointerdown', (e) => {
      if (e.target.closest('button') || e.target.closest('.cv-port')) return;
      state.selectedId = id;
      renderAll();
    });
  });

  els.nodesWrap.querySelectorAll('[data-drag-handle]').forEach((handle) => {
    handle.addEventListener('pointerdown', (e) => {
      if (e.button !== 0 || e.target.closest('button')) return;
      e.stopPropagation();
      const id = handle.dataset.dragHandle;
      const node = state.nodes.find((n) => n.id === id);
      if (!node) return;
      state.selectedId = id;
      const startX = e.clientX, startY = e.clientY;
      const origX = node.x, origY = node.y;
      let moved = false;

      const onMove = (ev) => {
        const dx = (ev.clientX - startX) / state.zoom;
        const dy = (ev.clientY - startY) / state.zoom;
        if (!moved && (Math.abs(dx) > 3 || Math.abs(dy) > 3)) {
          pushUndo();
          moved = true;
        }
        node.x = Math.round(origX + dx);
        node.y = Math.round(origY + dy);
        const dom = els.nodesWrap.querySelector(`[data-node-id="${id}"]`);
        if (dom) { dom.style.left = `${node.x}px`; dom.style.top = `${node.y}px`; }
        renderEdges();
      };
      const onUp = () => {
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', onUp);
        if (!moved) renderAll();
      };
      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
    });
  });

  els.nodesWrap.querySelectorAll('[data-port-out]').forEach((p) => {
    p.addEventListener('click', (e) => {
      e.stopPropagation();
      const fromId = p.dataset.portOut;
      state.connectingFrom = state.connectingFrom === fromId ? null : fromId;
      if (state.connectingFrom) showToast('请点击目标「生成器节点」左侧圆点完成连线');
      renderNodes();
    });
  });

  els.nodesWrap.querySelectorAll('[data-port-in]').forEach((p) => {
    p.addEventListener('click', (e) => {
      e.stopPropagation();
      const toId = p.dataset.portIn;
      if (state.connectingFrom) {
        connectNodes(state.connectingFrom, toId);
        state.connectingFrom = null;
      } else {
        showToast('请先点击图片或提示词节点右侧圆点发起连线');
      }
    });
  });

  els.nodesWrap.querySelectorAll('[data-del-node]').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      deleteNode(btn.dataset.delNode);
    });
  });

  els.nodesWrap.querySelectorAll('[data-run-gen]').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      runGenerator(btn.dataset.runGen);
    });
  });
}

function renderEdges() {
  const OX = 4000, OY = 4000;
  const paths = [];
  for (const edge of state.edges) {
    const a = state.nodes.find((n) => n.id === edge.from);
    const b = state.nodes.find((n) => n.id === edge.to);
    if (!a || !b) continue;
    const domA = els.nodesWrap.querySelector(`[data-node-id="${a.id}"]`);
    const domB = els.nodesWrap.querySelector(`[data-node-id="${b.id}"]`);
    const x1 = a.x + (domA?.offsetWidth || 248) + OX;
    const y1 = a.y + (domA?.offsetHeight || 120) / 2 + OY;
    const x2 = b.x + OX;
    const y2 = b.y + (domB?.offsetHeight || 140) / 2 + OY;
    const dx = Math.max(60, Math.abs(x2 - x1) * 0.45);
    const d = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
    paths.push(`<path class="cv-edge-path" data-edge-id="${esc(edge.id)}" d="${d}"><title>点击断开连线</title></path>`);
  }
  els.edgesSvg.innerHTML = paths.join('');
  els.edgesSvg.querySelectorAll('[data-edge-id]').forEach((el) => {
    el.addEventListener('click', (e) => {
      e.stopPropagation();
      pushUndo();
      state.edges = state.edges.filter((x) => x.id !== el.dataset.edgeId);
      renderAll();
    });
  });
}

function renderInspector() {
  const n = state.nodes.find((x) => x.id === state.selectedId);
  if (!n) {
    els.inspBody.innerHTML = `
      <div class="cv-insp-section">
        <h4>节点属性检查器</h4>
        <p style="margin:0;font-size:12px;color:var(--ink-2)">
          点击画布中的任意节点查看或编辑属性。<br><br>
          <b>连线方式：</b>点击图片/提示词节点右侧蓝色圆点 → 再点击生成器节点左侧圆点。点击连线本身可断开。
        </p>
      </div>`;
    return;
  }

  if (n.type === 'image') {
    els.inspBody.innerHTML = `
      <div class="cv-insp-section">
        <h4>图片节点</h4>
        <div class="field"><label>标题</label><input type="text" id="inTitle" value="${esc(n.title)}"></div>
        <div class="field">
          <label>语义角色</label>
          <select id="inRole">
            ${['参考图', '人物', '服装', '姿势', '场景', '道具'].map((r) => `<option value="${r}" ${n.role === r ? 'selected' : ''}>${r}</option>`).join('')}
          </select>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;margin-top:10px">
          <button type="button" class="btn sm" id="inUploadImg">上传 / 替换本地图片</button>
          <input type="file" id="inUploadFile" accept="image/*" hidden>
          ${n.blob_sha ? `
            <button type="button" class="btn sm" id="inSendEditor">送去「局部编辑」 ↗</button>
            <button type="button" class="btn sm" id="inPromoteAsset">存入素材库…</button>
            <a class="btn sm" href="/api/blobs/${esc(n.blob_sha)}" download="${esc(n.title)}.png" style="text-decoration:none">下载原图</a>
          ` : ''}
          <button type="button" class="btn sm danger" id="inDelNode">删除节点</button>
        </div>
      </div>`;
    document.getElementById('inTitle').addEventListener('input', (e) => { n.title = e.target.value; renderNodes(); });
    document.getElementById('inRole').addEventListener('change', (e) => { n.role = e.target.value; renderNodes(); });
    document.getElementById('inUploadImg').addEventListener('click', () => document.getElementById('inUploadFile').click());
    document.getElementById('inUploadFile').addEventListener('change', async (e) => {
      const f = e.target.files?.[0];
      if (!f) return;
      const fd = new FormData();
      fd.append('file', f);
      try {
        const res = await api.upload('/api/blobs', fd);
        n.blob_sha = res.blob.sha256;
        n.url = res.blob.url;
        n.thumb_url = res.blob.thumb_url;
        n.title = n.title === '图片节点' ? f.name : n.title;
        renderAll();
      } catch (err) {
        showToast(err.message, 'err');
      }
    });
    document.getElementById('inSendEditor')?.addEventListener('click', () => navigateToPage('editor', { blob: n.blob_sha }));
    document.getElementById('inPromoteAsset')?.addEventListener('click', () => promoteBlobToLibrary(n.blob_sha, n.title));
    document.getElementById('inDelNode').addEventListener('click', () => deleteNode(n.id));
    return;
  }

  if (n.type === 'text') {
    els.inspBody.innerHTML = `
      <div class="cv-insp-section">
        <h4>提示词节点</h4>
        <div class="field"><label>标题</label><input type="text" id="inTitle" value="${esc(n.title)}"></div>
        <div class="field">
          <label>套用模板</label>
          <select id="inPromptTpl">
            <option value="">选择提示词模板…</option>
            ${state.prompts.map((p) => `<option value="${esc(p.id)}">${esc(p.title)}</option>`).join('')}
          </select>
        </div>
        <div class="field"><label>提示词内容</label><textarea id="inText" rows="6">${esc(n.text)}</textarea></div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn sm" id="inPolish" style="flex:1">✨ AI 润色</button>
          <button type="button" class="btn sm danger" id="inDelNode">删除</button>
        </div>
      </div>`;
    document.getElementById('inTitle').addEventListener('input', (e) => { n.title = e.target.value; renderNodes(); });
    document.getElementById('inText').addEventListener('input', (e) => { n.text = e.target.value; renderNodes(); });
    document.getElementById('inPromptTpl').addEventListener('change', (e) => {
      const p = state.prompts.find((x) => x.id === e.target.value);
      if (p) { n.text = p.body; n.title = p.title; renderAll(); }
    });
    document.getElementById('inPolish').addEventListener('click', async (e) => {
      if (!n.text.trim()) return showToast('请先输入草稿', 'err');
      e.target.disabled = true;
      try {
        // 文案润色由 DSH 自己的模型完成，与所选生图上游无关。
        const r = await api.post('/api/polish', { prompt: n.text });
        n.text = r.polished;
        renderAll();
        showToast('提示词已润色', 'ok');
      } catch (err) {
        showToast(err.message, 'err');
      } finally {
        e.target.disabled = false;
      }
    });
    document.getElementById('inDelNode').addEventListener('click', () => deleteNode(n.id));
    return;
  }

  // Generator node inspector
  els.inspBody.innerHTML = `
    <div class="cv-insp-section">
      <h4>生成器节点</h4>
      <div class="field"><label>标题</label><input type="text" id="inTitle" value="${esc(n.title)}"></div>
      <div class="field"><label>主提示词（自动合并连入的提示词节点）</label><textarea id="inGenPrompt" rows="5">${esc(n.prompt)}</textarea></div>
      <div class="grid-2">
        <div class="field">
          <label>画幅比例</label>
          <select id="inRatio">
            ${['1:1', '3:4', '4:3', '2:3', '3:2', '9:16', '16:9'].map((r) => `<option value="${r}" ${n.ratio === r ? 'selected' : ''}>${r}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label>像素尺寸</label>
          <select id="inSize">
            ${['1024x1024', '1024x1536', '1536x1024'].map((s) => `<option value="${s}" ${n.size === s ? 'selected' : ''}>${s}</option>`).join('')}
          </select>
        </div>
      </div>
      <div style="display:flex;gap:6px;margin-top:8px">
        <button type="button" class="btn primary" id="inRunBtn" style="flex:1" ${n.busy ? 'disabled' : ''}>${n.busy ? '生成中…' : '▶ 运行生成'}</button>
        <button type="button" class="btn danger" id="inDelNode">删除</button>
      </div>
    </div>`;
  document.getElementById('inTitle').addEventListener('input', (e) => { n.title = e.target.value; renderNodes(); });
  document.getElementById('inGenPrompt').addEventListener('input', (e) => { n.prompt = e.target.value; renderNodes(); });
  document.getElementById('inRatio').addEventListener('change', (e) => {
    n.ratio = e.target.value;
    if (n.ratio === '1:1') n.size = '1024x1024';
    else if (['3:4', '2:3', '9:16'].includes(n.ratio)) n.size = '1024x1536';
    else n.size = '1536x1024';
    renderAll();
  });
  document.getElementById('inSize').addEventListener('change', (e) => { n.size = e.target.value; });
  document.getElementById('inRunBtn').addEventListener('click', () => runGenerator(n.id));
  document.getElementById('inDelNode').addEventListener('click', () => deleteNode(n.id));
}

/* ---------- Generation ---------- */
async function runGenerator(genId) {
  const gen = state.nodes.find((n) => n.id === genId);
  if (!gen || gen.busy) return;
  const up = upstreamPicker.getValue();
  if (!up.hasUpstream) {
    window.dispatchEvent(new CustomEvent('cw:open-settings', { detail: { tab: 'upstreams', openAdd: true } }));
    return showToast('请先添加一个上游渠道', 'err');
  }

  const inputs = state.edges.filter((e) => e.to === genId).map((e) => state.nodes.find((x) => x.id === e.from)).filter(Boolean);
  const blobShas = inputs.filter((i) => i.type === 'image' && i.blob_sha).map((i) => i.blob_sha);
  const promptParts = [
    ...inputs.filter((i) => i.type === 'text' && i.text.trim()).map((i) => i.text.trim()),
    gen.prompt.trim(),
  ].filter(Boolean);
  const finalPrompt = promptParts.join('\n\n');
  if (!finalPrompt) return showToast('请输入提示词或连入提示词节点', 'err');

  gen.busy = true;
  gen.lastError = '';
  gen.lastErrorHtml = '';
  renderAll();
  try {
    const res = await api.post('/api/generate', {
      prompt: finalPrompt,
      upstream_id: up.upstream_id,
      model: up.model,
      ratio: gen.ratio,
      size: gen.size,
      blob_shas: blobShas,
      source_page: 'canvas',
    });
    const outputs = res.outputs || [];
    outputs.forEach((o, idx) => {
      const outNode = addNode('image', {
        x: gen.x + 350,
        y: gen.y + idx * 290,
        title: `生成结果 · ${res.model || ''}`.trim(),
        blob_sha: o.blob.sha256,
        url: o.blob.url,
        thumb_url: o.blob.thumb_url,
        role: '参考图',
      });
      state.edges.push({ id: uid('e'), from: gen.id, to: outNode.id });
    });
    showToast(`生成完成 (${(res.elapsed_ms / 1000).toFixed(1)}s)`, 'ok');
    loadHistorySide();
  } catch (err) {
    const d = describeError(err);
    gen.lastError = d.message;
    gen.lastErrorHtml = errorDetailHtml(err);
    showToast(`生成失败：${err.shortMessage || d.message}`, 'err');
  } finally {
    gen.busy = false;
    renderAll();
  }
}

async function promoteBlobToLibrary(blobSha, defaultTitle) {
  if (!state.libraries.length) return showToast('请先在「作品与素材」中创建一个素材库', 'err');
  const lib = state.libraries[0];
  const title = prompt(`存入素材库「${lib.name}」，请输入素材名称：`, defaultTitle || '画布图片');
  if (!title) return;
  try {
    await api.post('/api/assets/from-blob', { library_id: lib.id, blob_sha: blobSha, title });
    showToast(`已存入素材库「${lib.name}」`, 'ok');
    loadAssetsSide(true);
  } catch (err) {
    showToast(err.message, 'err');
  }
}

/* ---------- Sidebar Assets & History ---------- */
async function loadLibraries() {
  try {
    const [lr, pr] = await Promise.all([api.get('/api/libraries'), api.get('/api/prompts?limit=100')]);
    state.libraries = lr.items || [];
    state.prompts = pr.items || [];
    renderLibPills();
  } catch (_) {}
}

function renderLibPills() {
  els.libPills.innerHTML = [
    `<button type="button" class="chip ${!state.activeLibId ? 'active' : ''}" data-lib="">全部</button>`,
    ...state.libraries.map((l) => `<button type="button" class="chip ${state.activeLibId === l.id ? 'active' : ''}" data-lib="${esc(l.id)}">${esc(l.name)} (${l.asset_count})</button>`),
  ].join('');
  els.libPills.querySelectorAll('[data-lib]').forEach((b) => {
    b.addEventListener('click', () => {
      state.activeLibId = b.dataset.lib;
      state.activeCatId = '';
      renderLibPills();
      loadAssetsSide(true);
    });
  });

  const curLib = state.libraries.find((l) => l.id === state.activeLibId);
  if (curLib && curLib.categories?.length) {
    els.catPills.hidden = false;
    els.catPills.innerHTML = [
      `<button type="button" class="chip ${!state.activeCatId ? 'active' : ''}" data-cat="">全部分类</button>`,
      ...curLib.categories.map((c) => `<button type="button" class="chip ${state.activeCatId === c.id ? 'active' : ''}" data-cat="${esc(c.id)}">${esc(c.name)} (${c.count})</button>`),
    ].join('');
    els.catPills.querySelectorAll('[data-cat]').forEach((b) => {
      b.addEventListener('click', () => {
        state.activeCatId = b.dataset.cat;
        renderLibPills();
        loadAssetsSide(true);
      });
    });
  } else {
    els.catPills.hidden = true;
  }
}

async function loadAssetsSide(reset = false) {
  if (reset) { state.assetOffset = 0; state.assets = []; }
  const qs = new URLSearchParams({ limit: '40', offset: String(state.assetOffset) });
  if (state.activeLibId) qs.set('library_id', state.activeLibId);
  if (state.activeCatId) qs.set('category_id', state.activeCatId);
  const q = els.assetSearch.value.trim();
  if (q) qs.set('q', q);

  try {
    const res = await api.get(`/api/assets?${qs.toString()}`);
    state.assetTotal = res.total || 0;
    state.assets = reset ? (res.items || []) : [...state.assets, ...(res.items || [])];
    state.assetOffset = state.assets.length;
    els.assetMore.hidden = state.assets.length >= state.assetTotal;

    els.assetGrid.innerHTML = state.assets.length ? state.assets.map((a) => `
      <div class="cv-asset-card" data-add-asset="${esc(a.id)}" title="点击加入画布：${esc(a.title)}">
        <div class="cv-asset-thumb">
          ${a.kind === 'image' && a.thumb_url
            ? `<img src="${esc(a.thumb_url)}" loading="lazy" alt="${esc(a.title)}">`
            : `<div class="cv-asset-text-preview">${esc((a.text_content || a.description || '').slice(0, 90))}</div>`}
        </div>
        <div class="cv-asset-meta">${esc(a.title)}</div>
      </div>
    `).join('') : '<div style="grid-column:1/-1;text-align:center;padding:24px;color:var(--ink-3);font-size:12px">暂无匹配素材</div>';

    els.assetGrid.querySelectorAll('[data-add-asset]').forEach((card) => {
      card.addEventListener('click', () => {
        const a = state.assets.find((x) => x.id === card.dataset.addAsset);
        if (!a) return;
        if (a.kind === 'image' && a.blob_sha) {
          const roleMap = { person: '人物', garment: '服装', pose: '姿势', scene: '场景', prop: '道具' };
          addNode('image', { title: a.title, blob_sha: a.blob_sha, url: a.url, thumb_url: a.thumb_url, role: roleMap[a.facet] || '参考图' });
        } else {
          addNode('text', { title: a.title, text: a.text_content || a.description || a.title });
        }
      });
    });
  } catch (err) {
    showToast(`素材加载失败：${err.message}`, 'err');
  }
}

async function loadHistorySide() {
  const qs = new URLSearchParams({ limit: '40' });
  const q = els.histSearch.value.trim();
  if (q) qs.set('q', q);
  try {
    const res = await api.get(`/api/history?${qs.toString()}`);
    const items = (res.items || []).filter((h) => h.output_blob_sha);
    els.histGrid.innerHTML = items.length ? items.map((h) => `
      <div class="cv-asset-card" data-add-hist="${esc(h.id)}" title="点击放回画布：${esc(h.prompt)}">
        <div class="cv-asset-thumb"><img src="${esc(h.thumb_url)}" loading="lazy" alt=""></div>
        <div class="cv-asset-meta">${esc(h.prompt || h.model || '作品')}</div>
      </div>
    `).join('') : '<div style="grid-column:1/-1;text-align:center;padding:24px;color:var(--ink-3);font-size:12px">暂无生成记录</div>';

    els.histGrid.querySelectorAll('[data-add-hist]').forEach((card) => {
      card.addEventListener('click', () => {
        const h = items.find((x) => x.id === card.dataset.addHist);
        if (!h) return;
        addNode('image', { title: (h.prompt || '历史作品').slice(0, 20), blob_sha: h.output_blob_sha, url: h.url, thumb_url: h.thumb_url });
      });
    });
  } catch (_) {}
}

/* ---------- Boards Save & Load ---------- */
async function saveBoard() {
  const title = prompt('请输入画布存档名称：', state.boardTitle || '未命名画布');
  if (!title) return;
  const firstImg = state.nodes.find((n) => n.type === 'image' && n.blob_sha);
  try {
    const res = await api.post('/api/boards', {
      id: state.boardId,
      title: title.trim(),
      content: { nodes: state.nodes, edges: state.edges, pan: state.pan, zoom: state.zoom },
      thumb_blob_sha: firstImg?.blob_sha || null,
    });
    state.boardId = res.item.id;
    state.boardTitle = res.item.title;
    renderAll();
    showToast(`画布已保存（v${res.item.revision}）`, 'ok');
  } catch (err) {
    showToast(err.message, 'err');
  }
}

async function openBoardsModal() {
  els.boardsModal.hidden = false;
  els.boardsList.innerHTML = '加载中…';
  try {
    const res = await api.get('/api/boards');
    const items = res.items || [];
    els.boardsList.innerHTML = items.length ? items.map((b) => `
      <div class="up-card">
        <div style="display:flex;gap:10px;align-items:center">
          ${b.thumb_url ? `<img src="${esc(b.thumb_url)}" style="width:48px;height:48px;object-fit:cover;border-radius:6px">` : ''}
          <div>
            <div style="font-weight:600">${esc(b.title)} <span class="badge">v${b.revision}</span></div>
            <div style="font-size:12px;color:var(--ink-2)">${b.node_count} 个节点 · 更新于 ${fmtTime(b.updated_at)}</div>
          </div>
        </div>
        <div class="up-card-actions">
          <button type="button" class="btn sm primary" data-load-board="${esc(b.id)}">载入</button>
          <button type="button" class="btn sm danger" data-del-board="${esc(b.id)}">删除</button>
        </div>
      </div>
    `).join('') : '<div style="text-align:center;padding:24px;color:var(--ink-3)">暂无服务器画布存档</div>';

    els.boardsList.querySelectorAll('[data-load-board]').forEach((btn) => btn.addEventListener('click', async () => {
      const r = await api.get(`/api/boards/${btn.dataset.loadBoard}`);
      const c = r.item.content || {};
      state.boardId = r.item.id;
      state.boardTitle = r.item.title;
      state.nodes = c.nodes || [];
      state.edges = c.edges || [];
      state.pan = c.pan || { x: 80, y: 60 };
      state.zoom = c.zoom || 1;
      state.selectedId = null;
      els.boardsModal.hidden = true;
      renderAll();
      showToast(`已载入「${r.item.title}」`, 'ok');
    }));
    els.boardsList.querySelectorAll('[data-del-board]').forEach((btn) => btn.addEventListener('click', async () => {
      if (!confirm('确认删除此画布存档？')) return;
      await api.del(`/api/boards/${btn.dataset.delBoard}`);
      openBoardsModal();
    }));
  } catch (err) {
    els.boardsList.innerHTML = `<div style="color:var(--danger)">${esc(err.message)}</div>`;
  }
}

/* ---------- Events ---------- */
document.getElementById('tbAddImage').addEventListener('click', () => addNode('image'));
document.getElementById('tbAddText').addEventListener('click', () => addNode('text'));
document.getElementById('tbAddGen').addEventListener('click', () => addNode('generator'));
document.getElementById('cvEmptyAddGen').addEventListener('click', () => addNode('generator'));
document.getElementById('cvEmptyAddText').addEventListener('click', () => addNode('text'));
els.tbUndo.addEventListener('click', undo);
els.tbRedo.addEventListener('click', redo);
document.getElementById('tbSaveBoard').addEventListener('click', saveBoard);
document.getElementById('tbOpenBoards').addEventListener('click', openBoardsModal);
document.getElementById('cvBoardsClose').addEventListener('click', () => { els.boardsModal.hidden = true; });

document.querySelectorAll('[data-side-tab]').forEach((btn) => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('[data-side-tab]').forEach((b) => b.classList.toggle('active', b === btn));
    document.getElementById('sideAssets').hidden = btn.dataset.sideTab !== 'assets';
    document.getElementById('sideHistory').hidden = btn.dataset.sideTab !== 'history';
    if (btn.dataset.sideTab === 'history') loadHistorySide();
  });
});

els.assetSearch.addEventListener('input', debounce(() => loadAssetsSide(true), 220));
els.histSearch.addEventListener('input', debounce(() => loadHistorySide(), 220));
els.assetMore.addEventListener('click', () => loadAssetsSide(false));
document.getElementById('cvHistRefresh').addEventListener('click', loadHistorySide);

document.getElementById('cvQuickUploadBtn').addEventListener('click', () => {
  document.getElementById('cvQuickUploadInput').click();
});
document.getElementById('cvQuickUploadInput').addEventListener('change', async (e) => {
  const files = Array.from(e.target.files || []);
  if (!files.length) return;
  const targetLib = state.activeLibId || state.libraries[0]?.id;
  if (!targetLib) return showToast('请先在「作品与素材」创建素材库', 'err');
  let ok = 0;
  for (const f of files) {
    const fd = new FormData();
    fd.append('file', f);
    fd.append('library_id', targetLib);
    fd.append('title', f.name);
    try { await api.upload('/api/assets/upload', fd); ok++; } catch (_) {}
  }
  e.target.value = '';
  showToast(`已上传 ${ok} 张图片`, 'ok');
  await loadLibraries();
  loadAssetsSide(true);
});

// Stage Pan & Zoom
els.stage.addEventListener('pointerdown', (e) => {
  if (e.target.closest('.cv-node') || e.target.closest('.cv-zoom-bar') || e.target.closest('.cv-empty-card')) return;
  state.selectedId = null;
  state.connectingFrom = null;
  renderAll();
  els.stage.classList.add('panning');
  const sx = e.clientX, sy = e.clientY;
  const ox = state.pan.x, oy = state.pan.y;
  const onMove = (ev) => {
    state.pan.x = ox + (ev.clientX - sx);
    state.pan.y = oy + (ev.clientY - sy);
    updateViewportTransform();
  };
  const onUp = () => {
    els.stage.classList.remove('panning');
    window.removeEventListener('pointermove', onMove);
    window.removeEventListener('pointerup', onUp);
  };
  window.addEventListener('pointermove', onMove);
  window.addEventListener('pointerup', onUp);
});

els.stage.addEventListener('wheel', (e) => {
  e.preventDefault();
  const rect = els.stage.getBoundingClientRect();
  const mx = e.clientX - rect.left;
  const my = e.clientY - rect.top;
  const factor = e.deltaY < 0 ? 1.1 : 0.9;
  const next = Math.max(0.25, Math.min(2.4, state.zoom * factor));
  state.pan.x = mx - (mx - state.pan.x) * (next / state.zoom);
  state.pan.y = my - (my - state.pan.y) * (next / state.zoom);
  state.zoom = next;
  updateViewportTransform();
}, { passive: false });

document.getElementById('cvZoomIn').addEventListener('click', () => { state.zoom = Math.min(2.4, state.zoom * 1.15); updateViewportTransform(); });
document.getElementById('cvZoomOut').addEventListener('click', () => { state.zoom = Math.max(0.25, state.zoom / 1.15); updateViewportTransform(); });
document.getElementById('cvZoomFit').addEventListener('click', fitView);

window.addEventListener('keydown', (e) => {
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
    e.preventDefault();
    if (e.shiftKey) redo(); else undo();
  } else if (e.key === 'Delete' || e.key === 'Backspace') {
    if (state.selectedId) deleteNode(state.selectedId);
  } else if (e.key.toLowerCase() === 'f') {
    fitView();
  }
});

window.addEventListener('cw:assets-changed', async () => {
  await loadLibraries();
  loadAssetsSide(true);
});

/* ---------- Init ---------- */
(async () => {
  await loadLibraries();
  await loadAssetsSide(true);
  const qs = new URLSearchParams(location.search);
  const initBlob = qs.get('blob');
  if (initBlob) {
    const imgNode = addNode('image', {
      x: 100, y: 120, title: '传入图片',
      blob_sha: initBlob, url: `/api/blobs/${initBlob}`, thumb_url: `/api/blobs/${initBlob}/thumb`,
    });
    const genNode = addNode('generator', { x: 430, y: 120, prompt: '' });
    state.edges.push({ id: uid('e'), from: imgNode.id, to: genNode.id });
  }
  renderAll();
})();
