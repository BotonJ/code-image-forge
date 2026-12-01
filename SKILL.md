---
name: code-image-forge
description: 用代码（SVG）生成可编辑的图片素材——图标、海报/封面、纹理底纹、信息图——再用「渲染→观察→校验→修改」的闭环把它改对。任何模型都能用：能看图就直接看图；不能看图，也有浏览器实测几何、字符画、像素级碰撞检测等备选观察手段。当用户要图标、封面、海报、纹理背景、信息图、示意图，或抱怨 AI 生图「改不动 / 文字乱 / 换尺寸就崩 / 一套图不统一 / 像模板」时使用；也用于把已有素材做参数化重构。
---

# 代码即画笔

你写的不是一张图，是**一段短程序**；图是它的输出。程序能改、能量、能复现——这是本技能全部收益的来源。
下面是操作步骤。命令里的 `forge` 代指 `python <本技能目录>/scripts/forge.py`。

## 0. 三十秒判断：这件事该不该用代码

| 需求 | 走哪条路 |
|---|---|
| 图标、logo、海报、封面、纹理、图案、信息图、图表、示意图、流程图 | **代码**（本技能） |
| 照片级、真人、复杂材质光影、氛围图 | 扩散模型 |
| 既有照片质感又要可编辑（海报配图、带纹理的背景） | 混合：扩散模型出素材或参考图，代码负责版式与文字 |

比表格更硬的判断：问一句——**这张图里有多少细节必须逐像素指定？** 占比高（材质、氛围）就没有短程序，代码必输；
占比低（结构、版式、数据）才划算。
再问一句：**"做完了"能不能说清？** 有参考图、尺寸、约束、使用场景的，闭环能收敛；只说"好看一点"的，先把它问成约束。

需求不清时只问三件事：用在哪、多大尺寸、上面写什么字。

## 1. 开工前：两条命令

```bash
forge doctor --probe              # 渲染器、中文字体、整条链路是否通；并告诉你能走哪条观察路径
forge init --asset poster         # 从模板起步：复制 gen.py + spec.json 到当前目录（icon / texture / infographic）
```

然后确定**你的观察路径**（决定第 4 步怎么做）：

| 你能做什么 | 路径 | 第 4 步用什么 |
|---|---|---|
| 能用工具直接查看 PNG | **A** | `view`：整图、局部放大、使用尺寸、序号标注 |
| 不能看图，但 `doctor` 找到了浏览器 | **B1** | `check`（实测几何）→ `ascii` → `collide` → `stats` |
| 不能看图，也没有浏览器 | **B2** | `check --static` → `table`（近似；看不懂的构造会列出来） |
| 用户在场 | **C** | 请用户看渲染结果，按「截图 + 指哪」反馈 |

A、B1、B2 的区别只在"怎么看"，其余步骤完全相同。细节见 `references/loop.md`。

## 2. 写目标状态 `spec.json`（不要跳）

闭环收敛的第一个条件是**说清楚什么叫做完**。至少写这几项：

```json
{
  "use": {"sizes": [[1200, 1600]], "must_work_at": [[300, 400]], "medium": "竖版海报"},
  "canvas": {"w": 1200, "h": 1600},
  "rules": {"margin": 0.04, "bleed": ["g:g-art"]},
  "assert": [
    {"type": "inside", "a": "g:g-text", "b": "safe"},
    {"type": "outside", "a": "text", "b": "g:g-art"},
    {"type": "gap", "a": "g:g-text", "b": "#t-footer", "min": 16}
  ],
  "forbid": ["文字压在花纹上", "标题与副标题分不出层级"]
}
```

- `use.must_work_at`：图必须在哪些尺寸下仍然成立（缩略图、16px 图标）。
- `assert`：**与生成器一起写的逐图断言**。类型：`inside` `outside` `gap` `inset` `align` `order` `size_min` `count` `font_min` `font_max` `stroke_in` `pair_gap`。
  选择器：`#id` · `g:组id` · `.class` · `text` · `rect` · `*` · 裸 id。每种类型的参数见 `references/loop.md`。
