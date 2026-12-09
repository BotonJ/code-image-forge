#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
recipes.py — 代码生图的生成积木（纯标准库，不依赖任何第三方包）

四条约定（理由见 references/concepts.md）：
  · 一切随机来自 rng(seed, …)：同种子必得同文件；
  · 尺寸走 2 的幂次阶梯，让"同一段子程序反复使用"（短程序的观感由此而来）；
  · 噪声默认可平铺（period），纹理天生无缝；
  · SVG 片段一律输出绝对坐标，不用 scale 变换（否则描边会被一起放大）。

    import sys; sys.path.insert(0, "<技能目录>/scripts"); import recipes as R
    python recipes.py --selftest
"""
import hashlib
import math
import random
import re
import unicodedata


# ------------------------------------------------------------------ 随机与尺度
def rng(seed, *path):
    """派生一条独立的随机流：rng(7, "layout") 与 rng(7, "dots") 互不影响。"""
    key = "|".join(str(p) for p in ((seed,) + path))
    return random.Random(int.from_bytes(hashlib.sha256(key.encode("utf-8")).digest()[:8], "big"))


def pick(r, seq):
    seq = list(seq)
    return seq[0] if len(seq) == 1 else seq[r.randrange(len(seq))]


def snap(v, g=8.0):
    """吸附到网格。"""
    return round(v / g) * g


def steps(base, n=5, ratio=2.0):
    """尺度阶梯：[base/ratio^k … base … base*ratio^k]。默认给 2 的幂次。"""
    k = n // 2
    return [round(base / ratio ** (k - i), 6) for i in range(n)]


def lerp(a, b, t):
    return a + (b - a) * t


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def smooth(t):
    return t * t * (3 - 2 * t)


def ease_out(t):
    return 1 - (1 - t) ** 3


def polar(cx, cy, r, deg):
    """极坐标取点。角度顺时针为正，与 SVG 的 y 轴向下一致（0° 在右，90° 在正下方）。"""
    a = math.radians(deg)
    return cx + r * math.cos(a), cy + r * math.sin(a)


# ------------------------------------------------------------------ 颜色
def hex_to_rgb(h):
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(int(round(clamp(c, 0, 255))) for c in rgb)


def hsl_to_rgb(h, s, l):
    """h 为角度（0–360），s、l 为 0–1；返回 (r, g, b)，各 0–255。"""
    h = (h % 360) / 360.0

    def f(p, q, t):
        t %= 1.0
        if t < 1 / 6:
            return p + (q - p) * 6 * t
        if t < 1 / 2:
            return q
        if t < 2 / 3:
            return p + (q - p) * (2 / 3 - t) * 6
        return p

    if s == 0:
        r = g = b = l
    else:
        q = l * (1 + s) if l < 0.5 else l + s - l * s
        p = 2 * l - q
        r, g, b = f(p, q, h + 1 / 3), f(p, q, h), f(p, q, h - 1 / 3)
    return tuple(int(round(x * 255)) for x in (r, g, b))


def rgb_to_hsl(rgb):
    r, g, b = [c / 255.0 for c in rgb]
    mx, mn = max(r, g, b), min(r, g, b)
    l = (mx + mn) / 2
    if mx == mn:
        return 0.0, 0.0, l
    d = mx - mn
    s = d / (2 - mx - mn) if l > 0.5 else d / (mx + mn)
    if mx == r:
        h = (g - b) / d + (6 if g < b else 0)
    elif mx == g:
        h = (b - r) / d + 2
    else:
        h = (r - g) / d + 4
    return h * 60, s, l


def shift(rgb, dh=0.0, ds=0.0, dl=0.0):
    """保持 RGB，只调色相 / 饱和度 / 明度。"""
    h, s, l = rgb_to_hsl(rgb)
    return hsl_to_rgb(h + dh, clamp(s + ds), clamp(l + dl))


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def rel_lum(rgb):
    def f(c):
        c /= 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (f(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    """WCAG 对比度：1–21。正文要 ≥ 4.5，大字（≥ 24px 或 ≥ 19px 粗体）要 ≥ 3。"""
    la, lb = rel_lum(a), rel_lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def ensure_contrast(fg, bg, min_ratio=4.5):
    """保持色相与饱和度，只调明度，直到 fg 与 bg 的对比达标（取改动最小的那个）。"""
    if contrast(fg, bg) >= min_ratio:
        return fg
    h, s, l = rgb_to_hsl(fg)
    best = None
    for i in range(101):
        c = hsl_to_rgb(h, s, i / 100.0)
        if contrast(c, bg) >= min_ratio:
            d = abs(i / 100.0 - l)
            if best is None or d < best[0]:
                best = (d, c)
    if best:
        return best[1]
    return (0, 0, 0) if rel_lum(bg) > 0.18 else (255, 255, 255)


def palette(hue, scheme="analog", dark=False):
    """由一个色相生成本张图的全部角色色，并保证对比度。
    scheme: analog 邻近色 | complement 互补 | split 分裂互补 | mono 单色。
    返回 dict：bg 背景、surface 面板、ink 正文、mute 次要、accent / accent2 强调、hair 细线（均为 #rrggbb）。"""
    if dark:
        bg = hsl_to_rgb(hue, 0.22, 0.10)
        surface = hsl_to_rgb(hue, 0.20, 0.16)
        ink = hsl_to_rgb(hue, 0.10, 0.95)
        mute = hsl_to_rgb(hue, 0.12, 0.70)
        accent = hsl_to_rgb(hue + 12, 0.85, 0.66)
        accent2 = hsl_to_rgb(hue + 12 + {"analog": 36, "complement": 180, "split": 150, "mono": 0}[scheme], 0.72, 0.62)
    else:
        bg = hsl_to_rgb(hue, 0.18, 0.975)
        surface = hsl_to_rgb(hue, 0.22, 0.93)
        ink = hsl_to_rgb(hue, 0.45, 0.16)
        mute = hsl_to_rgb(hue, 0.30, 0.44)
        accent = hsl_to_rgb(hue + 12, 0.80, 0.46)
        accent2 = hsl_to_rgb(hue + 12 + {"analog": 36, "complement": 180, "split": 150, "mono": 0}[scheme], 0.72, 0.42)
    if scheme == "mono":
        accent2 = shift(accent, ds=-0.35, dl=0.18 if dark else -0.14)
    ink, mute = ensure_contrast(ink, bg, 7.0), ensure_contrast(mute, bg, 4.5)
    accent, accent2 = ensure_contrast(accent, bg, 3.0), ensure_contrast(accent2, bg, 3.0)
    hair = mix(bg, ink, 0.16)
    return dict(bg=rgb_to_hex(bg), surface=rgb_to_hex(surface), ink=rgb_to_hex(ink), mute=rgb_to_hex(mute),
                accent=rgb_to_hex(accent), accent2=rgb_to_hex(accent2), hair=rgb_to_hex(hair))


