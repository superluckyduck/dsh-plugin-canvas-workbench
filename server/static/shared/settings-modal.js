/* Unified Settings & Multi-Upstream Management Modal */
import { api, esc, fmtBytes, showToast } from '/shared/api.js';

let modalEl = null;
let schemas = [];
let upstreams = [];
let settings = {};
let stats = null;
let dshCatalog = { providers: [], default: {}, selected: {} };
let activeTab = 'upstreams';
let editingId = null;
let showForm = false;

export function openSettingsModal({ tab = 'upstreams', openAdd = false } = {}) {
  activeTab = tab;
  if (openAdd) {
    editingId = null;
    showForm = true;
  }
  ensureModal();
  modalEl.hidden = false;
  loadAll();
}

export function closeSettingsModal() {
  if (modalEl) modalEl.hidden = true;
}

function ensureModal() {
  if (modalEl) return;
  modalEl = document.createElement('div');
  modalEl.className = 'cw-modal-backdrop';
  modalEl.hidden = true;
  modalEl.innerHTML = `
    <div class="cw-modal" role="dialog" aria-modal="true" aria-label="上游与系统设置">
      <div class="cw-modal-head">
        <h2>⚙ 上游渠道与统一设置</h2>
        <span class="cw-spacer"></span>
        <button type="button" class="btn sm ghost" data-close>✕ 关闭</button>
      </div>
      <div class="cw-modal-tabs">
        <button type="button" class="cw-modal-tab" data-tab="upstreams">上游渠道管理</button>
        <button type="button" class="cw-modal-tab" data-tab="global">全局生成参数</button>
        <button type="button" class="cw-modal-tab" data-tab="storage">统一存储与导入</button>
      </div>
      <div class="cw-modal-body" id="cwSettingsBody">加载中…</div>
    </div>`;
  modalEl.addEventListener('click', (e) => {
    if (e.target === modalEl || e.target.closest('[data-close]')) closeSettingsModal();
  });
  modalEl.querySelectorAll('[data-tab]').forEach((btn) => {
    btn.addEventListener('click', () => {
      activeTab = btn.dataset.tab;
      showForm = false;
      render();
    });
  });
  document.body.appendChild(modalEl);
}

async function loadAll() {
  try {
    const [sc, up, st, sg, dsh] = await Promise.all([
      api.get('/api/upstreams/schemas'),
      api.get('/api/upstreams'),
      api.get('/api/settings'),
      api.get('/api/storage/stats'),
      api.get('/api/dsh/models').catch(() => ({ providers: [], default: {}, selected: {} })),
    ]);
    schemas = sc.schemas || [];
    upstreams = up.items || [];
    settings = st.settings || {};
    stats = sg;
    dshCatalog = {
      providers: dsh.providers || [],
      default: dsh.default || {},
      selected: dsh.selected || {},
    };
  } catch (err) {
    showToast(`加载设置失败：${err.message}`, 'err');
  }
  render();
}

function render() {
  if (!modalEl) return;
  modalEl.querySelectorAll('[data-tab]').forEach((b) => b.classList.toggle('active', b.dataset.tab === activeTab));
  const body = modalEl.querySelector('#cwSettingsBody');
  if (activeTab === 'upstreams') renderUpstreamsTab(body);
  else if (activeTab === 'global') renderGlobalTab(body);
  else renderStorageTab(body);
}

