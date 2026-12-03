# 统一化迁移记录（MIGRATION）

旧插件：`E:\apps\project\edgeever-dev\canvas-studio\dsh-plugin`（`dsh-plugin-canvas-workbench` v0.3.0，181 个文件，嵌在 `canvas-studio` 单体仓库里，未纳入独立版本控制）。
新插件：`E:\apps\project\dsh-test\dsh-plugin-canvas-workbench`（v1.0.0，独立工程，零外部仓库依赖）。

## 一、旧插件的五类分歧

### 1. 前端页面 / 导航分散
- 站点有 6 个页面 + 5 个弹窗 + 3 套导航：`index.workbench.html`（7579 行，含 panel 与 canvas 双模式 pill 切换）、`canvas/maicanvas.html`、`canvas/gallery.html`、`relay/index.html`（管理后台）、`data-admin/index.html`（数据管理）、若干 fullscreen dialog（`pages.js`）。
- 两套模式靠 `body[data-app-mode]` + CSS 作用域在构建期合并，`scripts/build-static.py` 用字符串拼接生成 `index.html`。
- 结论：页面职责重复（画廊 / 素材 / 历史 / 管理后台互相重叠），导航入口不一致，用户无法判断该去哪。

### 2. 上游配置与调用链断裂
- 后端存在 4 个协议（`openai` / `lupi` / `dashscope` / `minimax`）+ 号池反代，但入口不统一：
  - `openai_shim.py` 丢弃请求里的 `model`，只走「当前激活的单一 profile」，无法按模型路由。
  - `maicanvas.js` 直接请求 `/upstream/health`、`/lupi/v1/images/*`、`/orbitix/v1/images/*`，这三个路径在新插件里全是 404。
  - 前端存在 3 处配置界面（设置弹窗、面板顶部、maicanvas 的 providerSelect）。
  - `gallery.js` 只读浏览器 IndexedDB（`canvas_studio_history`，上限 200），与后端 `history.jsonl`、SQLite 完全脱节。

### 3. 存储与历史四分五裂
- 图片目录 5 处：`images/`、`canvas-library/images/`、`refs/`、`thumbs/`、旧库 `assets/img`。
- 历史 4 套：浏览器 IndexedDB、`history.jsonl`、SQLite `history`、`workbench_meta`。
- `canvas_store.py` 仍使用旧 schema（`assets.facet` / `assets.category` 字符串 / `assets.tags` 字符串），迁移脚本建好了 `categories` / `tags` / `asset_*` 归一化表却**从未被读写**。
- `mirror_asset()` 会把每次上传/生成的图硬链接到 `images/`、`history.jsonl`、`THUMB_DIR` 三处。

### 4. 配置来源四套
`config.local.json`（`provider_profiles`、`output_dir`、`workers`、`wx_gateway`）、环境变量 `.env`（`UPSTREAM_URL`、`LUPI_API_KEY`、`ORBITIX_API_KEY`）、SQLite `settings`、以及各页面的 `localStorage`。改一处不生效，且密钥明文散落。

### 5. 对父仓库的硬耦合
- `host.js`：`CANVAS_LEGACY_ROOT = resolve(PLUGIN_DIR, '..', '..')`，并把 `server/` 全量 `syncTree` 到 `~/.dsh/image-workbench/server`。
- `canvas_api.py: _legacy_roots()` 硬编码 `huanzhuang` 与 `zishi/ai-pose-gallery-zh` 两个兄弟目录。
- `scripts/build-static.py:466` 从父仓库取 `theme.css`。
- `maicanvas.js` 里有 EdgeEver 外部反代地址。
- 结论：插件无法脱离 `canvas-studio` 单独安装/分发，`package.json` 的 `files` 还漏了 `server/relay`。

## 二、统一化决策（已落地）

