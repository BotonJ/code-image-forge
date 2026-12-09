# 生成器库索引

由 `forge library index --write` 生成，不要手改。先在总表里找「要做的是不是这一类」，命中了只读那一个条目的参数表；
都没有命中才自己写生成器（写法照 `forgegen/library/*.py`），写完过 `forge library gate` 再进这里。

参数分两种：**可扫**的能随机取值，扫参时逐个验证过；**内容**是文字、数据，只能照给。画缩略图在 `thumbs/`。

| id | 做什么 | 可扫：风格与结构 | 可扫：内容 | 只能照给 | 扫参合法率 | 缩略图 |
|---|---|---|---|---|---|---|
| `chart.grouped_hbar` | 分组横向条形图：每个类目并排两到四根条，对比若干系列（本期对上期、方案 A 对 B）；右上角图例 | hue、dark、size | data、series、title、subtitle、unit | source | 100% | [看](thumbs/chart.grouped_hbar.png) |
| `chart.hbar` | 横向条形图：若干类目按大小排列，一项高亮；标题是结论，底部有出处行 | sort、hue、dark、size | data、title、subtitle、source、unit、highlight | — | 100% | [看](thumbs/chart.hbar.png) |
| `cover.wide` | 横版 16:9 封面（文章头图、幻灯片封面、视频封面）：左栏文字，右侧程序化画面 | seed、layout、art、text_share、hue、dark、size、kicker_px | kicker、title、subtitle、lines、footer | — | 100% | [看](thumbs/cover.wide.png) |
| `icon.line` | 24 网格的线性图标，一次一个：lock / alert / eye / key / nodes / check | glyph、stroke、hue、dark | — | — | 100% | [看](thumbs/icon.line.png) |
| `icon.sheet` | 整套图标的总览：每个放大若干倍并排，检查像不像一套 | scale、gap、stroke、hue、dark | names | — | 100% | [看](thumbs/icon.sheet.png) |
| `icon.transport` | 24 网格的播放器线性图标：prev / play / pause / next，与 icon.line 同族 | glyph、stroke、hue、dark | — | — | 100% | [看](thumbs/icon.transport.png) |
| `icon.transport.sheet` | 播放控制图标总览：四个放大并排，可附带 icon.line 原有图标做同族对照 | compare、scale、gap、stroke、hue、dark | names | — | 100% | [看](thumbs/icon.transport.sheet.png) |
| `media.kit.sheet` | 整套播放器素材总览：四个图标并排 + 正在播放进度环，带中文名称 | progress、scale、gap、stroke、hue、dark | names | — | 100% | [看](thumbs/media.kit.sheet.png) |
| `media.ring` | 正在播放的圆形进度环：外环按进度 0–100 填一段弧，中间写百分比 | progress、size、weight、hue、dark | — | — | 100% | [看](thumbs/media.ring.png) |
| `poster.vertical` | 竖版活动海报：小标、大标题、副标题、信息行、页脚，配程序化画面 | layout、art、seed、hue、dark、size、kicker_px | kicker、title、subtitle、lines、footer | — | 100% | [看](thumbs/poster.vertical.png) |
| `texture.tile` | 可平铺的无缝底纹：网页背景、海报底、PPT 底图 | seed、style、S、period、hue、dark、ink | — | — | 100% | [看](thumbs/texture.tile.png) |

## `chart.grouped_hbar`

分组横向条形图：每个类目并排两到四根条，对比若干系列（本期对上期、方案 A 对 B）；右上角图例。介质 `svg`，配套 spec `chart.grouped_hbar.spec.json`。

类目 2–8 个、系列 2–4 个；每个数值不小于 0。条形从 0 起，长度与数值成比例，条尾标数值。只有一个系列时用 chart.hbar（它有单根条的高亮）。扫参只覆盖两个系列的情形。

