#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
入库门与扫参：一个条目要进索引，四关都过；装饰类条目（varied=True）另加表达范围一关。数字由工具量，不由人报。

  1 确定性    两个独立进程、同一组参数，产出的 SVG 字节相同
  2 spec      断言写得都能查；默认参数下硬错误为 0
  3 语义参数  可扫的参数至少两个；每个单独改动，渲染结果都有看得见的变化
  4 扫参      在可扫的参数上采样，逐个跑 check，合法率不低于下限
  5 表达范围  装饰类条目：内容与画幅不动，只在风格与结构参数上随机出 24 张，版面上分得出的类数不少于下限

扫参的结果（哪些取值合法、不合法的错在哪个参数上）写成参数空间地图：<id>.sweep.json，
连同缩略图 thumbs/<id>.png 与样张 sheets/<id>.png。地图记着它对应哪一版生成器，生成器改了就作废。
"""
import contextlib
import datetime
import hashlib
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile

import forgegen as G


def fresh_svg(e, kw):
    """在新进程里出一张图：模块级缓存、哈希随机化都影响不到它。生成器出错时抛 RuntimeError。
    候选条目（不在库目录里的）在新进程里按文件路径再登记一次。"""
    load = ""
    if not e.fn.__code__.co_filename.startswith(G.LIBRARY + os.sep):
        load = "import importlib.util as U;s=U.spec_from_file_location('cand',sys.argv[4]);m=U.module_from_spec(s);s.loader.exec_module(m);"
    code = ("import json,sys;sys.path.insert(0,sys.argv[1]);import forgegen as G;" + load +
            "sys.stdout.buffer.write(G.svg(sys.argv[2],**json.loads(sys.argv[3])).encode('utf-8'))")
    p = subprocess.run([sys.executable, "-c", code, G.ROOT, e.id, json.dumps(kw, ensure_ascii=False), e.fn.__code__.co_filename],
                       capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr.decode("utf-8", "replace").strip().splitlines()[-1])
    return p.stdout.decode("utf-8")


def visible(a, b, box=320):
    """两张渲染图差了多少：差异像素（任一通道相差 12 以上）占画布的比例。
    统一压到 320×320 再比，画幅不同的两张也能比。"""
    a, b = a.resize(box, box), b.resize(box, box)
    pa, pb = a.px, b.px
    n = 0
    for i in range(0, len(pa), 3):
        if max(abs(pa[i] - pb[i]), abs(pa[i + 1] - pb[i + 1]), abs(pa[i + 2] - pb[i + 2])) >= 12:
            n += 1
    return round(n / float(box * box), 4)


def measure(F, K, svg, spec_path, d, tag):
    """一张图：写成文件 → check → 渲染。返回 (记录, 位图)。analyze 会往标准输出说话，这里收掉。"""
    p = os.path.join(d, tag + ".svg")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(svg)
    spec = F.load_spec(p, spec_path)
    png = os.path.join(d, tag + ".png")
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            g, issues, info = F.analyze(p, spec)
        except SystemExit:                                    # check 自己放弃了（例如不是合法 XML）：按不合法算
            return dict(errors=1, warns=0, unchecked=1, total=0, codes=["E_EXIT"]), None
        K.render(p, png, 1.0)
    return dict(errors=sum(i["sev"] == "error" for i in issues), warns=sum(i["sev"] == "warn" for i in issues),
                unchecked=len(info.get("unchecked") or []), total=info.get("assert_total") or 0,
                codes=sorted({i["code"] for i in issues if i["sev"] == "error"})), K.Bitmap.load(png)


def _try(e, kw):
    """出图。生成器自己出错（断言、越界、崩溃）时返回 (None, 一行原因)。"""
    try:
        return G.svg(e.id, **kw), ""
    except Exception as ex:
        return None, "%s: %s" % (type(ex).__name__, ex)


def sample(e, r, probe=None, pool=None):
    """一组采样参数。probe 给了参数名就只动它，用 probe() 那个值（单独改动，看图上有没有变化）；
    没给就每个可扫参数各以一半的概率随机换值——至少换一个。pool 限定在哪些参数里采。"""
    if probe:
        return {probe: e.params[probe].probe()}
    sw = pool or e.sweepable
    kw = dict((p.name, p.draw(r)) for p in sw if r.random() < 0.5)
    if not kw:
        p = r.choice(sw)
        kw = {p.name: p.draw(r)}
    return kw


ALIKE = dict(struct=0.90, dhash=0.90, ncd=0.15)     # 「很像」的门槛，与 forge sheet --diversity 相同


def _alike(a):
    """聚类用的「同一类」：版面相关系数（struct）够高——同一张图换了花纹或配色。
    只看版面：表达范围的缺口在骨架，不在画面（画面有多少种，登记表里数得出来）。
    与 forge sheet --diversity 不同：那里三个指标任一命中就提醒人来看。"""
    return a["struct"] >= ALIKE["struct"]


def clusters(K, bmps):
    """把互相「很像」的图并成一类（单链），返回 (类数, 每张图的类号)。量表达范围用：
    随机出的图里，人眼分得出几类。只换配色的图在版面量（struct）上是一样的，会落进同一类。"""
    parent = list(range(len(bmps)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(bmps)):
        for j in range(i + 1, len(bmps)):
            if find(i) != find(j) and _alike(K.similarity(bmps[i], bmps[j])):
                parent[find(i)] = find(j)
    root = {}
    labels = [root.setdefault(find(i), len(root)) for i in range(len(bmps))]
    return len(root), labels


def variety(e, K, r, d, n=24):
    """表达范围：内容参数与画幅都不动，只在风格与结构参数上随机取值，出 n 张，数版面上分得出几类。
    返回 (类数, 位图列表)；风格与结构参数不足两个时返回 (None, [])。"""
    pool = [p for p in e.sweepable if not p.content and p.name != "size"]
    if len(pool) < 2:
        return None, []
    bmps = []
    for k in range(n):
        s, _ = _try(e, sample(e, r, pool=pool))
        if not s:
            continue
        p = os.path.join(d, "variety-%d.svg" % k)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(s)
        png = p[:-4] + ".png"
        try:
            K.render(p, png, 1.0)
            bmps.append(K.Bitmap.load(png))
        except RuntimeError:
            pass
    if len(bmps) < 2:
        return 0, bmps
    return clusters(K, bmps)[0], bmps


def _sheet(K, items, cols=6, cell=200, gap=8):
    """样张：默认那张排第一，其余是扫参样本；不合法的画红框。items 是 [(位图, 不合法)]。"""
    sheet = K.contact_sheet([b for b, _ in items], cols, cell, gap).mut()
    ratio = max(b.h / float(b.w) for b, _ in items)
    ch = max(1, int(round(cell * ratio)))
    for n, (_, bad) in enumerate(items):
        if bad:
            x, y = gap + (n % cols) * (cell + gap), gap + (n // cols) * (ch + gap)
            sheet.rect(x - 2, y - 2, x + cell + 2, y + ch + 2, (214, 48, 49), t=3)
    return sheet


def load_candidates(d):
    """把一个目录里的候选条目登记进来：目录下每个含 @gen( 的 .py（不含子目录）。登记过的 id 跳过。
    候选条目不用放进库目录就能过门——过了门，人再把文件挪进 forgegen/library/。"""
    import importlib.util as U
    out = []
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        if not f.endswith(".py") or not os.path.isfile(p) or "@gen(" not in open(p, encoding="utf-8").read():
            continue
        before = set(_ids())
        s = U.spec_from_file_location("forgegen_candidate_" + f[:-3], p)
        m = U.module_from_spec(s)
        try:
            s.loader.exec_module(m)
        except ValueError as ex:
            if "登记了两次" not in str(ex):
                raise
            print("跳过 %s：这个 id 已经在库里了（要改库里的条目就直接改 forgegen/library/ 里的文件）" % f)
            continue
        out += [G.get(i) for i in sorted(set(_ids()) - before)]
    return out


def _ids():
    return [e.id for e in G.entries()]


def _same_ratio(p, v):
    """size 参数的候选值与默认值等比：图只是整体缩放，缩到同一大小后看不出区别，不该按「看不见」算。"""
    d = p.default
    try:
        return p.name == "size" and isinstance(v, (list, tuple)) and isinstance(d, (list, tuple)) \
            and abs(v[0] / float(v[1]) - d[0] / float(d[1])) < 1e-6
    except (TypeError, IndexError, ZeroDivisionError):
        return False


def gate(e, F, K, samples=10, min_valid=G.MIN_VALID, min_variety=None):
    """对一个条目跑四关加表达范围，写扫参结果与缩略图（缩略图与样张写在条目所在目录下的 thumbs/、sheets/）。
    min_variety 是表达范围的类数下限，不给用 G.MIN_VARIETY；非装饰类条目只报数。返回 True 表示通过。"""
    say = print
    bad, d = [], tempfile.mkdtemp(prefix="forge-gate-")
    try:
        say("入库门  %s" % e.id)
        # ---- 1 确定性
        sha = None
        try:
            a, b = fresh_svg(e, {}), fresh_svg(e, {})
            sha = hashlib.sha256(a.encode("utf-8")).hexdigest()[:12]
            same = a == b
            why = "" if same else "两个进程产出不同"
        except RuntimeError as ex:
            same, why = False, str(ex)
        say("  %s 确定性     %s" % ("✓" if same else "✗", "两个进程产出一致（sha %s）" % sha if same else why))
        if not same:
            bad.append("确定性")

        # ---- 2 spec 与默认样本
        dead = dict(errors=1, warns=0, unchecked=0, total=0, codes=["E_EXIT"])
        has_spec = bool(e.spec) and os.path.isfile(e.spec)
        s0, why0 = _try(e, {})
        rec0, bmp0 = measure(F, K, s0, e.spec, d, "default") if s0 and has_spec else (dead, None)
        if not has_spec:
            bad.append("spec")
            say("  ✗ spec       没有配套 spec：%s" % e.spec)
        else:
            ok = rec0["errors"] == 0 and rec0["unchecked"] == 0 and rec0["total"] >= 1
            say("  %s spec       %s" % ("✓" if ok else "✗", "断言 %d 条都能查，默认参数错误 0" % rec0["total"] if ok else
                                       "默认参数：%s错误 %d，没查 %d，断言 %d 条" % (
                                           ("生成器出错：" + why0 + "；") if why0 else "", rec0["errors"], rec0["unchecked"], rec0["total"])))
            if not ok:
                bad.append("spec")

        # ---- 3 语义参数：每个可扫参数单独换一个值，图上要看得见
        r = random.Random("gate-" + e.id)
        probes, items = [], [(bmp0, False)] if bmp0 else []
        for p in e.sweepable:
            kw = sample(e, r, p.name)
            s, why = _try(e, kw)
            rec, bmp = measure(F, K, s, e.spec, d, "probe-" + p.name) if s and has_spec else (dead, None)
            vis = visible(bmp0, bmp) if bmp0 is not None and bmp is not None else None
            probes.append(dict(param=p.name, value=kw[p.name], visible=vis, errors=rec["errors"], codes=rec["codes"], error=why,
                               skipped=_same_ratio(p, kw[p.name])))      # 等比画幅：不比，也不算「看不见」
            if bmp:
                items.append((bmp, rec["errors"] > 0))
        sw = e.sweepable
        seen = [q for q in probes if q["visible"] is not None and q["visible"] >= G.MIN_VISIBLE]
        blind = [q["param"] for q in probes if not q["skipped"] and (q["visible"] is None or q["visible"] < G.MIN_VISIBLE)]
        skip = [q["param"] for q in probes if q["skipped"]]
        ok = len(sw) >= 2 and not blind and len(seen) >= 2
        say("  %s 语义参数   %s" % ("✓" if ok else "✗", "可扫 %d 个，每个单独改动都看得见（最小变化 %.1f%%）%s" % (
            len(sw), 100 * min(q["visible"] for q in seen), "；等比画幅不比：%s" % "、".join(skip) if skip else "") if ok else
            "可扫 %d 个%s" % (len(sw), ("；改了看不见变化的：%s" % "、".join(blind)) if blind else
                           ("；等比画幅不比：%s" % "、".join(skip) if skip else "（至少要两个）"))))
        if not ok:
            bad.append("语义参数")

        # ---- 4 扫参：随机组合逐个过 check
        rand = []
        for n in range(samples):
            kw = sample(e, r)
            s, why = _try(e, kw)
            rec, bmp = measure(F, K, s, e.spec, d, "random-%d" % n) if s and has_spec else (dead, None)
            rand.append(dict(params=kw, errors=rec["errors"], warns=rec["warns"], codes=rec["codes"], error=why))
            if bmp:
                items.append((bmp, rec["errors"] > 0))
        allr = probes + rand
        n_ok = sum(1 for q in allr if q["errors"] == 0)
        rate = n_ok / float(len(allr))
        lost = [q for q in allr if q["errors"]]
        if lost:
            by = {}
            for q in lost:
                for k in (q.get("params") or {q["param"]: None}):
                    by[k] = by.get(k, 0) + 1
            codes = {}
            for q in lost:
                for c in q["codes"]:
                    codes[c] = codes.get(c, 0) + 1
            crashes = {}
            for q in lost:
                if q.get("error"):
                    crashes[q["error"]] = crashes.get(q["error"], 0) + 1
            detail = "；不合法的样本里改动过：%s；常见错误：%s%s" % (
                "、".join("%s ×%d" % kv for kv in sorted(by.items(), key=lambda t: -t[1])),
                "、".join("%s ×%d" % kv for kv in sorted(codes.items(), key=lambda t: -t[1])),
                ("；生成器自己出错：%s" % "；".join("%s ×%d" % kv for kv in sorted(crashes.items(), key=lambda t: -t[1]))) if crashes else "")
        else:
            detail = ""
        ok = rate >= min_valid
        say("  %s 扫参       %d 个样本里 %d 个合法（%.0f%%，下限 %.0f%%）%s" % (
            "✓" if ok else "!", len(allr), n_ok, 100 * rate, 100 * min_valid, detail))
        if not ok:
            bad.append("扫参")

        # ---- 5 表达范围：只动风格与结构参数，随机出 24 张，版面上分得出几类
        kinds, vbmps = variety(e, K, random.Random("variety-" + e.id), d)
        if kinds is None:
            say("  -  表达范围   风格与结构参数不足两个，不量")
        else:
            need = (min_variety if min_variety is not None else G.MIN_VARIETY) if e.varied else None
            ok = need is None or kinds >= need
            say("  %s 表达范围   %d 张里版面上分得出 %d 类%s" % (
                "✓" if ok else "✗", len(vbmps), kinds,
                "（装饰类条目，下限 %d 类）" % need if need is not None else "（只报数不判：这一类的多样性来自数据与内容）"))
            if not ok:
                bad.append("表达范围")
            if vbmps:
                os.makedirs(os.path.join(e.dir, "sheets"), exist_ok=True)
                _sheet(K, [(b, False) for b in vbmps]).save(os.path.join(e.dir, "sheets", e.id + ".variety.png"))

        # ---- 落盘：参数空间地图、缩略图、样张
        os.makedirs(os.path.join(e.dir, "thumbs"), exist_ok=True)
        os.makedirs(os.path.join(e.dir, "sheets"), exist_ok=True)
        if bmp0:
            k = min(1.0, 480.0 / bmp0.w)
            bmp0.resize(int(bmp0.w * k), int(bmp0.h * k)).save(os.path.join(e.dir, "thumbs", e.id + ".png"))
        if items:
            _sheet(K, items).save(os.path.join(e.dir, "sheets", e.id + ".png"))
        with open(os.path.join(e.dir, e.id + ".sweep.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(dict(id=e.id, generator_sha=e.sha(), date=datetime.date.today().isoformat(), samples=samples, n=len(allr),
                           valid_rate=round(rate, 4), min_visible=G.MIN_VISIBLE, variety=kinds, variety_n=len(vbmps),
                           passed=not bad, probes=probes, random=rand),
                      f, ensure_ascii=False, indent=1)
            f.write("\n")
        say("  %s  %s" % ("✓ 通过" if not bad else "✗ 未通过", ("四关与表达范围都过了" if not bad else "没过的是：" + "、".join(bad))))
        return not bad
    finally:
        shutil.rmtree(d, ignore_errors=True)


def check(e):
    """便宜的日常检查，不用浏览器：确定性、扫参结果是否对得上这一版生成器。返回问题列表。"""
    bad = []
    try:
        if fresh_svg(e, {}) != fresh_svg(e, {}):
            bad.append("两个进程产出不同")
    except RuntimeError as ex:
        bad.append("出不了图：%s" % ex)
    if not e.sweep():
        bad.append("扫参结果缺失或过期（生成器改过之后要重跑 gate）")
    return bad
