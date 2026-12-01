#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen.py — 图标集生成器模板（圆文法）。

    python gen.py                                  # → out/icon-<名字>.svg（24×24 各一张）+ out/icons.svg（整套总览）
    python "<技能目录>/scripts/forge.py" check out/icon-lock.svg --spec spec.json
    python "<技能目录>/scripts/forge.py" render out/icons.svg
    python "<技能目录>/scripts/forge.py" view out/icons.png --thumb 352x68   # 缩到实际显示尺寸看还认不认得出

圆文法（Schmidhuber《Low-Complexity Art》Rule 1–6）落到 24 网格图标上的工程化：
  · 半径只能取画框圆 R=8 的 2^-n：8 / 4 / 2 / 1          —— Rule 2
  · 线宽等于某个合法半径（这里取 2）                        —— Rule 5
  · 弧线端点落在格点或圆的交点上                            —— Rule 4
  · 直线 = 半径无穷大的合法弧（论文画杠铃的手法）
  · 偏离规则也可以，但必须能由同一小段程序确定                —— Comment 4
同一套规则出一整套图标，"像一家人"是规则自带的，不靠事后对齐。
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
    U=24,                                            # 图标网格
    R=8,                                             # 画框圆半径（合法半径 = R / 2^n）
    sw=2,                                            # 线宽：本身就是合法半径
    hue=226, scheme="split", dark=False,
    names=["lock", "alert", "eye", "key", "nodes", "check"],
    scale=4, gap=24,                                 # 总览图里每个图标放大几倍、间距多少
)


def line(x0, y0, x1, y1):
    return R.line_d([(x0, y0), (x1, y1)])


def ring(x, y, r):
    return R.circle_d(x, y, r)


def edge(a, b, r):
    """两个圆心之间的连线，两头各让出半径 r（不画进节点里）。"""
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    k = r / d
    return line(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, b[0] - (b[0] - a[0]) * k, b[1] - (b[1] - a[1]) * k)


# 每个图标 = 若干条 path 的 d；坐标全部在格点、半格点或合法圆上
def icon_lock(U):
    c = U / 2.0
    return [R.arc_d(c, c - 4, 4, 180, 360),                 # 锁梁：r=4 的上半圆
            R.rect_d(5, c - 4, U - 10, 12, rx=2),           # 锁体：圆角 = 合法半径 2
            ring(c, c + 2, 1) + line(c, c + 3, c, c + 5)]   # 锁孔：r=1 + 一段直线


def icon_alert(U):
    c = U / 2.0
    return [ring(c, c, 8), line(c, 8, c, 13), ring(c, 16, 1)]


def icon_eye(U):
    c = U / 2.0
    return ["M5,%sA8,8 0 0 1 19,%sM19,%sA8,8 0 0 1 5,%s" % (R.num(c), R.num(c), R.num(c), R.num(c)),   # 两段 r=8 的弧合成眼形
            ring(c, c, 2)]


def icon_key(U):
    c = U / 2.0
    return [ring(8, c, 4), ring(8, c, 1), line(12, c, 20, c), line(16, c, 16, c + 3), line(19, c, 19, c + 3)]


def icon_nodes(U):
    a, b, c = (7, 7), (17, 7), (12, 17)
    return [edge(a, b, 3), edge(a, c, 3), edge(b, c, 3), ring(a[0], a[1], 2), ring(b[0], b[1], 2), ring(c[0], c[1], 2)]


def icon_check(U):
    c = U / 2.0
    return [ring(c, c, 8), R.line_d([(8, 12), (11, 15), (16, 9)])]


ICONS = {"lock": icon_lock, "alert": icon_alert, "eye": icon_eye, "key": icon_key, "nodes": icon_nodes, "check": icon_check}


def icon_group(name, U, ink, sw):
    d = "".join(ICONS[name](U))
    return R.group("i-" + name, R.path("p-" + name, d, stroke=ink, sw=sw, cap="round", join="round"), cls="icon")


def build_icon(name, c):
    p = R.palette(c["hue"], c["scheme"], c["dark"])
    return R.doc(c["U"], c["U"], icon_group(name, c["U"], p["ink"], c["sw"]), title="icon " + name,
                 desc="图标 %s · 圆文法：半径 ∈ {8,4,2,1}，线宽 %s" % (name, c["sw"]), bg=p["bg"])


def build_sheet(c):
    p = R.palette(c["hue"], c["scheme"], c["dark"])
    cell, gap = c["U"] * c["scale"], c["gap"]
    W, H = gap + len(c["names"]) * (cell + gap), cell + 2 * gap
    body = []
    for i, name in enumerate(c["names"]):
        x, y = gap + i * (cell + gap), gap
        body.append(R.group("cell-" + name, R.rect("box-" + name, x, y, cell, cell, p["surface"], rx=8), cls="cell"))
        body.append(R.group("s-" + name, icon_group(name, c["U"], p["ink"], c["sw"]),
                            transform="translate(%s,%s) scale(%s)" % (R.num(x), R.num(y), R.num(c["scale"]))))
    return R.doc(W, H, "\n".join(body), title="icon sheet", desc="图标总览：%s" % "、".join(c["names"]), bg=p["bg"])


if __name__ == "__main__":
    os.makedirs("out", exist_ok=True)
    for name in CONFIG["names"]:
        path = os.path.join("out", "icon-%s.svg" % name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(build_icon(name, CONFIG))
    with open(os.path.join("out", "icons.svg"), "w", encoding="utf-8") as f:
        f.write(build_sheet(CONFIG))
    print("✓ out/icon-{%s}.svg + out/icons.svg（%d 个图标，24 网格，线宽 %s）" % (",".join(CONFIG["names"]), len(CONFIG["names"]), CONFIG["sw"]))
