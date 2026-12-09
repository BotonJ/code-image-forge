# 接口：给建在本技能之上的附加技能

> 本文写的是**承诺过的接口**：附加技能只用这里列出的东西；改动遵守 §9 的规矩。
> `forge.py` / `forgekit.py` 的其它内部函数随时会变，不要依赖。
> 接口版本 0（2026-12-02）。`forge.py --selftest` 里有一条「文档对表」用例：验证器会报的每个代码、每种断言、
> `rules` 的每个键，在本文里找不到就算自检失败——所以这里不会悄悄过时。

## 0. 定位：一个方法，很多附加技能

code-image-forge 是方法层——「怎么科学地用代码出图」：先写目标状态，再写短程序，渲染、观察、由独立的一方判定、到点就停，
外加一套让这条纪律可执行的验证器。它**不内置任何一类图的审美规范**：不规定配色关系，不提供骨架库，评审表只给客观锚点。

图标集、示意图、社媒卡片、品牌海报……这些技能解决的是「这类图该长什么样」。它们建在本技能之上，本文叫**附加技能**。

依赖是**单向**的：附加技能读本技能的文件、调本技能的命令、复用本技能的积木；
本技能不知道任何附加技能的存在，它的目录里不放任何一类图的专用规则。所以：

- 附加技能升级，不用改本技能；本技能按 §9 升级，附加技能不用改。
- 用户只说「做一套图标」时，被触发的多半是附加技能，**本技能不一定被自动加载**。
  所以附加技能必须自己写明依赖（下一步），不能假设执行者已经读过本技能。

### 0.1 写一个附加技能：最小做法

1. **声明依赖**：在附加技能的 `SKILL.md` 开头写明「本技能依赖 code-image-forge：先用它跑闭环，本技能只加这一类图的约束」。
2. **找到它**：按目录名 `code-image-forge` 在 agent 的技能目录里找（`~/.agents/skills/`、`~/.zcode/skills/`、项目的 `.agents/skills/`）。
   找不到就告诉用户怎么安装（§1.2），不要悄悄退回到「不验证」。目录里没有 `scripts/` 时走手册模式（§1.1）。
3. **让执行者读什么**：本技能的 `SKILL.md`（方法）和本文的 §2–§4（spec 与验证器）。`loop.md` 要做评审时读；
   `representation.md`、`concepts.md` 按需。
4. **增量放对地方**：

   | 你要加的东西 | 放哪 |
   |---|---|
   | 这一类图的目标状态 | 一份 `spec` 样板（§2），随模板一起带 |
   | 只有这一类图才有的检查 | 钩子文件（§4.5）：`CHECKS` 里加新断言类型。**不要改 forgekit** |
   | 这一类图关心的数字（套内墨量差、连线长度……） | 钩子的 `METRICS`（§5），进 `forge log` 的前后对比 |
   | 版式与画面的专用积木 | 附加技能自己的 `recipes`；通用的才提给本技能 |
   | 审美判断 | 附加技能自己的评审表；沿用三条规矩——评审者不等于生成者、每一分要有证据、不打总分 |
   | 起步样板 | 附加技能自己的 `examples/` |

5. **约束先分类再落位**。把这类图的要求逐条分成五类，各归各位：

   | 类别 | 判据 | 落到哪 |
   |---|---|---|
   | **assert** | 验证器能把它量成数字或几何 | `spec.assert`；内置类型不够就写钩子 |
   | **forbid** | 只能靠判断 | `spec.forbid`，交给评审者（`forge brief` 会原样列出） |
   | **token / 骨架** | 是生成器里的取值或结构选择 | 生成器的 `CONFIG` / `TOKENS`，或让种子去选 |
   | **评审锚点** | 某个维度「满分长什么样」，带可参照的量 | 附加技能的评审表 |
   | **不可翻译** | 纯口味 | 不写进技能 |

   写带百分比的数字时**写明分母**（「套内墨量相差不超过 15 个百分点」，不是「约 15%」）——
   分母不同，生成器、评审、spec 会各算一个数。

6. **自己的检查也要先证伪**：每条钩子断言先用一个必然失败的样本跑出 ✗，再算它在查。

## 1. 用法与目录

### 1.1 两种用法

| | 完整（目录里有 `scripts/`） | 手册模式（只有 `SKILL.md`） |
|---|---|---|
| 渲染 | `forge render` | 自己找渲染器：浏览器无头截图、resvg、rsvg-convert、Inkscape、cairosvg |
| 几何 | 浏览器实测；没有浏览器时静态近似 | 自算或目测 |
| 校验 | `forge check`：硬规则 + 断言 | 对着渲染图逐条核对 §4.3 的阈值和 §2 的断言；交付时**逐条列出查了什么、怎么查、哪些没查** |
| 轮次纪律 | `forge log / history / status / snapshot` | `history.md`，每轮一行：改了什么、错误数前后、判定 |
| 评审者 | 照换（§6） | 照换 |

附加技能的 spec 与钩子在完整模式下由工具执行，在手册模式下由执行者按 §2 的语义逐条核对——
所以附加技能写的每条约束都要让人**不跑脚本也读得懂怎么查**。

### 1.2 目录与安装

```
code-image-forge/
├── SKILL.md                  方法。技能被触发时加载的就是它
├── pyproject.toml            打包信息：python -m pip install -e "<技能目录>" --no-deps
├── forgegen/                 生成器库：会积累的那一部分（§10）
│   ├── __init__.py           登记（@gen / Param）、出图（svg / render）、索引
│   ├── gate.py               入库门与扫参
│   ├── cli.py                forge library … 的实现
│   └── library/              条目：*.py 生成器、同名 *.spec.json、*.sweep.json（参数空间地图）、INDEX.md、thumbs/、sheets/
├── scripts/
│   ├── forge.py              唯一入口
│   ├── forgekit.py           引擎（内部，不要 import）
│   ├── recipes.py            生成积木，纯标准库
│   └── selftest/             回归样本
├── references/
│   ├── interface.md          本文
│   ├── loop.md               观察、评审、补丁协议、停止规则的细则
│   ├── representation.md     表示法
│   ├── concepts.md           概念对照（想知道「为什么这样设计」时读）
│   └── playbooks/            四类素材的经验——附加、可选
├── examples/                 四类素材的样板：调用库的 gen.py、spec 与实际输出，`forge init` 的来源
├── docs/                     决策记录、交接与调研；执行任务不需要读
└── SOURCES.md
```

安装：把整个目录复制或做目录联接到 agent 的技能目录（例如 `~/.agents/skills/code-image-forge`）。联接保持单一来源。
脚本只依赖自己的目录，从任何工作目录调用都行。