| 分歧 | 决策 |
| --- | --- |
| 页面分散 | 收敛为 4 页：无限画布 / 面板生图 / 局部编辑 / 作品与素材；删除 relay 管理后台、data-admin、模式 pill、构建期 HTML 合并 |
| 配置入口分散 | 唯一入口：顶栏右上角「⚙ 上游与设置」，三 tab（上游渠道 / 全局生成参数 / 统一存储与导入），由 `app-shell.js` 注入，四页共用 |
| 上游 | 统一 `/api/upstreams` CRUD + `ADAPTER_SCHEMAS` 驱动的前端表单，5 类适配器；`/v1/*` 网关按 `model` 精确路由 |
| 存储 | 单库 `workbench.sqlite3` + SHA-256 内容寻址 `blobs/` + WebP `thumbs/`；`assets` 卡片式归一化关系（分类/标签）真正被读写 |
| 历史 | 单表 `history`；画廊读它，`promote` 可转存素材库，ZIP 可导出 |
| 配置 | `settings` 表 + `upstreams` 表；密钥只在本地库内，接口返回掩码；支持「是否继承系统代理」 |
| 解耦 | 删除 `CANVAS_LEGACY_ROOT` / `syncTree` / `huanzhuang` / `zishi` / EdgeEver；`host.js` 只负责拉起本插件后端 |

## 三、素材归并（旧 → 新，一次性导入 2499 条）

`scripts/import_legacy_assets.py` 以 `meta_json.legacy_origin` 做幂等键，可重复执行：

| 库 id | 库名 | 条数 | 来源 |
| --- | --- | --- | --- |
| `lib_costume` | 服装灵感 | 1515 | `huanzhuang/data.js` + `assets/img`（13 分类） |
| `lib_pose` | 姿势参考 | 642 | `zishi/ai-pose-gallery-zh/data/pose-zh.json` + `img`（13 分类） |
| `lib_person` | 人物参考 | 63 | `canvas-studio/celebrity_asset_library/cells`（7 张九宫格裁切） |
| `lib_upload` | 上传素材 | 9 | 旧 `.library-data/library.sqlite3` 中未被删除的图片 |
| `lib_scene` | 场景提示词 | 230 | `canvas-studio/.local-dev/scenes.json`（文本素材，51 分类） |
| `lib_sticker` | 道具与贴纸提示词 | 40 | `prop-sticker-grid-batch.json` 20 + `journal-sticker-strip-batch.json` 20 |

结果：`assets_count = 2499`（image 2229 / text 270），`blob_count = 2229`，`blob_bytes ≈ 339 MB`，分类 13 + 13 + 51 + 2，标签头部 `huanzhuang 1515` / `zishi 642` / `服装 1515` / `姿势 642`。面板目录另从旧 `catalog.json` 迁入（370 风格 / 170 版式 / 36 配色）。

## 四、验证

- `python scripts/smoke_test.py`：**79 / 79** 通过（四页 HTML + 静态资源解析 + 全部读接口 + 写入生命周期：库/分类/blob/素材上传/from-blob/text/软删/恢复/清空/目录导入/模板+版本+渲染/画布存档/草稿/settings/上游 CRUD+测试+同步模型/`/v1/models` + 无上游时优雅失败）。
- 浏览器走查四页：无限画布（素材库切库、分类、缩略图、节点新增）、面板生图（目录下拉、拆卡、批量、ZIP）、局部编辑（选区工具、比例、版本栏）、作品与素材（三 tab、批量选择、导入目录、存储统计）。修复项见下。
- 端口：旧插件占用 8092，新插件改用 **8192**（`cordis.patch.yml` / `host.js` / `client.js` / `main.py` 四处一致）。

### 走查中修掉的缺陷
- 工具栏重复的「⚙ 上游与设置」（壳层注入 + 页面各自注入）：统一由壳层注入。
- 作品区 4 条失败历史导致网格空白无空态：按有输出的行过滤并给出失败提示。
- 左侧 rail「提示词 0」懒加载不同步：初始化即取计数。
- 画廊排序下拉被 `select{width:100%}` 撑满整行、标签云爆炸（200+ 个）：限宽 + 标签折叠 `+N`。
- 面板左栏底部按钮 `sticky` 覆盖在「版式构图」下拉上：改 `pn-scroll` 滚动容器 + 静态底栏。
- 画布素材卡片缩略图塌陷（`aspect-ratio` + flex 的固有尺寸计算导致行高被压成 17.5px）：`grid-auto-rows: min-content` + 固定 120px 缩略区。
- 浏览器缓存旧 CSS/JS 导致改样式不生效：页面 HTML 注入 `?v=<mtime 戳>` + `no-cache`。

