#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen.py — 信息图样板（横向条形图）：调用生成器库里的 chart.hbar。数据驱动，没有一处坐标是手摆的。

    python gen.py                                      # → out/infographic.svg
    python "<技能目录>/scripts/forge.py" render out/infographic.svg
    python "<技能目录>/scripts/forge.py" check  out/infographic.svg --spec spec.json

生成器本体在 <技能目录>/forgegen/library/infographic.py。信息图的三条规矩：
  · 标题就是结论：读标题即得到信息，图是证据；
  · 数据 → 标记：刻度用 nice_ticks()（1/2/5 规则），条长按比例，标签由布局算位置；
  · 每个数字带出处：示意性数据直接标 illustration，不冒充测量值。
"""
import os
import sys

SKILL_DIR = "__SKILL_DIR__"                           # 模板占位；forge.py init 会把它替换成技能目录
if not os.path.isdir(os.path.join(SKILL_DIR, "forgegen")):            # 在 examples/<类型>/ 里原地运行时走这里
    SKILL_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not os.path.isdir(os.path.join(SKILL_DIR, "forgegen")):
    raise SystemExit("找不到技能目录：把 gen.py 顶部的 SKILL_DIR 改成 code-image-forge 所在的路径")
sys.path.insert(0, SKILL_DIR)
import forgegen as G  # noqa: E402

CONFIG = dict(
    hue=226, dark=False,
    title="校验环节占了将近三成耗时",
    subtitle="各环节耗时占比 · 按高低排列",
    source="示意数据（illustration），仅用于版式示范 · 2026-11",
    unit="%",
    sort=True,                                        # 排名图按大小排；表现流程/时间顺序时改 False
    highlight=None,                                   # 要强调的那一项的名字；None = 最大的那项
    data=[("接入", 18), ("清洗", 9), ("校验", 27), ("入账", 6), ("对账", 14), ("出表", 11), ("归档", 5)],
)


if __name__ == "__main__":
    G.render("chart.hbar", os.path.join("out", "infographic.svg"), **CONFIG)
    print("✓ %s（%d 项数据；改 CONFIG['data'] 换数据）" % ("out/infographic.svg", len(CONFIG["data"])))
