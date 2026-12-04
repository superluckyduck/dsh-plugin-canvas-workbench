# 九宫格女生人物提示词 · 文章分析与生成方案

> 生成日期：2026-12-03
> 参考图：`知的でミステリアスな九面ポートレート.png`（1254×1254，冷调知性神秘的九宫格女性肖像）
> 上游渠道：lucky（relay_pool / gpt-image-2，url=`https://moreimage.lucky996.online/v1`）

## 一、两篇公众号文章分析

### 文章 1：《AI人物生成总是一个模子？这份90种五官关键词图鉴，建议收藏！》
来源：观稷Ai天下，2026-11-05，https://mp.weixin.qq.com/s/9MWHWFg_aY6tgXtBYsFo_A

核心观点：AI 人物"撞脸"的根因是五官描述过于笼统（"精致五官、深邃眼神、高挺鼻梁"这类泛化词）。
解决方法是把人物外貌拆成 **7 个维度、共 90 个可选关键词**，按角色气质组合，而不是堆砌形容词。

90 个关键词明细（为笛卡尔积提供全部取值）：

#### 眼型（16 种）

| 序号 | 关键词 | English | 气质标签 |
| --- | --- | --- | --- |
| 01 | 杏仁眼 | Almond Eyes | 自然/耐看/经典 |
| 02 | 圆眼 | Round Eyes | 可爱/无辜/幼态 |
| 03 | 下垂眼 | Droopy Eyes | 温柔/楚楚/无辜 |
| 04 | 上挑眼 | Upturned Eyes | 冷艳/妩媚/攻击性 |
| 05 | 丹凤眼 | Phoenix Eyes | 东方美/高贵/凌厉 |
| 06 | 瑞凤眼 | Narrow Eyes | 深邃/神秘/高冷 |
| 07 | 桃花眼 | Peach Blossom Eyes | 浪漫/妩媚/多情 |
| 08 | 猫眼 | Cat Eyes | 性感/危险/神秘 |
| 09 | 睡眼 | Sleepy Eyes | 慵懒/随性/迷离 |
| 10 | 三白眼 | Three Whites | 冷漠/疏离/强势 |
| 11 | 四白眼 | Four Whites | 惊悚/特殊/强烈 |
| 12 | 单眼皮 | Single Eyelid | 清冷/现代/高级 |
| 13 | 双眼皮 | Double Eyelid | 立体/精致/明亮 |
| 14 | 内双 | Inner Double | 含蓄/自然/耐看 |
| 15 | 欧式眼 | Deep-set Eyes | 深邃/立体/混血感 |
| 16 | 异色瞳 | Heterochromia | 独特/奇幻/记忆点强 |

#### 眉型（16 种）

| 序号 | 关键词 | English | 气质标签 |
| --- | --- | --- | --- |
| 01 | 平眉 | Straight Brow | 清冷/清淡/自然/柔和 |
| 02 | 柳叶眉 | Willow Brow | 温柔/古典/优雅/东方 |
| 03 | 剑眉 | Sword Brow | 英气/硬朗/端正/隽美 |
| 04 | 上挑眉 | Upturned Brow | 魅惑/妖媚/个性/攻击性 |
| 05 | 下垂眉 | Droopy Brow | 无辜/柔弱/可爱/楚楚 |
| 06 | 弯月眉 | Crescent Brow | 甜美/灵动/少女/减龄 |
| 07 | 平直眉 | Flat Brow | 冷静/克制/中性 |
| 08 | 欧美厚眉 | European Brow | 立体/深邃/成熟/大气 |
| 09 | 微笑眉 | Smiling Brow | 自然/随性/野性/真实 |
| 10 | 一字眉 | Flat Brow | 冷淡/高级/现代/中性 |
| 11 | 细眉 | Thin Brow | 精致/清冷/高贵/古典 |
| 12 | 浓眉 | Thick Brow | 力量/阳刚/个性/果断 |
| 13 | 短眉 | Short Brow | 幼态/俏皮/减龄/灵动 |
| 14 | 长眉 | Long Brow | 成熟/优雅/知性/大气 |
| 15 | 断眉 | Broken Brow | 个性/不羁/冷酷/疏离 |
| 16 | 眉尾分叉 | Forked Brow | 奇幻/独特/风格化/神秘 |