## 五、接入与归档（2026-11-27 完成）

- 桌面 profile `C:\Users\Administrator\.dsh\profiles\desktop\package.json`：
  - `"dsh-plugin-canvas-workbench": "link:E:/apps/project/dsh-test/dsh-plugin-canvas-workbench"`（原指向旧的 `edgeever-dev/canvas-studio/dsh-plugin`）
  - `dsh.profile.bundles` 移除 `dsh-plugin-image-workbench`（包仍保留安装，只是不再作为 bundle 加载），侧边栏只留一个入口
  - `pnpm install` 已执行，`node_modules/dsh-plugin-canvas-workbench` → 新目录 v1.0.0
- 旧插件目录已改名归档：`E:\apps\project\edgeever-dev\canvas-studio\dsh-plugin` → `dsh-plugin.legacy`；旧后端进程（8092，pid 33548）已停止，8092 端口释放。
- 旧运行副本 `~/.dsh/image-workbench/`（同步出来的 server 副本 + 2170 条素材旧库）保留未删，可随时丢弃——其中的可用素材已全量导入新库。
- 上游渠道「717333 网关」已配置并实测：`gpt-image-2`，文生图 20.5s / 1254×1254，标注图局部重绘 50.6s（只改红色标注区域，区域外保持不变）。

## 六、网页版素材库补充（2026-11-27 完成，+3905 条）

网页版 `lucky996.online` 的后台库（`/opt/canvas-studio/.library-data/library.sqlite3`，7578 行 / 5408 条未删除、10 个库）此前与插件完全脱节。做法：

1. 远程导出 manifest（`asset_id,library_ids,library_names,facet,kind,title,tags,origin,mime,rel,sha256,size,text`）与本机 blob sha 清单；
2. 按 sha 去重：5408 行里 **1503 条已存在**（与旧盘素材同源），需下载 **3905 个文件 / 1.02 GB**；
3. 6 个 tar 分卷下载（实测 13 MB/s）后解包到 `.tmp/incoming/files/<sha>.<ext>`；
4. `scripts/import_web_library.py` 按 `LIBSPEC` 建 9 个新库并按规则分类：姿势按 `pose_system`、服装/贴纸按 tag（`first_tag` / `last_tag` 二选一，取短的一方）、场景固定 `scene`、宫格固定 `grid`。幂等键 `meta_json.web_asset_id`。

导入结果（429.6s，约 9 张/秒，瓶颈是生成缩略图）：`created 3905 / skipped_dup 1503 / failed 0`。

| 库 id | 库名 | 新增 |
| --- | --- | --- |
| `lib_pose_multi` | 姿势参考 · 多角度 | 890 |
| `lib_journal_cut` | 手账贴纸 · 精确分割 | 762 |
| `lib_prop_sticker` | 道具贴纸 | 520 |
| `lib_person_sticker` | 人物贴纸 | 520 |
| `lib_person_cn` | 写实中国人贴纸 | 520 |
| `lib_costume_web` | 服装参考 · 网页版 | 393 |
| `lib_scene_img` | 场景图 | 230 |
| `lib_grid_source` | 宫格原图 | 50 |
| `lib_journal_strip` | 手账贴纸长条 | 20 |

合计 **6404 条 / 15 个库**（`assets_count=6404`）。

## 七、第三轮前端改造（2026-11-27）

用户反馈「贴纸在素材库里显示成文字」+「面板生图排版不像给用户用的」。两处根因与改法：

- **文本素材没有图**：场景提示词 / 贴纸提示词是 `kind=text`（`blob_sha` 为空），原来落回 `img` 占位框。改为 `promptCardMedia()` 渲染「提示词卡」：分类胶囊 + 「提示词」badge + 正文摘要（ASCII 用等宽字体）+「点击查看全文」。真正的贴纸图（手账/道具/人物）本就来自网页版库的透明 PNG，导入后自然显示为图。
- **面板生图是参数堆**：370 风格 / 170 版式 / 36 配色三排原生 `<select>`，220 个选项，既占屏也难找，底部按钮还 `sticky` 压住下拉。改为三步引导：① 写内容（标题/正文/示例/润色/拆分镜）→ ② 选视觉（画法分段 + 三个「可搜索分组选择器」+ 画幅分段）→ ③ 配参考图（素材库弹窗选择 / 上传 / 补充要求）；底部 dock 固定「上游 + 模型 + 张数 + 开始生成」，右侧是结果网格与任务徽标。顺带把 220 个 `<option>` 从 DOM 里拿掉，页面 outline 从数万 token 降到 80 行。
- 其它：gallery 支持 `?library=<id>` 深链（此前只在内存里记库，分享链无效）；卡片标题去掉 `.png` 后缀（`prettyTitle()`）；面板结果卡标题改用正文首行而不是整段提示词。

