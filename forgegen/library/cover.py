#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
横版 16:9 封面（文章头图、幻灯片封面、视频封面）。版式与竖版海报相反：文字在左栏，画面在右侧通栏出血。
文字块、三种画面、令牌全部复用 poster.py——这里只写横版特有的那一点布局；尺寸没有裸数，都从画幅令牌来。
"""
from forgegen import gen, Param
import recipes as R
from forgegen.library import poster as P


@gen(id="cover.wide", makes="横版 16:9 封面（文章头图、幻灯片封面、视频封面）：左栏文字，右侧程序化画面",
     spec="cover.spec.json",
     notes="文字栏宽度由 text_share 定；标题最多两行、每行 2–6 个汉字最稳；主标题全文别超过 12 个字（缩略图上只读得到它）。"
           "三种画面由 art 选。竖版活动海报用 poster.vertical，不用这个。",
     params=dict(
         seed=Param("种子：画面的起伏与密度", 7, lo=1, hi=9999),
         art=Param("画面：contour 等值线 / truchet 弧线 / dots 点阵", "contour", choices=["contour", "truchet", "dots"]),
         text_share=Param("文字栏占画布宽的比例：越小画面越大、标题字号越小", 0.44, lo=0.3, hi=0.6, step=0.02),
         hue=Param("色相 0–360：全部角色色由它生成", 226, lo=0, hi=359),
         dark=Param("深色底", False, choices=[False, True]),
         size=Param("画幅：宽、高（像素），都是 16:9；字号与间距随画幅缩放", [1920, 1080], choices=[[1920, 1080], [1600, 900]]),
         kicker=Param("小标：一行", "TECH TALK · 第 42 期", content=True, alts=["季度复盘", "OPEN SOURCE MONTH"]),
         title=Param("标题：每行一项，1–2 行", ["把图", "画对"], content=True,
                     alts=[["代码生图", "实战"], ["短程序"]]),
         subtitle=Param("副标题：按栏宽自动折行，最多 3 行", "从生成器到验收：一次讲清怎么用代码出图", content=True,
                        alts=["十个常见坑与对策"]),
         lines=Param("信息行：主讲、时间，每行一项，1–2 行", ["主讲：林一", "12.12 周四 16:00 · 3F 会议室"], content=True,
                     alts=[["主讲：周舟", "线上直播"]]),
         footer=Param("页脚：一句话", "全员参加 · 带上电脑", content=True, alts=["欢迎旁听"]),
     ))
def build(c):
    T = P.tokens(c, floor=18)
    W, H, p, band = T["W"], T["H"], T["pad"], T["foot_band"]
    colw = int(W * c["text_share"]) - p - T["SP"]["col"]     # 文字栏宽：先定它，再给画面留位
    x_art = p + colw + T["SP"]["col"]
    art = P.ARTS[c["art"]](x_art, 0, W - x_art, H, T, c["seed"])
    clip = '<clipPath id="art-clip"><rect x="%s" y="0" width="%s" height="%s"/></clipPath>' % (R.num(x_art), R.num(W - x_art), R.num(H))
    body = [R.el("g", art, id="g-art", clip_path="url(#art-clip)"),   # 画面通栏出血：贴边的线头由裁剪切齐，不越出画布
            P.text_block(T, c, p, p, colw, H - p - band - p)[0],      # 文字块的底线：页脚带在它下面
            R.text("t-footer", p, H - p, c["footer"], T["sz_footer"], T["mute"], family=T["font"], weight="600")]
    return R.doc(W, H, "\n".join(body), title="".join(c["title"]), defs=clip,
                 desc="横版封面 · 画面 %s · 文字栏占 %d%% · 色相 %s · 种子 %s" % (c["art"], round(100 * c["text_share"]), c["hue"], c["seed"]),
                 bg=T["bg"])
