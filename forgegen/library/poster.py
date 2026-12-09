#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
海报：竖版活动海报。三段式——TOKENS（配色与字阶）→ LAYOUT（种子选骨架，先量文字块再给画面留位）→ ART（程序化画面）。
内容参数是文字；风格与结构参数是种子、色相、配色关系、明暗、画幅。
"""
from forgegen import gen, Param
import recipes as R

# ------------------------------------------------------------------ 1) TOKENS
def tokens(c, scheme="split", floor=24):
    """画幅令牌（recipes.Frame）+ 配色 + 字体栈。尺寸全部由画幅推导，这里没有一个裸数；
    floor 是这张图最小的字号，与 spec 的 font_min 一致。"""
    W, H = c.get("W") or c["size"][0], c.get("H") or c["size"][1]
    F = R.frame(W, H, floor=floor)
    t = F.tokens()
    t["px"] = F.px                                   # 「k 个单位是多少像素」：条目里要用不在字阶里的尺寸就走它
    t["foot_band"] = int(round(t["sz_footer"] * 2.3))   # 页脚带：文字块必须停在它上面。页脚字号的 2.3 倍，页脚才不像最后一行信息行
    t.update(R.palette(c["hue"], c.get("scheme", scheme), c["dark"]))
    t["font"] = R.font_stack()
    #    小标用强调色。强调色只保证 3.0（大字的标准）：小标不到 24px 就按正文的 4.5 再抬一次
    t["kicker"] = R.rgb_to_hex(R.ensure_contrast(R.hex_to_rgb(t["accent"]), R.hex_to_rgb(t["bg"]),
                                                 3.0 if t["sz_kicker"] >= 24 else 4.5))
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
    return (T["sz_kicker"] + T["SP"]["sm"]
            + title_size * 0.86 + (len(c["title"]) - 1) * title_size * 1.06
            + T["SP"]["blk"] + T["sz_sub"] + (len(sub) - 1) * T["sz_sub"] * 1.6
            + T["SP"]["md"] + T["sz_line"] + (len(c["lines"]) - 1) * T["sz_line"] * 1.8)


def fit_title(T, c, w, avail_h, start=None, floor=None, step=4):
    """标题字号同时受宽度和高度约束：既要放得下宽，也要放得下高。"""
    start, floor = start or T["sz_title_max"], floor or T["sz_title_min"]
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
    out.append(R.text("t-kicker", x, y + T["sz_kicker"], c["kicker"], T["sz_kicker"], T["kicker"], anchor=mid, family=T["font"], tracking=4))
    y += T["sz_kicker"] + T["SP"]["sm"]
    for i, ln in enumerate(c["title"]):
        out.append(R.text("t-title-%d" % (i + 1), x, y + size * 0.86 + i * size * 1.06, ln, size, T["ink"],
                          anchor=mid, family=T["font"], weight="700", tracking=-2))
    y += size * 0.86 + (len(c["title"]) - 1) * size * 1.06 + T["SP"]["blk"]
    sub = R.wrap(c["subtitle"], w, T["sz_sub"], max_lines=3)
    for i, ln in enumerate(sub):
        out.append(R.text("t-sub-%d" % (i + 1), x, y + T["sz_sub"] + i * T["sz_sub"] * 1.6, ln, T["sz_sub"], T["mute"], anchor=mid, family=T["font"]))
    y += T["sz_sub"] + (len(sub) - 1) * T["sz_sub"] * 1.6 + T["SP"]["md"]
    for i, ln in enumerate(c["lines"]):
        out.append(R.text("t-info-%d" % (i + 1), x, y + T["sz_line"] + i * T["sz_line"] * 1.8, ln, T["sz_line"], T["ink"], anchor=mid, family=T["font"]))
    y += T["sz_line"] + (len(c["lines"]) - 1) * T["sz_line"] * 1.8
    assert y <= y0 + avail_h + 1, "文字块放不下（%d > %d）" % (y - y0, avail_h)
    group = R.group("g-text", "".join(out))
    if panel:                                        # 文字坐在实色面板上：面板就是对比度的保证
        return R.rect("panel", x - T["SP"]["col"], y0 - 40, w + 2 * T["SP"]["col"], (y - y0) + 40 + T["foot_band"] + 20,
                      T["surface"], rx=24) + group, y
    return group, y


@gen(id="poster.vertical", makes="竖版活动海报：小标、大标题、副标题、信息行、页脚，配程序化画面",
     spec="poster.spec.json",
     notes="标题最多两行，每行 2–6 个汉字最稳；信息行 2–3 行。四种骨架与三种画面由种子选，换种子看 `sheet`。",
     params=dict(
         seed=Param("种子：选骨架（左文右图 / 上图下文 / 满底图 / 中轴）、画面（等值线 / Truchet / 点阵）与密度", 7, lo=1, hi=9999),
         hue=Param("色相 0–360：全部角色色由它生成，对比度有保证", 226, lo=0, hi=359),
         dark=Param("深色底", False, choices=[False, True]),
         size=Param("画幅：宽、高（像素）；字号与间距随画幅缩放", [1200, 1600], choices=[[1200, 1600], [1080, 1440], [1000, 1414]]),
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
    SP, FOOT, r = T["SP"], T["foot_band"], R.rng(c["seed"], "layout")
    #    页脚与信息行差两样：字号小一档（0.60 对 0.72 个单位）、用次级色——所以它读起来是页脚，不是第四行信息行
    foot_left = lambda: R.text("t-footer", p, H - p, c["footer"], T["sz_footer"], T["mute"], family=T["font"], weight="600")
    foot_mid = lambda: R.text("t-footer", W / 2, H - p, c["footer"], T["sz_footer"], T["mute"], anchor="middle", family=T["font"], weight="600")
    art_name = R.rng(c["seed"], "art").choice(sorted(ARTS))     # desc 里写名字：函数的 repr 带内存地址，同一个种子两次运行文件就不一样了
    skel, art = c["seed"] % 4, ARTS[art_name]
    bottom, wide = H - p - FOOT, W - 2 * p            # 文字块的底线、满宽
    body = []

    if skel == 0:                                    # A 左文右图：页脚跟着左栏
        colw = T["px"](11.2)
        block, _ = text_block(T, c, p, p, colw, bottom - p)
        body.append(R.group("g-art", art(p + colw + SP["col"], p, W - p - (p + colw + SP["col"]), H - 2 * p, T, c["seed"])))
        body.append(block)
        foot = foot_left()
    elif skel == 1:                                  # B 上图下文：画面满宽出血，高度 = 画布减文字块
        top = int(bottom - SP["md"] - block_height(T, c, wide, T["sz_title_max"]))
        if top < int(H * 0.22):                      # 连 22% 高的画面带都留不出 → 缩标题
            top = int(H * 0.22)
        size = fit_title(T, c, wide, bottom - (top + SP["md"]))
        top = min(top, int(H * 0.46))
        body.append(R.group("g-art", art(0, 0, W, top, T, c["seed"])))
        block, _ = text_block(T, c, p, top + SP["md"], wide, bottom - (top + SP["md"]))
        body.append(block)
        foot = foot_mid()
    elif skel == 2:                                  # C 满底图 + 实色面板承载全部文字
        body.append(R.group("g-bg-art", art(0, 0, W, H, T, c["seed"])))
        size = fit_title(T, c, wide, 1e9)
        top = max(int(H * 0.26), int(bottom - block_height(T, c, wide, size) - SP["sm"]))
        block, _ = text_block(T, c, p, top + SP["sm"], wide, bottom - (top + SP["sm"]), panel=True)
        body.append(block)
        foot = foot_mid()
    else:                                            # D 中轴：画面取剩余空间的正方形，文字居中在下
        side = r.choice([SP["lg"], SP["xl"], T["px"](3.2)])
        size = fit_title(T, c, wide, 1e9)
        while size > T["sz_title_min"] and min(wide - side, bottom - (p + SP["sm"]) - block_height(T, c, wide, size)) < T["px"](9.6):
            size -= 8
        sq = min(wide - side, bottom - (p + SP["sm"]) - block_height(T, c, wide, size))
        body.append(R.group("g-art", art(p + side / 2, p, sq, sq, T, c["seed"])))
        block, _ = text_block(T, c, W / 2, p + sq + SP["sm"], wide, bottom - (p + sq + SP["sm"]), anchor="middle")
        body.append(block)
        foot = foot_mid()

    desc = "海报 · 骨架 %s · 画面 %s · 色相 %s · 种子 %s" % ("ABCD"[skel], art_name, c["hue"], c["seed"])
    return R.doc(W, H, "\n".join(body + [foot]), title="".join(c["title"]), desc=desc, bg=T["bg"])