库可以额外装进当前 Python 环境：`python -m pip install -e "<技能目录>" --no-deps`（不联网、无依赖）。
装的是这个解释器；别的解释器或虚拟环境要各装一次。装不了就退回路径导入（§1.3）。

### 1.3 入口与环境

```bash
python <技能目录>/scripts/forge.py <子命令> …        # 下文写作 forge <子命令>
python <技能目录>/scripts/forge.py --selftest        # 改过 forge.py / forgekit.py 就跑
python <技能目录>/scripts/recipes.py --selftest
```

每个命令与参数的说明问工具自己：`forge <子命令> -h`。

- Python 3.10+，只用标准库（装了 Pillow 时位图操作更快）。
- 渲染优先用浏览器（Chrome / Edge / Chromium），文字、字体、CSS 的处理与真实显示一致；
  没有浏览器时可用 resvg / rsvg-convert / Inkscape / ImageMagick / cairosvg 渲染，但校验退到静态近似（`--static`，没有像素层）。
- `forge doctor [--probe]` 报告这台机器的状态，以及能走哪条观察路径。

生成器里用积木：

```python
import os, sys
SKILL_DIR = r"<技能目录>"                      # code-image-forge 所在的目录
sys.path.insert(0, os.path.join(SKILL_DIR, "scripts"))
import recipes as R                            # 纯标准库，不装任何包
```

用库里的生成器（§10；装没装都行，没装就先把 `<技能目录>` 本身插进 `sys.path`）：

```python
import forgegen as G
G.svg("poster.vertical", seed=3)                         # → SVG 文本；参数名或取值写错抛 ValueError
G.render("icon.line", "out/lock.svg", glyph="lock", png=4)     # 写 SVG，顺带一张 4 倍的 PNG
```

命令行是同一个库：`forge library list / show / render`。

## 2. `spec.json` 模式

spec 是**目标状态**：什么叫做完。它和生成器一起写、一起改。

### 2.1 位置与读取

- `forge check out/a.svg --spec spec.json`。不带 `--spec` 时依次找：SVG 所在目录 → 上一级目录 → 当前目录的 `spec.json`。
- 读不到、或顶层不是对象 → 退出 2。
- `canvas` 与 SVG 的 `viewBox` 不一致：只提示「以 SVG 为准」，不拒跑。**看到这条提示先确认 spec 是不是套错了**——
  套错的 spec 上跑出来的错误没有意义。

### 2.2 顶层键

| 键 | 内容 | 谁读 |
|---|---|---|
| `use` | `sizes`（出图尺寸）、`must_work_at`（必须可用的尺寸）、`medium`（用在哪）、`seamless` | 验证器只读 `must_work_at`；其余进简报，给评审者 |
| `canvas` | `w` `h`（与 SVG 核对）、`bg`（没有满版底色时的背景色） | 验证器 |
| `rules` | 覆盖工程默认值，键见 §4.3 | 验证器 |
| `assert` | 逐图断言，见下 | 验证器 |
| `forbid` | 字符串数组：写不成断言的要求 | 评审者；验证器只原样列出 |
| `extra` | 钩子文件，路径相对 spec 所在目录；字符串或数组 | 验证器 |
| `asset` `name` `title` `version` `notes` `description` `budget` | 说明性字段，不参与检查。`budget` **不会**设轮次预算，预算用 `forge log --budget N` | 人 |

顶层键写错会明说：`assertions` `checks` 之类（想写 `assert`）→ `E_SPEC`，那几条断言全部算「没查」；
`rule` `uses` `canvases` 之类 → `E_SPEC` 指出正确的键；别的未知键 → `I_SPEC`。
`rules` / `canvas` 里没有被读取的键 → `W_SPEC`。

### 2.3 断言（`assert`）

`assert` 是数组，每条 `{type, a, b, …参数}`。`a` 是被查的对象，可选，默认 `*`；`b` 是参照物，可选，默认画布。
每条可以带 `why` / `note` / `notes` / `comment` / `desc` / `description` 说明字段，不参与检查。

选择器（`a` 与 `b` 的写法）：`#id` · `g:组id` · `.class` · 标签名（`text` `rect` `path` `circle` `line` `ellipse` `polygon` `polyline` `image` `use`）
· `标签.class` · `*`（全部非组元素）· 裸 id。`b` 另外认两个特殊名：`canvas`（画布）、`safe`（安全区内）。

| 类型 | 必需 | 可选 | 判定 |
|---|---|---|---|
| `inside` | — | `b` `tol` | a 的每一个都完整落在 b 内。`tol` 默认 0.5px |
| `outside` | — | `b` `tol` | a 不碰 b。文字按墨迹像素判（像素层；一次最多对 6 个不同的 `b` 做，多了退回包围盒），`tol` 是允许的重叠像素数（默认另留 4px 给抗锯齿）；非文字按包围盒判，`tol` 是允许的重叠面积 px²（默认 0） |
| `gap` | `min` | `b` | a 的每一个到 b 的间距 ≥ min。a 在 b 里面时间距恒为 0——那不是间距问题，想写「带内边距的包含」用 `inset` |
| `inset` | `min` | `b` `sides` `tol` | a 在 b 里面，且到 b 指定边的距离 ≥ min。`sides` 取 `left` `top` `right` `bottom`，默认四边；a 不在 b 里直接报错 |
| `align` | — | `b` `edge` `tol` | a 与 b 的 `edge`（`left` `center` `right` `top` `middle` `bottom`，默认 `left`）对齐，容差默认 1px |
| `order` | — | `b` `dir` | a 的每一个都在 b 的 `dir` 方向：`above` `below` `left-of` `right-of`（默认 `above`），以包围盒不相交为准 |
| `size_min` | `min_w` `min_h` 至少一个 | — | a 的宽 ≥ `min_w`、高 ≥ `min_h` |
| `count` | `min` `max` `n` 至少一个 | — | a 的数量在 `[min, max]` 内，或等于 `n` |
| `font_min` | `min` | — | a 里的文字（只有 `text` 元素算，图元继承来的字号不算）字号 ≥ min |
| `font_max` | `max` | — | 同上，字号 ≤ max |
| `stroke_in` | `values` | — | a 里有描边的元素，线宽取自 `values`（数字数组；容差 0.05） |
| `pair_gap` | `min` | `b` | a 与 b 按「id 第一个连字符后的部分相同」配对（`val-3` 配 `bar-3`），每对间距 ≥ min；找不到配对报错 |

`b` 是选择器时取选中元素的**并集包围盒**；`g:组` 的包围盒是组内可见图元的并集（不是 `<g>` 自己的框）。

选不到东西：`a` 选不到 → `E_ASSERT`「找不到」；`b` 选不到 → `I_ASSERT_ABSENT`「对象不存在」，这条**算没查**。

