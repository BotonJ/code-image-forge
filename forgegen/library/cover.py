#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
横版 16:9 封面（文章头图、幻灯片封面、视频封面）。版式与竖版海报相反：文字在左栏，画面在右侧通栏出血。
文字块、令牌全部复用 poster.py，画面取自登记表 arts.py——这里只写横版特有的那一点布局；尺寸没有裸数，都从画幅令牌来。
"""
from forgegen import gen, Param
import recipes as R
from forgegen.library import poster as P
from forgegen.library import arts as A


@gen(id="cover.wide", makes="横版 16:9 封面（文章头图、幻灯片封面、视频封面）：左栏文字，右侧程序化画面",
     spec="cover.spec.json",
     notes="文字栏宽度由 text_share 定；标题最多两行、每行 2–6 个汉字最稳；主标题全文别超过 12 个字（缩略图上只读得到它）。"
           "画面由 art 选，文字栏窄时选疏一点的（plant、scatter、truchet）。竖版活动海报用 poster.vertical，不用这个。",
     params=dict(
         seed=Param("种子：画面的起伏与密度", 7, lo=1, hi=9999),
         layout=Param("版式：left 文字在左 / right 文字在右 / panel 满版画面、文字坐在实色面板上", "left", choices=["left", "right", "panel"]),
         art=Param("画面，取自画面登记表；各条目通用", "contour", choices=A.names()),
         text_share=Param("文字栏占画布宽的比例：越小画面越大、标题字号越小", 0.44, lo=0.3, hi=0.6, step=0.02),
         hue=Param("色相 0–360：全部角色色由它生成", 226, lo=0, hi=359),
         dark=Param("深色底", False, choices=[False, True]),
         size=Param("画幅：宽、高（像素），都是 16:9；字号与间距随画幅缩放", [1920, 1080], choices=[[1920, 1080], [1600, 900]]),
         kicker=Param("小标：一行", "TECH TALK · 第 42 期", content=True, alts=["季度复盘", "OPEN SOURCE MONTH"]),
         kicker_px=Param("小标字号（像素）；不给就按画幅推导。缩到 800×450 时默认值只有 9px，介意就调到 28 或 32", None,
                         choices=[None, 28, 32]),
         title=Param("标题：每行一项，1–2 行", ["把图", "画对"], content=True,
                     alts=[["代码生图", "实战"], ["短程序"]]),
         subtitle=Param("副标题：按栏宽自动折行，最多 3 行", "从生成器到验收：一次讲清怎么用代码出图", content=True,
                        alts=["十个常见坑与对策"]),
         lines=Param("信息行：主讲、时间，每行一项，1–2 行", ["主讲：林一", "12.12 周四 16:00 · 3F 会议室"], content=True,
                     alts=[["主讲：周舟", "线上直播"]]),
         footer=Param("页脚：一句话", "全员参加 · 带上电脑", content=True, alts=["欢迎旁听"]),
     ), varied=True)
def build(c):
    T = P.tokens(c, floor=18)
    W, H, p, band, lay = T["W"], T["H"], T["pad"], T["foot_band"], c["layout"]
    colw = int(W * c["text_share"]) - p - T["SP"]["col"]     # 文字栏宽：先定它，再给画面留位
    mute = T["mute_panel"] if lay == "panel" else T["mute"]        # 页脚坐在面板上时，对面板色也要够
    foot = R.text("t-footer", p, H - p, c["footer"], T["sz_footer"], mute, family=T["font"], weight="600")
    defs = ""
    ty = p
    T["panel_out"] = 0                                       # 封面的面板顶到画布边：它是版面的一块，不是浮在留白里的卡片
    if lay == "panel":                                       # 满版画面：文字坐在实色面板上，面板就是对比度的保证
        x_art, tx, tw = 0, p + T["SP"]["col"], min(colw, int(W * 0.5))
        ty = p + 40                                           # 面板比文字块大出一圈：这一圈算在边距里，面板自己不贴边
    elif lay == "right":                                     # 画面在左，文字在右
        x_art, tx, tw = 0, W - p - colw, colw
    else:                                                    # 文字在左，画面在右
        x_art, tx, tw = p + colw + T["SP"]["col"], p, colw
    aw = (tx - T["SP"]["col"] - x_art) if lay == "right" else (W - x_art)   # 文字在右时，画面到栏间距为止，不伸到文字底下
    art = A.get(c["art"])(x_art, 0, aw, H, T, c["seed"])
    if lay == "panel":
        g_art = R.group("g-bg-art", art)                      # 满底画面另有 id：spec 里「文字不压画面」只管 g-art
    else:                                                    # 画面通栏出血：贴边的线头由裁剪切齐，不越出画布
        defs = '<clipPath id="art-clip"><rect x="%s" y="0" width="%s" height="%s"/></clipPath>' % (R.num(x_art), R.num(aw), R.num(H))
        g_art = R.el("g", art, id="g-art", clip_path="url(#art-clip)")
    block, yb = P.text_block(T, c, tx, ty, tw, H - p - band - ty, panel=(lay == "panel"))
    if lay == "panel" and yb < H - p - band:                   # 面板版式：文字块贴着页脚带底对齐，面板才盖得住页脚
        block, _ = P.text_block(T, c, tx, H - p - band - (yb - ty), tw, H - p - band - ty, panel=True)
    body = [g_art, block,                                       # 文字块的底线：页脚带在它下面
            foot if lay != "right" else R.text("t-footer", tx, H - p, c["footer"], T["sz_footer"], mute, family=T["font"], weight="600")]
    return R.doc(W, H, "\n".join(body), title="".join(c["title"]), defs=defs,
                 desc="横版封面 · 版式 %s · 画面 %s · 文字栏占 %d%% · 色相 %s · 种子 %s" % (
                     lay, c["art"], round(100 * c["text_share"]), c["hue"], c["seed"]),
                 bg=T["bg"])
