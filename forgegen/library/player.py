#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
音乐播放器界面素材：四个播放控制图标 + 一个「正在播放」进度环。

与库里 icon.line 同族：24 网格、画框圆 R=8、半径只取 8/4/2/1、整套一个线宽、
圆头圆角、同一个 hue/dark 色板。这里只用「直线 = 半径无穷大的合法弧」，
不改动 icon.py —— 样式参数直接从已登记的 icon.line 条目里取，不另抄一份。

一份几何，三处复用：prims() 给出 24 网格里的图元，prims_to_d() 把它按倍率
换算成绝对坐标（不用 transform scale，描边不会被连坐放大），
所以单图、四图总览、整套总览共用同一段程序，一致性是结构自带的。

条目：
  icon.transport        一次一个：prev / play / pause / next
  icon.transport.sheet   四个图标并排的总览，可附带原有图标做对照
  media.ring             正在播放的圆形进度环：外环按 0–100 填一段弧，中间百分比
  media.kit.sheet        整套素材总览（四个图标 + 进度环 + 名称）
"""
import math

from forgegen import gen, Param, get
import recipes as R
from forgegen.library import icon as base

# ---- TOKENS：线宽 / 色相 / 明暗直接复用 icon.line（同一个 Param 对象，默认值不会漂移）
_STYLE = {k: get("icon.line").params[k] for k in ("stroke", "hue", "dark")}

NAMES = ["prev", "play", "pause", "next"]
LABELS = {"prev": "上一曲", "play": "播放", "pause": "暂停", "next": "下一曲", "ring": "正在播放"}

# ---- 24 网格上的图元。坐标落在格点；直线是半径无穷大的合法弧（圆文法 Rule 4）
def prims(name):
    if name == "prev":                       # 竖杠 + 朝左的三角轮廓
        return [("line", [(5, 5), (5, 19)], False),
                ("line", [(19, 5), (19, 19), (9, 12)], True)]
    if name == "play":                      # 朝右的三角轮廓
        return [("line", [(5, 5), (5, 19), (19, 12)], True)]
    if name == "pause":                     # 两根竖杠
        return [("line", [(6, 5), (6, 19)], False),
                ("line", [(18, 5), (18, 19)], False)]
    if name == "next":                      # 朝右的三角轮廓 + 竖杠
        return [("line", [(5, 5), (5, 19), (15, 12)], True),
                ("line", [(19, 5), (19, 19)], False)]
    raise ValueError("没有这个图形：%s（可用：%s）" % (name, " / ".join(NAMES)))


def prims_to_d(parts, k=1.0, ox=0.0, oy=0.0):
    """图元 → 绝对坐标的 path d。k 是倍率，ox/oy 是原点；角度不随倍率变。"""
    out = []
    for q in parts:
        if q[0] == "line":
            out.append(R.line_d([(ox + k * x, oy + k * y) for x, y in q[1]], q[2]))
        elif q[0] == "circle":
            out.append(R.circle_d(ox + k * q[1], oy + k * q[2], k * q[3]))
        elif q[0] == "arc":
            out.append(R.arc_d(ox + k * q[1], oy + k * q[2], k * q[3], q[4], q[5]))
        elif q[0] == "rect":
            out.append(R.rect_d(ox + k * q[1], oy + k * q[2], k * q[3], k * q[4], k * q[5]))
    return "".join(out)


def glyph_group(name, k, ox, oy, ink, sw):
    """一个图标：一条合并的 path，包在 class=icon 的组里（与 icon.line 的 id 规则一致）。"""
    d = prims_to_d(prims(name), k, ox, oy)
    return R.group("i-" + name, R.path("p-" + name, d, stroke=ink, sw=sw,
                                      cap="round", join="round"), cls="icon")


def ring_parts(cx, cy, S, progress, weight, p, tag="ring"):
    """进度环：轨道整圆（hair）+ 一段从 12 点顺时针的弧（accent）+ 真 text 的百分比（ink）。

    S 是直径；r/w/字号都按 S/120 缩放，换画幅版面自己重算。进度 100 用整圆，
    0 留一段 0.01° 的弧（圆头会落成一个点），所以 .progress 元素恒有一个。
    """
    k = S / 120.0
    r, w, pad = 48 * k, weight * k, 8 * k
    inner = 2 * (r - w / 2.0 - pad)                 # 中心可写字的净宽
    label = "%d%%" % int(round(progress))
    fs = R.fit_size(["100%"], inner, start=0.30 * S, floor=12, step=1, weight=700)
    a0 = -90.0
    sweep = 3.6 * progress
    d = R.circle_d(cx, cy, r) if sweep >= 359.999 else R.arc_d(cx, cy, r, a0, a0 + max(sweep, 0.01))
    track = R.path("arc-track-" + tag, R.circle_d(cx, cy, r),
                   stroke=p["hair"], sw=w, cap="round", cls="track")
    arc = R.path("arc-progress-" + tag, d, stroke=p["accent"], sw=w, cap="round", cls="progress")
    num = R.text("t-percent-" + tag, cx, cy, label, fs, p["ink"], anchor="middle",
                 family=R.font_stack(), weight=700, baseline="central", cls="percent")
    return "\n".join([track, arc, num])


def _names(c):
    names = list(c["names"])
    for n in names:
        prims(n)                                   # 写错名字当场报错，不静默跳过
    return names


@gen(id="icon.transport", makes="24 网格的播放器线性图标：prev / play / pause / next，与 icon.line 同族",
     spec="player.controls.spec.json",
     notes="沿用 icon.line 的线宽与色相；只用直线（圆文法里半径无穷大的合法弧），不改动 icon.py。"
           "16px 下认不认得出验证器查不了，用 `forge view --thumb 16x16` 或盲认。",
     params=dict(
         glyph=Param("图形", "prev", choices=NAMES),
         **_STYLE,
     ))
def build_transport(c):
    p = R.palette(c["hue"], "split", c["dark"])
    body = glyph_group(c["glyph"], 1.0, 0.0, 0.0, p["ink"], c["stroke"])
    return R.doc(24, 24, body, title="icon " + c["glyph"],
                 desc="播放控制图标 %s · 与 icon.line 共享 24 网格圆文法：线宽 %s、圆头圆角、色相 %s" % (
                     c["glyph"], c["stroke"], c["hue"]), bg=p["bg"])


@gen(id="icon.transport.sheet", makes="播放控制图标总览：四个放大并排，可附带 icon.line 原有图标做同族对照",
     spec="player.controls.sheet.spec.json",
     notes="names 只认 prev/play/pause/next；compare 打开时把 icon.line 的六个图标接在后面，"
           "用来肉眼核对两套是不是一家人。总览画布随个数与间距变，套错 spec 只提示。",
     params=dict(
         names=Param("要并排的图形，按顺序", NAMES[:], content=True,
                     alts=[["play", "pause"], ["next", "play", "pause", "prev"]]),
         compare=Param("末尾并排附上库里原有的六个图标做对照", False, choices=[False, True]),
         scale=Param("每个图标放大几倍", 4, choices=[3, 4, 6]),
         gap=Param("格子间距（像素）", 24, lo=8, hi=48, step=8),
         **_STYLE,
     ))
def build_sheet(c):
    p = R.palette(c["hue"], "split", c["dark"])
    names = _names(c)
    old = list(base.NAMES) if c["compare"] else []
    k, cell, gap = c["scale"], 24 * c["scale"], c["gap"]
    W, H = gap + (len(names) + len(old)) * (cell + gap), cell + 2 * gap
    body = []
    for i, name in enumerate(names + old):
        x = gap + i * (cell + gap)
        body.append(R.group("cell-" + name,
                            R.rect("box-" + name, x, gap, cell, cell, p["surface"], rx=2 * k), cls="cell"))
        if name in NAMES:
            body.append(glyph_group(name, k, x, gap, p["ink"], c["stroke"] * k))
        else:
            body.append(R.group("s-" + name, base.icon_group(name, 24, p["ink"], c["stroke"]),
                                transform="translate(%s,%s) scale(%s)" % (R.num(x), R.num(gap), R.num(k))))
    return R.doc(W, H, "\n".join(body), title="transport icons",
                 desc="播放控制图标总览：%s%s；圆文法 24 网格，线宽 %s×%s" % (
                     "、".join(names), ("；对照原有：" + "、".join(old)) if old else "", c["stroke"], k), bg=p["bg"])


@gen(id="media.ring", makes="正在播放的圆形进度环：外环按进度 0–100 填一段弧，中间写百分比",
     spec="player.ring.spec.json",
     notes="弧从 12 点顺时针起；progress 是唯一的数据，百分比文字由它生成，是真 <text>。"
           "环的线宽是自己的 weight（默认 8 = 图标线宽 2 ×4 倍），不借用 24 网格的 stroke，"
           "所以这一条没有 stroke 参数。验证器看不到路径数据，弧长本身没有断言级检查——"
           "用它渲染多个进度值肉眼核对。",
     params=dict(
         progress=Param("进度 0–100：外环填充的比例，也是中间的数字", 68, lo=0, hi=100, step=1),
         size=Param("画幅边长（像素），版面按它重算", 120, choices=[96, 120, 160]),
         weight=Param("环的线宽（120 画幅下的像素值）", 8, choices=[6, 8, 10]),
         hue=_STYLE["hue"], dark=_STYLE["dark"],
     ))
def build_ring(c):
    p = R.palette(c["hue"], "split", c["dark"])
    S = c["size"]
    body = R.group("g-ring", ring_parts(S / 2.0, S / 2.0, S, c["progress"], c["weight"], p, "now"))
    return R.doc(S, S, body, title="正在播放 · %d%%" % c["progress"],
                 desc="圆形进度环：半径 %s，线宽 %s，从 12 点顺时针 %s°；中心文字是真实 text" % (
                     R.num(48 * S / 120.0), R.num(c["weight"] * S / 120.0), R.num(3.6 * c["progress"])),
                 bg=p["bg"])


@gen(id="media.kit.sheet", makes="整套播放器素材总览：四个图标并排 + 正在播放进度环，带中文名称",
     spec="player.kit.sheet.spec.json",
     notes="给评审者看整套餐用；图标、环、文字都从同一份 TOKENS 出。"
           "画布随 scale/gap/names 重算，套错 spec 只提示。",
     params=dict(
         progress=Param("进度环的进度 0–100", 68, lo=0, hi=100, step=1),
         names=Param("要并排的图标，按顺序", NAMES[:], content=True,
                     alts=[["play", "pause"], ["next", "play", "pause", "prev"]]),
         scale=Param("每个图标放大几倍", 3, choices=[3, 4, 6]),
         gap=Param("格子间距（像素）", 20, lo=8, hi=48, step=8),
         **_STYLE,
     ))
def build_kit(c):
    p = R.palette(c["hue"], "split", c["dark"])
    names = _names(c)
    k, cell, gap, S = c["scale"], 24 * c["scale"], c["gap"], 120
    row_y = 60
    row_h = max(cell, S)
    W = gap + len(names) * (cell + gap) + S + gap
    H = row_y + row_h + 20 + gap + 8
    # 标题是整套总览里唯一的层级锚点：字号约为名称的 2.5 倍，宽度约占画布 40%
    body = [R.text("t-title", gap, 38, "播放器界面素材", 30, p["ink"],
                   family=R.font_stack(), weight=600, cls="title")]
    for i, name in enumerate(names):
        x = gap + i * (cell + gap)
        y = row_y + (row_h - cell) / 2.0
        body.append(R.group("cell-" + name,
                            R.rect("box-" + name, x, y, cell, cell, p["surface"], rx=2 * k), cls="cell"))
        body.append(glyph_group(name, k, x, y, p["ink"], c["stroke"] * k))
        body.append(R.text("t-label-" + name, x + cell / 2.0, row_y + row_h + 20, LABELS[name], 12,
                           p["mute"], anchor="middle", family=R.font_stack(), cls="label"))
    rx = gap + len(names) * (cell + gap)
    ry = row_y + (row_h - S) / 2.0
    body.append(R.group("g-ring-kit", ring_parts(rx + S / 2.0, ry + S / 2.0, S, c["progress"], 8, p, "kit")))
    body.append(R.text("t-label-ring", rx + S / 2.0, row_y + row_h + 20, LABELS["ring"], 12,
                       p["mute"], anchor="middle", family=R.font_stack(), cls="label"))
    return R.doc(W, H, "\n".join(body), title="播放器界面素材 · 整套总览",
                 desc="四个 24 网格线性图标（线宽 %s×%s）与一个 %d%% 进度环，同一色相 %s" % (
                     c["stroke"], k, c["progress"], c["hue"]), bg=p["bg"])