#### 鼻型（16 种）

| 序号 | 关键词 | English | 气质标签 |
| --- | --- | --- | --- |
| 01 | 直鼻 | Straight Nose | 自然/端正/清冷/高级 |
| 02 | 小翘鼻 | Upturned Nose | 甜美/减龄/精致/可爱 |
| 03 | 鹰钩鼻 | Aquiline Nose | 强势/个性/成熟/异域 |
| 04 | 驼峰鼻 | Hump Nose | 硬朗/冷峻/英气/特殊 |
| 05 | 圆鼻头 | Round Nose | 幼态/亲和/甜美/自然 |
| 06 | 尖鼻头 | Pointed Nose | 精致/冷艳/立体/上镜 |
| 07 | 宽鼻翼 | Wide Nostrils | 大气/有力量/成熟/个性 |
| 08 | 窄鼻翼 | Narrow Nostrils | 精致/秀气/优雅/高级 |
| 09 | 短鼻 | Short Nose | 幼态/减龄/活泼/甜美 |
| 10 | 长鼻 | Long Nose | 成熟/冷感/知性/高级 |
| 11 | 朝天鼻 | Snub Nose | 可爱/天真/少女/俏皮 |
| 12 | 希腊鼻 | Greek Nose | 立体/高贵/典雅/温血感 |
| 13 | 罗马鼻 | Roman Nose | 英气/硬朗/立体/霸气 |
| 14 | 蒜头鼻 | Bulbous Nose | 亲和/接地气/可爱/真实 |
| 15 | 鼻基底饱满 | Full Nose Base | 年轻/饱满/柔和/贵气 |
| 16 | 鼻基底凹陷 | Sunken Nose Base | 清冷/成熟/骨感/气质 |

#### 唇型（16 种）

| 序号 | 关键词 | English | 气质标签 |
| --- | --- | --- | --- |
| 01 | 薄唇 | Thin Lips | 清冷/理性/高级 |
| 02 | 厚唇 | Full Lips | 性感/热情/年轻 |
| 03 | M型唇 | M-shaped Lips | 精致/甜美/幼态 |
| 04 | 樱桃唇 | Cherry Lips | 可爱/甜美/少女 |
| 05 | 上扬唇 | Upturned Lips | 活泼/亲和/自信 |
| 06 | 下垂唇 | Downturned Lips | 楚楚/无辜/忧郁 |
| 07 | 平直唇 | Straight Lips | 冷静/克制/中性 |
| 08 | 欧美厚唇 | Western Full Lips | 立体/性感/成熟 |
| 09 | 微笑唇 | Smiling Lips | 温柔/亲切/治愈 |
| 10 | 嘟嘟唇 | Pouty Lips | 可爱/幼态/撒娇 |
| 11 | 花瓣唇 | Petal Lips | 柔美/浪漫/精致 |
| 12 | 轮廓分明唇 | Defined Lips | 立体/个性/冷艳 |
| 13 | 不对称唇 | Asymmetrical Lips | 独特/个性/故事感 |
| 14 | 薄上厚下唇 | Thin Upper Fuller Lower | 性感/慵懒/成熟 |
| 15 | 双唇微开 | Slightly Open Lips | 欲感/呼吸感/生动 |
| 16 | 咬唇 | Bitten Lips | 羞涩/青春/故事感 |

#### 脸型（12 种）

