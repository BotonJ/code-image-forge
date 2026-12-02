#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen.py — 海报生成器模板。要改内容只动 CONFIG，不用动下面的代码。

    python gen.py                                        # → out/poster.svg
    python gen.py --seed 3 --out out/seed-3.svg          # 换种子出一张；一份生成器出一个系列
    python "<技能目录>/scripts/forge.py" render out/poster.svg
    python "<技能目录>/scripts/forge.py" check  out/poster.svg --spec spec.json

三段式：
  TOKENS  配色与字号，集中在一处（配色由 recipes.palette 生成，对比度有保证）
  LAYOUT  由种子选骨架；先量文字块的高度、再给画面留位——放不下在构造上就不可能
  ART     程序化画面（等值线 / Truchet / 点阵场），几十行程序替代一张纹理图

同一种子必得同一文件；换种子换的是骨架、画面、密度，不只是换颜色。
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
    seed=7,
    W=1200, H=1600,
    hue=226, scheme="split", dark=False,            # 一个色相 + 一种配色关系 → 全部角色色
    kicker="PROCEDURAL DESIGN · WORKSHOP",
    title=["短程序", "长画面"],
    subtitle="用代码生成可编辑的视觉素材：一次写对，改一个数就换一张",
    lines=["12.20 周六 14:00 — 17:00", "创客空间 3F · 十人小班", "带一台电脑，空手来也行"],
    footer="免费参加 · 位子有限",
)

FOOT = 64                                             # 页脚带的高度：文字块必须停在它上面


# ------------------------------------------------------------------ 1) TOKENS
def tokens(c):
    p = R.palette(c["hue"], c["scheme"], c["dark"])
    t = dict(W=c["W"], H=c["H"], pad=R.snap(c["W"] * 0.06, 8), font=R.font_stack(),
             sz_title=200, sz_sub=44, sz_kicker=24, sz_line=36, sz_footer=28)
    t.update(p)
    return t


# ------------------------------------------------------------------ 3) ART
def art_contour(x, y, w, h, T, seed, levels=7, cols=72, rows=96):
    """噪声场 → 等值线：最短的"有机形状"程序。每三条用强调色。"""
    per = R.rng(seed, "contour").choice([(2, 3), (3, 3), (3, 4), (4, 4)])
    F = R.field(cols, rows, lambda u, v: R.fbm(u * per[0], v * per[1], 4, 0.55, 2.0, seed))
    fx = lambda i: x + i * w / (cols - 1)
    fy = lambda j: y + j * h / (rows - 1)
    out = []
    for n in range(1, levels + 1):
        acc = n % 3 == 0
        out.append(R.path("contour-%d" % n, R.segs_path(R.contours(F, n / (levels + 1.0), fx, fy)),
                          stroke=T["accent"] if acc else T["ink"], sw=4 if acc else 2.5, opacity=0.92))
    return "".join(out)


def art_truchet(x, y, w, h, T, seed):
    """Truchet 弧线：每格随机取向，跨格连成长曲线。格子大小由种子定。"""
    cell = R.rng(seed, "truchet").choice([56, 72, 88, 104])
    cols, rows = int(round(w / cell)), int(round(h / cell))
    return R.path("truchet", R.truchet(x, y, cols * cell, rows * cell, cell, seed), stroke=T["ink"], sw=6, opacity=0.9)


def art_dots(x, y, w, h, T, seed):
    """点阵场：半径由噪声调制，整场一条 path。"""
    cols = R.rng(seed, "dots").choice([18, 24, 30])
    rows = int(round(cols * h / w))
    return R.path("dots", R.dot_field(x, y, w, h, cols, rows,
                                      lambda u, v, cx, cy: 2 + 12 * R.fbm(u * 3, v * 3, 3, 0.5, 2.0, seed)), fill=T["accent"])


ARTS = {"contour": art_contour, "truchet": art_truchet, "dots": art_dots}


# ------------------------------------------------------------------ 2) LAYOUT
def block_height(T, c, w, title_size):
    """文字块的高度：先量后放。"""
    sub = R.wrap(c["subtitle"], w, T["sz_sub"], max_lines=3)
    return (T["sz_kicker"] + 64
            + title_size * 0.86 + (len(c["title"]) - 1) * title_size * 1.06
            + 56 + T["sz_sub"] + (len(sub) - 1) * T["sz_sub"] * 1.6
            + 72 + T["sz_line"] + (len(c["lines"]) - 1) * T["sz_line"] * 1.8)


def fit_title(T, c, w, avail_h, start=200, floor=96, step=4):
    """标题字号同时受宽度和高度约束：既要放得下宽，也要放得下高。"""
    size = R.fit_size(c["title"], w, start, floor=floor, step=step, weight=700, tracking=-2)
    while size > floor and block_height(T, c, w, size) > avail_h:
        size -= step
    return size