类型、参数写错（没识别的类型、不是这种类型的参数、缺必需参数、`size_min` / `count` 一个界限都没给）→ `E_ASSERT_SPEC`，
那条断言算没查，表头写成「断言 N 条：查了 x，没查 y」。

**每写一条新断言，先用一个必然失败的值跑一次 `check`，看到对应的 ✗ 再改回真要求。** 不然你不知道它到底在不在查。

## 3. 生成器约定

附加技能的生成器不必用 `recipes`，但要满足下面几条，验证器才认得它画的东西：

1. 输出合法 XML 的 SVG，根元素带 `viewBox`（或像素 `width` / `height`）。不合法 → `check` 退出 2——浏览器容错，设计软件不容错。
2. 要被引用的元素带 `id`；一组相关元素包进 `<g id="g-…">`。反馈才能落到「改哪个」。
3. 文字用真正的 `<text>`（字号由 `R.fit_size()` 按宽度反推；中文字体走 `R.font_stack()` 的兜底链），不把字画成路径。
4. 片段输出绝对坐标，不用 `scale` 变换（描边会被一起放大）；几百个同类图元合并成一条 `path`。
5. 一切随机来自 `R.rng(seed, 用途)`；同种子必得同一文件。
6. 顶部 `CONFIG` 是用户唯一要看的地方；交付的 `gen.py` 能重跑出同一个文件。
7. **验证器只看包围盒和样式**（§4.4）：线段端点、圆心半径、路径数据它都看不到。需要这些的检查，让生成器把几何另存一份
   （例如 `out/a.geom.json`），钩子去读。`check` 会把读了外部文件的断言标成**声明值**（`I_SIDE_FILE`，表头计数）：
   它查了，但验证器不知道那个文件是谁写的——生成器导出的值和它自己声明的意图总是对的，这不等于渲染结果对。
8. 包围盒会说谎：稀疏的大 path、斜线、圆，框里大部分是空的。有浏览器时，对比度、压花纹、文字的 `outside` 都按像素判；
   没有浏览器时按包围盒估计。

`recipes.py` 的公开函数（名字与位置参数不变；完整签名看文件里的 `def` 行）：

| 用途 | 函数 |
|---|---|
| 随机与尺度 | `rng(seed, *path)` `pick(r, seq)` `snap(v, g=8)` `steps(base, n=5, ratio=2)` `lerp(a, b, t)` `clamp` `smooth` `ease_out` `polar(cx, cy, r, deg)` |
| 颜色 | `hex_to_rgb` `rgb_to_hex` `hsl_to_rgb(h, s, l)` `rgb_to_hsl` `shift(rgb, dh, ds, dl)` `mix(a, b, t)` `rel_lum(rgb)` `contrast(a, b)` `ensure_contrast(fg, bg, min_ratio=4.5)` `palette(hue, scheme, dark=False)` |
| 文字度量 | `char_width(ch, weight=400)` `text_width(text, size, weight=400, tracking=0)` `fit_size(lines, box_w, start, floor=12, …)` `wrap(text, box_w, size, weight=400, max_lines=None)`（遵守避头尾；两行时不留孤字） `font_stack(cjk=True)`；字体链常量 `CJK_SANS` `CJK_SERIF` `LATIN_SANS` `MONO` |
| 噪声与场 | `value_noise(x, y, seed=0, period=None)` `gradient_noise(…)` `fbm(x, y, octaves=4, persistence=0.5, lacunarity=2.0, seed=0, period=None, kind="value")` `field(cols, rows, fn)` `diamond_square(n=16, roughness=0.55, seed=0)` `contours(F, level=0.5, fx=None, fy=None)` `bayer(n=4)` |
| 散布与图案 | `jitter_grid(…)` `poisson_disk(w, h, r_min, seed=0, k=30, margin=0.0)` `truchet(x0, y0, w, h, cell, seed=0, variant="arc")` `dot_field(…)` `lsystem(axiom, rules, n=4)` `turtle(s, step, angle, heading)` `circle_lattice(cx, cy, R, levels=4)` |
| SVG 构件 | `doc(w, h, body, title=None, desc=None, defs="", style="", bg=None)` `group` `rect` `circle` `path` `line` `text`；路径片段 `circle_d` `arc_d` `line_d(pts, close=False)` `rect_d` `segs_path(segs)`；`num(v)` `xml_escape(s, attr=False)` `el(tag, body=None, **attrs)` |
| 图表 | `nice_ticks(vmax, n=4)` `fmt_num(v)` |

噪声函数的 `period` 让噪声可平铺——纹理的无缝靠它，不靠事后修。

## 4. 验证器接口

### 4.1 命令与退出码

| 命令 | 作用 | 退出码 |
|---|---|---|
| `forge doctor [--probe]` | 环境与观察路径 | 0 |
| `forge init --asset poster\|icon\|texture\|infographic [--dir D]` | 复制样板生成器与 spec | 0 |
| `forge render SVG [-o PNG] [-s 倍数]` | SVG → PNG；`-s 2` 出 @2x，画布与内容一起放大；不给 `-o` 时放大图叫 `<名字>@2x.png`，不覆盖 1× 图 | 0；渲染失败 2 |
| `forge measure SVG [-o JSON]` | 浏览器回传每个元素的实测包围盒 | 0；没有浏览器 2 |
| `forge check SVG [--spec S] [--extra 钩子] [--static] [--json 文件] [--brief]` | 硬规则 + 断言 | 有 error 1；否则 0；输入有误 2 |
| `forge prove SVG [--spec S] [--only N]` | 证伪：每条断言逐条改坏各跑一次 check，都要看到 ✗ | 都报了 0；有没报的 1；输入有误 2 |
| `forge brief SVG [--spec S] [--extra 钩子] [--static]` | 给评审者的事实简报 | 0 |
| `forge table` `ascii` `view` `stats` `isolate` `sheet` `tiletest` `collide` | 观察手段，见 `SKILL.md` 与 `loop.md` | 0（`collide` 有 ✗、`tiletest` 有缝时 1） |
| `forge log` `history` `status` `snapshot` | 轮次纪律，见 §6 | 0；`log` 既没 `--svg` 也没 `--no-check` 时 2 |
| `forge library list\|show\|render` | 生成器库：读索引、看参数表、出图（§10） | 0；id 或参数写错 2 |
| `forge library gate [id …] [--dir 工作目录]` `index --write` `check` | 入库门、重写索引、日常检查（§10） | `gate` 有条目没过 1，没有浏览器或 `--dir` 里没有候选条目 2；`check` 有问题 1 |
| `forge --selftest` | 回归自检 | 有失败 1 |

退出码约定，附加技能可以据此分支：