| 序号 | 关键词 | English | 气质标签 |
| --- | --- | --- | --- |
| 01 | 鹅蛋脸 | Oval Face | 柔和/百搭/耐看/自然 |
| 02 | 瓜子脸 | Heart-shaped Face | 精致/上镜/显瘦/甜美 |
| 03 | 圆脸 | Round Face | 幼态/减龄/柔和/可爱 |
| 04 | 方脸 | Square Face | 立体/大气/高级/有辨识度 |
| 05 | 长脸 | Oblong Face | 成熟/知性/气质/显瘦 |
| 06 | 菱形脸 | Diamond Face | 立体/冷艳/时尚/个性 |
| 07 | 心形脸 | Heart Face | 甜美/灵动/减龄/上镜 |
| 08 | 方圆脸 | Square-round Face | 柔和/耐看/自然 |
| 09 | 倒三角脸 | Inverted Triangle Face | 精致/上镜/显瘦/清冷 |
| 10 | 标准脸 | Proportionate Face | 协调/耐看/百搭/自然 |
| 11 | 小脸 | Small Face | 精致/显幼/上镜/瘦脸 |
| 12 | 短脸 | Short Face | 幼态/减龄/柔和/可爱 |

#### 肤色（8 种）

| 序号 | 关键词 | English | 气质标签 |
| --- | --- | --- | --- |
| 01 | 冷白皮 | Cool Pale | 冷调/通透/清冷/高级 |
| 02 | 粉调白 | Pinkish Fair | 粉调/甜美/少女/柔和 |
| 03 | 中性白 | Neutral Fair | 中性/自然/干净/百搭 |
| 04 | 象牙白 | Ivory | 暖调/柔和/优雅/经典 |
| 05 | 自然肤色 | Natural | 自然/健康/真实/日常 |
| 06 | 小麦色 | Wheat | 健康/阳光/活力/个性 |
| 07 | 橄榄色 | Olive | 冷调/特殊/时尚/独特 |
| 08 | 健康深色 | Deep | 深色/立体/强烈/异域 |

#### 发际线（6 种）

| 序号 | 关键词 | English | 气质标签 |
| --- | --- | --- | --- |
| 01 | 圆弧发际线 | Rounded Hairline | 柔和/亲切/额头比例自然 |
| 02 | M型美人尖 | M-shaped Hairline | 辨识度高/古典/优雅 |
| 03 | 高发际线 | High Hairline | 上庭偏长/成熟/知性/利落 |
| 04 | 低发际线 | Low Hairline | 缩短上庭/显脸小/显年轻 |
| 05 | 胎毛碎发发际线 | Baby Hair Hairline | 柔化边缘/真实人物 |
| 06 | 平直发际线 | Straight Hairline | 利落/冷感/中性/轮廓较强 |

文章给出的组合示例进一步验证了"先定气质、再选五官"的思路：
- 温润儒雅型：窄长脸 + 杏仁眼 + 平眉 + 直鼻 + 薄唇 + 象牙白 + 圆弧发际线
- 清冷凌厉型：方颌脸 + 丹凤眼 + 剑眉 + 挺直鼻梁 + 轮廓分明的薄唇 + 冷白皮 + M型发际线
- 阳光少年型：圆脸 + 桃花眼 + 自然野生眉 + 小翘鼻 + 微笑唇 + 健康自然肤色 + 额前碎发

### 文章 2：《30个漫剧女主发型分享！5种职业、5种风格，真的太全面了！》
来源：右楠谈智能体，2026-11-30，https://mp.weixin.qq.com/s/VgrHmhia9Q3iArdSDmjxIg

核心观点：发型必须与人物身份匹配，否则观众出戏。文章按 **5 类角色 × 每类 6 款发型 = 30 款**整理：

| 角色类别 | 发型（6 款/类） |
| --- | --- |
| 海派名媛 | 丝绒复古卷、珍珠云髻、偏分名媛卷、水波长卷、玉簪低挽发、华灯高髻 |
| 女警 | 高束利落马尾、冷感低马尾、机动感短碎发、侧分通勤锁骨发、干练盘发髻、轻层次飒感短发 |
| 落魄千金 | 慵懒长卷发、风吹低马尾、清冷黑长直、雨幕湿发卷、侧编松麻花、素净低挽发 |
| 逆风翻盘 | 初始清直发、自信锁骨卷、轻熟侧分浪、强势高马尾、女王大波浪、礼服高盘发 |
| 女医生 | 高颅顶低马尾、温柔低盘发、清爽短碎发、偏分锁骨发、干练丸子头、轻熟微卷发 |