- `forbid`：写不成断言的要求放这里，交给评审者判断。
- 写不进 `use` / `assert` / `forbid` 的要求，这个技能接不了——先把它问清楚。写进 `assert` 但验证器不认的东西
  （键名、类型、参数写错）会直接报错并算进表头的「没查」——那条要求等于没提，改 spec，不要绕过去。

## 3. 写生成器（短程序）

三段式，顺序不要反：

1. **TOKENS** 配色与字号，集中在一处。配色用 `recipes.palette(色相, 配色关系)` 生成，对比度有保证；字号 3–4 级。
2. **LAYOUT** 由种子选骨架，坐标全部算出来。**先量后放**：先算文字块的高度，再给画面留位。
3. **ART** 程序化画面：等值线、Truchet、点阵场、噪声——几十行程序替代一张纹理图。

五条规矩：

- 每个要被引用的元素写 `id`；一组相关元素包进 `<g id="g-…">`。反馈才能落到"改哪个"。
- 文字用真正的 `<text>`，字号用 `fit_size()` 由宽度反推；中文字体要写进兜底链（`font_stack()`）。
- 尺寸走 2 的幂次阶梯（`steps()`），同一个值反复用——"像一家人"是这么来的。
- 一切随机来自 `rng(seed, 用途)`；换种子换的是骨架、密度、构图，不只是颜色。
- 片段输出绝对坐标，不用 `scale` 变换（描边会被一起放大）；几百个圆合并成一条 path。

先抓本质：**先用少量的大图元把意思摆对，渲染一次，再决定要不要加细节。**
"可接受但简单"比"可接受但复杂"难得多——堆细节是退路，不是出路。积木见 `references/representation.md`，
四类素材的要点见 `references/playbooks/`。

## 4. 闭环：每轮四步

```bash
forge render out/a.svg                      # ① 渲染。不渲染等于闭着眼改图
```

**② 观察**（按你的路径）：

```bash
# A 看得见图
forge view out/a.png --ids                 # 标出每个元素的序号与包围盒（序号与 table 一致）
forge view out/a.png --crop 64,960,1136,1480 --zoom 2     # 局部放大：文字是否在容器里、是否压花纹
forge view out/a.png --thumb 300x400       # 按使用尺寸看：还读得出标题吗
# B1 看不见图，有浏览器
forge check  out/a.svg --spec spec.json    # 硬规则 + 断言。几何是浏览器实测的，有浏览器时自带像素层；先看表头确认断言查了几条
forge ascii  out/a.svg                     # 字符画：重量分布、文字落在哪、哪里是空的
forge collide out/a.svg                    # 文字背后是不是花纹（像素级）
forge stats  out/a.png --diff 上一版.png   # 分区墨量；这一刀改到了哪里
# B2 看不见图，也没有浏览器
forge check out/a.svg --spec spec.json --static
forge table out/a.svg [--at 400,300]
```

**③ 判定**，两层分开：

- 硬：`check` 的 **error 必须清零**；warn 逐条判断。不打总分——分数会把不同性质的问题混成一个数。
- 软：`forge brief out/a.svg` 出一份只有事实的简报，连同评审表（`references/loop.md`）交给**评审者**：
  新上下文的子代理、另一次会话，或者用户。**不要自己给自己打分。**

**④ 改**，一轮只改一类：

- 改生成器里的 token 或参数，不手改 SVG，不改坐标。
- 修一类不修一个：一处文字伸出胶囊，就改"把文字放进胶囊"的那个函数。
- 优先删、并、复用；加东西是最后手段。
- 改完回到 ①，用 `stats --diff` 确认改动落在预期位置，再和上一版比较。

每轮结束记一笔，由工具管纪律：

```bash
forge log --round 2 --action "标题字号 200→176，副标题重排" --svg out/a.svg --spec spec.json --verdict keep --budget 4
                                             # 工具自己量这一轮的指标，并和上一轮比
forge history                               # 每轮指标的前后对比
forge snapshot out/a.svg out/a.png         # 这一版比之前好，存为当前最佳
forge status                               # 该继续还是该停
```

## 5. 什么时候停

停止条件来自生成器之外，三条任一满足即停：

1. 硬错误清零，**且评审者说不出"改哪个元素、为什么改"**。
2. 连续 2 轮没有保留下来的改进。
3. 轮次预算用完（默认 4 轮）。

