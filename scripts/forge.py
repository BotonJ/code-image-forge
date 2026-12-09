#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
forge.py — 代码生图的闭环工具箱：渲染 / 测量 / 校验 / 观察 / 日志，一个入口管完。

    python scripts/forge.py doctor [--probe]                   # 这台机器能走哪条观察路径
    python scripts/forge.py init --asset poster [--dir .]      # 从模板起步：复制 gen.py + spec.json
    python scripts/forge.py render out/a.svg [-s 2]            # 渲染 → out/a.png
    python scripts/forge.py check out/a.svg [--spec spec.json] # 硬规则 + 逐图断言（error 必须清零）

    看得见图的模型（路径 A）：
    python scripts/forge.py view out/a.png --ids               # 标出元素序号与包围盒
    python scripts/forge.py view out/a.png --crop 64,960,1136,1480 --zoom 1
    python scripts/forge.py view out/a.png --thumb 300x400     # 按实际使用尺寸看

    看不见图的模型（路径 B）：
    python scripts/forge.py table out/a.svg [--at X,Y]         # 元素表（有浏览器时是实测坐标）
    python scripts/forge.py ascii out/a.svg                    # 字符画：大致版面
    python scripts/forge.py collide out/a.svg                  # 文字是否压在花纹上（像素级）
    python scripts/forge.py stats out/a.png [--diff 上一版.png] # 墨量 / 分区 / 改动范围
    python scripts/forge.py isolate out/a.svg --only g:art     # 只渲染某些图层

    家族与纹理：
    python scripts/forge.py sheet "out/seed-*.png" --diversity # 拼图总览 + 相似度
    python scripts/forge.py tiletest out/tile.png              # 无缝检测

    闭环纪律（轮次 / 回滚 / 停止）放在这里，不放在提示词里：
    python scripts/forge.py log --round 1 --action "…" --svg out/a.svg [--spec spec.json] --verdict keep
                                                             # 量这一轮的指标、和上一轮比、记下来
    python scripts/forge.py history                        # 每轮指标的前后对比
    python scripts/forge.py snapshot out/a.svg out/a.png        # 存为当前最佳
    python scripts/forge.py status

    生成器库（先查索引；命中了就只填参数，命中不了才自己写生成器）：
    python scripts/forge.py library list                       # 读索引
    python scripts/forge.py library show poster.vertical      # 一个条目的参数表
    python scripts/forge.py library render icon.line -o out/lock.svg --set glyph=lock --png 4
    python scripts/forge.py library gate [id …]               # 入库门：确定性 / spec / 语义参数 / 扫参
    python scripts/forge.py library index --write             # 过门之后重写索引

    改过验证器之后：
    python scripts/forge.py --selftest                         # 回归：scripts/selftest/ 的样本逐个过 check