## 二、参考图人物细节拆解

参考图是同一位知性神秘女性以 9 种角度/姿态出现的九宫格肖像。可复用的视觉基底：
- **人物**：年轻东亚女性，黑色长发/盘发，细金属框眼镜，白衬衫 + 黑色领带 + 深色西装外套
- **气质**：知性、冷感、神秘、疏离，带一点职场精英/学院感
- **光影**：低饱和冷灰绿色调，低调布光，柔和轮廓光，明暗对比克制
- **镜头**：85mm 人像镜头，浅景深，细腻皮肤质感，轻微胶片颗粒，高级杂志摄影
- **构图**：3×3 等分九宫格，细白分隔线，每个格子头部与肩部取景，角度与姿态各不相同

## 三、九宫格人物提示词模板（可复用）

```text
A 3x3 contact sheet grid of nine DISTINCT young East Asian women, each occupying one equal square cell,
thin clean white gutters separating the 3 by 3 cells. Every woman has a different face and hairstyle:
cell1: {眼型} + {眉型} + {鼻型} + {唇型} + {脸型} + {肤色} + {发际线}, {发型};
cell2: ... ; ... cell9: ... .
Unified cinematic editorial style across all nine cells: intellectual and mysterious young East Asian women, thin metal-frame glasses, white collared shirt, black tie, dark tailored blazer, desaturated cool grey-green low-key lighting, soft rim light, shallow depth of field, 85mm portrait lens, subtle film grain, high-end magazine photography, head-and-shoulders framing with varied angles and poses per cell. Clean 3x3 contact sheet with thin white gutters, no text, no watermark, no border labels.
```

中文等价写法：

```text
3×3 九宫格人物肖像拼贴，九个等分方格，细白分隔线。九位完全不同的年轻东亚女性，每条五官与发型按下表指定：
第1格：{眼型}、{眉型}、{鼻型}、{唇型}、{脸型}、{肤色}、{发际线}，{发型}；
……第9格：……。
统一风格：知性神秘，细金属框眼镜，白衬衫，黑色领带，深色西装外套，低饱和冷灰绿低调光影，柔和轮廓光，
85mm 人像镜头浅景深，细腻皮肤质感，轻微胶片颗粒，高级杂志摄影，头肩取景，每格角度与姿态不同。
无文字、无水印、无边框标签。
```

## 四、笛卡尔积采样方案（99 张人脸）

- 五官维度取值空间：16×16×16×16×12×8×6 = **7,077,888** 种组合
- 再叠加 30 款发型：总空间约 **2.12 亿** 种组合
- 采样方法：固定随机种子 `20261203`，先固定第 1 张九宫格的 9 组（与参考图风格对齐），
  再让 30 款发型各出现 3 次（共 90 组），打散后按每格 9 组分入 11 张九宫格。
- 结果：**11 张九宫格 × 9 格 = 99 张人脸素材**，每张人脸的五官组合唯一，覆盖全部 5 类角色与 30 款发型。
- 分组清单见 `style_manifest.json`；每条记录含 `id`、`grid`、`cell`、`role`、
  8 个维度取值与用于素材库的 `tags`。

## 五、执行流程

1. 用 lucky 渠道按 `grid_prompts.json` 生成 11 张九宫格原图（1254×1254 PNG）。
2. 每张按 3×3 等分切分为 9 张 418×418 人脸图，共 99 张。
3. 分类：按 5 类角色归入素材库分类；打标签：角色、发型、7 个五官维度、批次标识。
4. 九宫格原图存入「宫格原图」库，99 张人脸存入「人物参考」库。