| 退出码 | 含义 |
|---|---|
| 0 | 没有发现 error。**不等于断言都查了**——先看输出的 `spec：` 一栏 |
| 1 | 有 error（`check` / `collide` / `tiletest` / `selftest`） |
| 2 | 输入有误：文件不存在、SVG 不是合法 XML、spec 读不了、渲染器缺失、参数写错。这时什么都没查 |

### 4.2 报告格式

人读（`check` 的默认输出）：

```
硬校验  a.svg   画布 1200×1600   几何来源：浏览器实测+像素   spec：有  断言 6 条：查了 5，没查 1（对象不存在 1）
------------------------------------------------------------------------
错误 1   警告 2   提示 3
✗ E_ASSERT_INSET     t-last 距 #panel 的下边 8px < 12  (t-last)
! W_MARGIN           t-foot 进入安全边距 64px 内 [24 1520 300 1560]  (t-foot)
· I_TEXT_OVER_ART     「标题」约 3% 的墨迹压在花纹上（…；候选：g-art）  (t-title, g-art)
侧写：最宽文字 …；字号阶梯 …；图元 … 个 …；填充色 …；背景 …
下一步：每条 ✗ 都带元素 id——改生成器里对应的 token 或参数，不要手改 SVG。
```

表头 `spec：` 一栏有四种写法：`无——硬规则之外什么都没查` · `有，没有 assert——硬规则之外什么都没查` ·
`有  断言 N 条：都查了` · `有  断言 N 条：查了 x，没查 y（原因 计数…）`。
有断言读外部文件时，后两种后面跟 `（声明值 k 条）`。
几何来源三种：`浏览器实测` · `浏览器实测+像素`（像素层做成了）· `静态近似`。

每条问题一行：级别符号（`✗` error、`!` warn、`·` info）、代码、说明、括号里的元素 key。不成立的断言，说明里带阈值。

`--brief`：只印 error 与 warn，没有提示和侧写。`--json 文件`：整个结果写成 JSON——

```json
{
  "file": "a.svg", "size": [1200, 1600], "source": "browser", "bg": "#f4f1ea",
  "spec": {"total": 6, "unchecked": [{"i": 3, "why": "对象不存在"}]},
  "errors": 1,
  "issues": [{"sev": "error", "code": "E_ASSERT_INSET", "msg": "t-last 距 #panel 的下边 8px < 12", "el": "t-last"}],
  "info": {"assert_total": 6, "unchecked": [], "pixels": true, "…": "供评审的侧写，见下"},
  "elements": [{"n": 1, "key": "t-title", "tag": "text", "bbox": [120, 96, 980, 300], "fill": "#111111", "font": 200, "text": "短程序", "contrast": 15.2}]
}
```

承诺的键：`file` `size` `source` `bg` `spec.total` `spec.unchecked[].i / .why` `errors`（error 级的条数）、
`issues[].sev / .code / .msg / .el`（`el` 是 key、key 的数组或 null）、`elements[].n / .key / .tag / .bbox / .fill / .font / .text / .contrast`。
`info` 是给评审的侧写（`widest` `largest_font` `type_ratio` `fonts` `shape_count` `palette` …），除了 `assert_total` `unchecked` `pixels` 三个，字段与格式不承诺。

### 4.3 问题代码与工程默认值

级别：**error 必须修**；warn 逐条判断，接受的写进 `forge log --note`；info 只报数，供评审参考。不打总分。

硬规则（括号里是 `rules` 里覆盖它的键与默认值）：

| 代码 | 级别 | 什么时候报 |
|---|---|---|
| `E_OUT` | 错误 | 图元越出画布 0.5px 以上。被祖先的矩形裁剪裁掉的部分不算；满版底色、贴边通栏、`rules.bleed` 里的元素及其内部图元不算 |
| `W_MARGIN` | 警告 | 进入安全边距（`margin`，默认 0.04 × 短边）；`bleed` 里的元素豁免 |
| `E_TEXT_OVERLAP` | 错误 | 两段文字：重叠面积超过较小者的 10%，且纵向交叠超过较小字号的半个字高（排版盒是整行高，紧排的行天然相交） |
| `W_SMALL_FONT` | 警告 | 字号小于 `min_font`（默认 12px） |
| `W_TEXT_FILL` | 警告 | 文字颜色无法确定（渐变、未设置）——这条文字的对比度不再查 |
| `E_CONTRAST` | 错误 | 与墨迹下的颜色对比不足：`min_contrast`（默认 4.5），字号 ≥ 24px 的用 `min_contrast_large`（默认 3.0）。与背后同色时写明「看不见」 |
| `W_TEXT_INVISIBLE` | 警告 | 渲染图里找不到这条文字的墨迹：被后画的图元盖住了 |
| `E_TEXT_SPILL` / `W_TEXT_SPILL` | 错误 / 警告 | 文字伸出了它的容器。像素层：墨迹落在主底色**以外**的平色上的比例，超过 15% 报错、超过 2% 报警告；没有像素层：文字框落在容器外的比例，超过 15% 报错、否则警告 |
| `W_TEXT_ALPHA` | 警告 | 文字不透明度低于 60% |
| `I_TEXT_OVER_ART` | 提示 | 文字的墨迹压在花纹上：超过 1% 的墨迹落在非平色像素上（像素层）；没有像素层时列包围盒相交的候选 |
| `E_TINY_AT_USE` / `W_SMALL_AT_USE` | 错误 / 警告 | 缩到 `use.must_work_at` 的尺寸后字号不足 7px / 10px。**只查字号**：使用尺寸下的线宽、间隙现在不查 |
| `W_CLIP_HIDDEN` / `I_CLIP_HIDDEN` | 警告 / 提示 | 文字 / 图元被裁剪完全遮住 |
| `W_PALETTE` | 警告 | 填充色超过 `max_colors`（默认 5） |
| `W_COUNT` | 警告 | 图元超过 `max_elements`（默认 300）：逐点成元素是失控 |
| `W_BYTES` | 警告 | 文件超过 `max_bytes`（默认 256 KB） |
| `I_GRID` | 提示 | 设了 `grid`（默认 0，不查）时，左上角和右下角两个角都没落在网格线 1px 内的图元数 |
| `W_UNSEEN` | 警告 | 静态解析看不懂的构造（滤镜、遮罩、复杂选择器、渐变……）：这部分没有被检查 |
| `W_CLIP_UNCHECKED` | 警告 | 裁剪不是算得准的形状（不是单个矩形）：这些元素的可见范围没有计入，结论可能偏严 |
| `W_NO_PIXELS` | 警告 | 浏览器模式下像素层没做成：对比度等是按包围盒估计的 |
| `E_SPEC` | 错误 | spec 本身有问题：顶层键写错、结构不对、钩子没加载。**相关的要求没有被查** |
| `E_ASSERT_SPEC` | 错误 | 断言的类型或参数不认识。这条断言没查 |
| `E_ASSERT` | 错误 | 断言的选择器无法识别、`a` 找不到任何元素、缺参数 |
| `E_ASSERT_INSIDE` `E_ASSERT_OUTSIDE` `E_ASSERT_GAP` `E_ASSERT_INSET` `E_ASSERT_ALIGN` `E_ASSERT_ORDER` `E_ASSERT_SIZE` `E_ASSERT_COUNT` `E_ASSERT_FONT` `E_ASSERT_STROKE` `E_ASSERT_PAIR` | 错误 | §2.3 的断言不成立（`E_ASSERT_PAIR` 是 `pair_gap` 找不到配对） |
| `I_ASSERT_ABSENT` | 提示 | 断言的 `b` 不存在：这条没有对象可查，算没查。确认 id 没写错 |
| `I_SIDE_FILE` | 提示 | 断言的参数指向磁盘上一个文件（钩子去读的几何、指标）。验证器不知道这个文件是谁写的；它若由生成器导出，这条核对的是声明值，不是渲染结果。表头计数 |
| `E_EXTRA` | 错误 | 钩子函数运行出错。这条断言没查，`check` 不跟着崩 |
| `W_SPEC` / `I_SPEC` | 警告 / 提示 | `rules` / `canvas` 里没被读取的键 / 没有任何检查读取的顶层键 |