def text_block(T, c, x, y, w, avail_h, anchor="start", panel=False):
    """从 y 开始向下排：小标 → 标题 → 副标题 → 信息行。返回 (SVG, 底部 y)。
    字号由可用宽度与高度反推，折行交给 wrap()——不心算任何字宽。"""
    y0 = y
    out = []
    mid = "middle" if anchor == "middle" else "start"
    size = fit_title(T, c, w, avail_h)
    out.append(R.text("t-kicker", x, y + T["sz_kicker"], c["kicker"], T["sz_kicker"], T["accent"], anchor=mid, family=T["font"], tracking=4))
    y += T["sz_kicker"] + 64
    for i, ln in enumerate(c["title"]):
        out.append(R.text("t-title-%d" % (i + 1), x, y + size * 0.86 + i * size * 1.06, ln, size, T["ink"],
                          anchor=mid, family=T["font"], weight="700", tracking=-2))
    y += size * 0.86 + (len(c["title"]) - 1) * size * 1.06 + 56
    sub = R.wrap(c["subtitle"], w, T["sz_sub"], max_lines=3)
    for i, ln in enumerate(sub):
        out.append(R.text("t-sub-%d" % (i + 1), x, y + T["sz_sub"] + i * T["sz_sub"] * 1.6, ln, T["sz_sub"], T["mute"], anchor=mid, family=T["font"]))
    y += T["sz_sub"] + (len(sub) - 1) * T["sz_sub"] * 1.6 + 72
    for i, ln in enumerate(c["lines"]):
        out.append(R.text("t-info-%d" % (i + 1), x, y + T["sz_line"] + i * T["sz_line"] * 1.8, ln, T["sz_line"], T["ink"], anchor=mid, family=T["font"]))
    y += T["sz_line"] + (len(c["lines"]) - 1) * T["sz_line"] * 1.8
    assert y <= y0 + avail_h + 1, "文字块放不下（%d > %d）" % (y - y0, avail_h)
    group = R.group("g-text", "".join(out))
    if panel:                                        # 文字坐在实色面板上：面板就是对比度的保证
        return R.rect("panel", x - 48, y0 - 40, w + 96, (y - y0) + 40 + FOOT + 20, T["surface"], rx=24) + group, y
    return group, y


def build(c):
    T = tokens(c)
    W, H, p = T["W"], T["H"], T["pad"]
    r = R.rng(c["seed"], "layout")
    art_name = R.rng(c["seed"], "art").choice(sorted(ARTS))     # desc 里写名字：函数的 repr 带内存地址，同一个种子两次运行文件就不一样了
    skel, art = c["seed"] % 4, ARTS[art_name]
    bottom, wide = H - p - FOOT, W - 2 * p            # 文字块的底线、满宽
    body = []

    if skel == 0:                                    # A 左文右图：页脚跟着左栏
        colw = 560
        block, _ = text_block(T, c, p, p, colw, bottom - p)
        body.append(R.group("g-art", art(p + colw + 48, p, W - p - (p + colw + 48), H - 2 * p, T, c["seed"])))
        body.append(block)
        foot = R.text("t-footer", p, H - p, c["footer"], T["sz_footer"], T["ink"], family=T["font"], weight="600")
    elif skel == 1:                                  # B 上图下文：画面满宽出血，高度 = 画布减文字块
        top = int(bottom - 72 - block_height(T, c, wide, 200))
        if top < int(H * 0.22):                      # 连 22% 高的画面带都留不出 → 缩标题
            top = int(H * 0.22)
        size = fit_title(T, c, wide, bottom - (top + 72))
        top = min(top, int(H * 0.46))
        body.append(R.group("g-art", art(0, 0, W, top, T, c["seed"])))
        block, _ = text_block(T, c, p, top + 72, wide, bottom - (top + 72))
        body.append(block)
        foot = R.text("t-footer", W / 2, H - p, c["footer"], T["sz_footer"], T["ink"], anchor="middle", family=T["font"], weight="600")
    elif skel == 2:                                  # C 满底图 + 实色面板承载全部文字
        body.append(R.group("g-bg-art", art(0, 0, W, H, T, c["seed"])))
        size = fit_title(T, c, wide, 1e9)
        top = max(int(H * 0.26), int(bottom - block_height(T, c, wide, size) - 64))
        block, _ = text_block(T, c, p, top + 64, wide, bottom - (top + 64), panel=True)
        body.append(block)
        foot = R.text("t-footer", W / 2, H - p, c["footer"], T["sz_footer"], T["ink"], anchor="middle", family=T["font"], weight="600")
    else:                                            # D 中轴：画面取剩余空间的正方形，文字居中在下
        side = r.choice([96, 128, 160])
        size = fit_title(T, c, wide, 1e9)
        while size > 96 and min(wide - side, bottom - (p + 64) - block_height(T, c, wide, size)) < 480:
            size -= 8
        sq = min(wide - side, bottom - (p + 64) - block_height(T, c, wide, size))
        body.append(R.group("g-art", art(p + side / 2, p, sq, sq, T, c["seed"])))
        block, _ = text_block(T, c, W / 2, p + sq + 64, wide, bottom - (p + sq + 64), anchor="middle")
        body.append(block)
        foot = R.text("t-footer", W / 2, H - p, c["footer"], T["sz_footer"], T["ink"], anchor="middle", family=T["font"], weight="600")

    desc = "海报 · 骨架 %s · 画面 %s · 色相 %s · 种子 %s" % ("ABCD"[skel], art_name, c["hue"], c["seed"])
    return R.doc(W, H, "\n".join(body + [foot]), title=c["title"][0] + c["title"][1], desc=desc, bg=T["bg"])


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="海报生成器：不改代码就能换种子、换输出位置")
    ap.add_argument("--seed", type=int, help="种子（不写用 CONFIG['seed']）：换的是骨架、画面、密度")
    ap.add_argument("--out", default="out/poster.svg", help="输出 SVG（默认 out/poster.svg）")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(build(CONFIG if a.seed is None else dict(CONFIG, seed=a.seed)))
    print("✓ %s（种子 %s；换种子：--seed N 或改 CONFIG['seed']）" % (a.out, a.seed if a.seed is not None else CONFIG["seed"]))
