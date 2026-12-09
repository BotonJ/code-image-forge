#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
画面登记表：海报、封面这类「文字 + 一块程序化画面」的条目从这里取画面。

    @art("contour", "等值线：噪声场的等高线")
    def a(x, y, w, h, T, seed): …        # 返回 SVG 片段，画在 (x, y, w, h) 这个框里

约定：只画在框里（要出血的由条目裁切）；颜色只从令牌 T 取（ink / mute / accent / accent2 / surface / bg）；
一切随机来自 seed；线宽按 T["u"]（画幅单位）取，没有 u 就按短边 ÷ 24。
登记过的画面自动出现在条目的 art 参数里——新写一个画面，所有用登记表的条目都多一种。
"""
import math

import recipes as R

_REGISTRY = {}


def art(name, makes):
    """登记一个画面。"""
    def deco(fn):
        if name in _REGISTRY:
            raise ValueError("画面 %s 登记了两次" % name)
        _REGISTRY[name] = (makes, fn)
        return fn
    return deco


def names():
    return sorted(_REGISTRY)


def get(name):
    return _REGISTRY[name][1]


def _unit(T, w, h):
    return T["u"] if T.get("u") else min(w, h) / 24.0


# ------------------------------------------------------------------ 连续场（同一种噪声的三种读法）
@art("contour", "等值线：噪声场的等高线，每三条一条用强调色")
def a_contour(x, y, w, h, T, seed):
    """噪声场 → 等值线：最短的"有机形状"程序。"""
    per = R.rng(seed, "contour").choice([(2, 3), (3, 3), (3, 4), (4, 4)])
    cols, rows, levels = 72, 96, 7
    F = R.field(cols, rows, lambda u, v: R.fbm(u * per[0], v * per[1], 4, 0.55, 2.0, seed))
    fx = lambda i: x + i * w / (cols - 1)
    fy = lambda j: y + j * h / (rows - 1)
    out = []
    for n in range(1, levels + 1):
        acc = n % 3 == 0
        out.append(R.path("contour-%d" % n, R.segs_path(R.contours(F, n / (levels + 1.0), fx, fy)),
                          stroke=T["accent"] if acc else T["ink"], sw=4 if acc else 2.5, opacity=0.92))
    return "".join(out)


@art("truchet", "弧线：Truchet 瓦片，跨格连成长曲线")
def a_truchet(x, y, w, h, T, seed):
    """Truchet 弧线：每格随机取向，跨格连成长曲线。格子大小由种子定。"""
    cell = R.rng(seed, "truchet").choice([56, 72, 88, 104])
    cols, rows = int(round(w / cell)), int(round(h / cell))
    return R.path("truchet", R.truchet(x, y, cols * cell, rows * cell, cell, seed), stroke=T["ink"], sw=6, opacity=0.9)


@art("dots", "点阵：半径由噪声调制，整场一条路径")
def a_dots(x, y, w, h, T, seed):
    """点阵场：半径由噪声调制，整场一条 path。"""
    cols = R.rng(seed, "dots").choice([18, 24, 30])
    rows = int(round(cols * h / w))
    return R.path("dots", R.dot_field(x, y, w, h, cols, rows,
                                      lambda u, v, cx, cy: 2 + 12 * R.fbm(u * 3, v * 3, 3, 0.5, 2.0, seed)), fill=T["accent"])


# ------------------------------------------------------------------ 散布（蓝噪：均匀而不规则）
@art("scatter", "散布：泊松盘撒下的圆点，大小不一，偶有强调色")
def a_scatter(x, y, w, h, T, seed):
    r = R.rng(seed, "scatter")
    r_min = min(w, h) * r.choice([0.05, 0.065, 0.08])
    pts = R.poisson_disk(w, h, r_min, seed, margin=0.0)
    ink, acc = [], []
    for n, (px, py) in enumerate(pts):
        cx, cy = x + px, y + py
        rad = r_min * (0.10 + 0.34 * R.fbm(px / r_min, py / r_min, 2, 0.5, 2.0, seed))
        (acc if n % 9 == 4 else ink).append(R.circle_d(cx, cy, rad))
    return (R.path("scatter", "".join(ink), fill=T["ink"]) + R.path("scatter-accent", "".join(acc), fill=T["accent"]))


# ------------------------------------------------------------------ 文法（L 系统）
_PLANTS = [("F", {"F": "FF-[-F+F+F]+[+F-F-F]"}, 22.5, 4),          # 分枝植物
           ("F", {"F": "F[+F]F[-F]F"}, 25.7, 5),                    # 对称的蕨叶
           ("F", {"F": "F+F-F-F+F"}, 90.0, 3)]                      # 科赫折线


@art("plant", "分枝：L 系统长出的分形，整条一条路径")
def a_plant(x, y, w, h, T, seed):
    axiom, rules, angle, n = R.rng(seed, "plant").choice(_PLANTS)
    polys = R.turtle(R.lsystem(axiom, rules, n), step=1.0, angle=angle, heading=-90.0)
    xs = [px for p in polys for px, _ in p]
    ys = [py for p in polys for _, py in p]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    k = 0.88 * min(w / (x1 - x0 or 1.0), h / (y1 - y0 or 1.0))       # 等比放大到框里，居中
    u = _unit(T, w, h)
    d = "".join(R.line_d([(x + w / 2 + (px - (x0 + x1) / 2) * k, y + h / 2 + (py - (y0 + y1) / 2) * k) for px, py in p])
                for p in polys if len(p) > 1)
    return R.path("plant", d, stroke=T["ink"], sw=max(1.2, 0.04 * u), cap="round", join="round")


# ------------------------------------------------------------------ 分形高度图
@art("terrain", "地层：分形高度图切成几层色带")
def a_terrain(x, y, w, h, T, seed):
    r = R.rng(seed, "terrain")
    F = R.diamond_square(16, roughness=r.choice([0.5, 0.65, 0.8]), seed=seed)
    layers, amp, cols = r.choice([3, 4, 5]), r.choice([0.10, 0.16, 0.22]), 48
    bg, ink = R.hex_to_rgb(T["bg"]), R.hex_to_rgb(T["ink"])
    out = []
    for k in range(layers):
        t = (k + 1) / float(layers)
        row = F[int(k * 16 / layers) % 16]
        pts = [(x + i * w / (cols - 1),
                y + t * h - amp * h * _at(row, i * 16.0 / cols)) for i in range(cols)]
        col = T["accent"] if k == layers - 2 else R.rgb_to_hex(R.mix(bg, ink, 0.10 + 0.5 * t))
        out.append(R.path("terrain-%d" % k, R.line_d(pts + [(x + w, y + h), (x, y + h)], close=True), fill=col))
    return "".join(out)


def _at(row, v):
    """一行高度图的线性插值。"""
    i = int(v) % 16
    f = v - int(v)
    return (row[i] - 0.5) * (1 - f) + (row[(i + 1) % 16] - 0.5) * f


# ------------------------------------------------------------------ 条纹与干涉
@art("weave", "织物：两组细条纹相互干涉，间距被正弦调制")
def a_weave(x, y, w, h, T, seed):
    r = R.rng(seed, "weave")
    n, per, amp = r.choice([26, 34, 44]), r.choice([2, 3, 4]), r.choice([0.25, 0.45])
    u = _unit(T, w, h)
    hor, ver = [], []
    for i in range(n):
        yy = y + (i + 0.5) * h / n + math.sin(i * 2 * math.pi * per / n) * amp * h / n
        hor.append("M%s,%sL%s,%s" % (R.num(x), R.num(yy), R.num(x + w), R.num(yy)))
        xx = x + (i + 0.5) * w / n + math.sin(i * 2 * math.pi * per / n + 1.3) * amp * w / n
        ver.append("M%s,%sL%s,%s" % (R.num(xx), R.num(y), R.num(xx), R.num(y + h)))
    sw = max(1.0, 0.03 * u)
    return (R.path("weave-h", "".join(hor), stroke=T["ink"], sw=sw, cap="butt")
            + R.path("weave-v", "".join(ver), stroke=T["accent"], sw=sw, cap="butt", opacity=0.75))


# ------------------------------------------------------------------ 抖动（把渐变变成点）
@art("dither", "网纹：Bayer 抖动，把一个渐变印成疏密不同的点")
def a_dither(x, y, w, h, T, seed):
    r = R.rng(seed, "dither")
    cols, kind = r.choice([40, 52, 64]), r.choice(["diag", "radial"])
    rows = max(8, int(round(cols * h / w)))
    M, nn = R.bayer(8), 64.0
    cell = min(w / cols, h / rows)

    def rad(u, v, cx, cy):
        i, j = int(u * (cols - 1) + 0.5), int(v * (rows - 1) + 0.5)
        val = math.hypot(u - 0.5, (v - 0.5) * 1.2) * 1.6 if kind == "radial" else (u + v) / 2.0
        return cell * 0.5 * (val ** 0.6) if val > M[j % 8][i % 8] + 0.5 / nn else 0.0

    return R.path("dither", R.dot_field(x, y, w, h, cols, rows, rad, min_r=0.25), fill=T["ink"])
