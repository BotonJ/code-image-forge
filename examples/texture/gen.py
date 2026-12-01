#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen.py — 无缝纹理 / 图案底纹生成器模板。

    python gen.py                                      # → out/tile.svg（CONFIG['style'] 选画面）
    python "<技能目录>/scripts/forge.py" render out/tile.svg
    python "<技能目录>/scripts/forge.py" tiletest out/tile.png      # 无缝检测 + 2×2 平铺预览
    python "<技能目录>/scripts/forge.py" stats out/tile.png          # 墨量：上面压字够不够干净

无缝靠构造保证，不靠事后修：
  · 噪声一律传 period（格点按周期取模）→ 左右边、上下边天然相等；
  · 点阵不抖动、格子数取整；等值线场的第一列等于最后一列；Truchet 的格数取整。
四种画面都是"粉噪做纹理、蓝噪做散布"里的前者：有机、连续、有层次。
"""
import math
import os
import sys

SKILL_DIR = "__SKILL_DIR__"                           # 模板占位；forge.py init 会把它替换成技能目录
if not os.path.isdir(os.path.join(SKILL_DIR, "scripts")):            # 在 examples/<类型>/ 里原地运行时走这里
    SKILL_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not os.path.isdir(os.path.join(SKILL_DIR, "scripts")):
    raise SystemExit("找不到技能目录：把 gen.py 顶部的 SKILL_DIR 改成 code-image-forge 所在的路径")
sys.path.insert(0, os.path.join(SKILL_DIR, "scripts"))
import recipes as R  # noqa: E402

CONFIG = dict(
    seed=7,
    S=600,                                           # 瓦片边长（像素）
    style="halftone",                                # halftone | contour | truchet | lines
    hue=226, scheme="analog", dark=False,
    period=3,                                        # 噪声周期：在一个瓦片里起伏几次
)


def tokens(c):
    return R.palette(c["hue"], c["scheme"], c["dark"])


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


def build(c):
    T = tokens(c)
    return R.doc(c["S"], c["S"], STYLES[c["style"]](c, T), title="texture " + c["style"],
                 desc="无缝纹理 · 画面 %s · 噪声周期 %s · 色相 %s · 种子 %s" % (c["style"], c["period"], c["hue"], c["seed"]), bg=T["bg"])


if __name__ == "__main__":
    os.makedirs("out", exist_ok=True)
    path = os.path.join("out", "tile.svg")
    with open(path, "w", encoding="utf-8") as f:
        f.write(build(CONFIG))
    print("✓ %s（画面 %s；其它画面：%s）" % (path, CONFIG["style"], " / ".join(s for s in STYLES if s != CONFIG["style"])))
