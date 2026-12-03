# dsh-plugin-canvas-workbench

> DSH 插件 · 统一版画布生图工作台：无限画布、面板生图、局部编辑、作品与素材四合一，单一 SQLite 存储，上游渠道在界面里配。

**完全独立**：不引用 `canvas-studio` 仓库、不依赖 `~/.dsh/image-workbench`、无目录硬编码、无外部反代。装好即在侧栏出现「画布生图」入口，`host.js` 自动拉起本地后端（默认 `127.0.0.1:8192`）。

## 四个页面

| 页面 | 职责 |
| --- | --- |
| 无限画布 | 节点式创作台：图片 / 提示词 / 生成器 / 结果节点，拖拽连线出图，画布存档 |
| 面板生图 | 三步引导：写内容 → 选视觉（370 风格 / 170 版式 / 36 配色，可搜索分组）→ 配参考图；单张 / 批量 / 拆分镜出图，打包 ZIP |
| 局部编辑 | 上传或选图，矩形 / 画笔 / 多边形框选，标注图驱动局部重绘，版本链 |
| 作品与素材 | 作品与素材库统一管理：筛选、收藏、转存、分类标签、提示词模板、存储统计；文本素材以「提示词卡」呈现 |

右上角「⚙ 上游与设置」是四个页面共用的唯一配置入口（上游渠道 / 全局生成参数 / 统一存储与导入）。

| 面板生图 | 作品与素材（贴纸图） | 作品与素材（提示词卡） |
| --- | --- | --- |
| ![](docs/screenshots/panel.png) | ![](docs/screenshots/gallery-assets.png) | ![](docs/screenshots/gallery-prompts.png) |

| 选视觉配图（配色选择器） | 已选风格带缩略图 |
| --- | --- |
| ![](docs/screenshots/panel-picker.png) | ![](docs/screenshots/panel-visual-selected.png) |

## 安装

### 方式一：插件市场「发现」标签页（推荐）

1. 侧栏 → **插件** → **实验性插件** → 启用 **自定义插件索引**（页面上会出现「已安装 / 发现」两个标签页）。
2. 在「发现」页添加索引源：

   ```text
   https://raw.githubusercontent.com/superluckyduck/dsh-plugin-canvas-workbench/main/market/plugin-market.json
   ```

   国内网络访问不通时改用镜像：

   ```text
   https://cdn.jsdelivr.net/gh/superluckyduck/dsh-plugin-canvas-workbench@main/market/plugin-market.json
   ```

3. 搜索 `canvas-workbench` → 安装。市场会用固定到提交的 `git+https` 地址安装，之后可从市场更新。

### 方式二：`plugin_manager`

```text
plugin_manager { action: "install_bundle", target: "git+https://github.com/superluckyduck/dsh-plugin-canvas-workbench.git#<40 位提交 SHA>" }
```

`<40 位提交 SHA>` 取索引里该版本的 `source.commit`；也可先用 `plugin_market` 工具搜到版本再装。

### 方式三：本地开发目录直装

```text
plugin_manager { action: "install_bundle", target: "E:\\apps\\project\\dsh-test\\dsh-plugin-canvas-workbench" }
```

装完若侧栏没出现面板：插件页确认 `dsh-plugin-canvas-workbench` 处于**启用**状态（profile 的 `cordis.patch.yml` 里该行不能是 `disabled: true`），然后重启 DSH。

### 首次启动做了什么

1. 在 `~/.dsh/canvas-workbench/` 下建数据目录，用系统 Python 建 `.venv` 并安装 `fastapi / uvicorn / httpx / pydantic / pillow / python-multipart`（离线时可先把依赖装进该 venv）。
2. 后台拉取面板「选视觉」的 576 张配图（370 风格 + 170 版式 + 36 配色，约 32 MB，不进发布包）。
3. 起 FastAPI 后端（`127.0.0.1:8192`），`host.js` 每 15 s 巡检一次，掉了自动重启；已有同服务在跑（`service === "canvas-workbench"`）则直接复用，不抢端口。

## 配置

打开任一页面右上角「⚙ 上游与设置」→「上游渠道管理」新增渠道，表单由 `/api/upstreams/schemas` 驱动，**加渠道不用改代码**。内置适配器：

| 适配器 | 说明 |
| --- | --- |
| `openai` | OpenAI 兼容（`/v1/images/generations`、`/v1/images/edits`），任意中转可填自定义 API Root |
| `dashscope` | 阿里云百炼 |
| `minimax` | MiniMax `api.minimaxi.com` |
| `lupi` | lupi 异步绘画协议 |
| `relay_pool` | 本地号池（OpenAI 兼容本地代理），可自动发现本机 relay 服务写入的 `sk-` 密钥 |

密钥只存本地 `workbench.sqlite3`，接口一律掩码返回（如 `sk-c…f3e3`）。

