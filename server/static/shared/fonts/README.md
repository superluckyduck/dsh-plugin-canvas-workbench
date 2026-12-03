# 自托管字体

| 文件 | 字体 | 用途 |
| --- | --- | --- |
| `noto-serif-sc-600.woff2` | Noto Serif SC 600 | 中文标题、分区标题、空状态 |
| `instrument-serif-400.woff2` | Instrument Serif 400 | 英文品牌字标与展示文字 |
| `instrument-serif-400-italic.woff2` | Instrument Serif 400 Italic | 提示词强调与引用 |

字体文件取自 [@fontsource](https://fontsource.org/)：
`@fontsource/noto-serif-sc@5`、`@fontsource/instrument-serif@5`。

两款字体均以 SIL Open Font License 1.1 发布，许可证全文见同目录
`OFL-noto-serif-sc.txt` 与 `OFL-instrument-serif.txt`。

`serve.py` 通过只读的 `/assets/` 路由提供这些文件；如果部署时由 Nginx
直接托管静态资源，需要把 `/assets/` 指向本项目目录。字体加载失败时，
CSS 会回退到 Songti SC / SimSun 与 Georgia，页面仍可正常使用。
