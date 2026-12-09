#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
forgegen — 生成器库：会积累的那一部分。

模型只做「选哪个生成器、参数填多少」，图由这里的确定性程序算出来。
所以换工具、换模型不改变结果；库每多一个条目，就有一类图从「模型现写代码」变成「查索引加填参」。

    import forgegen as G
    G.index()                                        # 条目表：id、做什么、哪些参数
    G.svg("poster.vertical", seed=3)                 # → SVG 文本
    G.render("icon.line", "out/lock.svg", glyph="lock", png=4)
    body, w, h = G.fragment("media.ring", progress=68)  # 条目当零件：不包文档外壳的片段，放进更大的画布

条目写在 forgegen/library/*.py 里，用 @gen 登记；入库要过四关（装饰类条目另加表达范围一关），由工具检查：

    python <技能目录>/scripts/forge.py library list          # 读索引（先查这里，命中了就只填参数）
    python <技能目录>/scripts/forge.py library gate [id …]   # 确定性 / spec / 语义参数 / 扫参

包名不叫 forge：生成器都把 scripts/ 插在搜索路径最前面，import forge 会撞上 forge.py 这个脚本。
"""
import difflib
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, "scripts")
LIBRARY = os.path.join(HERE, "library")
INDEX = os.path.join(LIBRARY, "INDEX.md")

if os.path.isfile(os.path.join(SCRIPTS, "recipes.py")) and SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)                           # 没安装时直接用技能目录里的积木；安装了也是同一份文件
import recipes as R  # noqa: E402

MIN_VISIBLE = 0.001       # 「看得见的变化」：差异像素占画布的比例下限（描述文字变了字节就会变，所以按像素比）。
                          # 死参数是 0；16:9 画布上一行小字换了内容约 0.15%，所以不能定在 0.2%。仍是先验，没有校准样本
MIN_VALID = 0.9           # 扫参合法率的下限。启动先验，没有校准样本
MIN_VARIETY = 8           # 表达范围：装饰类条目随机出 24 张，版面上至少分得出这么多类。
                          # 来由：写死四种版式的海报量出来是 5 类；规则化之后 12 类以上。8 在两者之间


class Param:
    """一个参数：desc 给模型看（说清改它会怎样），default 是默认值。
    choices / lo–hi 在调用时校验；alts 是扫参用的备选值——文字、数据这类没法随机生成的参数靠它。
    content=True 的是内容参数（标题、数据），其余是风格与结构。"""
    __slots__ = ("name", "desc", "default", "choices", "lo", "hi", "step", "alts", "content")

    def __init__(self, desc, default=None, choices=None, lo=None, hi=None, step=None, alts=None, content=False):
        self.desc, self.default, self.content = desc, default, bool(content)
        self.choices = list(choices) if choices is not None else None
        self.lo, self.hi, self.step = lo, hi, step
        self.alts = list(alts) if alts is not None else None
        if (lo is None) != (hi is None):
            raise ValueError("参数范围要同时给 lo 与 hi")

    @property
    def sweepable(self):
        """扫参能不能动它：有取值范围、候选值或备选值。"""
        return bool(self.choices or self.alts or self.lo is not None)

    def check(self, v):
        """调用时校验。不合法就抛 ValueError，说明可取什么值。"""
        if self.choices is not None and v not in self.choices:
            raise ValueError("只能是 %s，现在是 %r" % (" / ".join(repr(c) for c in self.choices), v))
        if self.lo is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or not self.lo <= v <= self.hi):
            raise ValueError("取值范围 %s–%s，现在是 %r" % (self.lo, self.hi, v))

    def _values(self):
        """它能取的全部值（范围类按 step 铺成格点）。"""
        if self.choices is not None:
            return list(self.choices)
        if self.alts is not None:
            return list(self.alts)
        step = self.step or 1
        n = int(round((self.hi - self.lo) / float(step))) + 1
        return [round(self.lo + i * step, 6) for i in range(n)]

    def probe(self):
        """单独改动它时用哪个值：列出来的取第一个不等于默认值的，范围类的取离默认值最远的。
        改动太小时图上看不出区别——色相差 2 度不能当成「这个参数没用」。"""
        if self.lo is None:
            return next(v for v in self._values() if v != self.default)
        return max((v for v in self._values() if v != self.default), key=lambda v: abs(v - self.default))

    def draw(self, r):
        """扫参时随机取一个不等于默认值的值。"""
        vals = [v for v in self._values() if v != self.default]
        return vals[r.randrange(len(vals))]


class Entry:
    """一个登记过的生成器。fn(c) 的 c 是全部参数的取值（dict），返回完整 SVG 文本。"""

    def __init__(self, id, makes, medium, spec, params, notes, fn, varied=False):
        self.id, self.makes, self.medium, self.notes, self.fn = id, makes, medium, notes, fn
        self.varied = varied
        self.params = dict(params or {})
        for n, p in self.params.items():
            p.name = n
        self.dir = os.path.dirname(os.path.abspath(fn.__code__.co_filename))
        self.spec = os.path.join(self.dir, spec) if spec else None

    @property
    def sweepable(self):
        return [p for p in self.params.values() if p.sweepable]

    def defaults(self):
        return dict((n, p.default) for n, p in self.params.items())

    def resolve(self, kw):
        """调用参数 → 全部取值。写错参数名、取值越界都在这里报，不悄悄放过。"""
        out, bad = self.defaults(), []
        for k, v in kw.items():
            p = self.params.get(k)
            if p is None:
                close = difflib.get_close_matches(k, self.params, 2, 0.5)
                bad.append("没有参数「%s」%s" % (k, "（相近的：%s）" % " / ".join(close) if close else ""))
            else:
                try:
                    p.check(v)
                except ValueError as e:
                    bad.append("参数「%s」%s" % (k, e))
                out[k] = v
        if bad:
            raise ValueError("生成器 %s：%s。可用的参数：%s" % (self.id, "；".join(bad), "、".join(self.params)))
        return out

    def sha(self):
        """生成器源文件的指纹。扫参结果记下它：生成器改了，旧的参数空间地图就作废。"""
        with open(self.fn.__code__.co_filename, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:12]

    def sweep(self):
        """上一次扫参的结果；没有、或对应的是旧版生成器时返回 None。"""
        p = os.path.join(self.dir, "%s.sweep.json" % self.id)
        if not os.path.isfile(p):
            return None
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            return None
        return d if d.get("generator_sha") == self.sha() else None


_ENTRIES = {}


def gen(id, makes, medium="svg", spec=None, params=None, notes="", varied=False):
    """登记一个生成器。

    id        点号分层：类别.变体（poster.vertical）
    makes     一句话：做什么用的图
    spec      配套 spec 的文件名（与本文件同目录）；没有 spec 的条目进不了索引
    params    dict(名=Param(…))，顺序就是索引里给模型看的顺序
    notes     给模型的提醒：这个生成器擅长什么、什么时候不该用
    varied    True 表示这是装饰类条目，表达范围要宽：入库门按「版面上分得出几类」判（图表、图标靠数据与内容，不判）
    被装饰的函数 fn(c) 返回完整 SVG 文本；一切随机来自 c["seed"]，不读全局状态。"""
    if "png" in (params or {}):
        raise ValueError("参数名 png 留给 render()（PNG 倍数），生成器 %s 换个名字" % id)

    def deco(fn):
        if id in _ENTRIES:
            raise ValueError("生成器 %s 登记了两次" % id)
        _ENTRIES[id] = Entry(id, makes, medium, spec, params, notes, fn, varied)
        return fn
    return deco


def entries():
    """全部条目，按 id 排序。"""
    return [_ENTRIES[k] for k in sorted(_ENTRIES)]


def get(id):
    if id not in _ENTRIES:
        close = difflib.get_close_matches(id, _ENTRIES, 2, 0.4)
        raise ValueError("库里没有生成器「%s」%s。可用：%s" % (
            id, "（相近的：%s）" % " / ".join(close) if close else "", "、".join(sorted(_ENTRIES))))
    return _ENTRIES[id]


def svg(id, **kw):
    """出一张图的 SVG 文本。参数名或取值写错会抛 ValueError。"""
    e = get(id)
    out = e.fn(e.resolve(kw))
    if not isinstance(out, str) or "<svg" not in out:
        raise ValueError("生成器 %s 没有返回 SVG 文本" % id)
    return out


def fragment(id, **kw):
    """条目当零件用：返回 (片段, 宽, 高)。片段是 <svg> 里除 <title>/<desc> 和底色矩形之外的全部内容（含 <defs>、<style>）。
    坐标是条目自己画幅里的绝对坐标：放进更大的画布时用 <g transform="translate(x,y)"> 平移，不要缩放
    （缩放会把描边一起放大）。条目内部的 id 原样保留，同一张图里放两个片段前先确认 id 不撞。"""
    s = svg(id, **kw)
    m = re.search(r'<svg[^>]*viewBox="0 0 (\S+) (\S+)"[^>]*>(.*)</svg>', s, re.S)
    body = re.sub(r"<title>.*?</title>", "", m.group(3), flags=re.S)
    body = re.sub(r"<desc>.*?</desc>", "", body, flags=re.S)
    body = re.sub(r'<rect[^>]*\bid="bg"[^>]*/>', "", body)
    return body.strip(), int(float(m.group(1))), int(float(m.group(2)))


