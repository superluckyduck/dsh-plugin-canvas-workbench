# 架构细节（DETAIL）

## 进程与集成

- `host.js`：DSH 插件宿主。直接 `spawn` `python -m uvicorn main:app`（工作目录 `server/`），注入 `DSH_CANVAS_WORKBENCH_HOME` 与端口；提供一条状态路由 `/api/canvas-workbench.status`（`GET` 读状态，`POST` 带 `{ "action": "start" | "stop" | "restart" }` 执行动作）。不做任何目录同步、不写 `.plugin-root`、不读取父仓库。
- `client.js`：DSH 侧边栏 / 面板入口，四个 tab 指向四个页面 URL；顶栏「⚙ 上游与设置」通过 `postMessage`（`dsh-open-settings`）打开弹窗，并下发 `dsh-theme` 同步明暗主题。
- `cordis.patch.yml`：默认 `port: 8192`、`autoStart`、watchdog。

## 后端目录

```
server/
├── main.py                 应用装配：init_db + seed_builtin_prompts + 路由挂载
│                           页面 HTML 注入 ?v=<静态文件 mtime 戳>，避免升级后浏览器仍用旧 CSS/JS
├── core/
│   ├── paths.py            运行时路径（DATA_HOME / db / blobs / thumbs / tmp / exports / catalog / catalog-images）
│   ├── db.py               SQLite schema（14 张表）+ 连接与迁移
│   ├── audit.py            破坏性操作审计：追加写 data_home/audit.log
│   └── blobs.py            SHA-256 内容寻址存储、dataURL 解码、WebP 缩略图、存储统计
├── providers/
│   ├── base.py             RATIO_TO_SIZE / SIZE_TO_RATIO、ADAPTER_SCHEMAS、请求响应模型、BaseAdapter
│   ├── openai_compat.py    /v1/images/generations、/v1/images/edits（multipart→JSON 回退、edits_style）
│   ├── lupi_async.py       LUPI 异步任务：Idempotency-Key + 轮询
│   ├── dashscope.py        阿里云 DashScope 原生 qwen-image / wanx
│   ├── minimax.py          MiniMax 原生 image-01
│   ├── relay_pool.py       本地号池 / 反代中转
│   ├── net.py              httpx 客户端工厂（settings.use_system_proxy 控制是否继承系统代理）
│   └── registry.py         适配器注册表
├── services/
│   ├── settings_svc.py     全局生成参数
│   ├── upstreams_svc.py    上游 CRUD / 默认上游 / 密钥掩码 / 同步模型 / 连通性测试
│   ├── jobs_svc.py         JobManager：同步与批量执行、并发 worker、取消、ZIP 打包
│   ├── history_svc.py      统一历史（生成作品）
│   ├── assets_svc.py       素材库 / 分类 / 标签 / 素材、本机目录导入、软删除与清空
│   ├── prompts_svc.py      {{变量|默认值}} 模板渲染、版本表、内置模板
│   ├── composer_svc.py     面板提示词编排（风格 / 版式 / 配色 / 文案拆卡）
│   ├── catalog_images_svc.py  目录配图补全：576 张样例图从上游仓库下载到 data_home/catalog-images
│   └── boards_svc.py       无限画布存档与草稿
├── api/                    REST 路由（见下）
└── static/
    ├── shared/             theme.css、api.js、app-shell.js、upstream-picker.js、settings-modal.js、字体
    └── pages/canvas|panel|editor|gallery/
```

## 数据模型（单库，全部表）

| 表 | 用途 |
| --- | --- |
| `settings` | 全局生成参数（默认比例、张数、并发、是否走系统代理等） |
| `upstreams` | 上游渠道：`kind`、`api_root`、`api_key`、`model_image`、`model_text`、`extra`、`is_default` |
| `blobs` | SHA-256 → 绝对路径、mime、宽高、字节数；图片与文本共用 |
| `libraries` | 素材库：`facet`（garment/pose/person/scene/prop/prompt/general）、描述、排序 |
| `categories` | 库内分类（一层） |
| `tags` | 标签 |
| `assets` | 素材：`kind=image|text`、`blob_sha`、`text_content`、`favorite`、`deleted_at`、`meta_json` |
| `asset_categories` / `asset_tags` | 多对多 |
| `prompts` / `prompt_versions` | 提示词模板与版本 |
| `history` | 统一生成历史：prompt、参数、`output_blob_sha`、`source_page`、`favorite`、错误信息 |
| `boards` | 无限画布存档 |
| `panel_drafts` | 面板生图草稿 |

