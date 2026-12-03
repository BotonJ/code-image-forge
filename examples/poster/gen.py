#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen.py — 海报样板：调用生成器库里的 poster.vertical。要改内容只动 CONFIG，不用动下面的代码。

    python gen.py                                        # → out/poster.svg
    python gen.py --seed 3 --out out/seed-3.svg          # 换种子出一张；一份生成器出一个系列
    python "<技能目录>/scripts/forge.py" render out/poster.svg
    python "<技能目录>/scripts/forge.py" check  out/poster.svg --spec spec.json

生成器本体在 <技能目录>/forgegen/library/poster.py：TOKENS（配色与字阶）→ LAYOUT（种子选骨架，先量文字块再给画面留位）
→ ART（程序化画面）。想看生成器怎么写，读那一个文件；这里只是用法。
同一种子必得同一文件；换种子换的是骨架、画面、密度，不只是换颜色。
"""
import argparse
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
    seed=7,
    hue=226, dark=False,                            # 一个色相 → 全部角色色
    kicker="PROCEDURAL DESIGN · WORKSHOP",
    title=["短程序", "长画面"],
    subtitle="用代码生成可编辑的视觉素材：一次写对，改一个数就换一张",
    lines=["12.20 周六 14:00 — 17:00", "创客空间 3F · 十人小班", "带一台电脑，空手来也行"],
    footer="免费参加 · 位子有限",
)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="海报样板：不改代码就能换种子、换输出位置")
    ap.add_argument("--seed", type=int, help="种子（不写用 CONFIG['seed']）：换的是骨架、画面、密度")
    ap.add_argument("--out", default="out/poster.svg", help="输出 SVG（默认 out/poster.svg）")
    a = ap.parse_args()
    seed = a.seed if a.seed is not None else CONFIG["seed"]
    G.render("poster.vertical", a.out, **dict(CONFIG, seed=seed))
    print("✓ %s（种子 %s；换种子：--seed N 或改 CONFIG['seed']）" % (a.out, seed))