def render(id, out, png=None, **kw):
    """出图并写到文件。png 给了就渲染 PNG（倍数；2 出 @2x）。返回 (SVG 路径, PNG 路径或 None)。
    行尾固定为 LF：换操作系统不改变字节。png 这个名字留给它，条目的参数不能叫 png。"""
    s = svg(id, **kw)
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)
    png_path = None
    if png:
        import forgekit as K
        tag = "" if png == 1 else "@%gx" % png
        png_path = os.path.splitext(out)[0] + tag + ".png"
        K.render(out, png_path, float(png))
    return out, png_path


def index_rows():
    """索引的一行：一个条目。"""
    rows = []
    for e in entries():
        sw = e.sweep()
        p = e.params
        rows.append(dict(id=e.id, makes=e.makes, medium=e.medium, spec=os.path.basename(e.spec) if e.spec else None,
                         sweep=("%.0f%%" % round(100 * sw["valid_rate"]) if sw else None),
                         sweepable=[n for n in p if p[n].sweepable and not p[n].content],
                         sweepable_content=[n for n in p if p[n].sweepable and p[n].content],
                         fixed=[n for n in p if not p[n].sweepable], notes=e.notes))
    return rows


def _span(v):
    """候选值怎么写：布尔写开 / 关，数字多于 6 个写首尾（那其实是范围），其余逐个列出。"""
    if v and all(isinstance(x, bool) for x in v):
        return "开 / 关"
    if len(v) > 6 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        return "%s–%s" % (v[0], v[-1])
    return " / ".join(json.dumps(x, ensure_ascii=False).strip('"') if not isinstance(x, list) else "×".join(str(i) for i in x) for x in v)


