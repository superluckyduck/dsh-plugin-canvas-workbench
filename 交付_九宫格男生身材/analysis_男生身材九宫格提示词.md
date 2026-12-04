# 男生薄肌少年感九宫格 · 提示词方案

> 2026-12-04 重做版：替换上一版「肌肉块过强」的男生素材。
> 核心气质：**薄肌清透少年感 / 卑微感 / 忧伤感 / 低眉顺眼 / 柔弱**

## 一、风格基底

- 年龄：20–24 岁成年男性，少年感、清透皮肤、薄肌（明确排除大块肌肉与健美体型）
- 神态：低眉顺眼、垂眸、自卑温和、忧伤脆弱、唇微张
- 着装：不穿上衣、深色宽松长裤，艺术人像摄影，非情色
- 光影：柔和漫射窗光、乳白低饱和冷调、柔和阴影、85mm 浅景深、细胶片颗粒、安静高级杂志感

## 二、5 类角色 × 6 款发型 = 30 款造型

| 清冷少年 | 黑色碎盖、空气刘海、中分短发、自然蓬松短发、侧分碎发、齐刘海短发 | cold delicate youth, aloof and gentle |
| 落魄贵公子 | 微卷中长发、湿发后梳、低马尾、半扎发、侧分卷发、自然披肩发 | fallen young aristocrat, fragile and proud |
| 病弱书生 | 清汤挂面短发、细软贴额发、眉上短刘海、短碎贴脸、自然直短发、薄刘海寸头 | frail scholarly youth, pale and gentle |
| 温柔学弟 | 狗狗碎发、蓬松微卷、短碎盖头、斜刘海、自然顺毛、清爽短发 | tender younger-brother type, shy and soft |
| 忧郁艺术家 | 长碎发、卷曲中长发、随意抓发、半长不短发、慵懒卷发、略乱刘海 | melancholic artistic youth, sensitive and withdrawn |

## 三、提示词模板

```text
A 3x3 contact sheet grid of nine DISTINCT young adult East Asian men, each occupying one equal square cell,
thin clean white gutters separating the 3 by 3 cells. Every man has a different face and hairstyle:
cell1: {眼型} + {眉型} + {鼻型} + {唇型} + {脸型} + {肤色} + {发际线}, {发型}, {气质};
... cell9: ... .
Unified delicate youth editorial style across all nine cells: young adult East Asian men aged 20-24, SLIM LEAN toned physique with soft subtle muscle definition, absolutely NOT bulky or bodybuilder-like, clear translucent pale skin, downcast eyes and lowered gaze, humble humble-and-obedient expression, melancholy fragile gentle demeanor, slightly parted soft lips; topless with only a faint lean chest definition, wearing dark loose trousers, non-sexual artistic portrait photography. Soft diffused window light, milky desaturated cool tones, gentle shadows, shallow depth of field, 85mm portrait lens, fine film grain, high-end quiet editorial photography, slightly high-angle viewpoint, camera positioned above eye level looking down at the subjects, upper-torso framing with varied downcast angles and poses per cell. Clean 3x3 contact sheet with thin white gutters, no text, no watermark, no border labels.
```

## 四、采样

从精选的柔弱气质五官取值中笛卡尔积采样（眼7×眉6×鼻6×唇6×脸5×肤4×发际线4），
种子 `20261205`，首张定气质，其余 90 组让 30 款发型各出现 3 次后打散，
共 11 张九宫格 × 9 格 = 99 张。清单见 `style_manifest.json`。
