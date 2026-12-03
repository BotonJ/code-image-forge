#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
横向条形图（排名 / 占比）。数据驱动，没有一处坐标是手摆的。信息图的三条规矩：
  · 标题就是结论：读标题即得到信息，图是证据；
  · 数据 → 标记：刻度用 nice_ticks()（1/2/5 规则），条长按比例，标签由布局算位置；
  · 每个数字带出处：示意性数据直接标 illustration，不冒充测量值。
"""
from forgegen import gen, Param
import recipes as R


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
         unit=Param("数值的单位，跟在刻度与数值后面", "%", choices=["%", "万", "件"]),
         sort=Param("按数值大小排列；表现流程或时间顺序时关掉", True, choices=[True, False]),
         highlight=Param("要高亮的那一项的名字；None 表示最大的那项", None, content=True, alts=["对账"]),
         hue=Param("色相 0–360", 226, lo=0, hi=359),
         dark=Param("深色底", False, choices=[False, True]),
         size=Param("画幅：宽、高（像素）。高不能超过宽的 3/4 再多——缩到 600×450 时刻度字会小于 7px", [1200, 900],
                    choices=[[1200, 900], [1080, 1080], [1600, 900]]),
     ))
def build(c):
    W, H = c["size"]
    p = R.palette(c["hue"], "complement", c["dark"])
    m, font = R.snap(W * 0.06, 8), R.font_stack()
    rows = sorted(c["data"], key=lambda d: -d[1]) if c["sort"] else list(c["data"])
    hi = c["highlight"] or rows[0][0]
    body = []

    # ---- 标题区：标题字号由宽度反推
    size = R.fit_size([c["title"]], W - 2 * m, 56, floor=32, weight=700)
    body.append(R.text("t-title", m, m + size * 0.86, c["title"], size, p["ink"], family=font, weight="700"))
    body.append(R.text("t-sub", m, m + size * 0.86 + 52, c["subtitle"], 28, p["mute"], family=font))
    top = m + size * 0.86 + 52 + 72
    bottom = H - m - 48                               # 底部留给来源行
    axis_y = bottom - 40

    # ---- 图表区：刻度、网格、坐标轴全部算出来
    lab_w = max(180, max(R.text_width(n, 28) for n, _ in rows) + 48)   # 类目列：先量最长的名字，再定条形从哪开始
    x0, x1 = m + lab_w, W - m - 110                   # 右侧 110 留给数值标签
    ticks, vmax = R.nice_ticks(max(v for _, v in rows), 4)
    sx = lambda v: x0 + (x1 - x0) * v / float(vmax)
    n, row_h = len(rows), (axis_y - top) / float(len(rows))
    for k, t in enumerate(ticks):
        x = sx(t)
        body.append(R.line("grid-%d" % k, x, top - 16, x, axis_y, p["hair"], 2))
        body.append(R.text("tick-%d" % k, x, axis_y + 22, R.fmt_num(t) + c["unit"], 20, p["mute"], anchor="middle", family=font, cls="tick"))
    body.append(R.line("axis", x0, axis_y, x1, axis_y, p["ink"], 3))

    for i, (name, v) in enumerate(rows):
        cy = top + (i + 0.5) * row_h
        bh = min(56, row_h * 0.56)
        on = name == hi
        col = p["accent"] if on else p["ink"]
        body.append(R.text("lab-%d" % i, x0 - 24, cy, name, 28, p["ink"], anchor="end", family=font, cls="lab", baseline="central"))
        body.append(R.rect("bar-%d" % i, x0, R.snap(cy - bh / 2, 0.5), max(2.0, sx(v) - x0), bh, col, rx=4, cls="bar"))
        body.append(R.text("val-%d" % i, sx(v) + 16, cy, R.fmt_num(v) + c["unit"], 28, col, family=font,
                           weight="700" if on else None, cls="val", baseline="central"))

    body.append(R.text("t-source", m, H - m, c["source"], 20, p["mute"], family=font))
    return R.doc(W, H, "\n".join(body), title=c["title"], desc="信息图 · %d 项 · 轴最大值 %s · 色相 %s" % (n, R.fmt_num(vmax), c["hue"]), bg=p["bg"])