def index_markdown():
    """索引正文：先是给模型挑用的总表，再是每个条目的参数表。由 forge library index --write 写进 INDEX.md。"""
    L = ["# 生成器库索引", "",
         "由 `forge library index --write` 生成，不要手改。先在总表里找「要做的是不是这一类」，命中了只读那一个条目的参数表；",
         "都没有命中才自己写生成器（写法照 `forgegen/library/*.py`），写完过 `forge library gate` 再进这里。", "",
         "参数分两种：**可扫**的能随机取值，扫参时逐个验证过；**内容**是文字、数据，只能照给。画缩略图在 `thumbs/`。", "",
         "| id | 做什么 | 可扫：风格与结构 | 可扫：内容 | 只能照给 | 扫参合法率 | 缩略图 |",
         "|---|---|---|---|---|---|---|"]
    for r in index_rows():
        L.append("| `%s` | %s | %s | %s | %s | %s | %s |" % (
            r["id"], r["makes"], "、".join(r["sweepable"]) or "—", "、".join(r["sweepable_content"]) or "—",
            "、".join(r["fixed"]) or "—", r["sweep"] or "没扫", "[看](thumbs/%s.png)" % r["id"]))
    for e in entries():
        sw = e.sweep()
        L += ["", "## `%s`" % e.id, "", e.makes + "。介质 `%s`，配套 spec `%s`。" % (e.medium, os.path.basename(e.spec or ""))]
        if e.notes:
            L += ["", e.notes]
        if sw:
            L += ["", "扫参：%d 个样本，合法率 %.0f%%（不合法的样本与原因见 `%s.sweep.json`）。" % (
                sw["n"], 100 * sw["valid_rate"], e.id)]
        L += ["", "| 参数 | 改它会怎样 | 默认 | 取值 |", "|---|---|---|---|"]
        for n, p in e.params.items():
            if p.choices is not None:
                vals = _span(p.choices)
            elif p.lo is not None:
                vals = "%s–%s" % (p.lo, p.hi)
            elif p.alts is not None:
                vals = "扫参备选 %d 组" % len(p.alts)
            else:
                vals = "—"
            L.append("| `%s` | %s%s | `%s` | %s |" % (n, p.desc, "（内容）" if p.content else "", json.dumps(p.default, ensure_ascii=False), vals))
        L += ["", "```", "import forgegen as G", 'G.svg("%s")' % e.id, "```"]
    return "\n".join(L) + "\n"


def index_stale():
    """索引文件与现在的条目对不上：有条目改了却没重写索引。"""
    cur = open(INDEX, encoding="utf-8").read() if os.path.isfile(INDEX) else None
    return cur != index_markdown()


# 条目与登记机制分开放：条目模块要 from forgegen import gen, Param，所以最后才加载它们
import importlib as _il  # noqa: E402
import pkgutil as _pu  # noqa: E402

for _m in _pu.iter_modules([LIBRARY]):
    _il.import_module("forgegen.library." + _m.name)
del _il, _pu, _m
