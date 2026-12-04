# 无眼镜版九宫格女生提示词 · 采样说明

> 与上一批（戴眼镜）使用同一套文章数据：7 维度 90 五官关键词 + 5 类角色 30 款发型。
> 差异：**明确无眼镜 / no glasses / no eyewear / bare face with unobstructed eyes**，随机种子改为 `20261204`，
> 其余冷灰绿低调光影、白衬衫黑领带西装、85mm 杂志人像风格保持一致。

## 采样结果
- 数量：11 张九宫格 × 9 格 = **99 张人脸**
- 角色分布：海派名媛 24、女警 21、落魄千金 18、逆风翻盘 18、女医生 18
- 发型覆盖：30 款全部覆盖，每款 3–4 次
- 组合空间：16×16×16×16×12×8×6×30 ≈ 2.12 亿，固定种子抽样，五官组合互不重复

## 提示词模板
```text
A 3x3 contact sheet grid of nine DISTINCT young East Asian women, each occupying one equal square cell,
thin clean white gutters separating the 3 by 3 cells. Every woman has a different face and hairstyle:
cell1: {眼型} + {眉型} + {鼻型} + {唇型} + {脸型} + {肤色} + {发际线}, {发型};
…… cell9: …… 。
Unified cinematic editorial style across all nine cells: intellectual and mysterious young East Asian women, no glasses, no eyewear, bare face with unobstructed eyes, white collared shirt, black tie, dark tailored blazer, desaturated cool grey-green low-key lighting, soft rim light, shallow depth of field, 85mm portrait lens, subtle film grain, high-end magazine photography, head-and-shoulders framing with varied angles and poses per cell. Clean 3x3 contact sheet with thin white gutters, no text, no watermark, no border labels.
```
逐格取值见 `style_manifest.json` 的 `features` 字段。

## 生成参数
`upstream_id=up_4050343d21`，`model=gpt-image-2`，`size=1024x1024`，`ratio=1:1`，`n=1`。
