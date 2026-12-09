#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
分组横向条形图：每个类目并排若干根条，对比若干系列；图例在副标题那一行。
刻度、网格、标题区、类目列宽都与 chart.hbar 共用（infographic.py 的 header 与 tokens）——
那里是一根条一个类目，这里是每组几根。
"""
from forgegen import gen, Param
from forgegen.library.infographic import tokens, header
import recipes as R


@gen(id="chart.grouped_hbar", makes="分组横向条形图：每个类目并排两到四根条，对比若干系列（本期对上期、方案 A 对 B）；右上角图例",
     spec="chart.grouped_hbar.spec.json",
     notes="类目 2–8 个、系列 2–4 个；每个数值不小于 0。条形从 0 起，长度与数值成比例，条尾标数值。"
           "只有一个系列时用 chart.hbar（它有单根条的高亮）。扫参只覆盖两个系列的情形。",
     params=dict(
         data=Param("类目与各系列的数值：[(名字, [系列 1 的值, 系列 2 的值, …]), …]",
                    [("平台组", [12, 9]), ("算法组", [18, 14]), ("前端组", [7, 10])], content=True,
                    alts=[[("一月", [31, 40]), ("二月", [22, 19]), ("三月", [17, 25])],
                          [("门店 A", [120, 98]), ("门店 B", [86, 91]), ("门店 C", [64, 70]), ("门店 D", [45, 52])]]),
         series=Param("系列名，顺序与数值一一对应；不够的长动补成「系列 N」", ["上季度", "下季度"], content=True,
                      alts=["本期", "上期"]),
         title=Param("标题：一句结论，不是主题名", "三个组里两个缺陷数下降，前端组反升", content=True,
                     alts=["二月起每一家的客流都在回升"]),
         subtitle=Param("副标题：说明比的是什么", "各小组缺陷数 · 上季度对下季度", content=True, alts=["四家门店客流对比"]),
         source=Param("出处行：数据从哪来；示意数据要标明", "示意数据（illustration），非真实统计", content=True),
         unit=Param("数值的单位，任意文字，跟在刻度与数值后面", "个", content=True, alts="人"),
         hue=Param("色相 0–360", 226, lo=0, hi=359),
         dark=Param("深色底", False, choices=[False, True]),
         size=Param("画幅：宽、高（像素）；字号与间距随画幅缩放。只出横版——每组并排几根条，竖版的图区放不下", [1600, 900], choices=[[1600, 900], [1200, 900]]),
     ))
def build(c):
    W, H, T = c["size"][0], c["size"][1], tokens(c)
    p, g, font = T, T["g"], T["font"]
    m = T["margin"]
    rows = c["data"]
    n = len(rows[0][1])
    names = [c["series"][i] if i < len(c["series"]) else "系列 %d" % (i + 1) for i in range(n)]
    cols = [p["ink"], p["accent"], p["mute"], p["accent2"]][:n]
    head, top, sub_y = header(T, c)
    body = list(head)

    lab_w = max(g["lab_min"], max(R.text_width(name, T["sz_label"]) for name, _ in rows) + g["label"])   # 类目列：先量最长的名字
    x0, x1 = m + lab_w, W - m - g["right"]
    ticks, vmax = R.nice_ticks(max(max(v) for _, v in rows), 4)
    sx = lambda v: x0 + (x1 - x0) * v / float(vmax)
    axis_y = H - m - g["source"] - g["axis"]
    for k, t in enumerate(ticks):
        body.append(R.line("grid-%d" % k, sx(t), top - 16, sx(t), axis_y, p["hair"], 2))
        body.append(R.text("tick-%d" % k, sx(t), axis_y + 22, R.fmt_num(t) + c["unit"], T["sz_tick"], p["mute"], anchor="middle", family=font, cls="tick"))
    body.append(R.line("axis", x0, axis_y, x1, axis_y, p["ink"], 3))

    row_h = (axis_y - top) / float(len(rows))
    bh, bgap = min(g["bar_max"], row_h * 0.8 / n), g["ingroup"]                 # 每根条的厚度与组内间隙，由行高反推
    for i, (name, vals) in enumerate(rows):
        cy = top + (i + 0.5) * row_h
        gh = n * bh + (n - 1) * bgap
        body.append(R.text("lab-%d" % i, x0 - 24, cy, name, T["sz_label"], p["ink"], anchor="end", family=font, cls="lab", baseline="central"))
        for j, v in enumerate(vals[:n]):
            y = R.snap(cy - gh / 2 + j * (bh + bgap), 0.5)
            body.append(R.rect("s%d-%d" % (j, i), x0, y, max(2.0, sx(v) - x0), bh, cols[j], rx=4, cls="bar s%d" % j))
            body.append(R.text("v%d-%d" % (j, i), sx(v) + 16, y + bh / 2, R.fmt_num(v) + c["unit"], T["sz_tick"], p["ink"],
                               family=font, cls="val", baseline="central"))     # 条尾数值：两根条的差距不用数网格线
    for i in range(len(rows) - 1):                                             # 组与组之间一条细线：分得出哪几根是一组
        yy = top + (i + 1) * row_h
        body.append(R.line("sep-%d" % i, x0, yy, x1, yy, p["hair"], 2))

    leg, x = [], W - m                                                   # 图例：在副标题那一行，从右往左排
    for j in reversed(range(n)):
        x -= R.text_width(names[j], T["sz_tick"]) + 44
        leg.append(R.rect("swatch-%d" % j, x, sub_y - 16, 16, 16, cols[j], rx=3))
        leg.append(R.text("t-leg-%d" % j, x + 24, sub_y, names[j], T["sz_tick"], p["ink"], family=font, cls="leg"))
    body.append(R.group("g-legend", "".join(leg)))

    body.append(R.text("t-source", m, H - m, c["source"], T["sz_tick"], p["mute"], family=font))
    return R.doc(W, H, "\n".join(body), title=c["title"],
                 desc="分组条形图 · %d 个类目 × %d 个系列 · 轴最大值 %s · 色相 %s" % (len(rows), n, R.fmt_num(vmax), c["hue"]), bg=p["bg"])