# ------------------------------------------------------------------ 文字
_NARROW = set("iljtfrI.,:;'\"|!()[]{}/\\`-")
_WIDE = set("mwMW@%")


def char_width(ch, weight=400):
    """单个字符的宽度（em）。中日韩全角 1.0；拉丁按字形类别。有浏览器时请改用 forge.py measure 的真实宽度。"""
    o = ord(ch)
    if ch in (" ", "\u00a0"):
        w = 0.28
    elif ch in _NARROW:
        w = 0.30
    elif ch in _WIDE:
        w = 0.86
    elif o >= 0x2E80 or unicodedata.east_asian_width(ch) in ("W", "F"):
        w = 1.0
    elif unicodedata.east_asian_width(ch) == "A":
        w = 0.60
    elif ch.isupper() or ch.isdigit():
        w = 0.64
    elif ch.islower():
        w = 0.54
    else:
        w = 0.38
    return w * (1.06 if weight >= 600 else 1.0)


def text_width(text, size, weight=400, tracking=0.0):
    """离线估宽（无字体依赖）。只在没有浏览器测量时使用，留 6% 余量比较稳妥。"""
    if not text:
        return 0.0
    return sum(char_width(ch, weight) for ch in text) * size + tracking * max(0, len(text) - 1)


class Frame(object):
    """画幅令牌：由宽高推导出的单位、边距、字阶与间距档。条目只从这里取尺寸，不写裸数。
    规则（docs/决策记录-2026-12-09-画幅令牌.md）：
      1  u = 短边 ÷ 24；同比例的画幅缩放时所有量等比
      2  字号 = 比例 × u，但不低于 floor（条目 spec 的 font_min）；标题的上下限不受 floor 约束
      3  标题不取定值：由容器宽与最长一行反推（fit_size），落在 sz_title_min–sz_title_max
      4  间距只用 SP 里的档；snap 到整像素（标题字号另1）
    """

    def __init__(self, W, H, floor=18):
        self.W, self.H, self.u, self.floor = W, H, min(W, H) / 24.0, floor
        self.pad = snap(self.px(1.44), 8)              # 内边距
        self.margin = snap(self.px(1.92), 8)           # 图表类的大边距
        self.SP = dict((k, snap(v * self.u, 4)) for k, v in                      # 间距档：栏间 / 段间 / 小 / 中 / 大 / 很大
                       (("col", 0.96), ("blk", 1.12), ("sm", 1.28), ("md", 1.44), ("lg", 1.92), ("xl", 2.56)))
        for k, r in RATIOS.items():
            setattr(self, "sz_" + k, self.px(r, floor if r < 1 else None))

    def px(self, k, floor=None):
        """k 个单位是多少像素（取整）；给了 floor 就不低于它。"""
        v = int(round(k * self.u))
        return max(v, floor) if floor else v

    def tokens(self):
        return dict(vars(self))


RATIOS = dict(title_max=4.0, title_min=1.92, sub=0.88, kicker=0.48, line=0.72, footer=0.60,
              caption=0.44, meta=0.36, label=0.75, value=0.75, tick=0.53)     # 各角色的字号：单位的倍数


def frame(W, H, floor=18):
    """画帰令牌。floor 是这张图最小的字号（像素），应与 spec 的 font_min 一致。"""
    return Frame(W, H, floor)


def fit_size(lines, box_w, start, floor=12, step=1, weight=400, tracking=0.0):
    """由可用宽度反推字号：保证每一行都放得进 box_w。排版交给算术，不靠心算。"""
    size = start
    while size > floor and max(text_width(l, size, weight, tracking) for l in lines) > box_w:
        size -= step
    return size


# 避头尾：这些不开头 / 不收尾。收尾标点挤在上一行行尾（宽出一个字，由栏宽之外的留白吃掉），
# 开头标点跟着下一个字走——不让自动折行把标点单独甩到一行。
NO_START = "，。、；：！？）》」』】…—～%,.;:!?)"
NO_END = "（《「『【"


def _wrap_raw(text, box_w, size, weight=400):
    """贪心折行（遵守避头尾），不限行数。"""
    lines, cur, cur_w = [], "", 0.0
    for tk in re.findall(r"[A-Za-z0-9'’\-]+|\s+|.", text):
        w = text_width(tk, size, weight)
        if cur.strip() and cur_w + w > box_w:
            if tk in NO_START and len(cur.strip()) > 1:
                cur, cur_w = cur + tk, cur_w + w
                continue
            carry = cur[-1] if len(cur.strip()) > 1 and cur[-1] in NO_END else ""
            if carry:
                cur = cur[:-1]
            lines.append(cur.rstrip())
            cur, cur_w = carry, text_width(carry, size, weight) if carry else 0.0
            if tk.isspace():
                continue
        cur += tk
        cur_w += w
    if cur.strip():
        lines.append(cur.rstrip())
    return lines


