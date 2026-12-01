# -*- coding: utf-8 -*-
"""--extra 钩子的自检样本。center_in 是一个正经的附加断言；boom 用来确认钩子自己出错时 check 不会跟着崩。"""


def center_in(A, bbox_b, a, ctx):
    """a 的中心点落在 b 里面（内置的 inside 要求整个框都在，这个只看中心）。"""
    if bbox_b is None:                                   # b 选不到东西：这条没法查，要如实登记
        ctx.not_checked("对象不存在")
        return
    for e in A:
        cx, cy = (e["bbox"][0] + e["bbox"][2]) / 2.0, (e["bbox"][1] + e["bbox"][3]) / 2.0
        if not (bbox_b[0] <= cx <= bbox_b[2] and bbox_b[1] <= cy <= bbox_b[3]):
            ctx.add("error", "E_CENTER_IN", "%s 的中心 (%.0f, %.0f) 不在 %s 里" % (e["key"], cx, cy, a.get("b")), e["key"])


def boom(A, bbox_b, a, ctx):
    raise RuntimeError("钩子自己坏了")


CHECKS = {"center_in": center_in, "boom": boom}
PARAMS = {"center_in": ((), ())}                        # (必需参数, 可选参数)；b 不用声明，所有类型都认。不写的类型不校验参数
