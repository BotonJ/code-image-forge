#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen.py — 无缝纹理 / 图案底纹样板：调用生成器库里的 texture.tile。

    python gen.py                                      # → out/tile.svg（CONFIG['style'] 选画面）
    python "<技能目录>/scripts/forge.py" render out/tile.svg
    python "<技能目录>/scripts/forge.py" tiletest out/tile.png      # 无缝检测 + 2×2 平铺预览
    python "<技能目录>/scripts/forge.py" stats out/tile.png          # 墨量：上面压字够不够干净

生成器本体在 <技能目录>/forgegen/library/texture.py。无缝靠构造保证，不靠事后修：噪声一律传 period，
格点按周期取模，左右边、上下边天然相等。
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
    seed=7,
    S=600,                                           # 瓦片边长（像素）
    style="halftone",                                # halftone | contour | truchet | lines
    hue=226, dark=False,
    period=3,                                        # 噪声周期：在一个瓦片里起伏几次
)


if __name__ == "__main__":
    G.render("texture.tile", os.path.join("out", "tile.svg"), **CONFIG)
    print("✓ %s（画面 %s；其它画面：%s）" % ("out/tile.svg", CONFIG["style"], " / ".join(s for s in ("contour", "truchet", "lines", "halftone") if s != CONFIG["style"])))