## API 一览（66 个路径 / 81 个操作）

- 上游与配置：`GET/POST/PATCH/DELETE /api/upstreams*`、`/api/upstreams/schemas`、`/api/upstreams/{id}/{default,test,sync-models}`、`GET/PATCH /api/settings`、`GET /api/dsh/models`（DSH 模型目录，供文案能力选择）、`GET /api/storage/stats`
- Blob：`POST /api/blobs`、`GET /api/blobs/{sha}`（原图 / `?/thumb` card 360 / `?/preview` 960 / `?/meta` / `?/download`）
- 素材：`/api/libraries*`、`/api/libraries/{id}/categories`、`/api/libraries/{id}/import-folder`、`/api/assets*`（upload / from-blob / text / delete / restore / purge）、`/api/categories/{id}`、`/api/tags`、`/api/facets`
- 提示词：`/api/prompts*`、`/api/prompts/{id}/versions`、`POST /api/prompts/render`
- 生成：`POST /api/generate`、`POST /api/generate/batch`、`GET /api/jobs*`、`POST /api/jobs/{id}/cancel`、`POST /api/polish`（文案润色）、`POST /api/panel/analyse`（生图分析对话）
- 面板编排：`GET /api/catalog`（每项带 `img_rel`/`img_url`）、`POST /api/panel/compose`、`POST /api/panel/split`
- 目录配图：`GET /api/catalog/img/{rel:path}`、`GET /api/catalog/samples`、`POST /api/catalog/samples/sync`
- 历史：`GET/DELETE /api/history*`、`POST /api/history/{id}/favorite`、`POST /api/history/{id}/promote`、`POST /api/history/zip`
- 画布：`/api/boards*`、`/api/drafts*`
- 标准 OpenAI 兼容网关：`GET /v1/models`、`POST /v1/images/generations`、`POST /v1/images/edits`、`POST /v1/chat/completions`（按 `model` 自动选择上游；这是**对外**的兼容接口，面板自身的文案能力不走这里）

## 文案类模型走 DSH 自己的模型

润色（`/api/polish`）与生图分析（`/api/panel/analyse`）**不再借用生图上游渠道的文本模型**，而是调用 DSH 已配置的模型。

链路（`server/services/dsh_llm_svc.py` ↔ `host.js`）：

1. Host 进程里的 `host.js` 用 `ctx.inject(['webServer'], ...)` 注册一条**非 `/api`** 的精确路由 `/canvas-workbench/llm`。
   不能挂在 `/api` 下：`/api` 整段被 `@deepseek-ai/dsh-client-connection` 的 `connection.admit()` 浏览器鉴权挡住，Python 子进程没有 DSH 的会话 cookie。
2. 路由带一次性令牌（`randomBytes(24)`，请求头 `x-canvas-workbench-token`），通过两条途径交给 Python：spawn 环境变量 `DSH_CANVAS_WORKBENCH_LLM_URL` / `DSH_CANVAS_WORKBENCH_LLM_TOKEN`，以及 `data_home/llm-bridge.json`（`{url, token, pid}`，环境变量缺失时兜底）。
3. Host 侧通过 `ctx.get('llm')` / `ctx.get('agentDefaultModel')` 拿 DSH 服务（不 import `@deepseek-ai/*` 包），按 `dsh-session-title-llm` 的姿势调用：`llm.prepareCall({provider, model, temperature?, maxTokens?}, signal)` → 把 `call.config` 展开成 `GenerateOptions`（**必须展开**，否则 `callConfigEquals` 校验失败报 `INVALID_PREPARED_CALL`）→ `for await (const chunk of call.stream(options))` 累加 `text-delta`，并从终止 `finish` 块读 `reason.kind` / `reason.failure`（适配器错误**不会抛异常**，只会变成终止块）。
4. 协议：`{op:'chat'}` 返回 `{text, provider, model}`；`{op:'models'}` 返回 `{providers, default}`；`{op:'default'}` 只读默认选择。
5. 模型选择顺序：请求显式指定 → 插件设置 `dsh_provider`/`dsh_model` → DSH 的默认模型（`agentDefaultModel.currentSelection()`）。三者都拿不到时报 `NO_MODEL`，提示去「设置 → 全局生成参数」里选。

