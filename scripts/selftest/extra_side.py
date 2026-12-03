# -*- coding: utf-8 -*-
"""钩子读外部文件的自检样本。真实场景里这个文件由生成器导出（例如 out/a.geom.json）：
验证器不知道它是谁写的，所以 check 要把这条断言标成「声明值」。"""


def count_declared(A, bbox_b, a, ctx):
    """a 的个数等于外部文件里声明的个数。"""
    import json
    import os
    p = a.get("geom", "geom.json")
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.abspath(__file__)), p)
    try:
        with open(p, encoding="utf-8") as f:
            n = json.load(f)["n"]
    except Exception as e:
        ctx.not_checked("声明文件读不了：%s" % e)
        return
    if n != len(A):
        ctx.add("error", "E_DECLARED_COUNT", "%s 实测 %d 个，声明 %d 个" % (a.get("a", "*"), len(A), n), a.get("a"))


CHECKS = {"count_declared": count_declared}
PARAMS = {"count_declared": (("geom",), ())}