这些阈值是**启动先验**，不是审美真理；它们没有校准样本，只在明显出错时报警。附加技能要改，写进自己 spec 样板的 `rules` 里，
不要改默认值；说不清依据的阈值不要加。

### 4.4 元素模型与 `measure` 的输出

`forge measure out/a.svg` 让浏览器把每个元素的真实包围盒回传成 JSON（默认写到 `out/a.metrics.json`）：

```json
{"vw": 1200, "vh": 1600,
 "els": [{"tag": "text", "id": "t-title", "cls": "", "n": 1, "bbox": [120, 96, 980, 300], "hidden": false,
          "fill": "rgb(17, 17, 17)", "fillOpacity": "1", "opacity": "1", "stroke": "none", "strokeWidth": "1px", "strokeWidthUser": 0,
          "fontSize": "200px", "fontWeight": "400", "text": "短程序", "href": ""}],
 "unverified": [{"clip": "clip-path=url(#c)（不是单个矩形）", "owner": "g-art", "n": 3}]}
```

承诺的键：`vw` `vh`（画布）、`els[]`、`unverified[]`；出错时是 `{"error": "…"}` 而不是这些。
`els[]` 的每个元素（画布坐标，`bbox` 是 `[x0, y0, x1, y1]`，描边元素的外沿含半个线宽）：

| 键 | 含义 |
|---|---|
| `tag` | `rect` `circle` `ellipse` `line` `polyline` `polygon` `path` `text` `image` `use` `g` |
| `id` `cls` | 元素的 id 与 class（原始字符串，可为空） |
| `n` | 同类标签里的序号；没有 id 的元素靠它命名（`rect#3`） |
| `bbox` | **可见部分**的包围盒：已与祖先的矩形裁剪框求交；`g` 的框是组内可见图元的并集 |
| `hidden` | 被裁剪完全遮住 |
| `fill` `fillOpacity` `opacity` `stroke` `strokeWidth` | 浏览器的计算样式，原始字符串 |
| `strokeWidthUser` | 换算回画布坐标的线宽（px）；`0` 表示没有描边 |
| `fontSize` `fontWeight` `text` | 只有 `text` 有意义；其它元素上是从祖先继承来的计算值，不要用 |

**模型里没有的东西**：线段端点、圆心半径、路径数据、变换矩阵。`bbox` 是排版盒——文字的框是字体的整行高，
比墨迹高；像素层里 `ctx.ink(key)` 给的是实测墨迹框。静态模式（没有浏览器）下 `bbox` 是解析 SVG 算出来的近似：
图形与实测的误差在 0.02 以内，文字宽度是估算的。

### 4.5 钩子：挂自己的断言类型

`forge check` 只认 §2.3 的十二种断言。附加技能常有只有自己才需要的检查——示意图要查「连线不穿节点」，
图标集要查「套内墨量差」。**不要改 forgekit，写一个钩子文件。**

钩子是一个普通的 Python 文件，放在你的项目或附加技能目录里，和 `gen.py` 是同一级信任：

```python
# checks.py —— 示意图附加技能的断言
def no_cross(A, bbox_b, a, ctx):
    """a 里的线段不穿过 b 里的节点。"""
    nodes = ctx.select(a["b"])
    if not nodes:
        ctx.not_checked("对象不存在")
        return
    for e in A:
        for n in nodes:
            if seg_rect(e, n["bbox"]):                 # 你自己的几何
                ctx.add("error", "E_NO_CROSS", "%s 穿过 %s" % (e["key"], n["key"]), e["key"])

def seg_rect(e, box):
    """占位的实现：只拿线段的包围盒和节点框比，描边伸出去一点就会误报。
    真要判断线段穿没穿过，需要线段的端点——元素模型不带原始几何，得从生成器那边另存一份（见 §3 第 7 条）。"""
    x0, y0, x1, y1 = e["bbox"]
    return not (x1 < box[0] or x0 > box[2] or y1 < box[1] or y0 > box[3])

CHECKS = {"no_cross": no_cross}                        # 必需：{断言类型: 函数}
PARAMS = {"no_cross": ((), ("tol",))}                  # 可选：(必需参数, 可选参数)；写了才校验参数
METRICS = lambda issues, info: {"crossings": sum(i["code"] == "E_NO_CROSS" for i in issues)}   # 可选：给 forge log 加指标
```

挂上去有两种方式，可以同时用：

- **写在 spec 里（推荐，忘不掉）**：`"extra": "checks.py"`，路径相对 spec 所在的目录；也可以是数组。
- **命令行**：`forge check out/a.svg --spec spec.json --extra checks.py`，可重复。`brief` 与 `log` 也认 `--extra`。

之后 spec 的 `assert` 里就能写 `{"type": "no_cross", "a": ".edge", "b": ".node", "tol": 2}`。
报告格式、退出码、表头的「断言 N 条：查了 x，没查 y」全都和内置断言一样。`a` 和 `b` 对所有类型都可用，不用写进 `PARAMS`。

**函数签名** `fn(A, bbox_b, a, ctx)`：没有返回值，问题通过 `ctx.add()` 报。

| 参数 | 是什么 |
|---|---|
| `A` | `a` 选择器选中的元素列表，可能为空。每个元素有 `key` `id` `tag` `cls` `bbox`[x0, y0, x1, y1] `fill`（rgb 元组或 None） `alpha` `stroke` `sw` `font` `text` `href` `hidden` |
| `bbox_b` | `b` 的包围盒：选择器选中元素的并集；`canvas` / `safe` 是特殊名。断言没写 `b`，或选不到东西时为 `None` |
| `a` | 这条断言本身（dict），参数都在里面 |
| `ctx` | 下表的帮手 |

