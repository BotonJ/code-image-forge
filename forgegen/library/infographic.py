#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
横向条形图（排名 / 占比）。数据驱动，没有一处坐标是手摆的。尺寸全部取自画幅令牌（tokens），条形图共用的
标题区、刻度、网格在 chart.py 里没有单独成条目的那几段函数——chart.grouped_hbar 也用它们。信息图的三条规矩：
  · 标题就是结论：读标题即得到信息，图是证据；
  · 数据 → 标记：刻度用 nice_ticks()（1/2/5 规则），条长按比例，标签由布局算位置；
  · 每个数字带出处：示意性数据直接标 illustration，不冒充测量值。
"""
from forgegen import gen, Param
import recipes as R

GAPS = dict(head=1.39, sub_top=1.92, source=1.28, axis=1.07, label=1.28, right=2.93, lab_min=4.8, bar_max=1.5, ingroup=0.11, row=0.56)
"""条形图的间距与几何：单位 u 的倍数（除 row 是行高的比例）。标准画幅 1200×900 时 u = 37.5，
就是 52 / 72 / 48 / 40 / 48 / 110 / 180 / 56 / 4。"""


def tokens(c, floor=18):
    """画幅令牌 + 互补配色。floor 与 spec 的 font_min 一致。"""
    W, H = c["size"]
    F = R.frame(W, H, floor=floor)
    t = F.tokens()
    t["px"] = F.px
    g = dict((k, int(round(v * t["u"]))) for k, v in GAPS.items())
    g["row"] = GAPS["row"]
    t["g"] = g
    t.update(R.palette(c["hue"], "complement", c["dark"]))
    t["font"] = R.font_stack()
    return t


def header(T, c):
    """标题区：标题字号由宽度反推，下面一行副标题。返回 (图元, 标题区底部的 y)。"""
    W, m, g, font = T["W"], T["margin"], T["g"], T["font"]
    size = R.fit_size([c["title"]], W - 2 * m, T["px"](1.5), floor=T["px"](0.85), weight=700)     # 标题区：字号由宽度反推
    el = [R.text("t-title", m, m + size * 0.86, c["title"], size, T["ink"], family=font, weight="700"),
          R.text("t-sub", m, m + size * 0.86 + g["head"], c["subtitle"], T["sz_label"], T["mute"], family=font)]
    return el, m + size * 0.86 + g["head"] + g["sub_top"], m + size * 0.86 + g["head"]       # (图元, 图表区顶, 副标题的基线)


@gen(id="chart.hbar", makes="横向条形图：若干类目按大小排列，一项高亮；标题是结论，底部有出处行",
     spec="infographic.spec.json",
     notes="类目 2–8 个、每个数值不小于 0。条形从 0 起，长度与数值成比例。要分组对比或折线，这个不够用。",
     params=dict(
         data=Param("类目与数值：[(名字, 数值), …]", [("接入", 18), ("清洗", 9), ("校验", 27), ("入账", 6), ("对账", 14), ("出表", 11), ("归档", 5)],
                    content=True,
                    alts=[[("基础设施", 31), ("研发", 22), ("运维", 17), ("市场", 9), ("培训", 4)],
                          [("一月", 12), ("二月", 19), ("三月", 8)]]),
         title=Param("标题：一句结论，不是主题名", "校验环节占了将近三成耗时", content=True,
                     alts=["基础设施吃掉了三成预算", "前三个月合计 39 件"]),
         subtitle=Param("副标题：说明比的是什么", "各环节耗时占比 · 按高低排列", content=True,
                        alts=["各项预算占比 · 按高低排列"]),
         source=Param("出处行：数据从哪来；示意数据要标明", "示意数据（illustration），仅用于版式示范 · 2026-11", content=True,
                      alts=["示意数据（illustration）"]),
         unit=Param("数值的单位，任意文字，跟在刻度与数值后面", "%", content=True, alts=["万", "件", "小时", "次"]),
         sort=Param("按数值大小排列；表现流程或时间顺序时关掉", True, choices=[True, False]),
         highlight=Param("要高亮的那一项的名字；None 表示最大的那项", None, content=True, alts=["对账"]),
         hue=Param("色相 0–360", 226, lo=0, hi=359),
         dark=Param("深色底", False, choices=[False, True]),
         size=Param("画幅：宽、高（像素）。高不能超过宽的 3/4 再多——缩到 600×450 时刻度字会小于 7px；字号与间距随画幅缩放", [1200, 900],
                    choices=[[1200, 900], [1080, 1080], [1600, 900]]),
     ))
def build(c):
    W, H, T = c["size"][0], c["size"][1], tokens(c)
    p, g, font = T, T["g"], T["font"]
    m = T["margin"]
    rows = sorted(c["data"], key=lambda d: -d[1]) if c["sort"] else list(c["data"])
    hi = c["highlight"] or rows[0][0]
    body, top = [], None

    # ---- 标题区
    head, top, _ = header(T, c)
    body += head
    bottom = H - m - g["source"]                      # 底部留给来源行
    axis_y = bottom - g["axis"]

    # ---- 图表区：刻度、网格、坐标轴全部算出来
    lab_w = max(g["lab_min"], max(R.text_width(n, T["sz_label"]) for n, _ in rows) + g["label"])   # 类目列：先量最长的名字，再定条形从哪开始
    x0, x1 = m + lab_w, W - m - g["right"]            # 右侧留给数值标签
    ticks, vmax = R.nice_ticks(max(v for _, v in rows), 4)
    sx = lambda v: x0 + (x1 - x0) * v / float(vmax)
    n, row_h = len(rows), (axis_y - top) / float(len(rows))
    for k, t in enumerate(ticks):
        x = sx(t)
        body.append(R.line("grid-%d" % k, x, top - 16, x, axis_y, p["hair"], 2))
        body.append(R.text("tick-%d" % k, x, axis_y + 22, R.fmt_num(t) + c["unit"], T["sz_tick"], p["mute"], anchor="middle", family=font, cls="tick"))
    body.append(R.line("axis", x0, axis_y, x1, axis_y, p["ink"], 3))

    for i, (name, v) in enumerate(rows):
        cy = top + (i + 0.5) * row_h
        bh = min(g["bar_max"], row_h * g["row"])
        on = name == hi
        col = p["accent"] if on else p["ink"]
        body.append(R.text("lab-%d" % i, x0 - 24, cy, name, T["sz_label"], p["ink"], anchor="end", family=font, cls="lab", baseline="central"))
        body.append(R.rect("bar-%d" % i, x0, R.snap(cy - bh / 2, 0.5), max(2.0, sx(v) - x0), bh, col, rx=4, cls="bar"))
        body.append(R.text("val-%d" % i, sx(v) + 16, cy, R.fmt_num(v) + c["unit"], T["sz_value"], col, family=font,
                           weight="700" if on else None, cls="val", baseline="central"))

    body.append(R.text("t-source", m, H - m, c["source"], T["sz_tick"], p["mute"], family=font))
    return R.doc(W, H, "\n".join(body), title=c["title"], desc="信息图 · %d 项 · 轴最大值 %s · 色相 %s" % (n, R.fmt_num(vmax), c["hue"]), bg=p["bg"])