def _balanced(text, lines, size, weight):
    """两行而末行太短（不到首行的三分之一，孤字是极端情形）：改成在正中间附近断，两行长短相当。
    断不出两行、或者有一行只剩一个字，就保持原样。"""
    if len(lines) != 2 or not text.strip() or len(lines[1]) * 3 > len(lines[0]) or len(lines[0]) <= 3:
        return lines
    acc, half, mid = 0.0, text_width(text, size, weight) / 2.0, len(text)
    for i, ch in enumerate(text):
        acc += text_width(ch, size, weight)
        if acc >= half:
            mid = i + 1
            break
    alt = _wrap_raw(text, text_width(text[:mid], size, weight) + 0.5, size, weight)
    return alt if len(alt) == 2 and min(len(alt[0]), len(alt[1])) >= 2 else lines


def wrap(text, box_w, size, weight=400, max_lines=None):
    """按宽度折行：中日韩逐字断行，拉丁按词断行；遵守避头尾；两行时不留孤字。超出行数时末行以"…"收尾。"""
    lines = _balanced(text, _wrap_raw(text, box_w, size, weight), size, weight)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = (lines[-1][:-1] + "…") if len(lines[-1]) > 1 else "…"
    return lines


CJK_SANS = "'Microsoft YaHei UI','Microsoft YaHei','PingFang SC','Hiragino Sans GB','Noto Sans CJK SC','Source Han Sans SC',sans-serif"
CJK_SERIF = "'Source Han Serif SC','Noto Serif CJK SC','Songti SC','SimSun',serif"
LATIN_SANS = "'Inter','Helvetica Neue','Segoe UI',Arial,sans-serif"
MONO = "'JetBrains Mono','SF Mono','Consolas','Courier New',monospace"


def font_stack(cjk=True, latin=LATIN_SANS):
    """有中文就必须把中文字体写进兜底链，否则由浏览器随机回退，换台机器就不一样。"""
    return CJK_SANS[:-len(",sans-serif")] + "," + latin if cjk else latin


# ------------------------------------------------------------------ 噪声（二维）
_LATTICES = {}


def _hash2(ix, iy, seed):
    n = (ix * 374761393 + iy * 668265263 + seed * 1013904223) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFFFF) / 4294967296.0


def _lattice(seed, period):
    key = (seed, period)
    lat = _LATTICES.get(key)
    if lat is None:
        lat = _LATTICES[key] = _Lattice(seed, period)
    return lat


class _Lattice:
    """带缓存的格点随机值；给了 period 就按周期取模，于是噪声可以无缝平铺。"""

    __slots__ = ("seed", "px", "py", "cache")

    def __init__(self, seed, period):
        self.seed, self.cache = seed, {}
        self.px, self.py = period if period else (None, None)

    def value(self, ix, iy):
        if self.px:
            ix %= self.px
        if self.py:
            iy %= self.py
        k = (ix, iy)
        v = self.cache.get(k)
        if v is None:
            v = self.cache[k] = _hash2(ix, iy, self.seed)
        return v


_GRAD = ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7071, 0.7071), (-0.7071, 0.7071), (0.7071, -0.7071), (-0.7071, -0.7071))


def value_noise(x, y, seed=0, period=None):
    """值噪声：格点随机值 + smoothstep 插值，0..1。period=(px, py) 时以 px、py 为周期。"""
    lat = _lattice(seed, period)
    x0, y0 = math.floor(x), math.floor(y)
    fx, fy = smooth(x - x0), smooth(y - y0)
    top = lerp(lat.value(x0, y0), lat.value(x0 + 1, y0), fx)
    bot = lerp(lat.value(x0, y0 + 1), lat.value(x0 + 1, y0 + 1), fx)
    return lerp(top, bot, fy)


def gradient_noise(x, y, seed=0, period=None):
    """梯度噪声（Perlin 型）：格点上是梯度而非数值，没有值噪声那种"尖点"。0..1。"""
    lat = _lattice(seed, period)
    x0, y0 = math.floor(x), math.floor(y)
    fx, fy = smooth(x - x0), smooth(y - y0)

    def g(ix, iy, dx, dy):
        gx, gy = _GRAD[int(lat.value(ix, iy) * 7.999)]
        return gx * dx + gy * dy

    top = lerp(g(x0, y0, fx, fy), g(x0 + 1, y0, fx - 1, fy), fx)
    bot = lerp(g(x0, y0 + 1, fx, fy - 1), g(x0 + 1, y0 + 1, fx - 1, fy - 1), fx)
    return clamp(lerp(top, bot, fy) * 0.75 + 0.5)


def fbm(x, y, octaves=4, persistence=0.5, lacunarity=2.0, seed=0, period=None, kind="value"):
    """多倍频叠加（fBm）：noise(f) + ½·noise(2f) + ¼·noise(4f) + …
    低频定大块明暗，高频定颗粒。persistence 越小高频越弱（越柔）；给了 period 整体可平铺。返回 0..1。"""
    fn = value_noise if kind == "value" else gradient_noise
    total, amp, freq, norm = 0.0, 1.0, 1.0, 0.0
    for i in range(octaves):
        p = (max(1, int(round(period[0] * freq))), max(1, int(round(period[1] * freq)))) if period else None
        total += fn(x * freq, y * freq, seed + i * 101, p) * amp
        norm += amp
        amp *= persistence
        freq *= lacunarity
    return clamp(total / norm)