`ctx`（钩子只用这里列出的东西）：

| 成员 | 作用 |
|---|---|
| `ctx.add(sev, code, msg, el=None)` | 报一条问题。`sev` 是 `error` / `warn` / `info`，含义与内置规则相同；`code` 用 `E_` / `W_` / `I_` 开头；`el` 是元素 key 或 key 的列表 |
| `ctx.not_checked(原因)` | 这条断言没法查时调用。表头会把它算进「没查」，不会当成通过 |
| `ctx.select(选择器)` | 元素列表，写法与 spec 相同；选不到返回 `[]` |
| `ctx.bbox(选择器)` | 并集包围盒；`canvas` / `safe` 是特殊名；选不到返回 `None` |
| `ctx.ink(文字 key)` | 这条文字的实测墨迹框。只有像素层（浏览器模式）才有，否则是 `None` |
| `ctx.W` `ctx.H` `ctx.safe` | 画布宽、高、安全区 `[x0, y0, x1, y1]` |
| `ctx.els` | 全部元素 |
| `ctx.inter` `ctx.inside` `ctx.gap` `ctx.area` | 两框相交面积；a 是否在 b 内（`tol` 默认 0.5）；两框间距；框面积 |

**规则**：

- 钩子类型与内置类型**重名就拒绝加载**（`E_SPEC`），内置的照常工作。钩子只能加新类型，不能覆盖。
- 文件加载不了（路径错、语法错、没有 `CHECKS`）→ `E_SPEC`「钩子没有加载」，它的类型随之报「没识别的类型」。
  两处都拦，断言不会被悄悄放过。
- 函数抛异常 → `E_EXTRA`「钩子检查 X 运行出错」，这条算「没查」，`check` 不跟着崩。
- 钩子类型没写 `PARAMS`：只认类型，不校验参数；写了就像内置断言一样校验（必需参数、未知参数、数字与枚举）。
- 包围盒会说谎的时候（稀疏的大 path、斜线、圆），以 `ctx.ink()` 的墨迹框为准。
- 报问题的说明里带上阈值（「间距 8 < 12」），执行者才知道改到多少算够。

## 5. 轮次指标：`forge log` 量什么，`forge history` 怎么显示

数字由工具量，不由执行者报。

```bash
forge log --round N --action "只改了什么" --svg out/a.svg [--spec spec.json] [--verdict keep|rollback|stop] [--budget K] [--note "…"]
forge history [--only errors,contrast_min]
```

`log` 自己跑一遍 `check`，把下面的指标连同 SVG 的 sha256（前 12 位，记下量的是哪一版图）存进 `forge_state.json`，
并印出和上一轮的对比：变了的写「上一轮→这一轮」，没变的只写现在。`history` 是同一份数据的表格，每轮一行。

| 键 | 含义 |
|---|---|
| `errors` `warns` `infos` | error / warn / info 的条数（`infos` 默认不显示） |
| `assert_total` `assert_unchecked` | 断言总数；其中没查的条数（没识别、对象不存在、钩子出错） |
| `contrast_min` | 所有文字里最小的对比度 |
| `over_art` | 报了「墨迹压在花纹上」的文字条数 |
| `widest_share` | 最宽文字占画布宽的比例 |
| `type_ratio` | 最大字号是次级字号的几倍；次级指比最大字号小两成以上的最大一档 |
| `shapes` `colors` `bytes` | 图元数、填充色数、SVG 文件的字节数 |
| 钩子给的 | 钩子里 `METRICS = lambda issues, info: {...}` 返回的键值，自动成为一列 |

`METRICS` 可以是函数或函数的列表；`info` 就是 §4.2 的 `info`。成套的图（图标集这类）内置的指标多半不变，
**自己关心的量要自己给 `METRICS`**——比如套内墨量的最大差。

约束：

- 没带 `--svg` 也没有 `--no-check` 时退出 2。`--no-check` 的那一轮 `metrics` 记 `null`，`status` 显示 `error —`，
  也不会说「硬错误已清零」。
- 没有 `--errors` 这类手填的数字。要记理由用 `--note`。
- 旧版状态文件（`errors` 直接放在轮次里）照样能读。

## 6. 循环纪律

方法本身在 `SKILL.md`，细则在 `loop.md`；这里只写**工具替执行者管住的部分**，附加技能不必重写：

| 环节 | 工具做什么 |
|---|---|
| 每轮记录 | `forge log` 自己量指标（§5），和上一轮比；`--action` 只写「这一轮改了什么」，逼出一轮只改一类 |
| 判定 | `--verdict` 是**和当前最佳版本比**的结论：更好 → `keep` 并 `forge snapshot`；没更好 → `rollback`，恢复 `best/`；`stop` 标记停止 |
| 停止建议 | `forge status`：预算用完 → 交付 `best/` 停；连续 2 轮没有 `keep` → 停；最后一轮 error 为 0 且 `keep` → 「由评审者决定」；最后一轮没有指标 → 明说不知道 |
| 预算 | `forge log --budget N` 设一次。`spec` 里的 `budget` 不被读取 |
| 最佳版本 | `forge snapshot out/a.svg out/a.png …` 把文件复制进 `best/` |

不由工具管、要靠执行者和评审者的：**评审者不等于生成者**（新上下文的子代理、另一次会话，或用户；只给它 spec、简报和图，
不给生成器）；**不打总分**；**一轮只改一类**；**改生成器不改 SVG**。图标、象形图这类「认不认得出」的判断，
评审材料里不许出现名字和顺序，只给编号——评审者先写「像什么」，再看答案（盲认，见 `loop.md` §2.6）。

## 7. 交付物

| 文件 | 说明 |
|---|---|
| `asset.svg` | 可编辑源文件：真 `<text>`、固定 `viewBox`、元素有 id、`<title>` / `<desc>` 写清这张图的规则与参数 |
| `asset@2x.png` | `forge render asset.svg -s 2` |
| `gen.py` | 生成器。顶部 `CONFIG` 是用户唯一需要看的地方 |
| `spec.json`（及钩子文件） | 目标状态与断言，下次改图时直接复用 |
| `forge_state.json` | 轮次记录：每轮改了什么、保留了什么，以及工具量的指标 |
| `sheet.png` | 成批时的总览 |

交付时告诉用户四件事：**怎么换内容、怎么换风格、怎么换尺寸，以及哪些检查没做**（走了静态模式、手册模式，
或 §8 里的任何一项）。

## 8. 验证器不查的东西

依赖本技能的附加技能不要高估它。下面这些**没有被检查**，需要的话自己写钩子，或交给评审者：