退出码：check 发现 error 时返回 1；渲染器缺失或输入有误返回 2；selftest 有失败返回 1；其余 0。
"""
import argparse
import contextlib
import datetime
import glob
import hashlib
import io
import json
import math
import os
import re
import shutil
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import forgekit as K  # noqa: E402
import recipes as R  # noqa: E402

STATE = "forge_state.json"
MARK = {"error": "✗", "warn": "!", "info": "·", "fatal": "✗"}


def say(*a):
    print(*a)


def fail(msg):
    say("! " + msg)
    sys.exit(2)


# ------------------------------------------------------------------ 公共流程
def _spec_path(svg_path, explicit):
    """spec 的位置：--spec 指定 > 图所在目录 > 上一级目录（项目根）> 当前目录。"""
    if explicit:
        return explicit
    d = os.path.dirname(os.path.abspath(svg_path))
    for cand in (d, os.path.dirname(d), os.getcwd()):
        p = os.path.join(cand, "spec.json")
        if os.path.isfile(p):
            return p
        near = [q for q in glob.glob(os.path.join(cand, "*spec.json")) if not q.endswith(".probe.json")]
        if len(near) == 1:                                  # 没有 spec.json、但目录里恰好只有一份 <名字>spec.json：就是它
            return near[0]
    return None


def load_spec(svg_path, explicit):
    p = _spec_path(svg_path, explicit)
    if not p:
        return {}
    try:
        with open(p, encoding="utf-8-sig") as f:            # utf-8-sig：容忍 PowerShell 的 Set-Content 写出的 BOM
            spec = json.load(f)
    except Exception as e:
        fail("spec 读取失败（%s）：%s" % (p, e))
    if not isinstance(spec, dict):
        fail("spec 的顶层应该是对象（%s）" % p)
    spec["_path"] = os.path.abspath(p)                    # spec 里的钩子路径相对它自己所在目录
    return spec


def _strict_xml(svg_path):
    """浏览器容错，设计软件不容错：先按 XML 严格解析一遍，不合法就不往下走。
    必须喂字节——带 encoding 声明的字符串 ElementTree 不收。"""
    with open(svg_path, "rb") as f:
        raw = f.read()
    try:
        ET.fromstring(raw)
    except ET.ParseError as e:
        fail("SVG 不是合法的 XML——浏览器容错，Illustrator / Figma / Inkscape 打不开：%s（%s）" % (e, os.path.basename(svg_path)))


def geometry(svg_path, spec, static=False, metrics=None):
    """元素几何：有浏览器就实测，否则静态近似。返回 dict(els, W, H, source, unseen)。"""
    _strict_xml(svg_path)
    data, unseen = None, []
    if metrics:
        try:
            with open(metrics, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            fail("metrics 读取失败：%s" % e)
    elif not static:
        try:
            data = K.measure(svg_path)
        except RuntimeError as e:
            say("! 浏览器测量失败，改用静态解析：%s" % e)
        if data and data.get("error"):
            say("! 浏览器测量出错，改用静态解析：%s" % data["error"])
            data = None
    if data:
        source = "browser"
    else:
        data, source = K.parse_static(svg_path), "static"
        unseen = data.get("unseen", [])
    els = K.normalize(data, source)
    W, H = float(data.get("vw") or data.get("w")), float(data.get("vh") or data.get("h"))
    c = spec.get("canvas") or {}                           # 画布以 SVG 自己的 viewBox 为准；spec 不一致只报警
    if c.get("w") and (abs(float(c["w"]) - W) > 0.5 or abs(float(c.get("h") or H) - H) > 0.5):
        say("! spec.json 的画布 %s×%s 与 SVG 的 %s×%s 不一致——以 SVG 为准。是不是套错了 spec？" % (
            c.get("w"), c.get("h"), R.num(W), R.num(H)))
    fallback = K.parse_color((spec.get("canvas") or {}).get("bg")) or ((255, 255, 255), 1.0)
    spec["_bg"] = K.mark_background(els, W, H, fallback[0])
    return dict(els=els, W=W, H=H, source=source, unseen=unseen, unverified=data.get("unverified") or [])


def pixel_pass(svg_path, g, spec):
    """像素层（需要浏览器）：原图、去文字图、以及「去文字再去 B」的图各渲染一份，逐条文字统计墨迹下面是什么。
    B 取自 outside 断言的 b。返回 (stats, over)；渲染不了就抛异常，由 analyze() 决定怎么报。"""
    targets = []
    for a in spec.get("assert") or []:
        if isinstance(a, dict) and a.get("type") == "outside" and a.get("b") and a.get("b") not in ("canvas", "safe") \
                and a["b"] not in targets:
            targets.append(a["b"])
    groups = [[]] + [["text"]] + [["text", t] for t in targets[:6]]
    css = [", ".join(K.selector_css(s) for s in grp) for grp in groups]
    try:
        bmps = K.render_variants(svg_path, css)          # 一次调用、上下堆在一页里
    except RuntimeError:                                 # 窗口被钳制放不下：退回逐个渲染
        d, bmps = tempfile.mkdtemp(prefix="forge-px-"), []
        try:
            for i, c in enumerate(css):
                p = os.path.join(d, "v%d.png" % i)
                K.render(svg_path, p, 1.0, css=c)
                bmps.append(K.Bitmap.load(p))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    return K.text_pixels(g, bmps[0], bmps[1], dict(zip(targets, bmps[2:])))


def _hooks(spec, extra_paths):
    """--extra 钩子：命令行给的文件，加上 spec 里 "extra" 写的（相对 spec 所在目录）。
    返回 (extra, 加载失败的问题)。加载失败不悄悄跳过——那等于断言没查。"""
    paths = list(extra_paths or [])
    xs = spec.get("extra") or []
    base = os.path.dirname(spec.get("_path") or "")
    for x in (xs if isinstance(xs, list) else [xs]):
        paths.append(x if os.path.isabs(x) else os.path.join(base, x))
    extra = K.load_extra(paths)
    return extra, [dict(sev="error", code="E_SPEC", msg="钩子没有加载：%s" % e, el=None) for e in extra["errors"]]


def analyze(svg_path, spec, static=False, metrics=None, want_pixels=True, extra_paths=()):
    """check / table / brief / log 共用的流程：几何 → 钩子 → spec 校验 → 像素层（有浏览器时）→ 硬规则与断言。
    返回 (g, issues, info)。"""
    g = geometry(svg_path, spec, static=static, metrics=metrics)
    extra, hook_issues = _hooks(spec, extra_paths)
    v = K.validate_spec(spec, extra)
    px, over, note = None, None, None
    if want_pixels and g["source"] == "browser":         # 包围盒会说谎：稀疏的大 path、斜线、圆。有浏览器就看像素
        if not K.find_browser():
            note = "没有浏览器可用，像素层没做——对比度 / 压花纹 / outside 是按包围盒估计的"
        else:
            try:
                px, over = pixel_pass(svg_path, g, spec)
            except Exception as e:                       # 浏览器模式却没做成像素层：必须说出来，不能悄悄退回包围盒
                note = "像素层没做成（%s）——对比度 / 压花纹 / outside 是按包围盒估计的" % e
    issues, info = K.run_rules(g["els"], g["W"], g["H"], spec, g["source"], g["unseen"], unverified=g.get("unverified", ()),
                               svg_bytes=os.path.getsize(svg_path), skip=v["skip"], pixels=px, pixels_out=over, extra=extra)
    if note:
        issues = [dict(sev="warn", code="W_NO_PIXELS", msg=note, el=None)] + issues
    info["assert_total"] = v["total"]
    info["declared"] = v["declared"]
    info["unchecked"] = v["unchecked"] + info.get("unchecked", [])
    info["pixels"] = bool(px)
    return g, hook_issues + v["issues"] + issues, info


def _spec_status(has_spec, info):
    """表头里的 spec 状态。「有」不够——要说清断言查了几条。"""
    if not has_spec:
        return "无——硬规则之外什么都没查"
    total = info.get("assert_total") or 0
    if not total:
        return "有，没有 assert——硬规则之外什么都没查"
    un = info.get("unchecked") or []
    dec = len(info.get("declared") or [])
    tag = "（声明值 %d 条）" % dec if dec else ""            # 查了，但读的是外部文件：核对的可能是生成器的声明值，不是渲染结果
    if not un:
        return "有  断言 %d 条：都查了%s" % (total, tag)
    why = {}
    for u in un:
        why[u["why"]] = why.get(u["why"], 0) + 1
    return "有  断言 %d 条：查了 %d，没查 %d（%s）%s" % (total, total - len(un), len(un), "、".join("%s %d" % kv for kv in why.items()), tag)


def numbered(g):
    """参与编号的元素：去掉满版底色。序号与 view --ids、table 一致。"""
    return [e for e in g["els"] if not e.get("is_bg")]


def print_issues(issues, brief=False):
    n_err = sum(1 for i in issues if i["sev"] == "error")
    n_warn = sum(1 for i in issues if i["sev"] == "warn")
    say("错误 %d   警告 %d" % (n_err, n_warn) if brief else "错误 %d   警告 %d   提示 %d" % (n_err, n_warn, len(issues) - n_err - n_warn))
    for i in issues:
        if brief and i["sev"] == "info":
            continue
        el = i.get("el")
        el = ("  (" + ", ".join(el) + ")") if isinstance(el, list) and el else (("  (" + el + ")") if el else "")
        say("%s %-18s %s%s" % (MARK[i["sev"]], i["code"], i["msg"], el))
    return n_err


def print_info(info):
    parts = []
    if info.get("widest"):
        w, b = info["widest"], info.get("largest_font") or {}
        ratio = info.get("type_ratio")
        s = "最宽文字 %s（占画布 %.0f%%，字号 %s）" % (w["key"], 100 * w["share"], R.num(w["font"]))
        if b:
            s += "；最大字号 %s（%spx，占画布 %.0f%%%s）" % (b["key"], R.num(b["font"]), 100 * b["share"],
                                                        "，是次级字号的 %.1f 倍" % ratio if ratio else "")
        parts.append(s)
    if info.get("fonts"):
        parts.append("字号阶梯 " + "/".join(R.num(f) for f in info["fonts"]))
    if info.get("shape_count") is not None:
        parts.append("图元 %d 个%s" % (info["shape_count"], "，" + info["reuse"] if info.get("reuse") else ""))
    if info.get("palette"):
        parts.append("填充色 " + info["palette"])
    parts.append("背景 %s%s" % (info.get("bg", ""), "；色带 " + " ".join(info["bands"]) if info.get("bands") else ""))
    say("侧写：" + "；".join(parts))


def auto_png(src, scale=1.0):
    """给 SVG 就现渲染到临时文件，给 PNG 就原样用。返回 (png 路径, 临时目录或 None)。"""
    if src.lower().endswith(".svg"):
        d = tempfile.mkdtemp(prefix="forge-img-")
        out = os.path.join(d, os.path.splitext(os.path.basename(src))[0] + ".png")
        K.render(src, out, scale)
        return out, d
    return src, None


def _scale_tag(scale):
    """放大图的文件名后缀：2 → @2x，1.5 → @1.5x，1 → 空。与 forgegen.render 的命名一致。"""
    if not scale or abs(scale - 1.0) < 1e-9:
        return ""
    return "@%sx" % (int(scale) if float(scale).is_integer() else scale)


def derived(png, suffix):
    return os.path.splitext(png)[0] + "." + suffix + ".png"


# ------------------------------------------------------------------ doctor
_FONTS = [(r"C:\Windows\Fonts\msyh.ttc", "Microsoft YaHei"), (r"C:\Windows\Fonts\simhei.ttf", "SimHei"),
          (r"C:\Windows\Fonts\Deng.ttf", "DengXian"), (r"C:\Windows\Fonts\NotoSansSC-VF.ttf", "Noto Sans SC"),
          (r"C:\Windows\Fonts\simsun.ttc", "SimSun"), ("/System/Library/Fonts/PingFang.ttc", "PingFang SC"),
          ("/System/Library/Fonts/STHeiti Medium.ttc", "Heiti SC"),
          ("/Library/Fonts/Hiragino Sans GB.ttc", "Hiragino Sans GB"),
          ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "Noto Sans CJK"),
          ("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc", "Noto Sans CJK")]


def cmd_doctor(a):
    say("Python %s · Pillow %s" % (sys.version.split()[0], "有（位图操作走它，快）" if K._PIL else "无（位图操作走纯 Python，较慢）"))
    exe, other = K.find_browser(), K.find_renderer()
    say("浏览器渲染器：%s" % (os.path.basename(exe) + "  ✓" if exe else "没有  ✗"))
    say("其它渲染器：%s" % (other[0] if other else "没有  ✗"))
    found = [name for p, name in _FONTS if os.path.isfile(p)]
    if not found and shutil.which("fc-list"):
        try:
            import subprocess
            out = subprocess.run(["fc-list", ":lang=zh", "family"], capture_output=True, timeout=10).stdout.decode("utf-8", "replace")
            found = sorted({l.split(",")[0].strip() for l in out.splitlines() if l.strip()})[:6]
        except Exception:
            pass
    say("中文字体：%s" % ("、".join(found) if found else "没找到常见的——中文会随机回退，先装一个"))
    if a.probe:
        d = tempfile.mkdtemp(prefix="forge-probe-")
        svg = os.path.join(d, "probe.svg")
        K.write_text(svg, K.R.doc(240, 120, K.R.text("t", 12, 70, "渲染与测量 probe", 28, "#111"), bg="#fff"))
        try:
            png = os.path.join(d, "probe.png")
            say("渲染：%s" % K.render(svg, png))
            m = K.measure(svg)
            say("测量：%s" % ("✓ %d 个元素" % len(m["els"]) if m and m.get("els") is not None else "✗"))
            say("图像分析：%s" % ("✓" if K.Bitmap.load(png).w == 240 else "✗"))
        except Exception as e:
            say("探测失败：%s" % e)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    say("")
    say("观察路径（由你——执行的模型——判断自己能不能直接查看 PNG）：")
    say("  A   能看图                render → view（整图 / 局部 / 使用尺寸 / 序号标注）")
    say("  B1  不能看图，有浏览器     check（实测几何）→ ascii → collide → stats --diff")
    say("  B2  不能看图，也没有浏览器 check --static → table（近似；看不懂的构造会列出来）")
    say("  C   用户在场               请用户看 render 的结果，按「截图 + 指哪」反馈")
    return 0


# ------------------------------------------------------------------ init
def cmd_init(a):
    src = os.path.join(SKILL, "examples", a.asset)
    if not os.path.isdir(src):
        fail("没有这种模板：%s（可选 poster / icon / texture / infographic）" % a.asset)
    os.makedirs(a.dir, exist_ok=True)
    copied = []
    for name in sorted(os.listdir(src)):                 # gen.py + 所有 spec*.json（有的素材带多份 spec）
        if name == "gen.py" or (name.startswith("spec") and name.endswith(".json")):
            K.write_text(os.path.join(a.dir, name),
                         K.read_text(os.path.join(src, name)).replace("__SKILL_DIR__", SKILL.replace("\\", "/")))
            copied.append(name)
    for sub in ("out", "ref", "best"):
        os.makedirs(os.path.join(a.dir, sub), exist_ok=True)
    say("✓ %s：%s；目录 out/ ref/ best/" % (a.dir, "、".join(copied)))
    say("  改 gen.py 顶部的 CONFIG 与 spec.json，然后：python gen.py && python \"%s\" check out/%s.svg --spec spec.json"
        % (os.path.abspath(sys.argv[0]).replace("\\", "/"), a.asset))
    return 0


# ------------------------------------------------------------------ render / measure
def cmd_render(a):
    out = a.out or os.path.splitext(a.svg)[0] + _scale_tag(a.scale) + ".png"    # 放大图另起名字，不覆盖 1× 图
    try:
        be = K.render(a.svg, out, a.scale)
    except Exception as e:
        fail("渲染失败：%s" % e)
    b = K.Bitmap.load(out)
    say("✓ %s  %d×%d  （%s）" % (out, b.w, b.h, be))
    return 0


def cmd_measure(a):
    try:
        m = K.measure(a.svg)
    except Exception as e:
        fail("测量失败：%s" % e)
    if m is None:
        fail("没有浏览器可用，无法实测；改用 check --static")
    out = a.out or os.path.splitext(a.svg)[0] + ".metrics.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    say("✓ %s  %d 个元素  画布 %s×%s" % (out, len(m.get("els", [])), R.num(m.get("vw", 0)), R.num(m.get("vh", 0))))
    return 0


# ------------------------------------------------------------------ check / table
def cmd_check(a):
    spec = load_spec(a.svg, a.spec)
    has_spec = bool(spec)                                # 先记下：geometry() 会往 spec 里塞内部字段
    g, issues, info = analyze(a.svg, spec, static=a.static, metrics=a.metrics, extra_paths=getattr(a, "extra", None))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(dict(file=os.path.basename(a.svg), size=[g["W"], g["H"]], source=g["source"], bg=info.get("bg"),
                           spec=dict(total=info.get("assert_total", 0), unchecked=info.get("unchecked", [])),
                           errors=sum(1 for i in issues if i["sev"] == "error"), issues=issues, info=info,
                           elements=[dict(n=n, key=e["key"], tag=e["tag"], bbox=[round(v, 1) for v in e["bbox"]],
                                          fill=R.rgb_to_hex(e["fill"]) if e["fill"] else None, font=e["font"],
                                          text=e["text"], contrast=e.get("contrast")) for n, e in enumerate(numbered(g), 1)]),
                      f, ensure_ascii=False, indent=1)
    if a.brief:
        n_err = print_issues(issues, brief=True)
    else:
        say("硬校验  %s   画布 %s×%s   几何来源：%s   spec：%s" % (
            os.path.basename(a.svg), R.num(g["W"]), R.num(g["H"]),
            ("浏览器实测" if g["source"] == "browser" else "静态近似") + ("+像素" if info.get("pixels") else ""),
            _spec_status(has_spec, info)))
        say("-" * 72)
        if not issues:
            say("✓ 没有发现问题")
        n_err = print_issues(issues)
        print_info(info)
        if n_err:
            say("下一步：每条 ✗ 都带元素 id——改生成器里对应的 token 或参数，不要手改 SVG。")
    return 1 if n_err else 0


def _row(n, e):
    x0, y0, x1, y1 = e["bbox"]
    tail = ""
    if e["tag"] == "text":
        tail = "  %spx  对比 %s  「%s」" % (R.num(e["font"] or 0), e.get("contrast", "—"), e["text"][:18])
    return "%3d  %-14s %-7s [%5.0f %5.0f %5.0f×%-5.0f] %s%s" % (
        n, e["key"][:14], e["tag"], x0, y0, x1 - x0, y1 - y0, R.rgb_to_hex(e["fill"]) if e["fill"] else ("描边" if e["stroke"] else "-"), tail)


def cmd_table(a):
    spec = load_spec(a.svg, a.spec)
    g, _, _ = analyze(a.svg, spec, static=a.static, extra_paths=getattr(a, "extra", None))      # 为了在表里填上对比度
    items = list(enumerate(numbered(g), 1))
    if a.select:
        keys = {e["key"] for e in (K.select(g["els"], a.select) or [])}
        items = [(n, e) for n, e in items if e["key"] in keys or e["id"] == a.select.lstrip("#")]
    if a.at:
        x, y = [float(v) for v in a.at.split(",")]
        hits = [(n, e) for n, e in items if e["bbox"][0] <= x <= e["bbox"][2] and e["bbox"][1] <= y <= e["bbox"][3]]
        say("点 (%s, %s) 落在 %d 个元素里（按绘制顺序，越靠后越在上面）：" % (R.num(x), R.num(y), len(hits)))
        for n, e in hits:
            say(_row(n, e))
        return 0
    rev = a.sort in ("area", "y", "x")
    items.sort(key=lambda t: (-K.area(t[1]["bbox"]) if a.sort == "area" else t[1]["bbox"][1 if a.sort == "y" else 0]), reverse=rev and a.sort == "area")
    say("画布 %s×%s   几何来源：%s   共 %d 个元素" % (R.num(g["W"]), R.num(g["H"]), "浏览器实测" if g["source"] == "browser" else "静态近似", len(items)))
    say(" 序号  key            类型    [x0    y0    宽×高  ] 填充")
    for n, e in items[:a.limit]:
        say(_row(n, e))
    if len(items) > a.limit:
        say("… 还有 %d 个（--limit 调整）" % (len(items) - a.limit))
    return 0


# ------------------------------------------------------------------ ascii / view / stats
def cmd_ascii(a):
    png, d = auto_png(a.src)
    try:
        bmp = K.Bitmap.load(png)
        region = [float(v) for v in a.region.split(",")] if a.region else None
        art = K.ascii_art(bmp, a.cols, region=region)
    finally:
        if d:
            shutil.rmtree(d, ignore_errors=True)
    say("字符画  %s   每格 ≈ %s×%s px   越重 = 与背景差别越大（%s…%s）" % (
        os.path.basename(a.src), R.num(art["cell_w"]), R.num(art["cell_h"]), K._RAMP[0], K._RAMP[-1]))
    say("+" + "-" * a.cols + "+")
    for ln in art["lines"]:
        say("|" + ln.ljust(a.cols) + "|")
    say("+" + "-" * a.cols + "+")
    return 0


def _find_svg(src):
    """view / ascii 给的是 PNG 时，找同名 SVG 来取元素几何。"""
    if src.lower().endswith(".svg"):
        return src
    p = os.path.splitext(src)[0] + ".svg"
    return p if os.path.isfile(p) else None


def cmd_view(a):
    ops = [bool(x) for x in (a.crop, a.thumb, a.ids, a.gray)]
    if a.out and sum(ops) > 1:
        fail("一次做了多种视图时不能用 -o 指定同一个文件名；省略 -o，输出会写成 <名字>.crop.png 等")
    if a.out and not os.path.isdir(os.path.dirname(os.path.abspath(a.out))):
        fail("输出目录不存在：%s" % os.path.dirname(os.path.abspath(a.out)))
    png, d = auto_png(a.src)
    base = os.path.splitext(a.src)[0] if a.src.lower().endswith(".svg") else os.path.splitext(a.src)[0]
    name = lambda suffix: a.out or base + "." + suffix + ".png"
    try:
        bmp = K.Bitmap.load(png)
        svg = _find_svg(a.src)
        k = 1.0                                   # 1 画布单位 = k 像素
        if svg:
            g = geometry(svg, {}, static=a.static)
            k = bmp.w / float(g["W"])
        elif a.size:
            k = bmp.w / float(a.size.lower().split("x")[0])
        outs = []
        if a.crop:
            if not svg and not a.size:
                fail("--crop 用的是画布坐标；src 是 PNG 时请加 --size WxH")
            x0, y0, x1, y1 = [float(v) * k for v in a.crop.split(",")]
            img = bmp.crop(x0, y0, x1, y1)
            if a.zoom > 1:
                img = img.resize(img.w * a.zoom, img.h * a.zoom)
            outs.append((name("crop"), img))
        if a.thumb:
            tw, th = [int(v) for v in a.thumb.lower().split("x")]
            r = min(tw / float(bmp.w), th / float(bmp.h))
            outs.append((name("thumb"), bmp.resize(max(1, round(bmp.w * r)), max(1, round(bmp.h * r)))))
        if a.ids:
            if not svg:
                fail("--ids 需要元素几何：请给 SVG，或把同名 SVG 放在 PNG 旁边")
            g = geometry(svg, {}, static=a.static)
            items = [(n, e["key"], e["bbox"], e["tag"]) for n, e in enumerate(numbered(g), 1)]
            if a.select:
                keys = {e["key"] for e in (K.select(g["els"], a.select) or [])}
                items = [t for t in items if t[1] in keys]
            outs.append((name("ids"), K.overlay(bmp, items, k)))
            say("序号 ↔ 元素（与 table 一致）：")
            for n, key, bbox, tag in items:
                say("  %3d  %-16s %-7s [%s]" % (n, key[:16], tag, " ".join("%.0f" % v for v in bbox)))
        if a.gray:
            outs.append((name("gray"), bmp.to_gray()))
        if not outs:
            fail("view 需要 --crop / --thumb / --ids / --gray 至少一个")
        for path, img in outs:
            img.save(path)
            say("✓ %s  %d×%d" % (path, img.w, img.h))
    finally:
        if d:
            shutil.rmtree(d, ignore_errors=True)
    return 0


def cmd_stats(a):
    png, d = auto_png(a.src)
    try:
        bmp = K.Bitmap.load(png)
        st = K.ink_stats(bmp, grid=tuple(int(v) for v in a.grid.lower().split("x")))
    finally:
        if d:
            shutil.rmtree(d, ignore_errors=True)
    gx, gy = st["grid"]
    say("像素体检  %s  %d×%d" % (os.path.basename(a.src), st["size"][0], st["size"][1]))
    if st["analysis"] != st["size"]:
        say("  （逐像素统计在 %d×%d 的降采样图上做）" % tuple(st["analysis"]))
    say("  背景色 %s   墨量 %.1f%%   有效色 %d 种   亮度熵 %.2f bit   边缘密度 %.0f%%" % (
        R.rgb_to_hex(st["bg"]), 100 * st["ink"], st["colors"], st["entropy"], 100 * st["edge"]))
    say("  分区墨量（%d×%d，左→右 上→下）：" % (gx, gy))
    for r in range(gy):
        say("    " + "  ".join("%5.1f%%" % (100 * v) for v in st["cells"][r * gx:(r + 1) * gx]))
    say("  这些只是描述量：墨量 7% 的海报和 40% 的信息图都可能是好图，没有一个通用阈值。")
    if a.diff:
        df = K.diff_stats(bmp, K.Bitmap.load(a.diff))
        say("与 %s 相比：%.1f%% 的像素变了" % (os.path.basename(a.diff), 100 * df["changed"]))
        if df["bounds"]:
            x0, y0, x1, y1 = df["bounds"]
            say("  改动集中在画布的 x %d–%d%%、y %d–%d%%" % (100 * x0, 100 * x1, 100 * y0, 100 * y1))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=1)
    return 0


# ------------------------------------------------------------------ collide / isolate / brief
def _collide_rows(svg_path, spec, g, hidden_png):
    """渲染一份去掉文字的版本，逐条文字看背后是什么颜色。返回 [{el, busy, worst, need, worst_c, flag}]。"""
    K.render(svg_path, hidden_png, 1.0, css="text{visibility:hidden !important}")
    bmp = K.Bitmap.load(hidden_png)
    k = bmp.w / float(g["W"])
    bg = spec.get("_bg", (255, 255, 255))
    rules = dict(K.DEFAULT_RULES)
    rules.update(spec.get("rules") or {})
    rows = []
    for e in [e for e in g["els"] if e["tag"] == "text"]:
        x0, y0, x1, y1 = e["bbox"]
        px0, py0 = int(x0 * k), int(y0 * k)
        px1, py1 = max(px0 + 1, int(math.ceil(x1 * k))), max(py0 + 1, int(math.ceil(y1 * k)))
        counts, total = {}, 0
        for y in range(max(0, py0), min(bmp.h, py1)):
            for x in range(max(0, px0), min(bmp.w, px1)):
                c = bmp.get(x, y)
                q = (c[0] >> 4, c[1] >> 4, c[2] >> 4)
                counts[q] = counts.get(q, 0) + 1
                total += 1
        if not total:
            continue
        dom, dom_n = max(counts.items(), key=lambda kv: kv[1])
        busy = 1.0 - dom_n / float(total)                 # 偏离主色的比例 = 文字背后的视觉变化量
        need = rules["min_contrast_large"] if (e["font"] or 0) >= 24 else rules["min_contrast"]
        fg = K.composite(e["fill"], bg, e["alpha"]) if e["fill"] else None
        worst, worst_c = None, None
        if fg:
            for q, cnt in [(dom, dom_n)] + sorted(counts.items(), key=lambda kv: -kv[1]):
                if q != dom and cnt < 0.04 * total:       # 占比不到 4% 的颜色（细线、抗锯齿边）不算数
                    continue
                c = ((q[0] << 4) + 8, (q[1] << 4) + 8, (q[2] << 4) + 8)
                ratio = R.contrast(fg, c)
                if worst is None or ratio < worst:
                    worst, worst_c = ratio, c
        flag = "✗" if (worst is not None and worst < need) else ("!" if busy > 0.12 else "✓")
        rows.append(dict(el=e, busy=busy, worst=worst, need=need, worst_c=worst_c, flag=flag))
    return rows


def cmd_collide(a):
    spec = load_spec(a.svg, a.spec)
    g, _, _ = analyze(a.svg, spec, want_pixels=False)       # collide 自己渲染去文字图，这里不用再做一遍像素层
    hidden = a.out or derived(os.path.splitext(a.svg)[0] + ".png", "no-text")
    try:
        rows = _collide_rows(a.svg, spec, g, hidden)
    except Exception as e:
        fail("无法渲染（collide 需要渲染器）：%s" % e)
    say("文字 vs 背后的像素  %s（已存去掉文字的版本 %s）" % (os.path.basename(a.svg), hidden))
    n_err = 0
    for r in rows:
        e = r["el"]
        n_err += r["flag"] == "✗"
        say("%s %-14s 背后花纹占 %4.0f%%   %s   (%s)" % (
            r["flag"], "「%s」" % (e["text"][:10] or e["key"]), 100 * r["busy"],
            ("与背后 %s 的对比 %.2f < %.1f" % (R.rgb_to_hex(r["worst_c"]), r["worst"], r["need"])) if r["flag"] == "✗" else
            (("最差对比 %.2f（≥ %.1f）" % (r["worst"], r["need"])) if r["worst"] is not None else "文字颜色无法确定"), e["key"]))
    return 1 if n_err else 0


def cmd_brief(a):
    """评审简报：只列事实，不带生成器的理由——交给一个没看过生成过程的评审者。"""
    spec = load_spec(a.svg, a.spec)
    has_spec = bool(spec)
    g, issues, info = analyze(a.svg, spec, static=a.static, extra_paths=getattr(a, "extra", None))
    use = spec.get("use") or {}
    say("评审简报  %s   %s×%s   几何来源：%s" % (os.path.basename(a.svg), R.num(g["W"]), R.num(g["H"]),
                                          "浏览器实测" if g["source"] == "browser" else "静态近似"))
    say("spec：%s" % _spec_status(has_spec, info))
    say("用途：%s   必须可用的尺寸：%s%s" % (use.get("medium", "未说明"), use.get("must_work_at") or use.get("sizes") or "未说明",
                                         "   要求无缝" if use.get("seamless") else ""))
    if spec.get("forbid"):
        say("禁止：%s" % "；".join(spec["forbid"]))
    hard = [i for i in issues if i["sev"] in ("error", "warn")]
    say("硬校验：错误 %d，警告 %d" % (sum(1 for i in hard if i["sev"] == "error"), sum(1 for i in hard if i["sev"] == "warn")))
    for i in hard:
        el = i.get("el")
        el = ("  (" + ", ".join(el) + ")") if isinstance(el, list) and el else (("  (" + el + ")") if el else "")
        say("%s %-18s %s%s" % (MARK[i["sev"]], i["code"], i["msg"], el))
    print_info(info)
    png, d = auto_png(a.svg)
    try:
        st = K.ink_stats(K.Bitmap.load(png), grid=(3, 3))
        say("分区墨量（3×3，左→右 上→下）：")
        for r in range(3):
            say("    " + "  ".join("%5.1f%%" % (100 * v) for v in st["cells"][r * 3:(r + 1) * 3]))
        rows = _collide_rows(a.svg, spec, g, os.path.join(d or ".", "forge-hidden.png"))
        bad = [r for r in rows if r["flag"] != "✓"]
        say("文字背后：%d 条文字，%d 条压在花纹上或对比不足%s" % (
            len(rows), len(bad), "：" + "、".join(r["el"]["key"] for r in bad) if bad else ""))
    except Exception as e:
        say("像素层不可用（需要渲染器）：%s" % e)
    finally:
        if d:
            shutil.rmtree(d, ignore_errors=True)
    say("")
    say("下一步：把这份简报 + 渲染图（或 table / ascii 的输出）+ references/loop.md 的评审表交给评审者。")
    say("评审者不要读 gen.py 的注释和你的思路——只看目标（spec）与事实。")
    return 0


def cmd_isolate(a):
    if bool(a.only) == bool(a.hide):
        fail("isolate 需要 --only 或 --hide 二选一")
    if a.only:
        sel = ",".join(K.selector_css(s.strip()) for s in a.only.split(","))
        css = "svg *{visibility:hidden} %s, %s *{visibility:visible}" % (sel, sel)
    else:
        sel = ",".join(K.selector_css(s.strip()) for s in a.hide.split(","))
        css = "%s, %s *{visibility:hidden}" % (sel, sel)
    out = a.out or derived(os.path.splitext(a.svg)[0] + ".png", "only" if a.only else "hide")
    try:
        K.render(a.svg, out, a.scale, css=css)
    except Exception as e:
        fail("无法渲染（isolate 需要渲染器）：%s" % e)
    say("✓ %s  （%s %s）" % (out, "只显示" if a.only else "隐藏", a.only or a.hide))
    say("  选择器写法：#id · g:组id · .class · text · rect · path · *")
    return 0


# ------------------------------------------------------------------ sheet / tiletest
def _expand(patterns):
    out = []
    for p in patterns:
        for f in sorted(glob.glob(p)) or ([p] if os.path.isfile(p) else []):
            if f not in out:
                out.append(f)
    return out


def cmd_sheet(a):
    paths = _expand(a.images)
    if not paths:
        fail("没有找到图片")
    bmps = [K.Bitmap.load(p) for p in paths]
    sheet = K.contact_sheet(bmps, a.cols, a.cell)
    out = a.out or "sheet.png"
    sheet.save(out)
    say("✓ %s  %d×%d  （%d 张）" % (out, sheet.w, sheet.h, len(bmps)))
    for n, p in enumerate(paths, 1):
        say("  %2d  %s" % (n, os.path.basename(p)))
    if a.diversity and len(bmps) > 1:
        sizes = {(b.w, b.h) for b in bmps}
        if len(sizes) > 1:
            say("  注意：图片尺寸不一致（%s），相似度仅供参考" % "、".join("%d×%d" % s for s in sorted(sizes)))
        pairs = []
        for i in range(len(bmps)):
            for j in range(i + 1, len(bmps)):
                s = K.similarity(bmps[i], bmps[j])
                pairs.append((i, j, s))
        say("  相似度（struct：版面相关，≥0.90 很像；dhash：梯度一致率；ncd：压缩距离，≤0.15 很像）")
        for i, j, s in pairs:
            alike = s["struct"] >= 0.90 or s["dhash"] >= 0.90 or s["ncd"] <= 0.15
            say("  %s %2d–%2d  struct %.3f   dhash %.3f   ncd %.3f" % ("!" if alike else " ", i + 1, j + 1, s["struct"], s["dhash"], s["ncd"]))
        alike_n = sum(1 for i, j, s in pairs if s["struct"] >= 0.90 or s["dhash"] >= 0.90 or s["ncd"] <= 0.15)
        say("  %d/%d 对很像。同一生成器只换配色通常就是这一类；要像「一家」又各不相同，就让种子去选骨架、密度、构图，不只是选颜色。"
            % (alike_n, len(pairs)))
    return 0


def cmd_tiletest(a):
    name = a.png
    if name.lower().endswith(".svg"):                       # 给的是 SVG：先渲成 PNG 再测，预览仍按 SVG 的名字起
        png = os.path.splitext(name)[0] + ".png"
        try:
            K.render(name, png, 1.0)
        except Exception as e:
            fail("渲染失败：%s" % e)
        name = png
    bmp = K.Bitmap.load(name)
    s = K.seam_ratio(bmp)
    worst = max(s["x"], s["y"])
    verdict = ("✓ 看不出缝" if worst <= 1.2 else
               "! 存疑：点开下面的平铺预览，盯着中线看；看不出就过" if worst <= 2 else "✗ 有可见的接缝")
    say("无缝检测  %s   左右接缝比 %s   上下接缝比 %s   %s" % (os.path.basename(a.png), s["x"], s["y"], verdict))
    say("  这是个筛查而不是证明：硬缝（渐变、错位、不连续）基本都会被抓到，很细微的缝可能漏——拿不准就看预览或请用户看。")
    if worst > 2:
        say("  对策：噪声函数传 period（recipes.fbm 的 period 参数）让格点取模；格数、行列数取整；波纹的振幅别让它越出瓦片。")
    n = max(1, a.tiles)
    out = K.Bitmap(bmp.w * n, bmp.h * n).mut()
    for j in range(n):
        for i in range(n):
            _blit(out, bmp, i * bmp.w, j * bmp.h)
    path = a.out or derived(a.png, "tiled%d" % n)          # 预览的名字跟着输入走：传 SVG 就挨着 SVG
    out.save(path)
    say("✓ %s  （%d×%d 平铺预览，看接缝就点开它）" % (path, n, n))
    return 0 if worst <= 2 else 1


def _blit(dst, src, x, y):
    dst.mut()
    for yy in range(src.h):
        o = ((y + yy) * dst.w + x) * 3
        i = yy * src.w * 3
        dst.px[o:o + src.w * 3] = src.px[i:i + src.w * 3]


# ------------------------------------------------------------------ log / status / snapshot
def _state(a, create=False):
    p = os.path.join(a.dir, STATE)
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f), p
    if not create:
        fail("还没有日志（%s）。每轮结束时用 log 记一笔。" % p)
    return {"rounds": [], "best": 0}, p


METRICS = [("errors", "错误"), ("warns", "警告"), ("assert_total", "断言总数"), ("assert_unchecked", "断言没查"),
           ("contrast_min", "对比度最小"), ("over_art", "压花纹"), ("widest_share", "最宽占比"), ("type_ratio", "字号倍数"),
           ("shapes", "图元"), ("colors", "填色"), ("bytes", "字节")]     # infos 也存，但默认不显示（只是提示条数）


def measure(svg_path, spec, static=False, extra_paths=()):
    """量一张图现在的样子：跑一遍 check，抽出能比的数字。数字由工具量，不由执行者报。返回 (指标, 问题列表)。"""
    g, issues, info = analyze(svg_path, spec, static=static, extra_paths=extra_paths)
    contrast = [e["contrast"] for e in g["els"] if e["tag"] == "text" and e.get("contrast") is not None]
    m = dict(errors=sum(i["sev"] == "error" for i in issues), warns=sum(i["sev"] == "warn" for i in issues),
             infos=sum(i["sev"] == "info" for i in issues), assert_total=info.get("assert_total") or 0,
             assert_unchecked=len(info.get("unchecked") or []), contrast_min=round(min(contrast), 2) if contrast else None,
             over_art=sum(1 for i in issues if i["code"] == "I_TEXT_OVER_ART"),
             widest_share=(info.get("widest") or {}).get("share"), type_ratio=info.get("type_ratio"),
             shapes=info.get("shape_count"), colors=len((info.get("palette") or "").split()), bytes=os.path.getsize(svg_path))
    for fn in _hooks(spec, extra_paths)[0]["metrics"]:     # 钩子自己关心的指标
        m.update(fn(issues, info) or {})
    return m, issues


def _num(v):
    if v is None:
        return "—"
    if isinstance(v, float):
        s = ("%.2f" % v).rstrip("0").rstrip(".")
        return "0" if s in ("", "-0") else s
    return str(v)


def _pad(s, w):
    """按显示宽度补空格：中文占两格。"""
    wide = sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in s)
    return s + " " * max(1, w - wide)


def _delta(prev, cur, only=None):
    """「错误 5→0，警告 2，…」：和上一轮比变了的写前后，没变的只写现在。"""
    known = dict(METRICS)
    keys = [k.strip() for k in only.split(",") if k.strip()] if only else \
        [k for k, _ in METRICS] + sorted(k for k in cur if k not in known and k != "infos")
    parts = []
    for k in keys:
        if prev is None or prev.get(k) == cur.get(k):
            parts.append("%s %s" % (known.get(k, k), _num(cur.get(k))))
        else:
            parts.append("%s %s→%s" % (known.get(k, k), _num(prev.get(k)), _num(cur.get(k))))
    return "，".join(parts)


def _errors(r):
    """一轮的错误数。新版存在 metrics 里；旧版状态文件直接放在轮次里；没有指标返回 None。"""
    m = r.get("metrics")
    return m["errors"] if m else r.get("errors")


def cmd_log(a):
    if not a.svg and not a.no_check:
        fail("log 要量这一轮的指标：加 --svg out/a.svg（工具自己跑 check）。确实没有图可量，就加 --no-check——"
             "这一轮会记成「没有指标」，status 不会替你下结论")
    if not os.path.isdir(a.dir):
        os.makedirs(a.dir)                                  # 每张图一个状态目录时，第一笔 log 不该因为目录还没建就崩
    st, p = _state(a, create=True)
    rec = dict(round=a.round, action=a.action, verdict=a.verdict, note=a.note or "", metrics=None,
               time=datetime.datetime.now().strftime("%H:%M:%S"))
    if a.svg:
        spec = load_spec(a.svg, a.spec)
        m, _ = measure(a.svg, spec, static=a.static, extra_paths=a.extra)
        with open(a.svg, "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()[:12]
        rec.update(svg=a.svg, svg_sha=sha, spec=spec.get("_path"), metrics=m)   # 记下量的是哪一版图
    st["rounds"] = sorted([r for r in st["rounds"] if r["round"] != a.round] + [rec], key=lambda r: r["round"])
    if a.verdict == "keep":
        st["best"] = a.round
    if a.budget:
        st["budget"] = a.budget
    with open(p, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    prev = [r for r in st["rounds"] if r["round"] < a.round and r.get("metrics")]
    prev = prev[-1] if prev else None
    if rec["metrics"]:
        say("第 %d 轮指标%s：%s" % (a.round, "（和第 %d 轮比）" % prev["round"] if prev else "",
                                _delta(prev["metrics"] if prev else None, rec["metrics"], a.only)))
    else:
        say("第 %d 轮没有指标（--no-check）：不知道硬错误是否清零。" % a.round)
    return cmd_status(a)


def cmd_history(a):
    st, p = _state(a)
    rows = [r for r in st["rounds"] if r.get("metrics")]
    if not rows:
        say("日志里没有带指标的轮次（%s）。forge log 带 --svg 才会量指标。" % p)
        return 0
    known = dict(METRICS)
    keys = [k.strip() for k in a.only.split(",") if k.strip()] if a.only else \
        [k for k, _ in METRICS] + sorted({k for r in rows for k in r["metrics"] if k not in known and k != "infos"})
    say(_pad("轮次", 6) + _pad("判定", 7) + _pad("动作", 25) + " ".join(_pad(known.get(k, k), 12) for k in keys))
    for i, r in enumerate(rows):
        prev = rows[i - 1]["metrics"] if i else None
        cells = [_pad("%s→%s" % (_num(prev.get(k)), _num(r["metrics"].get(k))) if prev is not None and prev.get(k) != r["metrics"].get(k)
                       else _num(r["metrics"].get(k)), 12) for k in keys]
        say(_pad("%d" % r["round"], 6) + _pad({"keep": "保留", "rollback": "回滚", "stop": "停"}.get(r["verdict"], r["verdict"]), 7)
            + _pad(r["action"][:24], 25) + " ".join(cells))
    say("第 2 轮起写「上一轮→这一轮」，没变的只写现在的值。数字是 forge log 带 --svg 时工具量的，不是执行者报的。")
    return 0


def cmd_status(a):
    st, p = _state(a)
    if a.budget:
        st["budget"] = a.budget
    rounds, budget = st["rounds"], st.get("budget")
    flat = 0
    for r in reversed(rounds):
        if r["verdict"] == "keep":
            break
        flat += 1
    say("轮次 %d%s   当前最佳：第 %s 轮%s   日志：%s" % (
        len(rounds), ("/%d" % budget) if budget else "", st.get("best") or "—",
        ("   连续 %d 轮无改进" % flat) if flat else "", p))
    for r in rounds[-6:]:
        err = _errors(r)
        say("  第 %d 轮  %-8s error %s   %s" % (r["round"], {"keep": "保留", "rollback": "回滚", "stop": "停"}.get(r["verdict"], r["verdict"]),
                                               "—" if err is None else err, r["action"]))
    last = rounds[-1] if rounds else None
    if budget and len(rounds) >= budget:
        say("→ 预算用完：交付 best/ 里的版本，停。")
    elif flat >= 2:
        say("→ 连续 2 轮没有保留下来的改进：停。回报是递减的，继续改多半是换个样子而不是更好。")
    elif last and last["verdict"] == "stop":
        say("→ 已标记停止。")
    elif last and _errors(last) is None:
        say("→ 最后一轮没有指标（log 没带 --svg）：不知道硬错误是否清零。先用 check 看清楚，再决定下一轮。")
    elif last and _errors(last) == 0 and last["verdict"] == "keep":
        say("→ 硬错误已清零。接下来由评审者（不是生成者）决定：说不出「改哪个元素、为什么改」就停。")
    elif last:
        say("→ 继续：下一轮只改一类问题。")
    else:
        say("→ 还没有轮次。先 render + check，再记第 1 轮。")
    return 0


def cmd_snapshot(a):
    st, p = _state(a, create=True)
    files = _expand(a.files)
    if not files:
        fail("没有要保存的文件")
    os.makedirs(os.path.join(a.dir, "best"), exist_ok=True)
    for f in files:
        shutil.copyfile(f, os.path.join(a.dir, "best", os.path.basename(f)))
    st["snapshot"] = len(st["rounds"])
    with open(p, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    say("✓ 已存入 %s（第 %d 轮）：%s" % (os.path.join(a.dir, "best"), len(st["rounds"]), "、".join(os.path.basename(f) for f in files)))
    return 0


# ------------------------------------------------------------------ library
def cmd_library(a):
    """生成器库的子命令。实现都在 forgegen 包里；没安装时用技能目录里的那一份。"""
    if SKILL not in sys.path:
        sys.path.insert(0, SKILL)
    import forgegen.cli
    return forgegen.cli.run(a, sys.modules[__name__])


# ------------------------------------------------------------------ prove
_PROBE_FLIP = {"edge": {"left": "right", "right": "left", "center": "right", "top": "bottom", "bottom": "top", "middle": "bottom"},
               "dir": {"above": "below", "below": "above", "left-of": "right-of", "right-of": "left-of"}}


def _probe_break(a, cand):
    """把一条断言改成一个必然失败、但仍被验证器认得的值。cand 是图里真存在的元素 id。
    没有准备失败值的类型（例如钩子加的）返回 None。"""
    b = dict(a)
    t = b["type"]
    if t == "count":
        b.update({"n": b["n"] + 7} if "n" in b else {"min": 999})
    elif t == "inside":
        b["b"] = "#" + cand
    elif t == "outside":
        b["b"] = "safe"                                     # a 在安全区里面，所以「在安全区外面」必然不成立
    elif t in ("gap", "inset", "pair_gap"):
        b["min"] = 9999
    elif t == "align":
        b["edge"] = _PROBE_FLIP["edge"].get(b.get("edge"), "left")
    elif t == "order":
        b["dir"] = _PROBE_FLIP["dir"].get(b.get("dir"), "below")
    elif t == "font_min":
        b["min"] = 999
    elif t == "font_max":
        b["max"] = 1
    elif t == "size_min":
        b.update(min_w=99999, min_h=99999)
    elif t == "stroke_in":
        b["values"] = [999]
    else:
        return None
    return b


def _probe_cand(svg_path):
    """给 inside 的探针找一个「真存在、又装不下 a」的元素：文档里第一个带 id 的文字。"""
    with open(svg_path, encoding="utf-8") as f:
        txt = f.read()
    for m in re.finditer(r"<text\b([^>]*)>", txt):
        i = re.search(r'\bid="([^"]+)"', m.group(1))
        if i:
            return i.group(1)
    for m in re.finditer(r'\bid="([^"]+)"', txt):
        if m.group(1) not in ("bg", "background"):
            return m.group(1)
    fail("图里找不到带 id 的元素，没法给 inside 断言准备失败值")


def _probe_run(svg, spec):
    """带一份 spec 跑一次 check 的流程，返回硬错误的代码集合。analyze 自己不打印，所以直接取它返回的问题列表。"""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            g, issues, info = analyze(svg, spec)
        return set(i["code"] for i in issues if i["sev"] == "error")
    except SystemExit:                                       # check 自己放弃了（例如不是合法 XML）
        return set(["ABORTED"])


def cmd_prove(a):
    """逐条证伪：把 spec 里每条断言改成一个必然失败的值，各跑一次 check——必须看到 ✗ 才算这条断言真的在查。"""
    spec = load_spec(a.svg, a.spec)
    asserts = spec.get("assert") or []
    if not asserts:
        fail("这份 spec 里没有 assert，没有可证伪的断言")
    if not os.path.isfile(a.svg):
        fail("找不到文件：%s" % a.svg)
    base = _probe_run(a.svg, spec)
    if "ABORTED" in base:
        fail("这张图带着这份 spec 跑不了 check（例如不是合法 XML，或 spec 本身有问题）：先让 check 跑通")
    cand = _probe_cand(a.svg)
    tmp = spec["_path"] + ".probe.json"
    bad = []
    say("证伪  %s   断言 %d 条（基线错误码：%s）" % (os.path.basename(a.svg), len(asserts), "、".join(sorted(base)) or "无"))
    for i, aOne in enumerate(asserts):
        if a.index is not None and a.index != i:
            continue
        broken = _probe_break(aOne, cand)
        if broken is None:
            say("  %d  %-10s 没有准备失败值（钩子加的类型要手工证伪）" % (i + 1, aOne.get("type")))
            bad.append(i + 1)
            continue
        probe = dict(spec)
        probe["assert"] = [broken]
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(probe, f, ensure_ascii=False, indent=2)
        try:
            out = _probe_run(a.svg, probe)
        finally:
            if os.path.isfile(tmp):
                os.remove(tmp)
        new = sorted(c for c in out if c not in base)
        if new:
            say("  %d  %-10s ✓ 改坏后报了 %s   %s" % (i + 1, aOne.get("type"), "、".join(new), (aOne.get("why") or "")[:40]))
        else:
            say("  %d  %-10s ✗ 改坏了也没报错——这条断言没在查，改写法   %s" % (i + 1, aOne.get("type"), (aOne.get("why") or "")[:40]))
            bad.append(i + 1)
    say("结论：%s" % ("每条断言都真的在查" if not bad else "没证伪的断言：%s" % bad))
    return 1 if bad else 0


# ------------------------------------------------------------------ selftest
# 回归用例。每个样本只复现一类缺陷，放在 scripts/selftest/；期望写在下面的表里，不写进样本。
# b=True 的用例要浏览器（裁剪、像素层）；没有浏览器时报「跳过」，不计入通过。
_SELFTEST_MARK = "# ------------------------------------------------------------------ selftest"
class _Result:
    def __init__(self, code, issues, info, out):
        self.code, self.issues, self.info, self.out = code, issues, info, out

    def has(self, code, sub=None):
        return [i for i in self.issues if i["code"] == code and (sub is None or sub in _itext(i))]


def _itext(i):
    el = i.get("el")
    return i["msg"] + " " + (", ".join(el) if isinstance(el, list) else (el or ""))


def _ink_extent(bmp):
    """非白像素的包围盒，按画布宽高归一：内容占到了画布的哪一段。空白图返回 None。"""
    x0, y0, x1, y1, px, w = bmp.w, bmp.h, -1, -1, bmp.px, bmp.w
    for y in range(bmp.h):
        base = y * w * 3
        if px[base:base + w * 3] == b"\xff" * (w * 3):
            continue
        for x in range(w):
            if px[base + x * 3:base + x * 3 + 3] != b"\xff\xff\xff":
                x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x + 1), max(y1, y + 1)
    return (x0 / w, y0 / bmp.h, x1 / w, y1 / bmp.h) if x1 >= 0 else None


def _self_run(argv):
    """在进程内跑一条 forge 命令，返回 (退出码, 标准输出)。"""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            code = main(list(argv))
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 2
    return code, buf.getvalue()


def _self_check(svg, spec=None, static=False):
    """在进程内跑一次 check，拿回退出码、问题列表、侧写与标准输出。"""
    d = tempfile.mkdtemp(prefix="forge-selftest-")
    js = os.path.join(d, "out.json")
    code, out = _self_run(["check", svg, "--json", js] + (["--spec", spec] if spec else []) + (["--static"] if static else []))
    issues, info = [], {}
    if os.path.isfile(js):
        with open(js, encoding="utf-8") as f:
            data = json.load(f)
        issues, info = data["issues"], data.get("info") or {}
    shutil.rmtree(d, ignore_errors=True)
    return _Result(code, issues, info, out)


def _self_cases():
    T = os.path.join(HERE, "selftest")

    def quiet(r):
        return [] if not r.issues else ["干净样本报了 %d 条：%s" % (len(r.issues), " ".join(i["code"] for i in r.issues))]

    def defaults(r):
        got = (K.DEFAULT_RULES.get("max_bytes"), K.DEFAULT_RULES.get("max_elements"))
        return [] if got == (256 * 1024, 300) else ["默认上限是 %s / %s" % got]

    def both(r):
        ok = (r.info.get("largest_font") or {}).get("key") == "t-num" and (r.info.get("widest") or {}).get("key") == "t-title"
        return [] if ok else ["侧写：%s" % {k: r.info.get(k) for k in ("largest_font", "widest")}]

    def logflow(_):
        """log 自己量指标、history 出前后对比、没图可量要明说。"""
        bad, d = [], tempfile.mkdtemp(prefix="forge-selftest-log-")
        try:
            c1, o1 = _self_run(["log", "--round", "1", "--action", "初版", "--svg", os.path.join(T, "clean.svg"), "--dir", d, "--static"])
            c2, o2 = _self_run(["log", "--round", "2", "--action", "改坏了", "--svg", os.path.join(T, "two-tone.svg"),
                                "--dir", d, "--static", "--verdict", "keep"])
            c3, o3 = _self_run(["history", "--dir", d])
            c4, o4 = _self_run(["log", "--round", "3", "--action", "没带图", "--dir", d, "--static"])
            c5, o5 = _self_run(["log", "--round", "3", "--action", "确实没图", "--dir", d, "--static", "--no-check"])
            with open(os.path.join(d, STATE), encoding="utf-8") as f:
                m = [r.get("metrics") for r in json.load(f)["rounds"]]
            if (c1, c2, c3, c5) != (0, 0, 0, 0):
                bad.append("log / history 退出码 %s %s %s %s" % (c1, c2, c3, c5))
            if not (m[0] and m[0].get("errors") == 0 and m[1] and m[1].get("errors") == 1):
                bad.append("指标不对：%s" % (m[0], m[1]))
            if m[2] is not None:
                bad.append("--no-check 的那一轮不该有指标：%s" % m[2])
            if "错误 0→1" not in o2:
                bad.append("第 2 轮的 log 没有印出和上一轮的对比：%s" % o2[-200:])
            if "0→1" not in o3:
                bad.append("history 没有前后对比：%s" % o3)
            if c4 != 2:
                bad.append("没带 --svg 也没有 --no-check 时应该退出 2，现在是 %s" % c4)
            if "没有指标" not in o5:
                bad.append("--no-check 的那一轮 status 没有说明它没有指标：%s" % o5[-200:])
            return bad
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def scales(_):
        """render -s 2：画布放大时内容要跟着放大——交付的 @2x 就是这么出的。"""
        bad, d = [], tempfile.mkdtemp(prefix="forge-selftest-scale-")
        try:
            ext = []
            for s in (1, 2):
                p = os.path.join(d, "x%d.png" % s)
                _self_run(["render", os.path.join(T, "clean.svg"), "-s", str(s), "-o", p])
                if not os.path.isfile(p):
                    return ["render -s %d 没有产出文件" % s]
                ext.append(_ink_extent(K.Bitmap.load(p)))
            e1, e2 = ext
            if e1 is None or e2 is None:
                bad.append("渲染图是空白的：%s" % (ext,))
            elif max(abs(a - b) for a, b in zip(e1, e2)) > 0.01:
                bad.append("放大后内容没有跟着放大：非白区域在画布上的范围 1x %s → 2x %s" % (
                    ["%.3f" % v for v in e1], ["%.3f" % v for v in e2]))
            return bad
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def library(_):
        """生成器库：每个条目两个进程产出一致、扫参结果对得上这一版、索引没过期；出图与样板一致；写错参数要报。"""
        bad, d = [], tempfile.mkdtemp(prefix="forge-selftest-lib-")
        try:
            c, o = _self_run(["library", "check"])
            if c != 0:
                bad.append("library check 没通过：%s" % o.strip()[-300:])
            out = os.path.join(d, "key.svg")
            c, o = _self_run(["library", "render", "icon.line", "-o", out, "--set", "glyph=key"])
            ref = open(os.path.join(SKILL, "examples", "icon", "out", "icon-key.svg"), encoding="utf-8").read().replace("\r\n", "\n")
            if c != 0 or not os.path.isfile(out):
                bad.append("library render 没有产出：%s" % o.strip()[-200:])
            elif open(out, encoding="utf-8").read() != ref:
                bad.append("库出的 icon-key.svg 与样板 examples/icon/out/icon-key.svg 不一致")
            c, o = _self_run(["library", "render", "icon.line", "-o", out, "--set", "glyph=padlock"])
            if c != 2 or "padlock" not in o:
                bad.append("参数取值写错应该退出 2 并说明现在给的是什么，现在是 %s" % c)
            c, o = _self_run(["library", "show", "posterr.vertical"])
            if c != 2 or "poster.vertical" not in o:
                bad.append("id 写错应该退出 2 并提示相近的 id，现在是 %s" % c)
            return bad
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def docsync(_):
        """文档对表：验证器会报的每个代码、每种断言、rules 的每个键，文档里都得找得到——不然文档在悄悄过时。"""
        bad = []
        refs = os.path.join(SKILL, "references")
        read = lambda p: open(p, encoding="utf-8").read()
        S, I, L = read(os.path.join(SKILL, "SKILL.md")), read(os.path.join(refs, "interface.md")), read(os.path.join(refs, "loop.md"))
        for t in sorted(K.ASSERT_TYPES):
            if "`%s`" % t not in S:
                bad.append("SKILL.md 里没有断言 %s" % t)
            if "`%s`" % t not in I:
                bad.append("interface.md 里没有断言 %s" % t)
        for k in sorted(K.DEFAULT_RULES):
            if "`%s`" % k not in I:
                bad.append("interface.md 里没有 rules 的键 %s" % k)
        src = read(os.path.join(HERE, "forgekit.py")) + read(os.path.join(HERE, "forge.py")).split(_SELFTEST_MARK)[0]
        for c in sorted(set(re.findall(r'"([EWI]_[A-Z0-9_]+)"', src))):
            if "`%s`" % c not in I:
                bad.append("验证器会报 %s，interface.md 的问题代码表里没有" % c)
            if "`%s`" % c not in L:
                bad.append("验证器会报 %s，loop.md 的问题代码表里没有" % c)
        return bad

    C = []

    def add(tag, name, svg, spec=None, b=False, static=False, **kw):
        C.append(dict(tag=tag, name=name, svg=os.path.join(T, svg), spec=os.path.join(T, spec) if spec else None,
                      b=b, also_static=static, **kw))

    add("对照", "正常样本、不带 spec：零问题", "clean.svg", exit=0, static=True, checks=[quiet])
    add("对照", "正常样本、合法 spec（含 asset / budget / why / note 说明字段）：零问题", "clean.svg", "spec-ok.json",
        exit=0, static=True, checks=[quiet])
    add("F1", "非法 XML 必须退出 2", "bad-xml.svg", exit=2)
    add("F2", "assertions（应为 assert）加未知类型：明说没识别、没查", "clean.svg", "spec-foreign.json", static=True,
        want=[("E_SPEC", "assertions")], want_out=["没查 2"], never_out=["✓ 没有发现问题"])
    add("F2", "size_min 写了 min：明说参数不对", "clean.svg", "spec-vacuous.json", static=True, want=[("E_ASSERT_SPEC", "min")])
    add("F2", "没有 assert 的 spec：明说硬规则之外什么都没查", "clean.svg", "spec-bare.json", static=True, want_out=["什么都没查"])
    add("F3", "稀疏合并 path 的包围盒不算实色底", "sparse-merged.svg", "sparse-merged.json", b=True,
        never=["E_CONTRAST", "E_ASSERT_OUTSIDE", "I_TEXT_OVER_ART"])
    add("F3", "文字真压在合并 path 的实心部分：必须报", "sparse-merged-bad.svg", "sparse-merged-bad.json", b=True,
        want=["E_CONTRAST", "E_ASSERT_OUTSIDE"])
    add("F4", "被矩形 clipPath 裁住的部分不算越界（除此之外零问题）", "clip-group.svg", b=True, never=["E_OUT", "W_MARGIN", "W_CLIP_UNCHECKED"],
        checks=[quiet])
    add("F4", "裁剪框自己也出了画布：仍要报越界", "clip-outside.svg", b=True, want=[("E_OUT", "sun")])
    add("F4", "非矩形裁剪记为未检查", "clip-complex.svg", b=True, want=["W_CLIP_UNCHECKED"])
    add("F5", "贴边通栏算背景：不报边距，色带上的字按色带算对比度", "two-tone.svg", static=True,
        never=["W_MARGIN", "E_OUT", ("E_CONTRAST", "t-sky"), ("E_CONTRAST", "t-ground")], want=[("E_CONTRAST", "t-bad")])
    add("F5", "无填充的边框不算压文字；连线穿字要报，候选是连线不是边框", "frame.svg", static=True,
        count=[("I_TEXT_OVER_ART", 1)], want=[("I_TEXT_OVER_ART", "link")], never=[("I_TEXT_OVER_ART", "frame"), "E_CONTRAST"])
    add("F6", "gap 表达不了包含：提示改用 inset；inset 本身能查、也能报", "inset.svg", "inset.json", static=True,
        want=[("E_ASSERT_GAP", "inset"), ("E_ASSERT_INSET", "t-top")], never=[("E_ASSERT_INSET", "t-last")])
    add("F7", "文件字节数与图元数各有一条上限", "many.svg", "many.json", static=True, want=["W_BYTES", "W_COUNT"])
    add("报错", "断言不成立：报错里写明阈值，不成立的断言通过", "clean.svg", "size.json", static=True,
        want=[("E_ASSERT_SIZE", "宽≥500")], never=["E_ASSERT_ALIGN"], want_out=["断言 2 条：都查了"])
    add("报错", "rules 里有不认识的键：列出可用键，check 不跟着崩", "clean.svg", "spec-unknown-rules.json", static=True, exit=0,
        want=[("W_SPEC", "contrast")], want_out=["min_contrast"], never=["E_SPEC"])
    add("报错", "font_min 不写 a：只查文字，图元继承来的字号不算；名字写 * 不写 None", "clean.svg", "fontmin.json", static=True,
        want=[("E_ASSERT_FONT", "t-sub"), ("E_ASSERT_FONT", "t-foot")], never=[("E_ASSERT_FONT", "dot"), ("E_ASSERT_FONT", "bg")],
        want_out=["* 字号≥30"])
    add("F7", "默认上限：256 KB / 300 个图元", "clean.svg", checks=[defaults])
    add("F8", "侧写同时报最大字号与最宽文字", "profile.svg", want_out=["t-num", "t-title"], checks=[both])
    add("钩子", "spec 里挂钩子：新断言类型能用，正常的不报；选择器与枚举值不会被当成外部文件", "extra.svg", "extra-ok.json", static=True,
        exit=0, want_out=["都查了"], never=["I_SIDE_FILE"], checks=[quiet])
    add("钩子", "钩子读外部文件：查了，但表头与提示都标明是声明值", "extra.svg", "spec-side.json", static=True, exit=0,
        want=[("I_SIDE_FILE", "side.json")], want_out=["声明值 1 条", "都查了"], never=["E_SPEC", "E_DECLARED_COUNT"])
    add("钩子", "钩子断言不成立：必须报", "extra.svg", "extra-bad.json", static=True, want=["E_CENTER_IN"])
    add("钩子", "钩子断言的参数写错：和内置断言一样明说", "extra.svg", "extra-param.json", static=True, want=[("E_ASSERT_SPEC", "「min」")])
    add("钩子", "钩子自己出错：报错、算没查，check 不跟着崩", "extra.svg", "extra-boom.json", static=True, want=["E_EXTRA"], want_out=["没查 1"])
    add("钩子", "没挂钩子却用了它的类型：报没识别，不悄悄放过", "extra.svg", "extra-missing.json", static=True, want=[("E_ASSERT_SPEC", "没识别")])
    add("钩子", "钩子想覆盖内置类型：拒绝，内置的照常工作", "extra.svg", "extra-collide.json", static=True,
        want=[("E_SPEC", "重名")], never=["E_ASSERT_INSIDE"])
    add("钩子", "钩子里对象不存在：算没查，原因写进表头", "extra.svg", "extra-absent.json", static=True, want_out=["对象不存在 1"])
    add("日志", "log 自己量指标，history 出前后对比；没图可量要明说", "clean.svg", checks=[logflow])
    add("渲染", "render -s 2：画布放大，内容跟着放大（@2x 交付）", "clean.svg", b=True, checks=[scales])
    def proving(_):
        """证伪：内置类型的断言逐条改坏都要报错；对象不存在的断言（恒成立）必须被点名。"""
        bad, d = [], tempfile.mkdtemp(prefix="forge-selftest-prove-")
        try:
            c, o = _self_run(["prove", os.path.join(T, "clean.svg"), "--spec", os.path.join(T, "spec-ok.json")])
            if c != 0 or "每条断言都真的在查" not in o or o.count("✓") < 7:
                bad.append("spec-ok 的 7 条断言应该都能证伪（退出码 %s）：%s" % (c, o[-300:]))
            vac = os.path.join(d, "spec.json")
            with open(vac, "w", encoding="utf-8") as f:                  # 对象不存在：这条断言恒成立
                json.dump({"assert": [{"type": "gap", "a": "no-such-id", "b": "t-foot", "min": 10},
                                      {"type": "font_min", "a": "text", "min": 12}]}, f)
            svg = os.path.join(d, "a.svg")
            shutil.copy(os.path.join(T, "clean.svg"), svg)
            c, o = _self_run(["prove", svg])
            if c != 1 or "没证伪的断言：[1]" not in o or "✓" not in o:
                bad.append("对象不存在的断言应该被点名、其余照常证伪、退出 1（退出码 %s）：%s" % (c, o[-300:]))
            return bad
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def naming(_):
        """render -s 2 不给 -o：出 <名字>@2x.png，不覆盖 1× 图；log --dir 目录不存在时自己建。"""
        bad, d = [], tempfile.mkdtemp(prefix="forge-selftest-name-")
        try:
            svg = os.path.join(d, "a.svg")
            shutil.copy(os.path.join(T, "clean.svg"), svg)
            for sc in ("1", "2"):
                c, o = _self_run(["render", svg, "-s", sc])
                if c != 0:
                    return ["render -s %s 失败：%s" % (sc, o[-200:])]
            if not os.path.isfile(os.path.join(d, "a@2x.png")):
                bad.append("render -s 2 不给 -o 时应该出 a@2x.png")
            if K.Bitmap.load(os.path.join(d, "a.png")).w != 400:
                bad.append("render -s 2 覆盖了 1× 图")
            nd = os.path.join(d, "new", "sub")
            c, o = _self_run(["log", "--dir", nd, "--round", "1", "--action", "x", "--no-check"])
            if c != 0 or not os.path.isfile(os.path.join(nd, "forge_state.json")):
                bad.append("log --dir 指向不存在的目录时应该自己建（退出码 %s）：%s" % (c, o[-200:]))
            return bad
        finally:
            shutil.rmtree(d, ignore_errors=True)

    add("证伪", "prove：每条断言改坏后都报错；对象不存在的断言被点名", "clean.svg", b=True, checks=[proving])
    add("命名", "render -s 2 不覆盖 1× 图；log --dir 自己建目录", "clean.svg", b=True, checks=[naming])
    add("文档", "文档对表：每个问题代码、每种断言、rules 的每个键，SKILL.md / interface.md / loop.md 里都有", "clean.svg", checks=[docsync])
    add("库", "生成器库：出图可复现、扫参不过期、索引对得上；出图与样板一致；参数或 id 写错要报", "clean.svg", checks=[library])
    return C


def _judge(c, r):
    bad = []
    for group, verb in (("want", "没有报"), ("never", "不该报")):
        for w in c.get(group, []):
            code, sub = (w, None) if isinstance(w, str) else w
            hits = r.has(code, sub)
            if (verb == "没有报") != bool(hits):
                bad.append("%s %s%s%s" % (verb, code, "（%s）" % sub if sub else "", "：" + hits[0]["msg"][:70] if hits else ""))
    if "exit" in c and r.code != c["exit"]:
        bad.append("退出码 %s，应为 %s" % (r.code, c["exit"]))
    for s in c.get("want_out", []):
        if s not in r.out:
            bad.append("输出里没有「%s」" % s)
    for s in c.get("never_out", []):
        if s in r.out:
            bad.append("输出里不该有「%s」" % s)
    for code, n in c.get("count", []):
        if len(r.has(code)) != n:
            bad.append("%s 报了 %d 条，应为 %d" % (code, len(r.has(code)), n))
    for fn in c.get("checks", []):
        try:
            bad += fn(r) or []
        except Exception as ex:                            # 用例自己崩了也算失败，不能让自检跟着中断
            bad.append("用例运行出错：%r" % (ex,))
    return bad


def cmd_selftest(a):
    browser = K.find_browser() is not None
    cases, fails, skipped, ran, t0 = _self_cases(), [], 0, 0, datetime.datetime.now()
    for c in cases:
        if c["b"] and not browser:
            skipped += 1
            say("– 跳过（需要浏览器）  %s" % c["name"])
            continue
        for static in ([False, True] if c["also_static"] else [False]):
            ran += 1
            r = _self_check(c["svg"], c["spec"], static)
            bad = _judge(c, r)
            label = "%s  %s%s" % (c["tag"], c["name"], "（静态）" if static else "")
            if bad:
                fails.append(label)
                say("✗ %s" % label)
                for b in bad:
                    say("      %s" % b)
            else:
                say("✓ %s" % label)
    say("-" * 72)
    say("自检：通过 %d，失败 %d，跳过 %d（需要浏览器）   用时 %.0fs" % (ran - len(fails), len(fails), skipped,
                                                    (datetime.datetime.now() - t0).total_seconds()))
    if fails:
        say("改验证器之后先让这里全绿，再动别的。每条失败都对应 scripts/selftest/ 里的一个样本。")
    return 1 if fails else 0


# ------------------------------------------------------------------ 入口
def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in argv:
        return cmd_selftest(None)
    ap = argparse.ArgumentParser(
        prog="forge.py", description="代码生图的闭环工具箱：渲染 / 测量 / 校验 / 观察 / 轮次纪律，一个入口管完。",
        epilog="退出码：check 发现 error 返回 1；渲染器缺失或输入有误返回 2；其余 0。\n"
               "每个命令的参数见 forge.py <命令> -h；说明与给附加技能的接口见 references/interface.md。")
    sub = ap.add_subparsers(dest="cmd", required=True, title="子命令")
    SVG, SPEC, OUT = "SVG 文件", "spec.json（不写就依次找：图所在目录 → 上一级目录 → 当前目录里的 spec.json，或那里唯一的一份 *spec.json）", "输出文件"
    STATIC = "不用浏览器：纯静态近似，没有像素层"

    s = sub.add_parser("doctor", help="检查环境：渲染器、中文字体，并给出你能走哪条观察路径")
    s.add_argument("--probe", action="store_true", help="实际渲染并测量一张小图，验证整条链路通不通")
    s.set_defaults(fn=cmd_doctor)
    s = sub.add_parser("init", help="从样板起步：复制 examples/<素材> 的 gen.py 与 spec*.json，并建 out/ ref/ best/")
    s.add_argument("--asset", required=True, choices=["poster", "icon", "texture", "infographic"], help="样板类型")
    s.add_argument("--dir", default=".", help="复制到哪个目录（默认当前目录）")
    s.set_defaults(fn=cmd_init)
    s = sub.add_parser("render", help="SVG → PNG")
    s.add_argument("svg", help=SVG)
    s.add_argument("-o", "--out", help=OUT + "（默认与 SVG 同名的 .png）")
    s.add_argument("-s", "--scale", type=float, default=1.0, help="放大倍数：2 出 @2x 图，画布与内容一起放大（默认 1）；不给 -o 时输出 <名字>@2x.png，不覆盖 1× 图")
    s.set_defaults(fn=cmd_render)
    s = sub.add_parser("measure", help="让浏览器回传每个元素的实测包围盒（JSON）")
    s.add_argument("svg", help=SVG)
    s.add_argument("-o", "--out", help=OUT + "（默认 <名字>.metrics.json）")
    s.set_defaults(fn=cmd_measure)
    s = sub.add_parser("check", help="硬规则 + spec 里的逐图断言；error 必须清零")
    s.add_argument("svg", help=SVG)
    s.add_argument("--spec", help=SPEC)
    s.add_argument("--metrics", help="已有的 measure 输出（可省一次浏览器调用）")
    s.add_argument("--extra", action="append", help="钩子：注册新断言类型的 Python 文件，可重复；也可写在 spec 的 extra 里")
    s.add_argument("--static", action="store_true", help=STATIC)
    s.add_argument("--json", help="把问题、侧写与元素表写成 JSON 到这个文件")
    s.add_argument("--brief", action="store_true", help="只印 error 与 warn（给评审者的短版）")
    s.set_defaults(fn=cmd_check)
    s = sub.add_parser("table", help="元素表：序号、id、类型、包围盒、颜色（序号与 view --ids 一致）")
    s.add_argument("svg", help=SVG)
    s.add_argument("--spec", help=SPEC)
    s.add_argument("--static", action="store_true", help=STATIC)
    s.add_argument("--at", help="哪个元素盖住了这个点，如 400,300")
    s.add_argument("--select", help="只列某些元素：#id · g:组 · .class · text · rect")
    s.add_argument("--sort", choices=["area", "y", "x"], default="area", help="排序：面积 / 纵坐标 / 横坐标")
    s.add_argument("--limit", type=int, default=40, help="最多列多少个（默认 40）")
    s.set_defaults(fn=cmd_table)
    s = sub.add_parser("ascii", help="字符画：给纯文本模型看大致版面")
    s.add_argument("src", help="SVG 或 PNG")
    s.add_argument("--cols", type=int, default=72, help="字符画宽度（默认 72 列）")
    s.add_argument("--region", help="只看这个区域：x0,y0,x1,y1（画布坐标）")
    s.set_defaults(fn=cmd_ascii)
    s = sub.add_parser("view", help="给看得见图的模型：裁切 / 放大 / 缩到使用尺寸 / 序号标注 / 灰度")
    s.add_argument("src", help="SVG 或 PNG")
    s.add_argument("--size", help="src 是 PNG 且要用 --crop 时，给出画布逻辑尺寸 WxH")
    s.add_argument("--crop", help="裁切区域：x0,y0,x1,y1（画布坐标）")
    s.add_argument("--zoom", type=int, default=1, help="放大倍数（默认 1）")
    s.add_argument("--thumb", help="缩到不超过这个尺寸：WxH（取 spec 的 must_work_at）")
    s.add_argument("--ids", action="store_true", help="画出元素序号与包围盒")
    s.add_argument("--select", help="配合 --ids，只标某些元素")
    s.add_argument("--static", action="store_true", help=STATIC)
    s.add_argument("--gray", action="store_true", help="转灰度：只靠颜色区分的信息还在吗")
    s.add_argument("-o", "--out", help=OUT + "（一次做多种视图时不能共用一个名字，省略它）")
    s.set_defaults(fn=cmd_view)
    s = sub.add_parser("stats", help="墨量 / 分区 / 色数 / 熵 / 改动范围")
    s.add_argument("src", help="PNG（或 SVG）")
    s.add_argument("--grid", default="3x3", help="分区墨量的网格（默认 3x3）")
    s.add_argument("--diff", help="与这张图比较：这一刀改到了哪里")
    s.add_argument("--json", help="把统计写成 JSON 到这个文件")
    s.set_defaults(fn=cmd_stats)
    s = sub.add_parser("collide", help="文字背后是不是花纹（像素级；图里没有文字就不用跑）")
    s.add_argument("svg", help=SVG)
    s.add_argument("--spec", help=SPEC)
    s.add_argument("-o", "--out", help=OUT + "（去掉文字的那张对照图）")
    s.set_defaults(fn=cmd_collide)
    s = sub.add_parser("brief", help="评审简报：只列事实，交给独立评审者")
    s.add_argument("svg", help=SVG)
    s.add_argument("--spec", help=SPEC)
    s.add_argument("--extra", action="append", help="钩子：注册新断言类型的 Python 文件，可重复")
    s.add_argument("--static", action="store_true", help=STATIC)
    s.set_defaults(fn=cmd_brief)
    s = sub.add_parser("isolate", help="只渲染 / 隐藏某些图层")
    s.add_argument("svg", help=SVG)
    s.add_argument("--only", help="只显示这些元素（选择器，逗号分隔）")
    s.add_argument("--hide", help="隐藏这些元素（选择器，逗号分隔）")
    s.add_argument("-s", "--scale", type=float, default=1.0, help="放大倍数（默认 1）")
    s.add_argument("-o", "--out", help=OUT + "（默认 <名字>.only.png / .hide.png）")
    s.set_defaults(fn=cmd_isolate)
    s = sub.add_parser("sheet", help="拼图总览 + 两两相似度")
    s.add_argument("images", nargs="+", help="PNG 列表，可用通配符")
    s.add_argument("--cols", type=int, default=4, help="每行几张（默认 4）")
    s.add_argument("--cell", type=int, default=360, help="每格宽度（默认 360px）")
    s.add_argument("--diversity", action="store_true", help="附上两两相似度（struct / dhash / ncd）")
    s.add_argument("-o", "--out", help=OUT + "（默认 sheet.png）")
    s.set_defaults(fn=cmd_sheet)
    s = sub.add_parser("tiletest", help="无缝检测 + 平铺预览")
    s.add_argument("png", help="一块纹理（PNG，或直接给 SVG）")
    s.add_argument("--tiles", type=int, default=2, help="预览拼几乘几（默认 2）")
    s.add_argument("-o", "--out", help=OUT + "（默认 <名字>.tiled<N>.png）")
    s.set_defaults(fn=cmd_tiletest)
    s = sub.add_parser("log", help="记一轮：量这一轮的指标、和上一轮比、记下改了什么")
    s.add_argument("--round", type=int, required=True, help="第几轮（同一轮号重记会覆盖）")
    s.add_argument("--action", required=True, help="这一轮只改了什么")
    s.add_argument("--svg", help="这一轮的图：工具自己跑 check 量指标")
    s.add_argument("--spec", help=SPEC)
    s.add_argument("--extra", action="append", help="钩子：注册新断言类型的 Python 文件，可重复")
    s.add_argument("--static", action="store_true", help="没有浏览器时用静态近似量")
    s.add_argument("--no-check", action="store_true", help="确实没有图可量时才用；这一轮会记成「没有指标」")
    s.add_argument("--verdict", choices=["keep", "rollback", "stop"], default="keep",
                   help="和当前最佳版本比的结论：keep 更好 / rollback 没更好 / stop 停")
    s.add_argument("--note", help="判断的理由，例如接受了哪条警告、为什么")
    s.add_argument("--only", help="只看这些指标，逗号分隔：errors,contrast_min")
    s.add_argument("--budget", type=int, help="总轮次预算，写一次即可")
    s.add_argument("--dir", default=".", help="项目目录（forge_state.json 与 best/ 所在；默认当前目录）")
    s.set_defaults(fn=cmd_log)
    s = sub.add_parser("history", help="每轮指标的前后对比")
    s.add_argument("--only", help="只看这些指标，逗号分隔")
    s.add_argument("--dir", default=".", help="项目目录（默认当前目录）")
    s.set_defaults(fn=cmd_history)
    s = sub.add_parser("status", help="轮次、最佳、是否该停")
    s.add_argument("--budget", type=int, help="总轮次预算，写一次即可")
    s.add_argument("--dir", default=".", help="项目目录（默认当前目录）")
    s.set_defaults(fn=cmd_status)
    s = sub.add_parser("snapshot", help="把当前版本存为最佳（best/）")
    s.add_argument("files", nargs="+", help="要存的文件：SVG、PNG、gen.py、spec.json……")
    s.add_argument("--dir", default=".", help="项目目录（默认当前目录）")
    s.set_defaults(fn=cmd_snapshot)
    s = sub.add_parser("prove", help="证伪：把每条断言改坏各跑一次 check，必须看到 ✗ 才算这条断言在查")
    s.add_argument("svg", help=SVG)
    s.add_argument("--spec", help=SPEC)
    s.add_argument("--only", dest="index", type=int, help="只证伪第几条（从 1 数）")
    s.set_defaults(fn=cmd_prove)
    s = sub.add_parser("selftest", help="回归自检：scripts/selftest/ 的样本逐个过 check；改过 forge.py / forgekit.py 就跑")
    s.set_defaults(fn=cmd_selftest)
    s = sub.add_parser("library", help="生成器库：先查索引，命中了只填参数；新写的生成器过门再进来")
    ls = s.add_subparsers(dest="lcmd", required=True, title="库命令")
    x = ls.add_parser("list", help="读索引的总表：有哪些生成器、各自能扫哪些参数")
    x.set_defaults(fn=cmd_library)
    x = ls.add_parser("show", help="一个条目的参数表：每个参数改它会怎样")
    x.add_argument("id", help="生成器 id，例如 poster.vertical")
    x.set_defaults(fn=cmd_library)
    x = ls.add_parser("render", help="用库里的生成器出一张图")
    x.add_argument("id", help="生成器 id")
    x.add_argument("-o", "--out", required=True, help=OUT + "（SVG）")
    x.add_argument("--png", dest="scale", type=float, help="顺带渲染 PNG：给倍数（4 出 4 倍图）；不给只出 SVG")
    x.add_argument("--set", action="append", dest="param", metavar="参数=值",
                   help="要改的参数，可重复；值按 JSON 读：--set seed=3 --set dark=true --set title='[\"a\",\"b\"]'")
    x.add_argument("--params", dest="pfile", help="参数文件（JSON 对象）：带引号、空格、数组的值走文件最稳，PowerShell 下必须走它")
    x.set_defaults(fn=cmd_library)
    x = ls.add_parser("gate", help="入库门：确定性 / spec / 语义参数 / 扫参；装饰类条目另查表达范围")
    x.add_argument("ids", nargs="*", help="查哪些生成器（默认全部）")
    x.add_argument("--samples", type=int, default=10, help="随机组合的扫参样本数（默认 10；另加每个可扫参数各一个）")
    x.add_argument("--min-valid", type=float, default=0.9, help="合法率下限（默认 0.9，启动先验）")
    x.add_argument("--min-variety", type=int, help="表达范围下限：随机 24 张里版面上至少分得出几类（默认 8）；0 表示只报数不判")
    x.add_argument("--dir", help="查工作目录里的候选条目（目录下含 @gen( 的 .py）；过了门再把文件挪进 forgegen/library/，扫参结果与缩略图也一起挪")
    x.set_defaults(fn=cmd_library)
    x = ls.add_parser("index", help="索引正文：不给 --write 只打印")
    x.add_argument("--write", action="store_true", help="写进 forgegen/library/INDEX.md（gate 之后跑）")
    x.set_defaults(fn=cmd_library)
    x = ls.add_parser("check", help="日常检查（不用浏览器）：每个条目出图是否可复现、扫参结果是否过期、索引是否对得上")
    x.set_defaults(fn=cmd_library)

    a = ap.parse_args(argv)
    for p in ("svg", "src", "png"):
        path = getattr(a, p, None)
        if path and not os.path.isfile(path):
            fail("找不到文件：%s" % path)
    try:
        return a.fn(a) or 0
    except (ValueError, RuntimeError) as e:
        fail(str(e))


if __name__ == "__main__":
    sys.exit(main())
