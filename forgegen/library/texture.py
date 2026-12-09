#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
无缝纹理 / 图案底纹。无缝靠构造保证，不靠事后修：
  · 噪声一律传 period（格点按周期取模）→ 左右边、上下边天然相等；
  · 点阵不抖动、格子数取整；等值线场的第一列等于最后一列；Truchet 的格数取整。
四种画面都是"粉噪做纹理、蓝噪做散布"里的前者：有机、连续、有层次。
"""
from forgegen import gen, Param
import recipes as R


def noise(c):
    """可平铺的 fBm：在整个瓦片里恰好周期性起伏 period 次。"""
    per = c["period"]
    return lambda u, v: R.fbm(u * per, v * per, 4, 0.5, 2.0, c["seed"], (per, per))


def tile_halftone(c, T):
    """半调点阵：点的半径由噪声调制。半径小到看不见就不画——留白也是图案的一部分。"""
    cols = R.rng(c["seed"], "cols").choice([16, 20, 24, 30])
    S, cell, f = c["S"], c["S"] / 24.0, noise(c)
    d = R.dot_field(0, 0, S, S, cols, cols, lambda u, v, x, y: 0.4 + 0.47 * cell * (f(u, v) ** 1.4), min_r=0.6)
    return R.path("halftone", d, fill=T["accent"])


def tile_contour(c, T):
    """等值线：噪声场的等高线，第一列与最后一列相同，所以左右无缝。"""
    S, n, f, out = c["S"], 60, noise(c), []
    F = R.field(n, n, f)
    for k in range(1, 6):
        acc = k == 3
        xy = S / float(n - 1)
        segs = R.contours(F, k / 6.5, lambda i: i * xy, lambda j: j * xy)
        out.append(R.path("contour-%d" % k, R.segs_path(segs), stroke=T["accent"] if acc else T["ink"], sw=5 if acc else 2.5))
    return "".join(out)


def tile_truchet(c, T):
    """Truchet：格数取整即无缝。"""
    S = c["S"]
    cell = R.rng(c["seed"], "cell").choice([50, 60, 75, 100])
    n = int(round(S / float(cell)))
    return R.path("truchet", R.truchet(0, 0, S, S, S / float(n), c["seed"]), stroke=T["ink"], sw=6, opacity=0.9)


def tile_lines(c, T):
    """波纹线：每条线在横向上周期起伏，线与线等距——左右、上下都无缝。
    振幅压在半个行距以内，线永远不会越出瓦片边缘（越出去，拼起来就是一道缝——tiletest 会抓到）。"""
    S, n, f, out = c["S"], 24, noise(c), []
    step = S / float(n)
    for k in range(n):
        y0 = (k + 0.5) * step
        pts = [(x * S / 120.0, y0 + step * 0.9 * (f(x, (k + 0.5) / float(n)) - 0.5)) for x in range(121)]
        out.append(R.path("line-%d" % k, R.line_d(pts), stroke=T["accent"] if k % 4 == 2 else T["ink"],
                          sw=6 if k % 4 == 2 else 3, cap="round"))
    return "".join(out)


STYLES = {"halftone": tile_halftone, "contour": tile_contour, "truchet": tile_truchet, "lines": tile_lines}


@gen(id="texture.tile", makes="可平铺的无缝底纹：网页背景、海报底、PPT 底图", spec="texture.spec.json",
     notes="上面压正文前先看 `forge stats` 的墨量；拼起来有没有缝用 `forge tiletest`。要压字就把 ink 调到 0.15–0.3，不要事后改 SVG。",
     params=dict(
         seed=Param("种子：噪声场的起伏、格子数", 7, lo=1, hi=9999),
         style=Param("画面：halftone 半调点阵 / contour 等值线 / truchet 弧线 / lines 波纹线", "halftone",
                     choices=["halftone", "contour", "truchet", "lines"]),
         S=Param("瓦片边长（像素）", 600, choices=[300, 400, 600, 800]),
         period=Param("噪声周期：一个瓦片里起伏几次，越大越密", 3, lo=1, hi=6),
         hue=Param("色相 0–360", 226, lo=0, hi=359),
         dark=Param("深色底", False, choices=[False, True]),
         ink=Param("图案浓淡：1 是原样，越小越淡。要压正文时 0.15–0.3", 1.0, lo=0.1, hi=1.0, step=0.05),
     ), varied=True)
def build(c):
    T = R.palette(c["hue"], "analog", c["dark"])
    body = R.group("g-ink", STYLES[c["style"]](c, T), opacity=c["ink"])      # 整幅图案在一层里：浓淡就是这一层的不透明度
    return R.doc(c["S"], c["S"], body, title="texture " + c["style"],
                 desc="无缝纹理 · 画面 %s · 噪声周期 %s · 色相 %s · 浓淡 %s · 种子 %s" % (
                     c["style"], c["period"], c["hue"], c["ink"], c["seed"]), bg=T["bg"])