回报是递减的：前两轮最值钱。过了平台期再多改，往往只是换了个样子，甚至更差。停下时交付 `best/` 里的版本。

## 6. 交付

`asset.svg`（可编辑）+ `asset@2x.png` + `gen.py` + `spec.json`；一批图再加一张 `sheet`。

告诉用户三件事：怎么换内容（改 `CONFIG`）、怎么换风格（改色相与配色关系）、怎么换尺寸（改画布，版面会重算）。
SVG 用真正的 `<text>`、固定 `viewBox`，交付后仍能在 Illustrator / Figma / Inkscape 里改字。

## 7. 硬约束：工程默认值，可改

| 指标 | 默认 | 依据 |
|---|---|---|
| 正文对比度 | ≥ 4.5:1，大字（≥ 24px）≥ 3:1 | WCAG AA |
| 安全边距 | ≥ 4% 短边；故意出血的元素在 `rules.bleed` 里豁免 | 印切与裁切 |
| 填充色 | ≤ 5 种 | 超过必脏 |
| 图元数 | ≤ 300，文件 ≤ 256 KB | 只拦"逐点成元素"的失控；体积大多半是坐标小数位太多或嵌了位图 |
| 最小字号 | 12px；另按 `must_work_at` 换算，缩到使用尺寸不足 7px 报错 | 可读性 |
| 文字重叠 | 纵向交叠 > 半个字高才算 | 字体行高约 1.3em，紧排标题天然相交 |

这些是**启动先验**，不是审美真理。它们没有校准样本，只在明显出错时报警；说不清依据的阈值不要往表里加。

## 8. 常见失败 → 对策

| 症状 | 对策 |
|---|---|
| 文字伸出容器 | `fit_size()` 反推字号；断言 `inside`；`collide` 看伸出部分落在什么颜色上 |
| 文字压在花纹上 | 版面给文字留实色区或面板；断言 `outside text g:画面` |
| 越改越乱 | 一轮只改一类；改完 `stats --diff` 确认落点；不好就回滚到 `best/` |
| 像 PPT 模板 | 画面要承载信息而不是装饰；让种子选骨架；换的是结构不只是颜色 |
| 一套图不统一 | 共用 TOKENS 与生成器；尺寸走同一阶梯；线宽/圆角用同一个值 |
| 一套图全一样 | 种子要驱动骨架、密度、构图；`sheet --diversity` 看相似度 |
| 改一个数全崩 | 表示太直接：往上退一层，用参数和种子描述，别摆坐标 |
| 细节越堆越多 | 回到"少量大图元"；每加一个元素问它承担什么信息 |
| 文件很大 | 程序化画面 + 图元合并 + 坐标最多两位小数；别嵌位图 |
| 缩略图下看不清 | `view --thumb`；`must_work_at` 写进 spec |

## 9. 文件

| 文件 | 作用 |
|---|---|
| `scripts/forge.py` | 唯一入口：doctor / init / render / measure / check / table / ascii / view / stats / collide / isolate / brief / sheet / tiletest / log / history / status / snapshot。`--selftest` 是验证器的回归自检，改过 `forge.py` / `forgekit.py` 就跑 |
| `scripts/recipes.py` | 生成积木：配色、字阶、二维噪声与 fBm、等值线、散布、Truchet、点阵场、L-system、圆文法、SVG 构件。`python recipes.py --selftest` |
| `scripts/forgekit.py` | 引擎：位图、渲染、浏览器测量、静态解析、规则、图像分析 |
| `references/loop.md` | 闭环详解：两条观察路径、评审表与协议、停止规则、补丁协议、成批出图 |
| `references/interface.md` | 给附加技能的接口：怎么挂自己的断言类型（`--extra` 钩子）、轮次指标量的是什么 |
| `references/representation.md` | 表示法：TOKENS 怎么设计、配方怎么选、种子驱动什么、SVG 约定 |
| `references/playbooks/` | 图标与 logo · 海报与封面 · 纹理与图案 · 信息图与图表 |
| `references/concepts.md` | 五个来源的每个概念落在技能的哪一步（想知道"为什么这样设计"看这里） |
| `examples/` | 四类素材的模板生成器与实际输出，也是 `forge init` 的来源 |
| `SOURCES.md` | 来源清单与链接 |
