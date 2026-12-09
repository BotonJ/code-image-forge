#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
海报：竖版活动海报。三段式——TOKENS（配色与字阶）→ LAYOUT（四种骨架，先量文字块再给画面留位）→ ART（画面，取自登记表 arts.py）。
内容参数是文字；结构参数是版式（layout）与画面（art）；风格参数是种子、色相、明暗、画幅。
"""
from forgegen import gen, Param
from forgegen.library import arts as A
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
    #    面板（full 版式里承载文字的实色块）四周离画布边这么远：与它比自己多出的那一圈（SP.col）合起来正好是一个边距，
    #    所以面板外侧的留白四边相等
    t["panel_out"] = t["pad"] - t["SP"]["col"]
    #    小标用强调色。强调色只保证 3.0（大字的标准）：小标不到 24px 就按正文的 4.5 再抬一次
    if c.get("kicker_px"):                                      # 小标字号可以指定：图会被缩得很小时，推导出来的值不够读
        t["sz_kicker"] = max(int(c["kicker_px"]), floor)
    need = 3.0 if t["sz_kicker"] >= 24 else 4.5
    k = R.ensure_contrast(R.hex_to_rgb(t["accent"]), R.hex_to_rgb(t["bg"]), need)
    t["kicker"] = R.rgb_to_hex(R.ensure_contrast(k, R.hex_to_rgb(t["surface"]), need))   # 文字坐在面板上时，对面板色也要够
    #    次要色（副标题、页脚）同理：面板色与背景色不同，只按背景色保证 4.5 是不够的
    t["mute_panel"] = R.rgb_to_hex(R.ensure_contrast(R.hex_to_rgb(t["mute"]), R.hex_to_rgb(t["surface"]), 4.5))
    return t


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


def block_panels(W, H, p, T, seed, min_text=0):
    """分块版式：把边距内、页脚带之上的区域切成两三块，一块给文字，其余的给画面。切的方向、比例、
    画面块再不再切、文字在哪一侧，都由种子定——一条规则出几十种骨架，而不是写死四个分支。
    min_text 是文字块至少要多高（先量后放）。返回 (文字块的 x, y, 宽, 高, 文字是否在左边, 画面矩形列表)。"""
    r = R.rng(seed, "blocks")
    x0, y0, x1, y1, g = p, p, W - p, H - p - T["foot_band"], T["SP"]["col"]
    panels, left = [], True
    if r.random() < 0.5:                                         # 竖切：文字一栏，画面一栏
        txw = int((x1 - x0) * r.choice([0.42, 0.46, 0.5, 0.54, 0.58]))
        left = r.random() < 0.6
        ax = txw + g if left else 0
        aw = x1 - x0 - txw - g
        if r.random() < 0.6:                                     # 画面栏再横切一刀
            t = r.choice([0.36, 0.5, 0.64])
            cut = int((y1 - y0) * t)
            panels = [(ax, 0, aw, cut - g / 2), (ax, cut + g / 2, aw, y1 - y0 - cut - g / 2)]
        else:
            panels = [(ax, 0, aw, y1 - y0)]
        tx, ty, tw, th = (0 if left else txw + g), 0, txw, y1 - y0
    else:                                                        # 横切：画面在上，文字在下
        ah = min(int((y1 - y0) * r.choice([0.34, 0.42, 0.5])), y1 - y0 - g - min_text)      # 画面带再大，也要给文字块留够
        if r.random() < 0.6:                                     # 画面带再竖切一刀
            t = r.choice([0.38, 0.5, 0.62])
            cut = int((x1 - x0) * t)
            panels = [(0, 0, cut - g / 2, ah), (cut + g / 2, 0, x1 - x0 - cut - g / 2, ah)]
        else:
            panels = [(0, 0, x1 - x0, ah)]
        tx, ty, tw, th = 0, ah + g, x1 - x0, y1 - y0 - ah - g
    return x0 + tx, y0 + ty, tw, th, left, [(x0 + a, y0 + b, w, h) for a, b, w, h in panels]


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
    mute = T["mute_panel"] if panel else T["mute"]
    for i, ln in enumerate(sub):
        out.append(R.text("t-sub-%d" % (i + 1), x, y + T["sz_sub"] + i * T["sz_sub"] * 1.6, ln, T["sz_sub"], mute, anchor=mid, family=T["font"]))
    y += T["sz_sub"] + (len(sub) - 1) * T["sz_sub"] * 1.6 + T["SP"]["md"]
    for i, ln in enumerate(c["lines"]):
        out.append(R.text("t-info-%d" % (i + 1), x, y + T["sz_line"] + i * T["sz_line"] * 1.8, ln, T["sz_line"], T["ink"], anchor=mid, family=T["font"]))
    y += T["sz_line"] + (len(c["lines"]) - 1) * T["sz_line"] * 1.8
    assert y <= y0 + avail_h + 1, "文字块放不下（%d > %d）" % (y - y0, avail_h)
    group = R.group("g-text", "".join(out))
    if panel:                                        # 文字坐在实色面板上：面板就是对比度的保证
        top, bot = y0 - T["px"](0.8), T["H"] - T["panel_out"]   # 上沿 = 文字上方 0.8 个单位；下沿由外侧留白定
        return R.rect("panel", x - T["SP"]["col"], top, w + 2 * T["SP"]["col"], bot - top, T["surface"], rx=24) + group, y
    return group, y


@gen(id="poster.vertical", makes="竖版活动海报：小标、大标题、副标题、信息行、页脚，配程序化画面",
     spec="poster.spec.json",
     notes="标题最多两行，每行 2–6 个汉字最稳；信息行 2–3 行。版式（layout）与画面（art）各选各的；种子在 blocks 版式下决定怎么切块，"
           "其余版式下只管画面的起伏与密度。文字压得住的只有 full（有实色面板）；文字多的用 split、top。",
     params=dict(
         layout=Param("版式：split 左文右图 / top 上图下文 / full 满底图配实色面板 / center 中轴、画面居中 / blocks 分块（两三块，切法由种子定）",
                      "center", choices=["split", "top", "full", "center", "blocks"]),
         art=Param("画面，取自画面登记表；各条目通用", "truchet", choices=A.names()),
         seed=Param("种子：画面的起伏与密度；blocks 版式下还决定怎么切块", 7, lo=1, hi=9999),
         hue=Param("色相 0–360：全部角色色由它生成，对比度有保证", 226, lo=0, hi=359),
         dark=Param("深色底", False, choices=[False, True]),
         size=Param("画幅：宽、高（像素）；字号与间距随画幅缩放", [1200, 1600], choices=[[1200, 1600], [1080, 1440], [1000, 1414]]),
         kicker=Param("小标：一行，别超过 20 个字符", "PROCEDURAL DESIGN · WORKSHOP", content=True,
                      alts=["开源工作坊 · 第三期", "CODE × DESIGN"]),
         kicker_px=Param("小标字号（像素）；不给就按画幅推导。图会被缩小时（群里的缩略图）调大它", None, choices=[None, 28, 32]),
         title=Param("标题：每行一项，1–2 行", ["短程序", "长画面"], content=True,
                     alts=[["代码即画笔"], ["周末", "工作坊"], ["用程序", "画出素材"]]),
         subtitle=Param("副标题：按宽度自动折行，最多 3 行", "用代码生成可编辑的视觉素材：一次写对，改一个数就换一张", content=True,
                        alts=["从零开始：写出你的第一个图形生成器", "图标、海报、纹理，都从几十行代码开始"]),
         lines=Param("信息行：时间、地点、带什么，每行一项", ["12.20 周六 14:00 — 17:00", "创客空间 3F · 十人小班", "带一台电脑，空手来也行"],
                     content=True, alts=[["11.02 周日 10:00", "线上 · 免费参加"]]),
         footer=Param("页脚：一句话", "免费参加 · 位子有限", content=True, alts=["报名请戳阅读原文"]),
     ), varied=True)
def build(c):
    c = dict(c, W=c["size"][0], H=c["size"][1])
    T = tokens(c)
    W, H, p = T["W"], T["H"], T["pad"]
    SP, FOOT, r = T["SP"], T["foot_band"], R.rng(c["seed"], "layout")
    #    页脚与信息行差两样：字号小一档（0.60 对 0.72 个单位）、用次级色——所以它读起来是页脚，不是第四行信息行
    foot_left = lambda: R.text("t-footer", p, H - p, c["footer"], T["sz_footer"], T["mute"], family=T["font"], weight="600")
    foot_mid = lambda: R.text("t-footer", W / 2, H - p, c["footer"], T["sz_footer"],
                              T["mute_panel"] if skel == 2 else T["mute"], anchor="middle", family=T["font"], weight="600")
    art_name = c["art"]                                          # desc 里写名字：函数的 repr 带内存地址，同一个种子两次运行文件就不一样了
    skel, art = ["split", "top", "full", "center", "blocks"].index(c["layout"]), A.get(art_name)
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
    elif skel == 3:                                  # D 中轴：画面取剩余空间的正方形，文字居中在下
        side = r.choice([SP["lg"], SP["xl"], T["px"](3.2)])
        size = fit_title(T, c, wide, 1e9)
        while size > T["sz_title_min"] and min(wide - side, bottom - (p + SP["sm"]) - block_height(T, c, wide, size)) < T["px"](9.6):
            size -= 8
        sq = min(wide - side, bottom - (p + SP["sm"]) - block_height(T, c, wide, size))
        body.append(R.group("g-art", art(p + side / 2, p, sq, sq, T, c["seed"])))
        block, _ = text_block(T, c, W / 2, p + sq + SP["sm"], wide, bottom - (p + sq + SP["sm"]), anchor="middle")
        body.append(block)
        foot = foot_mid()

    if skel == 4:                                    # E 分块：切法由种子定，一条规则出几十种骨架
        need = block_height(T, c, int((W - 2 * p) * 0.42), T["sz_title_min"]) + T["SP"]["sm"]   # 文字块最小要多高：按最窄的栏量
        tx, ty, tw, th, left, panels = block_panels(W, H, p, T, c["seed"], need)
        body.append(R.group("g-art", "".join(art(px, py, pw, ph, T, c["seed"] + 1000 * k)
                                             for k, (px, py, pw, ph) in enumerate(panels))))   # 每块画面各取一个种子：同一种画面，不同的起伏
        block, _ = text_block(T, c, tx, ty, tw, th)
        body.append(block)
        foot = foot_left() if left else foot_mid()

    desc = "海报 · 骨架 %s · 画面 %s · 色相 %s · 种子 %s" % ("ABCDE"[skel], art_name, c["hue"], c["seed"])
    return R.doc(W, H, "\n".join(body + [foot]), title="".join(c["title"]), desc=desc, bg=T["bg"])
