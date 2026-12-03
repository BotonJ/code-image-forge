#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
海报：竖版活动海报。三段式——TOKENS（配色与字阶）→ LAYOUT（种子选骨架，先量文字块再给画面留位）→ ART（程序化画面）。
内容参数是文字；风格与结构参数是种子、色相、配色关系、明暗、画幅。
"""
from forgegen import gen, Param
import recipes as R

FOOT = 64                                             # 页脚带的高度：文字块必须停在它上面


# ------------------------------------------------------------------ 1) TOKENS
def tokens(c):
    p = R.palette(c["hue"], "split", c["dark"])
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


@gen(id="poster.vertical", makes="竖版活动海报：小标、大标题、副标题、信息行、页脚，配程序化画面",
     spec="poster.spec.json",
     notes="标题最多两行，每行 2–6 个汉字最稳；信息行 2–3 行。四种骨架与三种画面由种子选，换种子看 `sheet`。",
     params=dict(
         seed=Param("种子：选骨架（左文右图 / 上图下文 / 满底图 / 中轴）、画面（等值线 / Truchet / 点阵）与密度", 7, lo=1, hi=9999),
         hue=Param("色相 0–360：全部角色色由它生成，对比度有保证", 226, lo=0, hi=359),
         dark=Param("深色底", False, choices=[False, True]),
         size=Param("画幅：宽、高（像素）", [1200, 1600], choices=[[1200, 1600], [1080, 1440], [1000, 1414]]),
         kicker=Param("小标：一行，别超过 20 个字符", "PROCEDURAL DESIGN · WORKSHOP", content=True,
                      alts=["开源工作坊 · 第三期", "CODE × DESIGN"]),
         title=Param("标题：每行一项，1–2 行", ["短程序", "长画面"], content=True,
                     alts=[["代码即画笔"], ["周末", "工作坊"], ["用程序", "画出素材"]]),
         subtitle=Param("副标题：按宽度自动折行，最多 3 行", "用代码生成可编辑的视觉素材：一次写对，改一个数就换一张", content=True,
                        alts=["从零开始：写出你的第一个图形生成器", "图标、海报、纹理，都从几十行代码开始"]),
         lines=Param("信息行：时间、地点、带什么，每行一项", ["12.20 周六 14:00 — 17:00", "创客空间 3F · 十人小班", "带一台电脑，空手来也行"],
                     content=True, alts=[["11.02 周日 10:00", "线上 · 免费参加"]]),
         footer=Param("页脚：一句话", "免费参加 · 位子有限", content=True, alts=["报名请戳阅读原文"]),
     ))
def build(c):
    c = dict(c, W=c["size"][0], H=c["size"][1])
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
    return R.doc(W, H, "\n".join(body + [foot]), title="".join(c["title"]), desc=desc, bg=T["bg"])