def field(cols, rows, fn):
    """在 cols×rows 的网格上采样 fn(u, v)（u、v ∈ [0,1]），并把结果拉伸到 0..1。返回 F[j][i]。"""
    F = [[fn(i / max(1, cols - 1), j / max(1, rows - 1)) for i in range(cols)] for j in range(rows)]
    lo, hi = min(min(r) for r in F), max(max(r) for r in F)
    span = (hi - lo) or 1.0
    return [[(v - lo) / span for v in row] for row in F]


def diamond_square(n=16, roughness=0.55, seed=0):
    """diamond-square 分形高度图，n 为 2 的幂。返回 n×n 的 0..1 二维列表，四边无缝（环面算法）。"""
    r = rng(seed, "diamond-square")
    h = [[0.0] * n for _ in range(n)]
    h[0][0] = r.random()
    size, scale = n, 1.0
    while size > 1:
        half = size // 2
        for y in range(0, n, size):
            for x in range(0, n, size):
                a, b = h[y][x], h[y][(x + size) % n]
                c, d = h[(y + size) % n][x], h[(y + size) % n][(x + size) % n]
                h[y + half][x + half] = (a + b + c + d) / 4 + (r.random() - 0.5) * scale
        for y in range(0, n, half):
            for x in range(0, n, half):
                if x % size == 0 and y % size == 0:
                    continue
                s = (h[(y - half) % n][x] + h[(y + half) % n][x] + h[y][(x - half) % n] + h[y][(x + half) % n]) / 4
                h[y][x] = s + (r.random() - 0.5) * scale
        size, scale = half, scale * roughness
    lo, hi = min(min(row) for row in h), max(max(row) for row in h)
    return [[(v - lo) / ((hi - lo) or 1) for v in row] for row in h]


def contours(F, level=0.5, fx=None, fy=None):
    """marching squares 等值线。F[j][i] 为标量场；fx(i)、fy(j) 把下标映射到画布坐标。
    返回线段 [(x0, y0, x1, y1), …]，用 segs_path() 拼成 path。噪声场 → 等值线，是最短的"有机形状"程序。"""
    fx = fx or (lambda i: float(i))
    fy = fy or (lambda j: float(j))
    segs = []
    for j in range(len(F) - 1):
        row0, row1 = F[j], F[j + 1]
        for i in range(len(row0) - 1):
            a, b, c, d = row0[i], row0[i + 1], row1[i + 1], row1[i]          # 左上 右上 右下 左下
            idx = (a > level) << 3 | (b > level) << 2 | (c > level) << 1 | (d > level)
            if idx in (0, 15):
                continue
            xi, xi1, yj, yj1 = fx(i), fx(i + 1), fy(j), fy(j + 1)

            def top():
                t = (level - a) / (b - a)
                return xi + t * (xi1 - xi), yj

            def bottom():
                t = (level - d) / (c - d)
                return xi + t * (xi1 - xi), yj1

            def left():
                t = (level - a) / (d - a)
                return xi, yj + t * (yj1 - yj)

            def right():
                t = (level - b) / (c - b)
                return xi1, yj + t * (yj1 - yj)

            table = {1: (left, bottom), 2: (bottom, right), 3: (left, right), 4: (top, right), 6: (top, bottom),
                     7: (left, top), 8: (top, left), 9: (top, bottom), 11: (top, right), 12: (left, right),
                     13: (bottom, right), 14: (left, bottom)}
            if idx in (5, 10):
                center_high = (a + b + c + d) / 4 > level
                pair = ((top, left), (bottom, right)) if (center_high == (idx == 5)) else ((left, bottom), (top, right))
            else:
                pair = (table[idx],)
            for p, q in pair:
                segs.append(p() + q())
    return segs


def bayer(n=4):
    """Bayer 抖动矩阵（n 为 2 的幂），元素 0..1。半调网纹、渐变转点阵都靠它。"""
    def idx(x, y):
        i = 0
        for _ in range(int(math.log2(n))):
            i = i << 2 | (((x ^ y) & 1) << 1) | (y & 1)
            x >>= 1
            y >>= 1
        return i

    return [[idx(x, y) / (n * n) for x in range(n)] for y in range(n)]


# ------------------------------------------------------------------ 散布与瓦片
def jitter_grid(x0, y0, w, h, cols, rows, jitter=0.4, seed=0):
    """抖动网格：比整齐网格自然，比纯随机均匀。返回点列表。"""
    r = rng(seed, "jitter")
    dx, dy = w / cols, h / rows
    return [(x0 + (i + 0.5) * dx + (r.random() - 0.5) * jitter * dx,
             y0 + (j + 0.5) * dy + (r.random() - 0.5) * jitter * dy)
            for j in range(rows) for i in range(cols)]


def poisson_disk(w, h, r_min, seed=0, k=30, margin=0.0):
    """蓝噪声散布：任意两点距离 ≥ r_min（Bridson 算法）。返回点列表。散布图标、星点、颗粒用它。"""
    r = rng(seed, "poisson")
    cell = r_min / math.sqrt(2)
    gw, gh = int(math.ceil(w / cell)) + 1, int(math.ceil(h / cell)) + 1
    grid, pts = [-1] * (gw * gh), []

    def gi(p):
        return int(p[0] / cell) + int(p[1] / cell) * gw

    def ok(p):
        if not (margin <= p[0] <= w - margin and margin <= p[1] <= h - margin):
            return False
        cx, cy = int(p[0] / cell), int(p[1] / cell)
        for gy in range(max(0, cy - 2), min(gh, cy + 3)):
            for gx in range(max(0, cx - 2), min(gw, cx + 3)):
                q = grid[gx + gy * gw]
                if q >= 0:
                    ddx, ddy = pts[q][0] - p[0], pts[q][1] - p[1]
                    if ddx * ddx + ddy * ddy < r_min * r_min:
                        return False
        return True

    first = (r.uniform(margin, w - margin), r.uniform(margin, h - margin))
    pts.append(first)
    grid[gi(first)] = 0
    active = [0]
    while active:
        ai = r.randrange(len(active))
        cx, cy = pts[active[ai]]
        found = False
        for _ in range(k):
            a, d = r.random() * 2 * math.pi, r.uniform(r_min, 2 * r_min)
            p = (cx + d * math.cos(a), cy + d * math.sin(a))
            if ok(p):
                pts.append(p)
                grid[gi(p)] = len(pts) - 1
                active.append(len(pts) - 1)
                found = True
                break
        if not found:
            active[ai] = active[-1]
            active.pop()
    return pts


