# Relay Pool Backend

这个目录收纳独立部署在 `moreimage.lucky996.online` 上的号池后端相关材料，和本仓库的画布插件前端分开管理。

- `scripts/`：迁移、运维、代理、PSD 分层与验证脚本；带 `_cmd_` 前缀的是当次远程诊断命令记录。
- `models/`：SAM2 模型与本地安装包缓存，用于服务器端 PSD 自动分层。
- `artifacts/`：号池 API/PSD 分层的测试输入、预览与交付结果。

运行中的生产后端仍在远程服务器 `/home/ubuntu/relay-pool`；此目录是本地运维与同步材料，不会随画布插件包发布。
