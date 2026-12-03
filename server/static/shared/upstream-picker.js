/* Reusable Upstream + Model Picker shared by Canvas, Panel, and Editor pages */
import { api, esc } from '/shared/api.js';

const STORAGE_KEY = 'cw_selected_upstream_model';

export function mountUpstreamPicker(container, { onChange, compact = false } = {}) {
  let upstreams = [];
  let state = loadSaved();

  function loadSaved() {
    try {
      return JSON.parse(sessionStorage.getItem(STORAGE_KEY) || '{}');
    } catch (_) {
      return {};
    }
  }
  function save() {
    try { sessionStorage.setItem(STORAGE_KEY, JSON.stringify(state)); } catch (_) {}
  }

  function render() {
    if (!upstreams.length) {
      container.innerHTML = `
        <div class="up-picker-empty">
          <span>尚未配置生图上游渠道</span>
          <button type="button" class="btn sm primary" data-open-settings="upstreams">＋ 添加上游</button>
        </div>`;
      container.querySelector('[data-open-settings]')?.addEventListener('click', () => {
        window.dispatchEvent(new CustomEvent('cw:open-settings', { detail: { tab: 'upstreams', openAdd: true } }));
      });
      onChange?.(getValue());
      return;
    }

    const active = upstreams.find((u) => u.id === state.upstream_id)
      || upstreams.find((u) => u.is_default)
      || upstreams[0];
    state.upstream_id = active.id;

    const imgModels = (active.models || []).filter((m) => m.kind !== 'text');
    const allModels = imgModels.length ? imgModels : (active.models || []);
    const modelIds = allModels.map((m) => m.id);
    if (active.default_image_model && !modelIds.includes(active.default_image_model)) {
      modelIds.unshift(active.default_image_model);
    }
    if (!state.model || (modelIds.length && !modelIds.includes(state.model))) {
      state.model = active.default_image_model || modelIds[0] || '';
    }
    save();

    const listId = `cw-models-${Math.random().toString(36).slice(2, 8)}`;
    container.innerHTML = `
      <div class="up-picker">
        <div class="up-picker-head">
          <span>生图上游与模型</span>
          <button type="button" class="btn sm ghost" data-manage-upstreams>管理上游 ⚙</button>
        </div>
        <div class="${compact ? '' : 'up-picker-row'}" style="${compact ? 'display:flex;flex-direction:column;gap:6px' : ''}">
          <select data-up-select aria-label="选择上游渠道" title="${esc(active.name)}${active.is_default ? ' (默认)' : ''}">
            ${upstreams.map((u) => `<option value="${esc(u.id)}" ${u.id === active.id ? 'selected' : ''}>${esc(u.name)}${u.is_default ? ' (默认)' : ''}</option>`).join('')}
          </select>
          <input type="text" data-model-input list="${listId}" value="${esc(state.model)}" placeholder="选择或输入模型名" autocomplete="off">
          <datalist id="${listId}">
            ${modelIds.map((id) => `<option value="${esc(id)}"></option>`).join('')}
          </datalist>
        </div>
      </div>`;

    const sel = container.querySelector('[data-up-select]');
    const inp = container.querySelector('[data-model-input]');
    sel.addEventListener('change', () => {
      state.upstream_id = sel.value;
      const next = upstreams.find((u) => u.id === state.upstream_id);
      state.model = next?.default_image_model || next?.models?.[0]?.id || '';
      save();
      render();
    });
    inp.addEventListener('input', () => {
      state.model = inp.value.trim();
      save();
      onChange?.(getValue());
    });
    container.querySelector('[data-manage-upstreams]').addEventListener('click', () => {
      window.dispatchEvent(new CustomEvent('cw:open-settings', { detail: { tab: 'upstreams' } }));
    });
    onChange?.(getValue());
  }

  async function refresh() {
    try {
      const res = await api.get('/api/upstreams?enabled_only=true');
      upstreams = res.items || [];
    } catch (_) {
      upstreams = [];
    }
    render();
  }

  function getValue() {
    const active = upstreams.find((u) => u.id === state.upstream_id) || upstreams[0] || null;
    return {
      upstream_id: active?.id || '',
      upstream_name: active?.name || '',
      model: state.model || active?.default_image_model || '',
      hasUpstream: Boolean(active),
    };
  }

  const onChanged = () => refresh();
  window.addEventListener('cw:upstreams-changed', onChanged);
  refresh();

  return {
    getValue,
    refresh,
    destroy: () => window.removeEventListener('cw:upstreams-changed', onChanged),
  };
}
