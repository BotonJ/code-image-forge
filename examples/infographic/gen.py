#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen.py — 信息图生成器模板（横向条形图： rankings / 占比）。数据驱动，没有一处坐标是手摆的。

    python gen.py                                      # → out/infographic.svg
    python "<技能目录>/scripts/forge.py" render out/infographic.svg
    python "<技能目录>/scripts/forge.py" check  out/infographic.svg --spec spec.json

信息图的三条规矩：
  · 标题就是结论：读标题即得到信息，图是证据；
  · 数据 → 标记：刻度用 nice_ticks()（1/2/5 规则），条长按比例，标签由布局算位置；
  · 每个数字带出处：示意性数据直接标 illustration，不冒充测量值。
"""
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
    W=1200, H=900,
    hue=226, scheme="complement", dark=False,
    title="校验环节占了将近三成耗时",
    subtitle="各环节耗时占比 · 按高低排列",
    source="示意数据（illustration），仅用于版式示范 · 2026-11",
    unit="%",
    sort=True,                                        # 排名图按大小排；表现流程/时间顺序时改 False
    highlight=None,                                   # 要强调的那一项的名字；None = 最大的那项
    data=[("接入", 18), ("清洗", 9), ("校验", 27), ("入账", 6), ("对账", 14), ("出表", 11), ("归档", 5)],
)


def build(c):
    p = R.palette(c["hue"], c["scheme"], c["dark"])
    W, H, m, font = c["W"], c["H"], R.snap(c["W"] * 0.06, 8), R.font_stack()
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
    x0, x1 = m + 180, W - m - 110                     # 左侧标签列 180；右侧 110 留给数值标签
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


if __name__ == "__main__":
    os.makedirs("out", exist_ok=True)
    path = os.path.join("out", "infographic.svg")
    with open(path, "w", encoding="utf-8") as f:
        f.write(build(CONFIG))
    print("✓ %s（%d 项数据；改 CONFIG['data'] 换数据）" % (path.replace("\\", "/"), len(CONFIG["data"])))