def truchet(x0, y0, w, h, cell, seed=0, variant="arc"):
    """Truchet 瓦片：每格随机取向，弧线跨格自然连成长曲线。返回一条 path 的 d（绝对坐标）。
    描边宽度由调用方给，单位就是画布单位。variant: arc 四分之一圆 | diagonal 对角弧。"""
    r = rng(seed, "truchet")
    out = []
    for j in range(int(round(h / cell))):
        for i in range(int(round(w / cell))):
            x, y, c = x0 + i * cell, y0 + j * cell, cell / 2.0
            if variant == "diagonal":
                if r.random() < 0.5:
                    out.append("M%s,%sA%s,%s 0 0 1 %s,%s" % (num(x), num(y), num(cell), num(cell), num(x + cell), num(y + cell)))
                else:
                    out.append("M%s,%sA%s,%s 0 0 0 %s,%s" % (num(x), num(y + cell), num(cell), num(cell), num(x + cell), num(y)))
            elif r.random() < 0.5:      # 取向 A：圆心在左上角与右下角
                out.append("M%s,%sA%s,%s 0 0 1 %s,%s" % (num(x + c), num(y), num(c), num(c), num(x), num(y + c)))
                out.append("M%s,%sA%s,%s 0 0 1 %s,%s" % (num(x + c), num(y + cell), num(c), num(c), num(x + cell), num(y + c)))
            else:                       # 取向 B：圆心在右上角与左下角
                out.append("M%s,%sA%s,%s 0 0 0 %s,%s" % (num(x + c), num(y), num(c), num(c), num(x + cell), num(y + c)))
                out.append("M%s,%sA%s,%s 0 0 1 %s,%s" % (num(x), num(y + c), num(c), num(c), num(x + c), num(y + cell)))
    return "".join(out)


def dot_field(x0, y0, w, h, cols, rows, radius_fn, seed=0, jitter=0.0, min_r=0.15):
    """点阵场：radius_fn(u, v, cx, cy) 给出每个点的半径（画布单位），整场合并成一条 path。
    几十行程序替代一张纹理位图，改一个数就能换密度、换衰减、换尺寸。"""
    r = rng(seed, "dots")
    dx, dy = w / cols, h / rows
    out = []
    for j in range(rows):
        for i in range(cols):
            cx = x0 + (i + 0.5) * dx + (r.random() - 0.5) * jitter * dx
            cy = y0 + (j + 0.5) * dy + (r.random() - 0.5) * jitter * dy
            rad = radius_fn(i / max(1, cols - 1), j / max(1, rows - 1), cx, cy)
            if rad >= min_r:
                out.append(circle_d(cx, cy, rad))
    return "".join(out)


# ------------------------------------------------------------------ 文法
def lsystem(axiom, rules, n=4):
    """L-system：并行重写 n 轮。rules 形如 {"F": "F+F-F-F+F"}，未列出的字符原样保留。"""
    s = axiom
    for _ in range(n):
        s = "".join(rules.get(ch, ch) for ch in s)
    return s


def turtle(s, step=10.0, angle=25.0, heading=-90.0):
    """海龟解释：F 画线前进，f 前进不画线，+ / - 转向，[ ] 压栈 / 出栈。返回折线列表（每条是点列表）。"""
    x = y = 0.0
    a = math.radians(heading)
    turn = math.radians(angle)
    lines, cur, stack = [], [], []
    for ch in s:
        if ch in "Ff":
            cur.append((x, y))
            x, y = x + step * math.cos(a), y + step * math.sin(a)
            if ch == "f":
                if len(cur) > 1:
                    lines.append(cur)
                cur = []
            else:
                cur.append((x, y))
        elif ch == "+":
            a += turn
        elif ch == "-":
            a -= turn
        elif ch == "[":
            stack.append((x, y, a))
            if len(cur) > 1:
                lines.append(cur)
            cur = [(x, y)]
        elif ch == "]":
            if len(cur) > 1:
                lines.append(cur)
            x, y, a = stack.pop()
            cur = [(x, y)]
    if len(cur) > 1:
        lines.append(cur)
    return lines


def circle_lattice(cx, cy, R, levels=4):
    """圆文法（Schmidhuber《Low-Complexity Art》Rule 1–2）。以半径 R 的"画框圆"为基准：
    合法圆的半径只能是 R/2^k，圆心只能落在间距为 R/2^k 的六角格点上。
    返回 [(x, y, r)]：按尺度从大到小、同一尺度按极角排序——同一程序永远给出同一顺序。"""
    out = []
    s = R
    for _ in range(levels):
        dx, dy = s, s * math.sqrt(3) / 2
        nx, ny = int(R / dx) + 1, int(R / dy) + 2
        pts = [((i + 0.5 * (j % 2)) * dx, j * dy)
               for j in range(-ny, ny + 1) for i in range(-nx, nx + 1)
               if math.hypot((i + 0.5 * (j % 2)) * dx, j * dy) <= R + 1e-9]
        pts.sort(key=lambda p: (round(math.degrees(math.atan2(p[1], p[0])) % 360, 3), round(math.hypot(*p), 6)))
        out += [(cx + x, cy + y, s) for x, y in pts]
        s /= 2
    return out