## 八、目录配图补齐（2026-11-28）

用户反馈「选视觉里风格/版式/配色原本都有配图，现在没显示」。查证后确认**这些图从来没进过发布包**：旧版 `app.py:1887` 自己就写着「首次安装时 repo_images 是空的（这 500 多张图不进发布包）」，本机、旧插件目录、远程 `/opt/*` 里的 `repo_images/{individual,layouts,colors}` 全为空。图源是 `catalog.py:3` 记录的 `https://github.com/yang0/handraw-style`。

落地方式：

- `server/services/catalog_images_svc.py`：把 `catalog.json` 里每个 `img` 归一化成 `individual/FA/FA-001.webp` 这样的相对路径，从 `raw.githubusercontent.com/yang0/handraw-style/main/images/<rel>` 拉取，落到 `$DSH_CANVAS_WORKBENCH_HOME/catalog-images/`（默认 `~/.dsh/canvas-workbench/catalog-images`，**不进包**）。6 线程 + 单文件 3 次重试，单次全量约 1 分钟（576 张 / 31.9 MB，实测 0 失败）。
- 触发：`GET /api/catalog` 首次调用时 `ensure_background()` 启动一次后台补图；`server/main.py` 启动时也会踢一次，所以装好就能自己补完。
- 新接口：`GET /api/catalog/img/{rel:path}`（带 `max-age=604800`，404 时前端落回渐变占位）、`GET /api/catalog/samples`（`total/have/missing/ready/by_kind`）、`POST /api/catalog/samples/sync`（手动催一次）。`GET /api/catalog` 现在给每项补 `img_rel` + `img_url`，原 `img` 字段保留。
- 前端：`panel.js` 的 `renderPicker()` 每行渲染 44px 缩略图 + 名称 + 作者/分组；已选项的按钮里也带 34px 缩略图；标签行在未补齐时显示「图 300/370」，补完自动消失（4 秒轮询）。
- 预下载：`python scripts/sync_catalog_images.py [--force|--check]`，用于离线机镜像或首次启动前预热。

## 九、遗留

- 局部编辑的版本链是会话内的；如需跨会话版本树，应把 `history.parent_id` 串成链并在编辑器里读取。
- `~/.dsh/image-workbench/` 旧副本可在确认新库无缺失后删除（素材本体已在 `~/.dsh/canvas-workbench/blobs/`）。
- 旧目录 `huanzhuang` / `zishi` / `canvas-studio` 本体未删（属于原项目资产），插件已不再引用；确认后可由用户决定是否归档。
- 目录配图依赖 GitHub raw 可达；完全断网时只在选择器里显示渐变占位，不影响生成。已发的 `catalog-images/` 不会自动清理。
- 破坏性操作（素材软删 / 物理清除 / 删库）现在会写 `~/.dsh/canvas-workbench/audit.log`（`core/audit.py`），但还没有对应的查看界面。
- **`pose:pair60_*`（成对生成）和 `pose:upper80v2_*`（含揉胸、解挂钩、褪肩带等明显性化动作）批次都已被判定为异常素材并从本地库清除，不要恢复。** 两者均已加入 `scripts/import_web_library.py` 的 `DENY_ORIGIN_PREFIXES`，重跑导入脚本只会记 `skipped_denied`；确需放行时显式加 `--allow-denied`。旧姿势库中的 `full_single_P003/P011/P022/P059/P078` 与 `upper80v2_P024` 是胸部导向或性感大胆姿势，已加入 `scripts/import_legacy_assets.py` 的 `DENY_LEGACY_POSE_ORIGIN_PREFIXES`；“胸前比心”保留。