- 使用尺寸下的最小笔画宽度与间隙——只查字号（`E_TINY_AT_USE`）。
- 文字的墨迹盒：排版盒比墨迹高。排得很紧的多行文字，像素层可能把相邻行的字顶算进来（`outside` 偶尔多报一条）。
- 非矩形的裁剪、遮罩、滤镜：只记「未检查」，不计入。
- 静态模式（没有浏览器）：没有像素层，对比度、压花纹、`outside` 都是按包围盒估计的。
- 斜线、折线与别的元素是否相交：模型里没有端点。
- 成套图的一致性与差异度：`sheet --diversity` 的三个量只是筛查。
- `forbid` 里的任何一条：那是评审者的工作。
- 配色好不好看、风格统不统一、像不像模板：验证器只量得出颜色数、字号阶梯、尺寸种类这些客观量。

## 9. 承诺的范围与改动规矩

**承诺的**（附加技能可以依赖）：§4.1 的子命令、参数与退出码约定；§2 的 spec 模式；§2.3 断言的语义与参数名；
问题代码的前缀与级别含义（`E_` 必须修、`W_` 逐条判断、`I_` 只报数）；§4.2 JSON 里列出的键；§4.4 `measure` 输出里列出的键；
§4.5 钩子协议（`CHECKS` / `PARAMS` / `METRICS`、函数签名、`ctx` 的成员）；§3 `recipes` 公开函数的名字与位置参数；
§10.5 列出的库的接口。

**不承诺的**：`forgekit` 的其它函数；`info` 里侧写字段的具体内容；输出的中文措辞；工程默认值的具体数字
（会随校准调整，调整时更新 `SKILL.md` 的表）；`--selftest` 的用例清单。

**改动规矩**：只增不改。要改已有的语义，先在本文登记「将变」并保留旧写法至少一个版本；`forge.py --selftest` 全绿才提交。
新增一种断言、一个问题代码或一个 `rules` 的键时，本文同步——「文档对表」用例会拦住漏掉的。

## 10. 生成器库（`forgegen`）

技能、工具、库各管一件事（`docs/决策记录-2026-12-03-生成器库.md`）：技能管方法，工具管渲染与校验，库管会积累的生成器。
**模型只做「选哪个生成器、参数填多少」，图由确定性程序算出来**——换工具、换模型不改变结果；
库每多一个条目，就有一类图从「模型现写代码」变成「查索引加填参」。

### 10.1 用法

```bash
forge library list                                   # 读索引总表：动手前先查这里
forge library show poster.vertical                   # 一个条目的参数表：每个参数改它会怎样
forge library render icon.line -o out/lock.svg --set glyph=lock --png 4
forge library render cover.wide -o out/cover.svg --params cover.params.json   # 参数走文件：带引号、空格、数组的值最稳
forge library gate [id …] [--samples 10] [--min-valid 0.9] [--min-variety 8]   # 入库门；要浏览器；有条目没过返回 1
forge library gate --dir out/candidate                        # 工作目录里的候选条目过门：不必先放进库
forge library index --write                          # 过门之后重写 INDEX.md
forge library check                                  # 日常检查，不用浏览器；--selftest 也跑它
```

命中了：填参数 → 出图 → 照常进闭环（spec 用条目配套的那份，拷到工作目录再改——**画幅、版式改了，`must_work_at`、`font_min`、断言里的选择器都要跟着核对**：例如海报 spec 的「文字不压 `g:g-art`」在 `full` 版式下没有对象可查，表头会报 `I_ASSERT_ABSENT`）。

`--set` 的值在命令行里要带引号。PowerShell 5.1 会把内层引号吃掉、把数组拆成字符串，报出来的是「文字块放不下」，指错了方向。**在 PowerShell 下一律用 `--params 文件`**；文件用 UTF-8（带 BOM 也认）。
**多张图分目录**：`forge init` 在同一目录跑第二次会覆盖上一次的 `gen.py`、`spec.json`；`forge log` 的记录按目录存，两张图在同一目录记同一轮会互相覆盖。每张图（或每类素材）一个目录。
没命中：照 §10.2 在工作目录里新写一个候选条目（`.py` 加 spec 放在同一个目录），
`forge library gate --dir <那个目录>` 过门；过了门由人把两个文件挪进 `forgegen/library/`，跑 `index --write`。
候选条目里 `spec=` 写同目录的文件名即可。它引用库里的东西照常 `from forgegen.library import …`。

### 10.2 写一个条目

`forgegen/library/<类别>.py`：

```python
from forgegen import gen, Param
import recipes as R

@gen(id="poster.vertical", makes="竖版活动海报：小标、大标题、副标题、信息行、页脚", spec="poster.spec.json",
     notes="给模型的提醒：擅长什么、什么时候不该用",
     params=dict(
         seed=Param("种子：选骨架、画面与密度", 7, lo=1, hi=9999),                     # 范围：调用时校验，扫参时随机采
         hue=Param("色相 0–360：全部角色色由它生成", 226, lo=0, hi=359),          # 候选值或范围：同上
         title=Param("标题：每行一项", ["短程序", "长画面"], content=True, alts=[["代码即画笔"]]),    # 内容参数：给了 alts 才扫得动
     ))
def build(c):                        # c 是全部参数的取值；返回完整 SVG 文本；一切随机来自 c["seed"]
    …
```

规矩：

- `id` 用点号分层（类别.变体）；`makes` 一句话说清做什么用的图；`notes` 说清边界。
- 参数是语义性的（种子、色相、留白、内容），不是坐标。`desc` 写「改它会怎样」——那是模型填参时唯一看得到的话。
- `fn(c)` 不读全局状态、不读时钟、不依赖导入顺序；随机流与行尾都固定。
- 配套 `spec` 与本文件同目录；断言先用必然失败的值证伪一遍（`SKILL.md` §5）。
- 尺寸不写裸数：从画幅令牌取（§10.3）。只有比例（行距 1.6、标题占宽 0.86）和零散的小量（圆角、描边宽）可以直接写。
- **结构上的选择各成参数**（版式、画面），不要塞进一个种子让模型没法指定；种子只管同一结构内的起伏与密度。
- **装饰类条目**（海报、封面、纹样这类靠版式与画面出变化的）登记时写 `varied=True`：入库门会查它的表达范围。
  图表、图标的变化来自数据与内容，不标。
- 包名是 `forgegen` 而不是 `forge`：生成器都把 `scripts/` 插在搜索路径最前面，`import forge` 会撞上 `forge.py`。

### 10.3 尺寸从画幅令牌来