扫参：18 个样本，合法率 100%（不合法的样本与原因见 `chart.grouped_hbar.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `data` | 类目与各系列的数值：[(名字, [系列 1 的值, 系列 2 的值, …]), …]（内容） | `[["平台组", [12, 9]], ["算法组", [18, 14]], ["前端组", [7, 10]]]` | 扫参备选 2 组 |
| `series` | 系列名，顺序与数值一一对应；不够的长动补成「系列 N」（内容） | `["上季度", "下季度"]` | 扫参备选 2 组 |
| `title` | 标题：一句结论，不是主题名（内容） | `"三个组里两个缺陷数下降，前端组反升"` | 扫参备选 1 组 |
| `subtitle` | 副标题：说明比的是什么（内容） | `"各小组缺陷数 · 上季度对下季度"` | 扫参备选 1 组 |
| `source` | 出处行：数据从哪来；示意数据要标明（内容） | `"示意数据（illustration），非真实统计"` | — |
| `unit` | 数值的单位，任意文字，跟在刻度与数值后面（内容） | `"个"` | 扫参备选 1 组 |
| `hue` | 色相 0–360 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |
| `size` | 画幅：宽、高（像素）；字号与间距随画幅缩放。只出横版——每组并排几根条，竖版的图区放不下 | `[1600, 900]` | 1600×900 / 1200×900 |

```
import forgegen as G
G.svg("chart.grouped_hbar")
```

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
| `unit` | 数值的单位，任意文字，跟在刻度与数值后面（内容） | `"%"` | 扫参备选 4 组 |
| `sort` | 按数值大小排列；表现流程或时间顺序时关掉 | `true` | 开 / 关 |
| `highlight` | 要高亮的那一项的名字；None 表示最大的那项（内容） | `null` | 扫参备选 1 组 |
| `hue` | 色相 0–360 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |
| `size` | 画幅：宽、高（像素）。高不能超过宽的 3/4 再多——缩到 600×450 时刻度字会小于 7px；字号与间距随画幅缩放 | `[1200, 900]` | 1200×900 / 1080×1080 / 1600×900 |

```
import forgegen as G
G.svg("chart.hbar")
```

## `cover.wide`

横版 16:9 封面（文章头图、幻灯片封面、视频封面）：左栏文字，右侧程序化画面。介质 `svg`，配套 spec `cover.spec.json`。

文字栏宽度由 text_share 定；标题最多两行、每行 2–6 个汉字最稳；主标题全文别超过 12 个字（缩略图上只读得到它）。画面由 art 选，文字栏窄时选疏一点的（plant、scatter、truchet）。竖版活动海报用 poster.vertical，不用这个。

扫参：23 个样本，合法率 100%（不合法的样本与原因见 `cover.wide.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `seed` | 种子：画面的起伏与密度 | `7` | 1–9999 |
| `layout` | 版式：left 文字在左 / right 文字在右 / panel 满版画面、文字坐在实色面板上 | `"left"` | left / right / panel |
| `art` | 画面，取自画面登记表；各条目通用 | `"contour"` | contour / dither / dots / plant / scatter / terrain / truchet / weave |
| `text_share` | 文字栏占画布宽的比例：越小画面越大、标题字号越小 | `0.44` | 0.3–0.6 |
| `hue` | 色相 0–360：全部角色色由它生成 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |
| `size` | 画幅：宽、高（像素），都是 16:9；字号与间距随画幅缩放 | `[1920, 1080]` | 1920×1080 / 1600×900 |
| `kicker` | 小标：一行（内容） | `"TECH TALK · 第 42 期"` | 扫参备选 2 组 |
| `kicker_px` | 小标字号（像素）；不给就按画幅推导。缩到 800×450 时默认值只有 9px，介意就调到 28 或 32 | `null` | null / 28 / 32 |
| `title` | 标题：每行一项，1–2 行（内容） | `["把图", "画对"]` | 扫参备选 2 组 |
| `subtitle` | 副标题：按栏宽自动折行，最多 3 行（内容） | `"从生成器到验收：一次讲清怎么用代码出图"` | 扫参备选 1 组 |
| `lines` | 信息行：主讲、时间，每行一项，1–2 行（内容） | `["主讲：林一", "12.12 周四 16:00 · 3F 会议室"]` | 扫参备选 1 组 |
| `footer` | 页脚：一句话（内容） | `"全员参加 · 带上电脑"` | 扫参备选 1 组 |

```
import forgegen as G
G.svg("cover.wide")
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

## `icon.transport`

24 网格的播放器线性图标：prev / play / pause / next，与 icon.line 同族。介质 `svg`，配套 spec `player.controls.spec.json`。

沿用 icon.line 的线宽与色相；只用直线（圆文法里半径无穷大的合法弧），不改动 icon.py。16px 下认不认得出验证器查不了，用 `forge view --thumb 16x16` 或盲认。

扫参：14 个样本，合法率 100%（不合法的样本与原因见 `icon.transport.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `glyph` | 图形 | `"prev"` | prev / play / pause / next |
| `stroke` | 线宽：整套一个值，等于某个合法半径 | `2` | 1.5 / 2 / 3 |
| `hue` | 色相 0–360 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |

```
import forgegen as G
G.svg("icon.transport")
```

## `icon.transport.sheet`

播放控制图标总览：四个放大并排，可附带 icon.line 原有图标做同族对照。介质 `svg`，配套 spec `player.controls.sheet.spec.json`。

names 只认 prev/play/pause/next；compare 打开时把 icon.line 的六个图标接在后面，用来肉眼核对两套是不是一家人。总览画布随个数与间距变，套错 spec 只提示。