function renderUpstreamsTab(body) {
  const editing = editingId ? upstreams.find((u) => u.id === editingId) : null;
  const schemaMap = Object.fromEntries(schemas.map((s) => [s.type, s]));

  if (showForm) {
    const curType = editing?.adapter_type || schemas[0]?.type || 'openai';
    const sc = schemaMap[curType] || schemas[0] || { fields: [], default_base_url: '', default_image_model: '', default_text_model: '' };
    body.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px">
        <strong>${editing ? `编辑上游 · ${esc(editing.name)}` : '添加新上游渠道'}</strong>
        <button type="button" class="btn sm" id="upCancelForm">← 返回列表</button>
      </div>
      <form id="upForm">
        <div class="grid-2">
          <div class="field">
            <label>渠道名称 *</label>
            <input type="text" name="name" required value="${esc(editing?.name || '')}" placeholder="如：OpenAI 中转 / LUPI / 通义万相">
          </div>
          <div class="field">
            <label>协议适配器 *</label>
            <select name="adapter_type" id="upAdapterType">
              ${schemas.map((s) => `<option value="${esc(s.type)}" ${s.type === curType ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}
            </select>
          </div>
        </div>
        <div class="grid-2">
          <div class="field">
            <label>API Base URL</label>
            <input type="url" name="base_url" id="upBaseUrl" value="${esc(editing?.base_url || sc.default_base_url || '')}" placeholder="https://api.openai.com/v1">
          </div>
          <div class="field">
            <label>API Key ${editing?.api_key_set ? `(已保存 ${esc(editing.api_key_masked)}，留空保持不变)` : ''}</label>
            <input type="password" name="api_key" placeholder="${editing?.api_key_set ? '留空不修改' : 'sk-...'}" autocomplete="new-password">
          </div>
        </div>
        <div class="grid-2">
          <div class="field">
            <label>默认生图模型</label>
            <input type="text" name="default_image_model" id="upImgModel" value="${esc(editing?.default_image_model || sc.default_image_model || '')}" placeholder="gpt-image-1 / wanx2.1-t2i-turbo">
          </div>
          <div class="field">
            <label>默认文本模型（可选，仅 /v1/chat/completions 兼容接口用）</label>
            <input type="text" name="default_text_model" id="upTxtModel" value="${esc(editing?.default_text_model || sc.default_text_model || '')}" placeholder="gpt-4o-mini">
          </div>
        </div>
        <div id="upExtraFields"></div>
        <div style="display:flex;gap:16px;margin:10px 0 14px">
          <label style="display:flex;align-items:center;gap:6px;font-size:12.5px">
            <input type="checkbox" name="is_default" style="width:auto" ${editing?.is_default || !upstreams.length ? 'checked' : ''}> 设为默认上游
          </label>
          <label style="display:flex;align-items:center;gap:6px;font-size:12.5px">
            <input type="checkbox" name="enabled" style="width:auto" ${editing ? (editing.enabled ? 'checked' : '') : 'checked'}> 启用此渠道
          </label>
        </div>
        <div style="display:flex;gap:8px;justify-content:flex-end">
          <button type="button" class="btn" id="upCancelForm2">取消</button>
          <button type="submit" class="btn primary">保存上游配置</button>
        </div>
      </form>`;

    const renderExtra = (type) => {
      const s = schemaMap[type];
      const host = body.querySelector('#upExtraFields');
      const extras = s?.extra_fields || [];
      if (!extras.length) { host.innerHTML = ''; return; }
      const cfg = editing?.config || {};
      host.innerHTML = `<div class="grid-2">${extras.map((f) => {
        const val = cfg[f.key] ?? f.default ?? '';
        if (f.kind === 'select') {
          return `<div class="field"><label>${esc(f.label)}</label><select data-cfg-key="${esc(f.key)}">${(f.options || []).map((o) => {
            const ov = typeof o === 'object' ? o.value : o;
            const ol = typeof o === 'object' ? o.label : o;
            return `<option value="${esc(ov)}" ${String(val) === String(ov) ? 'selected' : ''}>${esc(ol)}</option>`;
          }).join('')}</select></div>`;
        }
        return `<div class="field"><label>${esc(f.label)}</label><input type="text" data-cfg-key="${esc(f.key)}" value="${esc(val)}"></div>`;
      }).join('')}</div>`;
    };
    renderExtra(curType);

    body.querySelector('#upAdapterType').addEventListener('change', (e) => {
      const s = schemaMap[e.target.value];
      if (s && !editing) {
        body.querySelector('#upBaseUrl').value = s.default_base_url || '';
        body.querySelector('#upImgModel').value = s.default_image_model || '';
        body.querySelector('#upTxtModel').value = s.default_text_model || '';
      }
      renderExtra(e.target.value);
    });

    const back = () => { showForm = false; editingId = null; render(); };
    body.querySelector('#upCancelForm').addEventListener('click', back);
    body.querySelector('#upCancelForm2').addEventListener('click', back);

    body.querySelector('#upForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const config = {};
      body.querySelectorAll('[data-cfg-key]').forEach((el) => {
        config[el.dataset.cfgKey] = el.value;
      });
      const payload = {
        name: String(fd.get('name') || '').trim(),
        adapter_type: String(fd.get('adapter_type') || 'openai'),
        base_url: String(fd.get('base_url') || '').trim(),
        api_key: String(fd.get('api_key') || '').trim(),
        default_image_model: String(fd.get('default_image_model') || '').trim(),
        default_text_model: String(fd.get('default_text_model') || '').trim(),
        is_default: fd.get('is_default') === 'on',
        enabled: fd.get('enabled') === 'on',
        config,
      };
      try {
        if (editing) {
          if (!payload.api_key) delete payload.api_key;
          await api.patch(`/api/upstreams/${editing.id}`, payload);
          showToast('上游已更新', 'ok');
        } else {
          await api.post('/api/upstreams', payload);
          showToast('上游已添加', 'ok');
        }
        showForm = false;
        editingId = null;
        await loadAll();
        window.dispatchEvent(new CustomEvent('cw:upstreams-changed'));
      } catch (err) {
        showToast(err.message, 'err');
      }
    });
    return;
  }

  body.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;gap:8px;flex-wrap:wrap">
      <div style="font-size:12.5px;color:var(--ink-2)">
        所有页面（无限画布 / 面板生图 / 局部编辑 / OpenAI /v1 接口）共用以下上游渠道，支持多上游动态添加与按渠道路由。
      </div>
      <button type="button" class="btn primary" id="upAddBtn">＋ 添加上游渠道</button>
    </div>
    ${!upstreams.length ? `
      <div class="card" style="padding:28px;text-align:center;color:var(--ink-2)">
        尚未配置任何上游生图渠道。<br><br>
        <button type="button" class="btn primary" id="upAddEmptyBtn">立即添加第一个上游</button>
      </div>
    ` : upstreams.map((u) => `
      <div class="up-card ${u.is_default ? 'is-default' : ''}">
        <div style="min-width:0">
          <div class="up-card-title">
            <span>${esc(u.name)}</span>
            ${u.is_default ? '<span class="badge accent">默认</span>' : ''}
            <span class="badge">${esc(schemaMap[u.adapter_type]?.label || u.adapter_type)}</span>
            ${u.enabled ? '<span class="badge ok">已启用</span>' : '<span class="badge">已停用</span>'}
          </div>
          <div class="up-card-meta">
            ${esc(u.base_url || '(未填写 URL)')} · Key: ${u.api_key_set ? esc(u.api_key_masked) : '未设置'}
          </div>
          <div style="font-size:12px;color:var(--ink-2);margin-top:4px">
            默认生图：<code>${esc(u.default_image_model || '未指定')}</code> · 已缓存模型：<b>${(u.models || []).length}</b> 个
          </div>
        </div>
        <div class="up-card-actions">
          <button type="button" class="btn sm" data-test="${esc(u.id)}">测连通</button>
          <button type="button" class="btn sm" data-sync="${esc(u.id)}">拉模型</button>
          ${!u.is_default ? `<button type="button" class="btn sm" data-def="${esc(u.id)}">设默认</button>` : ''}
          <button type="button" class="btn sm" data-edit="${esc(u.id)}">编辑</button>
          <button type="button" class="btn sm danger" data-del="${esc(u.id)}">删除</button>
        </div>
      </div>
    `).join('')}`;

  const openNew = () => { editingId = null; showForm = true; render(); };
  body.querySelector('#upAddBtn')?.addEventListener('click', openNew);
  body.querySelector('#upAddEmptyBtn')?.addEventListener('click', openNew);

  body.querySelectorAll('[data-edit]').forEach((btn) => btn.addEventListener('click', () => {
    editingId = btn.dataset.edit;
    showForm = true;
    render();
  }));
  body.querySelectorAll('[data-def]').forEach((btn) => btn.addEventListener('click', async () => {
    await api.post(`/api/upstreams/${btn.dataset.def}/default`, {});
    showToast('已切换默认上游', 'ok');
    await loadAll();
    window.dispatchEvent(new CustomEvent('cw:upstreams-changed'));
  }));
  body.querySelectorAll('[data-del]').forEach((btn) => btn.addEventListener('click', async () => {
    if (!confirm('确认删除此上游渠道？')) return;
    await api.del(`/api/upstreams/${btn.dataset.del}`);
    showToast('已删除上游', 'ok');
    await loadAll();
    window.dispatchEvent(new CustomEvent('cw:upstreams-changed'));
  }));
  body.querySelectorAll('[data-test]').forEach((btn) => btn.addEventListener('click', async () => {
    btn.disabled = true;
    try {
      const res = await api.post(`/api/upstreams/${btn.dataset.test}/test`, {});
      showToast(res.ok ? `连通成功 (${res.latency_ms}ms): ${res.message}` : `连通失败: ${res.message}`, res.ok ? 'ok' : 'err');
      await loadAll();
    } catch (err) {
      showToast(err.message, 'err');
    } finally {
      btn.disabled = false;
    }
  }));
  body.querySelectorAll('[data-sync]').forEach((btn) => btn.addEventListener('click', async () => {
    btn.disabled = true;
    try {
      const res = await api.post(`/api/upstreams/${btn.dataset.sync}/sync-models`, {});
      showToast(`已同步 ${(res.models || []).length} 个模型`, 'ok');
      await loadAll();
      window.dispatchEvent(new CustomEvent('cw:upstreams-changed'));
    } catch (err) {
      showToast(`同步失败：${err.message}`, 'err');
    } finally {
      btn.disabled = false;
    }
  }));
}

function dshModelOptions(providerId, currentModel) {
  const provider = dshCatalog.providers.find((p) => p.id === providerId);
  if (!provider) return '';
  return (provider.models || [])
    .map((m) => `<option value="${esc(m.id)}" ${currentModel === m.id ? 'selected' : ''}>${esc(m.name || m.id)}</option>`)
    .join('');
}

function renderGlobalTab(body) {
  // 文案类能力（润色/分析）用 DSH 自己的模型，所以这里选的是 DSH 的 provider + model，
  // 而不是生图上游渠道。
  const providers = dshCatalog.providers || [];
  const selectedProvider = dshCatalog.selected.provider || dshCatalog.default.provider || providers[0]?.id || '';
  const selectedModel = dshCatalog.selected.model || dshCatalog.default.model || '';
  const defaultHint = dshCatalog.default.provider
    ? `留空则跟随 DSH 默认模型（${dshCatalog.default.provider} / ${dshCatalog.default.model}）`
    : '留空则跟随 DSH 默认模型';

  body.innerHTML = `
    <form id="globalSettingsForm">
      <div class="grid-2">
        <div class="field">
          <label>默认画幅比例</label>
          <select name="default_ratio">
            ${['1:1', '3:4', '4:3', '2:3', '3:2', '9:16', '16:9'].map((r) => `<option value="${r}" ${settings.default_ratio === r ? 'selected' : ''}>${r}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label>批量并发数 (1–16)</label>
          <input type="number" name="workers" min="1" max="16" value="${esc(settings.workers || 3)}">
        </div>
      </div>
      <div class="card" style="padding:12px;margin:4px 0 12px">
        <div style="font-size:12px;font-weight:600;margin-bottom:8px">✍️ 文案模型（润色 / 分析）</div>
        <div style="font-size:11.5px;color:var(--ink-3);margin-bottom:10px">
          使用 DSH 已配置的模型，不再借用生图上游渠道的文本模型。
        </div>
        <div class="grid-2">
          <div class="field">
            <label>DSH 模型提供方</label>
            <select name="dsh_provider" id="dshProviderSelect">
              <option value="">${esc(defaultHint)}</option>
              ${providers.map((p) => `<option value="${esc(p.id)}" ${selectedProvider === p.id ? 'selected' : ''}>${esc(p.name || p.id)}</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label>DSH 模型</label>
            <select name="dsh_model" id="dshModelSelect">
              <option value="">跟随默认</option>
              ${dshModelOptions(selectedProvider, selectedModel)}
            </select>
          </div>
        </div>
      </div>
      <div class="field">
        <label>本地导出目录</label>
        <input type="text" name="export_dir" value="${esc(settings.export_dir || '')}">
      </div>
      <div style="display:flex;justify-content:flex-end;margin-top:12px">
        <button type="submit" class="btn primary">保存全局参数</button>
      </div>
    </form>`;

  const providerSelect = body.querySelector('#dshProviderSelect');
  const modelSelect = body.querySelector('#dshModelSelect');
  providerSelect?.addEventListener('change', () => {
    const pid = providerSelect.value;
    const keep = pid === selectedProvider ? modelSelect.value : '';
    modelSelect.innerHTML = `<option value="">跟随默认</option>${dshModelOptions(pid, keep)}`;
  });

  body.querySelector('#globalSettingsForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const res = await api.patch('/api/settings', {
        default_ratio: fd.get('default_ratio'),
        workers: Number(fd.get('workers') || 3),
        dsh_provider: fd.get('dsh_provider'),
        dsh_model: fd.get('dsh_model'),
        export_dir: fd.get('export_dir'),
      });
      settings = res.settings || settings;
      showToast('全局设置已保存', 'ok');
    } catch (err) {
      showToast(err.message, 'err');
    }
  });
}

function renderStorageTab(body) {
  const s = stats || {};
  body.innerHTML = `
    <div class="grid-3" style="margin-bottom:14px">
      <div class="card" style="padding:12px"><div style="font-size:11.5px;color:var(--ink-3)">图片 Blob 总数</div><div style="font-size:22px;font-weight:700">${s.blob_count ?? '—'}</div><div style="font-size:11.5px;color:var(--ink-2)">去重占用 ${fmtBytes(s.blob_bytes)}</div></div>      <div class="card" style="padding:12px"><div style="font-size:11.5px;color:var(--ink-3)">素材库记录</div><div style="font-size:22px;font-weight:700">${s.assets_count ?? '—'}</div><div style="font-size:11.5px;color:var(--ink-2)">提示词模板 ${s.prompts_count ?? 0} 条</div></div>
      <div class="card" style="padding:12px"><div style="font-size:11.5px;color:var(--ink-3)">历史作品 / 画布存档</div><div style="font-size:22px;font-weight:700">${s.history_count ?? '—'} / ${s.boards_count ?? '—'}</div><div style="font-size:11.5px;color:var(--ink-2)">SQLite 体积 ${fmtBytes(s.db_bytes)}</div></div>
    </div>
    <div class="card" style="padding:12px;margin-bottom:14px;font-size:12px;color:var(--ink-2)">
      <div><b>统一数据根目录：</b><code>${esc(s.data_home || '')}</code></div>
      <div style="margin-top:4px"><b>数据库文件：</b><code>${esc(s.db_path || '')}</code></div>
    </div>
    <div class="card" style="padding:14px">
      <strong style="display:block;margin-bottom:8px">批量导入本机图片文件夹到素材库</strong>
      <div class="grid-2">
        <div class="field">
          <label>本机文件夹绝对路径</label>
          <input type="text" id="impFolderPath" placeholder="例如：D:\\my-assets\\portraits">
        </div>
        <div class="field">
          <label>目标素材库</label>
          <select id="impLibSelect"><option value="">加载中…</option></select>
        </div>
      </div>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px">
        <label style="display:flex;align-items:center;gap:6px;font-size:12px;color:var(--ink-2)">
          <input type="checkbox" id="impSubCat" checked style="width:auto"> 自动按子文件夹名归类
        </label>
        <button type="button" class="btn primary" id="impFolderBtn">开始导入</button>
      </div>
    </div>`;

  api.get('/api/libraries').then((res) => {
    const sel = body.querySelector('#impLibSelect');
    if (!sel) return;
    sel.innerHTML = (res.items || []).map((l) => `<option value="${esc(l.id)}">${esc(l.name)} (${l.asset_count})</option>`).join('');
  }).catch(() => {});

  body.querySelector('#impFolderBtn')?.addEventListener('click', async () => {
    const folder_path = body.querySelector('#impFolderPath').value.trim();
    const libId = body.querySelector('#impLibSelect').value;
    if (!folder_path || !libId) { showToast('请填写目录路径并选择素材库', 'err'); return; }
    const btn = body.querySelector('#impFolderBtn');
    btn.disabled = true;
    try {
      const r = await api.post(`/api/libraries/${libId}/import-folder`, {
        folder_path,
        category_from_subfolder: body.querySelector('#impSubCat').checked,
      });
      showToast(`导入完成：新增 ${r.imported} 张，跳过重复 ${r.skipped} 张`, 'ok');
      await loadAll();
      window.dispatchEvent(new CustomEvent('cw:assets-changed'));
    } catch (err) {
      showToast(`导入失败：${err.message}`, 'err');
    } finally {
      btn.disabled = false;
    }
  });
}

window.addEventListener('cw:open-settings', (e) => {
  openSettingsModal(e.detail || {});
});
