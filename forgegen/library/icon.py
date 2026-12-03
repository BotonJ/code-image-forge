#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
线性图标集（圆文法）。Schmidhuber《Low-Complexity Art》Rule 1–6 落到 24 网格上的工程化：
  · 半径只能取画框圆 R=8 的 2^-n：8 / 4 / 2 / 1          —— Rule 2
  · 线宽等于某个合法半径（默认 2）                          —— Rule 5
  · 弧线端点落在格点或圆的交点上                            —— Rule 4
  · 直线 = 半径无穷大的合法弧（论文画杠铃的手法）
同一套规则出一整套图标，"像一家人"是规则自带的，不靠事后对齐。
"""
import math

from forgegen import gen, Param
import recipes as R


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


GLYPHS = {"lock": icon_lock, "alert": icon_alert, "eye": icon_eye, "key": icon_key, "nodes": icon_nodes, "check": icon_check}
NAMES = list(GLYPHS)
_STYLE = dict(
    stroke=Param("线宽：整套一个值，等于某个合法半径", 2, choices=[1.5, 2, 3]),
    hue=Param("色相 0–360", 226, lo=0, hi=359),
    dark=Param("深色底", False, choices=[False, True]),
)


def icon_group(name, U, ink, sw):
    d = "".join(GLYPHS[name](U))
    return R.group("i-" + name, R.path("p-" + name, d, stroke=ink, sw=sw, cap="round", join="round"), cls="icon")


@gen(id="icon.line", makes="24 网格的线性图标，一次一个：lock / alert / eye / key / nodes / check", spec="icon.spec.json",
     notes="只有 lock / alert / eye / key / nodes / check 六个图形；要别的图形得在 icon.py 里按圆文法加。"
           "在 16px 下认不认得出查不了，用 `forge view --thumb` 或请人盲认。",
     params=dict(
         glyph=Param("图形", "lock", choices=NAMES),
         **_STYLE,
     ))
def build_icon(c):
    p = R.palette(c["hue"], "split", c["dark"])
    return R.doc(24, 24, icon_group(c["glyph"], 24, p["ink"], c["stroke"]), title="icon " + c["glyph"],
                 desc="图标 %s · 圆文法：半径 ∈ {8,4,2,1}，线宽 %s" % (c["glyph"], c["stroke"]), bg=p["bg"])


@gen(id="icon.sheet", makes="整套图标的总览：每个放大若干倍并排，检查像不像一套", spec="icon-sheet.spec.json",
     notes="成套时先出一个代表件确认剪影与线宽，再量产。总览的 spec 画布随个数变，套错了只报警。",
     params=dict(
         names=Param("要并排的图形，按顺序", ["lock", "alert", "eye", "key", "nodes", "check"], content=True,
                     alts=[["lock", "key", "check"], ["eye", "alert", "nodes", "key", "lock", "check", "eye"]]),
         scale=Param("每个图标放大几倍", 4, choices=[3, 4, 6]),
         gap=Param("格子间距（像素）", 24, lo=8, hi=48, step=8),
         **_STYLE,
     ))
def build_sheet(c):
    p = R.palette(c["hue"], "split", c["dark"])
    cell, gap = 24 * c["scale"], c["gap"]
    W, H = gap + len(c["names"]) * (cell + gap), cell + 2 * gap
    body = []
    for i, name in enumerate(c["names"]):
        x, y = gap + i * (cell + gap), gap
        body.append(R.group("cell-" + name, R.rect("box-" + name, x, y, cell, cell, p["surface"], rx=8), cls="cell"))
        body.append(R.group("s-" + name, icon_group(name, 24, p["ink"], c["stroke"]),
                            transform="translate(%s,%s) scale(%s)" % (R.num(x), R.num(y), R.num(c["scale"]))))
    return R.doc(W, H, "\n".join(body), title="icon sheet", desc="图标总览：%s" % "、".join(c["names"]), bg=p["bg"])