扫参：17 个样本，合法率 100%（不合法的样本与原因见 `icon.transport.sheet.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `names` | 要并排的图形，按顺序（内容） | `["prev", "play", "pause", "next"]` | 扫参备选 2 组 |
| `compare` | 末尾并排附上库里原有的六个图标做对照 | `false` | 开 / 关 |
| `scale` | 每个图标放大几倍 | `4` | 3 / 4 / 6 |
| `gap` | 格子间距（像素） | `24` | 8–48 |
| `stroke` | 线宽：整套一个值，等于某个合法半径 | `2` | 1.5 / 2 / 3 |
| `hue` | 色相 0–360 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |

```
import forgegen as G
G.svg("icon.transport.sheet")
```

## `media.kit.sheet`

整套播放器素材总览：四个图标并排 + 正在播放进度环，带中文名称。介质 `svg`，配套 spec `player.kit.sheet.spec.json`。

给评审者看整套餐用；图标、环、文字都从同一份 TOKENS 出。画布随 scale/gap/names 重算，套错 spec 只提示。

扫参：17 个样本，合法率 100%（不合法的样本与原因见 `media.kit.sheet.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `progress` | 进度环的进度 0–100 | `68` | 0–100 |
| `names` | 要并排的图标，按顺序（内容） | `["prev", "play", "pause", "next"]` | 扫参备选 2 组 |
| `scale` | 每个图标放大几倍 | `3` | 3 / 4 / 6 |
| `gap` | 格子间距（像素） | `20` | 8–48 |
| `stroke` | 线宽：整套一个值，等于某个合法半径 | `2` | 1.5 / 2 / 3 |
| `hue` | 色相 0–360 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |

```
import forgegen as G
G.svg("media.kit.sheet")
```

## `media.ring`

正在播放的圆形进度环：外环按进度 0–100 填一段弧，中间写百分比。介质 `svg`，配套 spec `player.ring.spec.json`。

弧从 12 点顺时针起；progress 是唯一的数据，百分比文字由它生成，是真 <text>。环的线宽是自己的 weight（默认 8 = 图标线宽 2 ×4 倍），不借用 24 网格的 stroke，所以这一条没有 stroke 参数。验证器看不到路径数据，弧长本身没有断言级检查——用它渲染多个进度值肉眼核对。

扫参：15 个样本，合法率 100%（不合法的样本与原因见 `media.ring.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `progress` | 进度 0–100：外环填充的比例，也是中间的数字 | `68` | 0–100 |
| `size` | 画幅边长（像素），版面按它重算 | `120` | 96 / 120 / 160 |
| `weight` | 环的线宽（120 画幅下的像素值） | `8` | 6 / 8 / 10 |
| `hue` | 色相 0–360 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |

```
import forgegen as G
G.svg("media.ring")
```

## `poster.vertical`

竖版活动海报：小标、大标题、副标题、信息行、页脚，配程序化画面。介质 `svg`，配套 spec `poster.spec.json`。

标题最多两行，每行 2–6 个汉字最稳；信息行 2–3 行。版式（layout）与画面（art）各选各的；种子在 blocks 版式下决定怎么切块，其余版式下只管画面的起伏与密度。文字压得住的只有 full（有实色面板）；文字多的用 split、top。

扫参：22 个样本，合法率 100%（不合法的样本与原因见 `poster.vertical.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `layout` | 版式：split 左文右图 / top 上图下文 / full 满底图配实色面板 / center 中轴、画面居中 / blocks 分块（两三块，切法由种子定） | `"center"` | split / top / full / center / blocks |
| `art` | 画面，取自画面登记表；各条目通用 | `"truchet"` | contour / dither / dots / plant / scatter / terrain / truchet / weave |
| `seed` | 种子：画面的起伏与密度；blocks 版式下还决定怎么切块 | `7` | 1–9999 |
| `hue` | 色相 0–360：全部角色色由它生成，对比度有保证 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |
| `size` | 画幅：宽、高（像素）；字号与间距随画幅缩放 | `[1200, 1600]` | 1200×1600 / 1080×1440 / 1000×1414 |
| `kicker` | 小标：一行，别超过 20 个字符（内容） | `"PROCEDURAL DESIGN · WORKSHOP"` | 扫参备选 2 组 |
| `kicker_px` | 小标字号（像素）；不给就按画幅推导。图会被缩小时（群里的缩略图）调大它 | `null` | null / 28 / 32 |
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

上面压正文前先看 `forge stats` 的墨量；拼起来有没有缝用 `forge tiletest`。要压字就把 ink 调到 0.15–0.3，不要事后改 SVG。

扫参：17 个样本，合法率 100%（不合法的样本与原因见 `texture.tile.sweep.json`）。

| 参数 | 改它会怎样 | 默认 | 取值 |
|---|---|---|---|
| `seed` | 种子：噪声场的起伏、格子数 | `7` | 1–9999 |
| `style` | 画面：halftone 半调点阵 / contour 等值线 / truchet 弧线 / lines 波纹线 | `"halftone"` | halftone / contour / truchet / lines |
| `S` | 瓦片边长（像素） | `600` | 300 / 400 / 600 / 800 |
| `period` | 噪声周期：一个瓦片里起伏几次，越大越密 | `3` | 1–6 |
| `hue` | 色相 0–360 | `226` | 0–359 |
| `dark` | 深色底 | `false` | 开 / 关 |
| `ink` | 图案浓淡：1 是原样，越小越淡。要压正文时 0.15–0.3 | `1.0` | 0.1–1.0 |

```
import forgegen as G
G.svg("texture.tile")
```