同一个生成器要能出 1200×1600 和 1080×1440：字号、间距若写死，小一档画幅文字块就放不下。所以条目里的尺寸由画幅推导，
`recipes.frame(W, H, floor)` 给出全部令牌（规则与依据见 `docs/决策记录-2026-12-09-画幅令牌.md`）：

| 规则 | 内容 |
|---|---|
| 单位 | `u = 短边 ÷ 24`。同比例的画幅缩放，所有量等比 |
| 字号 | `sz_<角色> = 比例 × u`，不低于 `floor`。比例：副标题 0.88、小标 0.48、信息行 0.72、页脚 0.60、图表标签 0.75、刻度 0.53、说明 0.44、辅助 0.36 |
| 标题 | 不取定值：`fit_size` 由容器宽与最长一行反推，落在 `sz_title_min`（1.92u）到 `sz_title_max`（4u）之间 |
| 边距 | `pad` 1.44u（海报、封面）；`margin` 1.92u（图表） |
| 间距 | 只用 `SP` 六档：`col` 0.96 / `blk` 1.12 / `sm` 1.28 / `md` 1.44 / `lg` 1.92 / `xl` 2.56 个单位 |
| 页脚 | 与信息行至少差两样：字号小一档、用次级色；页脚带 = 页脚字号 × 2.3，文字块不得进入 |
| 面板 | 外侧留白四边相等（`panel_out`）；内距上 0.8u、左右 `SP.col` |
| 小标 | 默认 0.48u；条目另有 `kicker_px` 可直接指定（图会被缩小时用） |
| 其它 | 不在字阶里的尺寸用 `T["px"](k)`（k 个单位），或者条目自己的一张比例表（如 `infographic.GAPS`） |

`floor` 是这张图最小的字号，取条目 spec 的 `font_min`：海报 24（近距离看、字号本来就大），封面与图表 18（屏幕上看，参照幻灯片正文的下限）。
**它是推导出来的，不是给模型填的参数**：模型只选 `size`，其余跟着变；只有小标留了 `kicker_px` 这个口子。
令牌跟着画幅缩，**小画幅要当心**：把 1200×900 上的间距倍数搬到 240×280，会静默地挤塌。小于 600 的画幅先看一眼 `tokens()` 的实际值。`size` 的候选值比例不同才有意义——等比的两个画幅在门里不比。

折行用 `wrap()`，两条规矩：

- **避头尾**：`，。、；：！？）` 等不开头（挤在上一行行尾），`（「` 等不收尾。
- **均衡**：折成两行而末行不到首行的三分之一（孤字是极端情形）时，改在正中间附近断，两行长短相当。
  断在冒号、逗号这类地方是碰巧，不是保证；要精确控制断点，把两行拆成两个参数。不要对 SVG 字符串做事后替换。

**画面取自登记表** `forgegen/library/arts.py`：`@art(名字, 一句话)` 登记 `fn(x, y, w, h, T, seed)`，返回画在框里的 SVG 片段；
颜色只从令牌 `T` 取，线宽按 `T["u"]` 取，一切随机来自 `seed`。条目用 `art=Param(…, choices=A.names())`，
`A.get(c["art"])(…)` 调用。登记过的画面自动出现在所有用登记表的条目里；已有八种：`contour` `truchet` `dots` `scatter` `plant`
`terrain` `weave` `dither`。

### 10.4 入库门

四关都过才进索引，装饰类条目再加第五关；数字由工具量：

| 关 | 查什么 | 不过，多半是 |
|---|---|---|
| 确定性 | 两个独立进程、默认参数，SVG 字节相同 | 读了全局状态，或依赖了哈希随机化 |
| spec | 断言写得都能查；默认参数下硬错误为 0 | spec 或默认值有问题 |
| 语义参数 | 可扫参数 ≥ 2；每个单独改动后，渲染结果都有看得见的变化（差异像素 ≥ 0.1%）。等比的 `size` 候选值不比也不计 | 这是手摆坐标的成品，不是生成器 |
| 扫参 | 每个可扫参数各一个样本，加 10 个随机组合，逐个 `check`；零错误的比例 ≥ 90% | 参数空间里有大片不合法的区域 |
| 表达范围 | （装饰类）内容与画幅不动，只在风格与结构参数上随机出 24 张，按版面相关系数聚类，**版面上分得出的类数 ≥ 8** | 骨架是写死的几个分支，随机出图是同一张换了花纹 |

扫参结果 `<id>.sweep.json` 是参数空间地图：哪些取值合法、不合法的样本改过哪些参数、常见错误是什么。
它记着生成器源文件的指纹——**生成器改了，地图作废**，`forge library check` 会报过期。
样张在 `sheets/<id>.png`（不合法的画红框），默认那张的缩略图在 `thumbs/<id>.png`；扫参结果里的 `variety` 是表达范围的类数。

90% 与 0.1% 是启动先验，没有校准样本。0.1% 的来由：死参数量出来是 0，而 16:9 画布上换一行小字约 0.15%。
「8 类」的来由：写死四种版式的海报量出来是 5 类，版式规则化之后 12 类以上。聚类只看版面相关系数（`struct` ≥ 0.90，单链）——
表达范围的缺口在骨架，不在画面。表达范围的样张在 `sheets/<id>.variety.png`，**要亲眼看**：类数量不出好不好看。合法率只量「不出错」，量不了「好不好看」。

入库先留人工关口：执行者在工作目录里产出候选条目并跑 `gate --dir`，缩略图、样张、扫参结果都落在那个目录；
过了门由人把文件挪进 `forgegen/library/`，跑 `index --write`。

### 10.5 承诺的

`gen(id, makes, medium, spec, params, notes)` 与 `Param(desc, default, choices, lo, hi, step, alts, content)` 的参数名；
`svg(id, **参数)` 返回 SVG 文本、`render(id, out, png=None, **参数)` 返回 `(SVG 路径, PNG 路径或 None)`（`png` 是倍数，这个名字是保留的，条目参数不能叫它）；
参数名或取值写错抛 `ValueError`；`INDEX.md` 由工具生成、总表在前；
`recipes.frame(W, H, floor=18)` 及它的 `u` `pad` `margin` `SP` `px(k)` `sz_<角色>` `tokens()`，`wrap()` 的避头尾与均衡；
`gen(…, varied=False)`；`arts.py` 的 `art(名字, 一句话)` `names()` `get(名字)` 与画面函数的参数 `(x, y, w, h, T, seed)`；
`fragment(id, **参数)` 返回 `(片段, 宽, 高)`：条目当零件用。片段是 `<svg>` 里除 `<title>/<desc>` 和底色矩形之外的全部内容，坐标是条目自己画幅里的绝对坐标——放进大画布用 `<g transform="translate(x,y)">` 平移，不要缩放（描边会被一起放大）；同一张图里放两个片段前先确认 id 不撞。
不承诺 `gate.py` 的内部函数。