### 环境变量

| 变量 | 默认 | 作用 |
| --- | --- | --- |
| `DSH_CANVAS_WORKBENCH_PORT` | `8192` | 后端端口（插件 config 里的 `port` 优先） |
| `DSH_CANVAS_WORKBENCH_HOME` | `~/.dsh/canvas-workbench` | 数据目录 |
| `DSH_CANVAS_WORKBENCH_DISABLE` | – | 设为 `1` 时 `host.js` 完全不动作（急用跳过插件） |

## 数据与存储

- 数据目录：`~/.dsh/canvas-workbench/`
- `workbench.sqlite3` 单库（WAL）：`settings` / `upstreams` / `blobs` / `libraries` / `categories` / `tags` / `assets` / `asset_categories` / `asset_tags` / `prompts` / `prompt_versions` / `history` / `boards` / `panel_drafts`
- `blobs/`：SHA-256 内容寻址去重（图 / 文本素材同图只存一份）
- `thumbs/`：WebP 缩略图（card 360px / preview 960px）
- `tmp/`、`exports/`：临时文件与导出
- `catalog-images/`：面板选视觉配图缓存
- `audit.log`：素材软删 / 物理清除 / 删库的追加式审计
- `server.log`：宿主拉起后端时的运行日志

## 本地单独跑后端

```bash
cd server
python -m uvicorn main:app --host 127.0.0.1 --port 8192
```

打开 `http://127.0.0.1:8192/`（302 到无限画布）。作为 DSH 插件运行时无需手动启动。

## 仓库结构

```text
host.js                 DSH Host 插件：拉起 / 巡检 Python 后端，注册状态路由与 LLM 桥
client.js               DSH Web 客户端：侧栏入口 + 内嵌面板（iframe + 主题同步）
cordis.patch.yml        插件挂载行（port / autoStart / watchdog）
server/                 FastAPI 后端（api / core / providers / services / static）
market/plugin-market.json   插件市场索引（格式 1），供「发现」标签页订阅
scripts/                素材导入、目录同步、离线预览、接口冒烟
docs/                   架构、API、宿主集成硬约束、迁移记录
```

## 脚本

```bash
# 面板目录配图：离线预热 / 检查（后端会自动补）
python scripts/sync_catalog_images.py --check
python scripts/sync_catalog_images.py

# 素材导入（幂等，可 --dry-run；需先按脚本头部注释准备清单）
python scripts/import_legacy_assets.py --root <旧素材根目录> --dry-run
python scripts/import_web_library.py --manifest .tmp/web-manifest.tsv --files .tmp/incoming/files --dry-run

# 后端接口冒烟（需后端已在 8192 运行）
python scripts/smoke_test.py
```

两个导入脚本都幂等：旧库靠 `meta_json.legacy_origin`，网页版靠 `meta_json.web_asset_id`，重复执行只补新增。`import_web_library.py` 另带拒绝名单 `DENY_ORIGIN_PREFIXES`，命中行记 `skipped_denied` 直接跳过（确需放行加 `--allow-denied`）。

## 发布新版本（维护者）

1. 改代码，`package.json` 与 README 里的版本号同步升版。
2. 提交并推送，拿到 40 位提交 SHA。
3. 更新 `market/plugin-market.json` 里该版本的 `version` / `publishTimestamp` / `source.commit`，再推一次。

索引格式（格式 1）最小结构：

```json
{
  "format": 1,
  "title": { "en": "…", "zh": "…" },
  "plugins": [{
    "name": "dsh-plugin-canvas-workbench",
    "versions": [{
      "version": "1.0.1",
      "publishTimestamp": 1764748800,
      "source": { "type": "git", "url": "https://github.com/superluckyduck/dsh-plugin-canvas-workbench", "commit": "<40 位 SHA>" }
    }]
  }]
}
```

## 排障

| 现象 | 处理 |
| --- | --- |
| 侧栏没有「画布生图」 | 插件页确认已启用；看 profile `cordis.patch.yml` 中 `canvas-workbench` 行是否 `disabled: true`；`DSH_CANVAS_WORKBENCH_DISABLE` 是否被设成 1 |
| DSH 起不来 | 见 `docs/DETAIL.md`「与 DSH 宿主集成的硬约束」；临时设 `DSH_CANVAS_WORKBENCH_DISABLE=1` 跳过本插件 |
| 面板显示后端未就绪 | 看 `~/.dsh/canvas-workbench/server.log`；多为端口被旧进程占用（`WinError 10048`），结束占用 8192 的进程后点「重启」 |
| 选视觉配图白块 | 配图依赖网络拉取；断网时显示渐变占位，不影响生成 |

## 许可

个人项目，未附带开源许可文件；如需二次分发请先联系作者。