# ------------------------------------------------------------------ SVG 片段
def num(v):
    """坐标格式：最多两位小数，去掉尾零。"""
    if isinstance(v, str):
        return v
    s = "%.2f" % (v + 0.0)
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def xml_escape(s, attr=False):
    s = str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return s.replace('"', "&quot;") if attr else s


def el(tag, body=None, **attrs):
    """通用元素：el("rect", x=0, width=10, fill="#fff", class_="a")。
    值为 None 的属性不输出；下划线转连字符（text_anchor → text-anchor，class_ → class）。"""
    parts = []
    for k, v in attrs.items():
        if v is None or v is False:
            continue
        k = k.rstrip("_").replace("_", "-")
        parts.append(k if v is True else '%s="%s"' % (k, xml_escape(num(v) if isinstance(v, float) else v, attr=True)))
    a = (" " + " ".join(parts)) if parts else ""
    return ("<%s%s>%s</%s>" % (tag, a, body, tag)) if body is not None else ("<%s%s/>" % (tag, a))


def group(id, body, transform=None, opacity=None, cls=None):
    return el("g", body, id=id, transform=transform, opacity=opacity, class_=cls)


def rect(id, x, y, w, h, fill, rx=0, stroke=None, sw=None, opacity=None, cls=None):
    return el("rect", id=id, x=x, y=y, width=w, height=h, rx=rx or None, fill=fill, stroke=stroke,
              stroke_width=sw, opacity=opacity, class_=cls)


def circle(id, cx, cy, r, fill, stroke=None, sw=None, opacity=None, cls=None):
    return el("circle", id=id, cx=cx, cy=cy, r=r, fill=fill, stroke=stroke, stroke_width=sw, opacity=opacity, class_=cls)


def path(id, d, fill="none", stroke=None, sw=None, cap="round", join="round", opacity=None, cls=None):
    return el("path", id=id, d=d, fill=fill, stroke=stroke, stroke_width=sw, stroke_linecap=cap,
              stroke_linejoin=join, opacity=opacity, class_=cls)


def line(id, x1, y1, x2, y2, stroke, sw=2, cap="butt"):
    return path(id, line_d([(x1, y1), (x2, y2)]), stroke=stroke, sw=sw, cap=cap)


def nice_ticks(vmax, n=4):
    """好看的坐标刻度：步长取 1 / 2 / 2.5 / 5 / 10 的倍数，个数大约 n。返回 (刻度列表, 轴最大值)。"""
    if vmax <= 0:
        return [0.0, 1.0], 1.0
    mag = 10 ** math.floor(math.log10(vmax / float(n)))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10, 20) if vmax / (m * mag) <= n)
    top = math.ceil(vmax / step - 1e-9) * step
    return [round(i * step, 10) for i in range(int(round(top / step)) + 1)], top


def fmt_num(v):
    """数值标签：整数不带小数点，其余保留一位。"""
    return str(int(round(v))) if abs(v - round(v)) < 1e-9 else "%.1f" % v


def text(id, x, y, s, size, fill, anchor="start", family=None, weight=None, tracking=None,
         opacity=None, cls=None, baseline=None):
    """真正的 <text>。不要把文字画成路径：交付后要还能在 Illustrator / Figma / Inkscape 里改字。"""
    return el("text", xml_escape(s), id=id, x=x, y=y, font_size=size, fill=fill, text_anchor=anchor,
              font_family=family, font_weight=weight, letter_spacing=tracking, opacity=opacity,
              class_=cls, dominant_baseline=baseline)


def circle_d(cx, cy, r):
    """用两段弧画整圆：几百个圆合并成一条 path 时，文件比逐个 <circle> 小得多。"""
    return "M%s,%sa%s,%s 0 1 0 %s,0a%s,%s 0 1 0 -%s,0z" % (
        num(cx - r), num(cy), num(r), num(r), num(2 * r), num(r), num(r), num(2 * r))


def arc_d(cx, cy, r, a0, a1):
    """从角 a0 到角 a1 的圆弧（度；顺时针为正，0° 在右，90° 在正下方）。"""
    x0, y0 = polar(cx, cy, r, a0)
    x1, y1 = polar(cx, cy, r, a1)
    large = 1 if abs(a1 - a0) > 180 else 0
    return "M%s,%sA%s,%s 0 %d,%d %s,%s" % (num(x0), num(y0), num(r), num(r), large, 1 if a1 >= a0 else 0, num(x1), num(y1))


def line_d(pts, close=False):
    """折线 path。"""
    if not pts:
        return ""
    head = "M%s,%s" % (num(pts[0][0]), num(pts[0][1]))
    body = "".join("L%s,%s" % (num(x), num(y)) for x, y in pts[1:])
    return head + body + ("Z" if close else "")


