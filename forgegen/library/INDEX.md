# 生成器库索引

由 `forge library index --write` 生成，不要手改。先在总表里找「要做的是不是这一类」，命中了只读那一个条目的参数表；
都没有命中才自己写生成器（写法照 `forgegen/library/*.py`），写完过 `forge library gate` 再进这里。

参数分两种：**可扫**的能随机取值，扫参时逐个验证过；**内容**是文字、数据，只能照给。画缩略图在 `thumbs/`。

| id | 做什么 | 可扫：风格与结构 | 可扫：内容 | 只能照给 | 扫参合法率 | 缩略图 |
|---|---|---|---|---|---|---|
| `chart.hbar` | 横向条形图：若干类目按大小排列，一项高亮；标题是结论，底部有出处行 | unit、sort、hue、dark、size | data、title、subtitle、source、highlight | — | 100% | [看](thumbs/chart.hbar.png) |
| `icon.line` | 24 网格的线性图标，一次一个：lock / alert / eye / key / nodes / check | glyph、stroke、hue、dark | — | — | 100% | [看](thumbs/icon.line.png) |
| `icon.sheet` | 整套图标的总览：每个放大若干倍并排，检查像不像一套 | scale、gap、stroke、hue、dark | names | — | 100% | [看](thumbs/icon.sheet.png) |
| `poster.vertical` | 竖版活动海报：小标、大标题、副标题、信息行、页脚，配程序化画面 | seed、hue、dark、size | kicker、title、subtitle、lines、footer | — | 100% | [看](thumbs/poster.vertical.png) |
| `texture.tile` | 可平铺的无缝底纹：网页背景、海报底、PPT 底图 | seed、style、S、period、hue、dark | — | — | 100% | [看](thumbs/texture.tile.png) |

## `chart.hbar`

横向条形图：若干类目按大小排列，一项高亮；标题是结论，底部有出处行。介质 `svg`，配套 spec `infographic.spec.json`。

类目 2–8 个、每个数值不小于 0。条形从 0 起，长度与数值成比例。要分组对比或折线，这个不够用。

扫参：20 个样本，合法率 100%（不合法的样本与原因见 `chart.hbar.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `data` | 类目与数值：[(名字, 数值), …]（内容） | `[["接入", 18], ["清洗", 9], ["校验", 27], ["入账", 6], ["对账", 14], ["出表", 11], ["归档", 5]]` | 扫参备选 2 组 |
| `title` | 标题：一句结论，不是主题名（内容） | `"校验环节占了将近三成耗时"` | 扫参备选 2 组 |
| `subtitle` | 副标题：说明比的是什么（内容） | `"各环节耗时占比 · 按高低排列"` | 扫参备选 1 组 |
| `source` | 出处行：数据从哪来；示意数据要标明（内容） | `"示意数据（illustration），仅用于版式示范 · 2026-11"` | 扫参备选 1 组 |
| `unit` | 数值的单位，跟在刻度与数值后面 | `"%"` | % / 万 / 件 |
| `sort` | 按数值大小排列；表现流程或时间顺序时关掉 | `true` | 开 / 关 |
| `highlight` | 要高亮的那一项的名字；None 表示最大的那项（内容） | `null` | 扫参备选 1 组 |
| `hue` | 色相 0–360 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |
| `size` | 画幅：宽、高（像素）。高不能超过宽的 3/4 再多——缩到 600×450 时刻度字会小于 7px | `[1200, 900]` | 1200×900 / 1080×1080 / 1600×900 |

```
import forgegen as G
G.svg("chart.hbar")
```

## `icon.line`

24 网格的线性图标，一次一个：lock / alert / eye / key / nodes / check。介质 `svg`，配套 spec `icon.spec.json`。

只有 lock / alert / eye / key / nodes / check 六个图形；要别的图形得在 icon.py 里按圆文法加。在 16px 下认不认得出查不了，用 `forge view --thumb` 或请人盲认。

扫参：14 个样本，合法率 100%（不合法的样本与原因见 `icon.line.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `glyph` | 图形 | `"lock"` | lock / alert / eye / key / nodes / check |
| `stroke` | 线宽：整套一个值，等于某个合法半径 | `2` | 1.5 / 2 / 3 |
| `hue` | 色相 0–360 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |

```
import forgegen as G
G.svg("icon.line")
```

## `icon.sheet`

整套图标的总览：每个放大若干倍并排，检查像不像一套。介质 `svg`，配套 spec `icon-sheet.spec.json`。

成套时先出一个代表件确认剪影与线宽，再量产。总览的 spec 画布随个数变，套错了只报警。

扫参：16 个样本，合法率 100%（不合法的样本与原因见 `icon.sheet.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `names` | 要并排的图形，按顺序（内容） | `["lock", "alert", "eye", "key", "nodes", "check"]` | 扫参备选 2 组 |
| `scale` | 每个图标放大几倍 | `4` | 3 / 4 / 6 |
| `gap` | 格子间距（像素） | `24` | 8–48 |
| `stroke` | 线宽：整套一个值，等于某个合法半径 | `2` | 1.5 / 2 / 3 |
| `hue` | 色相 0–360 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |

```
import forgegen as G
G.svg("icon.sheet")
```

## `poster.vertical`

竖版活动海报：小标、大标题、副标题、信息行、页脚，配程序化画面。介质 `svg`，配套 spec `poster.spec.json`。

标题最多两行，每行 2–6 个汉字最稳；信息行 2–3 行。四种骨架与三种画面由种子选，换种子看 `sheet`。

扫参：19 个样本，合法率 100%（不合法的样本与原因见 `poster.vertical.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `seed` | 种子：选骨架（左文右图 / 上图下文 / 满底图 / 中轴）、画面（等值线 / Truchet / 点阵）与密度 | `7` | 1–9999 |
| `hue` | 色相 0–360：全部角色色由它生成，对比度有保证 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |
| `size` | 画幅：宽、高（像素） | `[1200, 1600]` | 1200×1600 / 1080×1440 / 1000×1414 |
| `kicker` | 小标：一行，别超过 20 个字符（内容） | `"PROCEDURAL DESIGN · WORKSHOP"` | 扫参备选 2 组 |
| `title` | 标题：每行一项，1–2 行（内容） | `["短程序", "长画面"]` | 扫参备选 3 组 |
| `subtitle` | 副标题：按宽度自动折行，最多 3 行（内容） | `"用代码生成可编辑的视觉素材：一次写对，改一个数就换一张"` | 扫参备选 2 组 |
| `lines` | 信息行：时间、地点、带什么，每行一项（内容） | `["12.20 周六 14:00 — 17:00", "创客空间 3F · 十人小班", "带一台电脑，空手来也行"]` | 扫参备选 1 组 |
| `footer` | 页脚：一句话（内容） | `"免费参加 · 位子有限"` | 扫参备选 1 组 |

```
import forgegen as G
G.svg("poster.vertical")
```

## `texture.tile`

可平铺的无缝底纹：网页背景、海报底、PPT 底图。介质 `svg`，配套 spec `texture.spec.json`。

上面压正文前先看 `forge stats` 的墨量；拼起来有没有缝用 `forge tiletest`。

扫参：16 个样本，合法率 100%（不合法的样本与原因见 `texture.tile.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `seed` | 种子：噪声场的起伏、格子数 | `7` | 1–9999 |
| `style` | 画面：halftone 半调点阵 / contour 等值线 / truchet 弧线 / lines 波纹线 | `"halftone"` | halftone / contour / truchet / lines |
| `S` | 瓦片边长（像素） | `600` | 300 / 400 / 600 / 800 |
| `period` | 噪声周期：一个瓦片里起伏几次，越大越密 | `3` | 1–6 |
| `hue` | 色相 0–360 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |

```
import forgegen as G
G.svg("texture.tile")
```
