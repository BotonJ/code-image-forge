#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""forge library … 的实现。解析器在 scripts/forge.py 里（工具只有一个入口），这里只管做事。
F 是 forge.py 这个模块本身：出图、校验都调它的公共流程，不另起一套。"""
import json
import os

import forgegen as G
from . import gate


def _split(s):
    """索引正文 → (总表, {`id`: 该条目的一节})。"""
    head, rest = s.split("\n## `", 1)
    secs = {}
    for sec in rest.split("\n## `"):
        secs["`" + sec.split("`", 1)[0] + "`"] = "## `" + sec
    return head, secs


def _rel(p):
    try:
        return os.path.relpath(p).replace("\\", "/")
    except ValueError:                                    # 跨盘符时没有相对路径
        return p.replace("\\", "/")


def run(a, F):
    import forgekit as K
    c = a.lcmd
    if c in ("list", "index"):
        text = G.index_markdown()
        if c == "index" and a.write:
            with open(G.INDEX, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            print("✓ %s（%d 个条目）" % (_rel(G.INDEX), len(G.entries())))
            return 0
        if c == "index":
            print(text, end="")
            return 0
        head, _ = _split(text)
        print(head.rstrip())
        print("\n读某个条目的参数表：forge library show <id>；出图：forge library render <id> -o out/a.svg --set 参数=值")
        if G.index_stale():
            print("! INDEX.md 与现在的条目对不上：改过条目就跑 forge library index --write")
        return 0
    if c == "show":
        e = G.get(a.id)
        print(_split(G.index_markdown())[1]["`%s`" % e.id])
        sw = e.sweep()
        print("配套文件：%s%s；样张 sheets/%s.png" % (
            _rel(e.spec), "；参数空间地图 " + _rel(os.path.join(e.dir, e.id + ".sweep.json")) if sw else "（还没扫参）", e.id))
        return 0
    if c == "render":
        kw = {}
        if getattr(a, "pfile", None):                         # 参数文件：PowerShell 会吃掉命令行里的内层引号，数组会被拆坏
            with open(a.pfile, encoding="utf-8-sig") as f:    # utf-8-sig：容忍 PowerShell 写出的 BOM
                kw = json.load(f)
            if not isinstance(kw, dict):
                print("! 参数文件里应该是一个 JSON 对象：%s" % _rel(a.pfile))
                return 2
        for kv in a.param or []:
            k, _, v = kv.partition("=")
            try:                                          # 值按 JSON 读：seed=3 → 3，dark=true → True，title='["a","b"]' → 列表
                kw[k] = json.loads(v)
            except ValueError:
                kw[k] = v
        svg, png = G.render(a.id, a.out, png=a.scale, **kw)
        print("✓ %s%s  （生成器 %s%s）" % (_rel(svg), " + " + _rel(png) if png else "", a.id,
                                        "；" + "、".join("%s=%s" % kv for kv in kw.items()) if kw else "，默认参数"))
        return 0
    if c == "gate":
        if not K.find_browser():
            print("! 入库门要渲染和实测几何，没有找到浏览器（Chrome / Edge）")
            return 2
        bad = []
        if getattr(a, "dir", None):
            d = os.path.abspath(a.dir)
            todo = gate.load_candidates(d)
            if not todo:
                print("! %s 里没有候选条目：目录下要有含 @gen( 的 .py 文件与它引用的 spec" % _rel(d))
                return 2
            print("候选条目（%s）：%s" % (_rel(d), "、".join(e.id for e in todo)))
        else:
            todo = [G.get(i) for i in (a.ids or [])] or G.entries()
        if a.ids:
            todo = [e for e in todo if e.id in a.ids]
        for e in todo:
            if not gate.gate(e, F, K, samples=a.samples, min_valid=a.min_valid, min_variety=getattr(a, "min_variety", None)):
                bad.append(e.id)
        if len(todo) > 1:
            print("-" * 72)
            print("%d 个条目：%d 个通过%s" % (len(todo), len(todo) - len(bad), ("；没通过：" + "、".join(bad)) if bad else ""))
        return 1 if bad else 0
    if c == "check":
        bad = []
        for e in G.entries():
            why = gate.check(e)
            print("  %s %s%s" % ("✓" if not why else "✗", e.id, "：" + "；".join(why) if why else ""))
            bad += ["%s：%s" % (e.id, w) for w in why]
        if G.index_stale():
            bad.append("INDEX.md 与现在的条目对不上：跑 forge library index --write")
            print("  ✗ 索引过期")
        print("库检查：%s" % ("全部通过" if not bad else "%d 个问题" % len(bad)))
        return 1 if bad else 0
    return 2