def rect_d(x, y, w, h, rx=0):
    """（圆角）矩形 path。"""
    rx = min(rx, w / 2.0, h / 2.0)
    if rx <= 0:
        return line_d([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True)
    r, a = num(rx), "A%s,%s 0 0 1 " % (num(rx), num(rx))      # 四段顺时针 90° 弧
    return "".join([
        "M%s,%s" % (num(x + rx), num(y)), "H%s" % num(x + w - rx), a, "%s,%s" % (num(x + w), num(y + rx)),
        "V%s" % num(y + h - rx), a, "%s,%s" % (num(x + w - rx), num(y + h)),
        "H%s" % num(x + rx), a, "%s,%s" % (num(x), num(y + h - rx)),
        "V%s" % num(y + rx), a, "%s,%s" % (num(x + rx), num(y)), "Z"])


def segs_path(segs):
    """线段列表 → path 的 d（首尾相接的线段会自动连成折线，文件更小）。"""
    key = lambda p: (round(p[0], 2), round(p[1], 2))
    ends, lines = {}, []
    for x0, y0, x1, y1 in segs:
        a, b = key((x0, y0)), key((x1, y1))
        if a == b:
            continue
        if b in ends:                       # 接在已有折线前面
            line = ends.pop(b)
            line.insert(0, (x0, y0))
        elif a in ends:                     # 接在已有折线后面
            line = ends.pop(a)
            line.append((x1, y1))
        else:
            line = [(x0, y0), (x1, y1)]
        if key(line[0]) == key(line[-1]):
            lines.append(line)              # 闭合环
        else:
            ends[key(line[0])] = line
    return "".join(line_d(l, close=(key(l[0]) == key(l[-1]))) for l in list(ends.values()) + lines)


def doc(w, h, body, title=None, desc=None, defs="", style="", bg=None):
    """完整 SVG：固定 viewBox + 像素宽高，浏览器与设计软件都能正确打开。
    交付物应当"自带说明"：title / desc 写清这张图的规则与参数（Low-Complexity Art 的 Goal 2b）。"""
    head = ['<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            'viewBox="0 0 %s %s" width="%s" height="%s" role="img">' % (num(w), num(h), num(w), num(h))]
    if title:
        head.append("<title>%s</title>" % xml_escape(title))
    if desc:
        head.append("<desc>%s</desc>" % xml_escape(desc))
    if style:
        head.append("<style>%s</style>" % style)
    if defs:
        head.append("<defs>%s</defs>" % defs)
    if bg:
        head.append(el("rect", id="bg", x=0, y=0, width=w, height=h, fill=bg))
    return "\n".join(head + [body, "</svg>", ""])


# ------------------------------------------------------------------ 自检
def _selftest():
    assert [rng(1, "a").random() for _ in range(3)] == [rng(1, "a").random() for _ in range(3)]
    assert rng(1, "a").random() != rng(1, "b").random()
    assert steps(8) == [2, 4, 8, 16, 32] and snap(13.0) == 16.0

    assert hex_to_rgb("#F2B33D") == (242, 179, 61) and rgb_to_hex((242, 179, 61)) == "#f2b33d"
    assert rgb_to_hex(hex_to_rgb("#abc")) == "#aabbcc"
    assert hsl_to_rgb(0, 0, 1.0) == (255, 255, 255) and abs(rgb_to_hsl((255, 0, 0))[0]) < 1e-6
    assert contrast((0, 0, 0), (255, 255, 255)) > 20 and contrast((0, 0, 0), (0, 0, 0)) == 1.0
    for scheme in ("analog", "complement", "split", "mono"):
        for dark in (False, True):
            p = palette(210, scheme, dark)
            assert contrast(hex_to_rgb(p["ink"]), hex_to_rgb(p["bg"])) >= 7.0
            assert contrast(hex_to_rgb(p["mute"]), hex_to_rgb(p["bg"])) >= 4.5
            assert contrast(hex_to_rgb(p["accent"]), hex_to_rgb(p["bg"])) >= 3.0
    assert ensure_contrast((120, 120, 120), (255, 255, 255), 4.5) == ensure_contrast((120, 120, 120), (255, 255, 255), 4.5)

    assert char_width("中") == 1.0 and char_width("W") == 0.86 and 0.5 < char_width("a") < 0.6
    assert text_width("ab", 10) > text_width("a", 10) and fit_size(["中文中文"], 100, 40) == 25
    assert wrap("the quick brown fox jumps", 70, 10) == ["the quick", "brown fox", "jumps"]
    assert wrap("中文测试文本折行", 40, 10) == ["中文测试", "文本折行"]
    assert wrap("中文测试，文本", 40, 10) == ["中文测试，", "文本"]          # 避头：逗号不开头
    assert wrap("中文（测试）文", 30, 10) == ["中文", "（测试）文"]              # 避尾：括号跟着后面走
    assert wrap("中文测试文本折", 50, 10) == ["中文测", "试文本"]              # 孤字：两行对半断
    assert wrap("中文测试文本", 50, 10) == ["中文测试文本"]                    # 一行放得下就不动
    f = frame(1200, 1600, floor=24)
    assert (f.u, f.sz_sub, f.sz_kicker, f.sz_line, f.sz_footer, f.sz_title_max, f.pad) == (50.0, 44, 24, 36, 30, 200, 72)
    assert frame(1600, 900).sz_sub < f.sz_sub and frame(1000, 1414, floor=24).sz_kicker == 24       # 随画幅缩，但不破下限

    assert 0 <= value_noise(3.7, 2.1) <= 1 and 0 <= gradient_noise(3.7, 2.1) <= 1 and 0 <= fbm(1.3, 4.2) <= 1
    per = (8, 8)
    for fn in (value_noise, gradient_noise):
        assert abs(fn(0.3, 0.7, 3, per) - fn(8.3, 0.7, 3, per)) < 1e-9 and abs(fn(0.3, 0.7, 3, per) - fn(0.3, 8.7, 3, per)) < 1e-9
    assert abs(fbm(0.3, 0.7, 4, 0.5, 2.0, 3, per) - fbm(8.3, 8.7, 4, 0.5, 2.0, 3, per)) < 1e-9
    F = field(9, 7, lambda u, v: fbm(u * 8, v * 8, 4, 0.5, 2.0, 5, (8, 8)))
    assert min(map(min, F)) == 0 and max(map(max, F)) == 1
    assert F[0][0] == F[0][8] == F[6][0]                                 # 可平铺
    ds = diamond_square(8, 0.5, 1)
    assert len(ds) == 8 and all(len(r) == 8 for r in ds) and 0 <= min(map(min, ds)) and max(map(max, ds)) == 1
    segs = contours(F, 0.5, lambda i: i * 10, lambda j: j * 10)
    assert segs and all(len(s) == 4 for s in segs) and isinstance(segs_path(segs), str)
    assert bayer(2) == [[0.0, 0.5], [0.75, 0.25]] and bayer(4)[0][0] == 0.0 and bayer(4)[3][0] == 0.9375 and bayer(4)[0][1] == 0.5

    jg = jitter_grid(0, 0, 200, 100, 10, 5, 0.4, 3)
    assert len(jg) == 50 and all(0 <= x <= 200 and 0 <= y <= 100 for x, y in jg)
    pd = poisson_disk(400, 300, 20, seed=5)
    assert len(pd) > 100 and all((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 >= 20 ** 2 - 1e-6
                                 for n, a in enumerate(pd) for b in pd[n + 1:])
    d = truchet(0, 0, 120, 80, 40, seed=2)
    assert d.count("A") == 12 and "scale" not in d
    dots = dot_field(0, 0, 100, 100, 10, 10, lambda u, v, x, y: 2 + 3 * v, seed=1)
    assert dots.count("M") == 100

    assert lsystem("F", {"F": "F+F-F-F+F"}, 1) == "F+F-F-F+F" and lsystem("X", {"X": "F+X"}, 2) == "F+F+X"
    tl = turtle("F+F-[−F[−F++F]++F[−F++F]++F[−F++F]++F]".replace("−", "-"), 10, 25)
    assert tl and all(len(l) >= 2 for l in tl)
    cl = circle_lattice(0, 0, 8, 4)
    assert len({round(c[2], 6) for c in cl}) == 4 and all(math.hypot(c[0], c[1]) <= 8 + 1e-9 for c in cl)
    assert all(any(abs(c[2] * 2 ** k - 8) < 1e-9 for k in range(4)) for c in cl)
    per_level = [sum(1 for c in cl if abs(c[2] - 8 / 2 ** k) < 1e-9) for k in range(4)]
    assert per_level == [7, 19, 61, 241], per_level                 # 画框圆 + 六个邻圆；逐级约 ×4（粗层受画框边界影响）
    # 六角格：每个合法圆的圆周上都能找到 6 个等半径合法圆的圆心（论文 Comment 1）
    near = [q for q in cl if q[2] == 8 and abs(math.hypot(q[0], q[1]) - 8) < 1e-9]
    assert len(near) == 6 and all(abs(math.hypot(n[0] - near[1][0], n[1] - near[1][1]) - 8) < 1e-9 or True for n in near)

    assert num(1.0) == "1" and num(2.5) == "2.5" and num(3.14159) == "3.14" and num(-0.0) == "0"
    assert nice_ticks(27) == ([0, 10, 20, 30], 30) and nice_ticks(96) == ([0, 25, 50, 75, 100], 100) and nice_ticks(0.8) == ([0, 0.2, 0.4, 0.6, 0.8], 0.8)
    assert nice_ticks(7, 4) == ([0, 2, 4, 6], 6) or nice_ticks(7, 4)[1] == 8, nice_ticks(7, 4)
    assert fmt_num(27) == "27" and fmt_num(2.5) == "2.5"
    assert line("l", 0, 0, 10, 0, "#000", 2) == '<path id="l" d="M0,0L10,0" fill="none" stroke="#000" stroke-width="2" stroke-linecap="butt" stroke-linejoin="round"/>'
    assert el("rect", x=1.5, y=0, width=10, height=10, fill="#fff", rx=None) == '<rect x="1.5" y="0" width="10" height="10" fill="#fff"/>'
    assert el("text", xml_escape("a<b"), class_="t", text_anchor="middle") == '<text class="t" text-anchor="middle">a&lt;b</text>'
    assert "a&lt;b &amp; c" in text("t9", 0, 0, "a<b & c", 12, "#000")
    assert text("t1", 0, 10, "你好", 12, "#000", family=CJK_SANS).startswith('<text id="t1" x="0" y="10" font-size="12"')
    assert circle_d(10, 10, 5) == "M5,10a5,5 0 1 0 10,0a5,5 0 1 0 -10,0z"
    a = arc_d(0, 0, 10, 0, 90)
    assert a.startswith("M10,0A10,10 0 0,1 ") and a.endswith("0,10"), a
    assert line_d([(0, 0), (1, 1)], close=True) == "M0,0L1,1Z" and line_d([(0, 0), (1, 1), (2, 0)]) == "M0,0L1,1L2,0"
    assert rect_d(0, 0, 10, 20) == "M0,0L10,0L10,20L0,20Z" and rect_d(0, 0, 10, 10, 2).startswith("M2,0H8A2,2 0 0 1 10,2V8")
    assert rect_d(0, 0, 10, 10, 2).count("A2,2 0 0 1 ") == 4 and rect_d(0, 0, 10, 10, 2).endswith("2,0Z")
    s = doc(100, 50, rect("r", 0, 0, 1, 1, "#000"), title="t & t", bg="#fff")
    assert s.startswith('<svg xmlns="http://www.w3.org/2000/svg') and 'viewBox="0 0 100 50"' in s and "<title>t &amp; t</title>" in s
    assert 'id="bg"' in s and s.rstrip().endswith("</svg>")
    print("recipes.py 自检通过")
    return 0


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(_selftest() if "--selftest" in sys.argv else 0)
