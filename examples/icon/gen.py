#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen.py — 图标集样板：调用生成器库里的 icon.line（单个）与 icon.sheet（整套总览）。

    python gen.py                                  # → out/icon-<名字>.svg（24×24 各一张）+ out/icons.svg（整套总览）
    python "<技能目录>/scripts/forge.py" check out/icon-lock.svg --spec spec.json
    python "<技能目录>/scripts/forge.py" check out/icons.svg --spec spec.sheet.json
    python "<技能目录>/scripts/forge.py" render out/icons.svg
    python "<技能目录>/scripts/forge.py" view out/icons.png --thumb 352x68   # 缩到实际显示尺寸看还认不认得出

生成器本体在 <技能目录>/forgegen/library/icon.py（圆文法：半径只能取 8 / 4 / 2 / 1，线宽等于某个合法半径）。
同一套规则出一整套图标，"像一家人"是规则自带的，不靠事后对齐。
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
    stroke=2,                                        # 线宽：本身就是合法半径
    hue=226, dark=False,
    names=["lock", "alert", "eye", "key", "nodes", "check"],
    scale=4, gap=24,                                 # 总览图里每个图标放大几倍、间距多少
)


if __name__ == "__main__":
    os.makedirs("out", exist_ok=True)
    for name in CONFIG["names"]:
        G.render("icon.line", os.path.join("out", "icon-%s.svg" % name), glyph=name,
                 **{k: v for k, v in CONFIG.items() if k in ("stroke", "hue", "dark")})
    G.render("icon.sheet", os.path.join("out", "icons.svg"), **CONFIG)
    print("✓ out/icon-{%s}.svg + out/icons.svg（%d 个图标，24 网格，线宽 %s）" % (",".join(CONFIG["names"]), len(CONFIG["names"]), CONFIG["stroke"]))