前端「⚙ 上游与设置 → 全局生成参数」里的「✍️ 文案模型（润色 / 分析）」卡片就是这个选择器（`GET /api/dsh/models` 拉目录）。
上游表单里的「默认文本模型」只用于对外 `/v1/chat/completions` 兼容接口，与面板文案无关。

## 上游适配器

前端「⚙ 上游与设置 → 上游渠道管理」可直接新增渠道，表单字段由 `GET /api/upstreams/schemas` 驱动（`extra_fields` + `kind` + options），无需改代码：

| kind | 说明 |
| --- | --- |
| `openai` | OpenAI 兼容图像接口，支持 `edits_style = auto/json/multipart/off` |
| `lupi` | LUPI 异步任务接口 |
| `dashscope` | 阿里云 DashScope（`api_root` 填 `https://dashscope.aliyuncs.com/api/v1`） |
| `minimax` | MiniMax 原生 `image-01` |
| `relay_pool` | 本地号池 / 反代中转 |

图片尺寸统一按 `ratio` 换算（`RATIO_TO_SIZE`），编辑类请求可同时携带底图 blob 与标注图 dataURL。

## 与 DSH 宿主集成的硬约束（血泪教训）

这五条踩错任意一条都会让 DSH **启动失败、侧栏空白或文案能力不可用**，且报错信息分散在 `~/.dsh/logs/` 里不易定位：

1. **`dsh.client.platform` 必须是字符串**，不是数组。
   写 `["web","desktop"]` 会让 `@deepseek-ai/dsh-client-modules`（DSH 的必需插件）在 `parseDshClient` 里抛
   `client-modules: <pkg> dsh.client.platform must be a string`，于是 `dsh: startup failed: 1 required plugin did not activate`，
   **整个 DSH 起不来**。正确写法：`"platform": "web"`。同一处 `inject` / `external` 必须是字符串数组，`immediately` 必须是布尔；
   `entry` 字段不存在，不会被读取。

2. **`client.js` 必须是经典脚本**，用 `window.__ModuleLoader__.load({ id, factory(require) { ... } })` 包裹，
   `factory` 返回 `{ name, inject: ['slots', 'locale'], apply(ctx) }`。React 通过 `require('react')` 取。
   直接写 ESM `import * as React from 'react'` 会在渲染进程报
   `Uncaught SyntaxError: Cannot use import statement outside a module`，侧栏入口与面板都不会出现。

3. **Host 插件 `apply()` 不能抛错、不能同步阻塞**。
   `inject` 要写真实服务名（本插件用 `['connection']`）；写成 `{ required: [], optional: [...] }` 会被当成在等名为
   `required` / `optional` 的服务，插件永久 `pending`。
   探测 Python 一律用异步 `spawn` + 超时（旧实现用 `spawnSync` 会阻塞事件循环十几秒），子进程 `unref()` 且不接 DSH 的 stdio。
   `apply()` 的同步段与 `startServer()` 都包在 try/catch 里；万一仍有未捕获的拒绝，会写 `~/.dsh/canvas-workbench/crashed.json`，
   下次激活时读出来打一条 warn 再删掉——否则 `apply()` 里的抛错在 croner 里会变成 unhandled rejection，症状就是「重启后插件没反应」。

5. **后端进程的生命周期要跨会话兜住**。
   DSH 被强制结束（「停止」按钮 / 崩溃）时子进程不会被回收，端口上留下一个跑着**旧代码**的 uvicorn。
   旧实现一看到 `/health` 回 `service === 'canvas-workbench'` 就报 `already-running` 并复用，于是新版本永远不生效，
   `server.log` 里反复出现 `[Errno 10048] error while attempting to bind on address ('127.0.0.1', 8192)`。
   现在的规则：本次会话自己拉起的孩子 → 复用；上次会话遗留的 → 第一次先 `adopt`（复用但标记 `adopted`），
   之后若发现孩子不在就按端口 `reclaim`（Windows 用 `Get-NetTCPConnection -LocalPort <port> -State Listen` +
   `Stop-Process -Force`，POSIX 用 `fuser -k`/`lsof`）再自起新进程。页面切换触发的 effect 清理**不杀后端**。

