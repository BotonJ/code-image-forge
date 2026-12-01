# 接口：给建在这个技能之上的附加技能

> 本文写的是**承诺过的接口**：附加技能只用这里列出的东西，基础规范改动时会保持它们不变。
> `forge.py` / `forgekit.py` 的其它内部函数随时会变，不要依赖。
> 现在只有已经实现的两节。用法与目录、spec 模式、生成器约定、验证器的问题代码与退出码、交付物，
> 随第二批其余部分补上——眼下它们在 `SKILL.md` 与 `loop.md` 里。

## 1. 钩子：挂自己的断言类型

`forge check` 只认内置的十来种断言（表见 `loop.md`）。附加技能常有只有自己才需要的检查——
示意图要查「连线不穿节点」，信息图要查「条长与数值成比例」。**不要改 forgekit，写一个钩子文件。**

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
    真要判断线段穿没穿过，需要线段的端点——元素模型现在不带原始几何，得从生成器那边另存一份（见下文「已知缺口」）。"""
    x0, y0, x1, y1 = e["bbox"]
    return not (x1 < box[0] or x0 > box[2] or y1 < box[1] or y0 > box[3])

CHECKS = {"no_cross": no_cross}                        # 必需：{断言类型: 函数}
PARAMS = {"no_cross": ((), ("tol",))}                  # 可选：(必需参数, 可选参数)；写了才校验参数
METRICS = lambda issues, info: {"crossings": sum(i["code"] == "E_NO_CROSS" for i in issues)}   # 可选：给 forge log 加指标
```

挂上去有两种方式，可以同时用：

- **写在 spec 里（推荐，忘不掉）**：`"extra": "checks.py"`，路径相对 spec 所在的目录；也可以是数组。
- **命令行**：`forge check out/a.svg --spec spec.json --extra checks.py`，可重复。

之后 spec 的 `assert` 里就能写 `{"type": "no_cross", "a": ".edge", "b": ".node", "tol": 2}`。
报告格式、退出码、表头的「断言 N 条：查了 x，没查 y」全都和内置断言一样。`a` 和 `b` 对所有类型都可用，不用写进 `PARAMS`。

### 函数签名

`fn(A, bbox_b, a, ctx)`：没有返回值，问题通过 `ctx.add()` 报。

| 参数 | 是什么 |
|---|---|
| `A` | `a` 选择器选中的元素列表，可能为空。每个元素有 `key` `id` `tag` `bbox`[x0, y0, x1, y1] `fill` `stroke` `sw` `font` `text` `alpha` `hidden` |
| `bbox_b` | `b` 的包围盒：选择器选中元素的并集；`canvas` / `safe` 是特殊名。断言没写 `b`，或选不到东西时为 `None` |
| `a` | 这条断言本身（dict），参数都在里面 |
| `ctx` | 下表的帮手 |

### ctx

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

### 规则

- 钩子类型与内置类型**重名就拒绝加载**（`E_SPEC`），内置的照常工作。钩子只能加新类型，不能覆盖。
- 文件加载不了（路径错、语法错、没有 `CHECKS`）→ `E_SPEC`「钩子没有加载」，它的类型随之报「没识别的类型」。
  两处都拦，断言不会被悄悄放过。
- 函数抛异常 → `E_EXTRA`「钩子检查 X 运行出错」，这条算「没查」，`check` 不跟着崩。
- 包围盒会说谎的时候（稀疏的大 path、斜线、圆），以 `ctx.ink()` 的墨迹框为准。

### 已知缺口

元素现在只带包围盒和样式，**不带原始几何**（线段端点、圆心半径、路径数据）。要判断「线段穿没穿过节点」这类事，
包围盒不够用；眼下只能让生成器把自己的几何另存一份（例如 `out/a.geom.json`），钩子读它。
把原始几何加进 `measure` 的输出是以后的事，加之前这里的写法不变。

## 2. 轮次指标：`forge log` 量什么，`forge history` 怎么显示

数字由工具量，不由执行者报。

```bash
forge log --round N --action "只改了什么" --svg out/a.svg [--spec spec.json] [--verdict keep|rollback|stop] [--budget K]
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
| `type_ratio` | 最宽文字的字号是次级字号的几倍 |
| `shapes` `colors` `bytes` | 图元数、填充色数、SVG 文件的字节数 |
| 钩子给的 | 钩子里 `METRICS = lambda issues, info: {...}` 返回的键值，自动成为一列 |

约束：

- 没带 `--svg` 也没有 `--no-check` 时退出 2。`--no-check` 的那一轮 `metrics` 记 `null`，`status` 显示 `error —`，
  也不会说「硬错误已清零」。
- 没有 `--errors` 这类手填的数字。要记理由用 `--note`。
- 旧版状态文件（`errors` 直接放在轮次里）照样能读。