4. **给 Python 后端的回调路由不要放在 `/api` 下**。
   `/api` 前缀被 `dsh-client-connection` 的浏览器鉴权整段接管（无 cookie 直接 401 `unauthorized` / 403 `forbidden`），
   本机子进程没有这个 cookie。要自建通道就用 `ctx.inject(['webServer'], (webCtx) => webCtx.webServer.register({kind:'exact', path, handler}))`，
   路径避开 `/api`（本插件用 `/canvas-workbench/llm`），并自带令牌校验。

逃生开关：设置环境变量 `DSH_CANVAS_WORKBENCH_DISABLE=1` 后重启 DSH，本插件会完全跳过（不拉进程、不注册路由）。

## 前端约定

三个共享层文件，四页都只引它们，避免各页各写一套：

- `static/shared/app-shell.js`：顶栏 + 四页导航 + 主题（`dsh-theme`）+ 「⚙ 上游与设置」按钮（壳层注入，页面不要再自己塞）。
- `static/shared/upstream-picker.js`：`mountUpstreamPicker(el, {compact})`，把 `upstreams` 表渲染成「渠道 + 模型」两个控件，选择结果存 `sessionStorage.cw_selected_upstream_model`，四页共用同一选择。
- `static/shared/settings-modal.js`：唯一配置入口，三个 tab（上游渠道管理 / 全局生成参数 / 统一存储与导入），上游表单由 `/api/upstreams/schemas` 动态渲染；「全局生成参数」里的文案模型下拉由 `/api/dsh/models` 驱动。

各页分工（`pages/<id>/index.html` + `<id>.css` + `<id>.js`）：

| 页 | 关键实现 |
| --- | --- |
| `canvas` | 节点图 + 端口连线 + 缩放平移；左右侧栏分别挂素材库（`/api/assets`）与历史（`/api/history`）；画布存档走 `/api/boards` |
| `panel` | 三段引导；风格/版式/配色用「可搜索分组选择器」（自绘，不用 `<select>`，避免 220 个 option 拖慢页面）；结果卡支持存库 / 下载 / 去局部编辑 / 送画布；批量走 `/api/generate/batch` + `/api/jobs?batch_id=` 轮询 |
| `editor` | canvas 覆盖层画 rect / brush / polygon，导出「标注 PNG」作为第二张图送 `/api/generate?mode=edit`，提示词里声明「第二张图是标注示意图，只改红色区域」；右侧为会话内版本链 |
| `gallery` | 三 tab（作品 / 素材 / 提示词）+ rail 过滤器（库 / 分类 / 标签 / 收藏）；文本素材渲染为「提示词卡」；支持 `?library=` `?tab=` 深链 |

## 静态资源缓存策略

- 页面 HTML 由 `main.page_html` 渲染，把 `/shared/*`、`/pages/*` 的 `href/src` 追加 `?v=<最新静态文件 mtime 戳>`；HTML 自身 `Cache-Control: no-cache, must-revalidate`。
- `/api/blobs/{sha}` 因内容寻址而 `immutable, max-age=31536000`。

## 已知边界

- 局部编辑的版本链是**会话内**的（右侧「本会话版本」），落库的是每次生成的 `history`；跨会话回看请从「作品与素材 → 作品」进入。
- `/api/generate` 需要至少一个已启用的上游；未配置时四个页面都会给出「尚未配置生图上游渠道 → 添加上游」引导。
- 面板目录的 576 张配图（370 风格 / 170 版式 / 36 配色）**不在发布包里**，首次启动后台从 `raw.githubusercontent.com/yang0/handraw-style` 补齐到 `data_home/catalog-images`（约 32 MB）。断网时选择器只显示渐变占位，不影响生成；离线机可先跑 `scripts/sync_catalog_images.py`。
- 素材软删 / 物理清除 / 删库会追加写入 `data_home/audit.log`，目前没有查看界面；删库会把库内素材一并软删，避免孤儿素材继续计入统计。
