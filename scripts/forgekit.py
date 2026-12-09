# -*- coding: utf-8 -*-
"""
forgekit.py — forge.py 的引擎：位图读写、渲染、浏览器测量、静态解析、元素模型、规则与图像分析。

纯标准库即可运行；装了 Pillow 会自动用它加速位图编解码。
两条观察路径的分工都在这里实现：
  · 有浏览器 → measure() 拿到每个元素（含文字）在画布坐标系里的真实包围盒，与看图同精度；
  · 没有浏览器 → parse_static() 做近似解析，并明确报告哪些东西它看不见。
"""
import difflib
import importlib.util
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zlib
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recipes as R  # noqa: E402

try:
    from PIL import Image as _PIL
except Exception:  # pragma: no cover - 没装 Pillow 是正常情况
    _PIL = None


# ------------------------------------------------------------------ 小工具
def read_text(path):
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            with open(path, encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def write_text(path, s):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


def lum(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def composite(fg, bg, a):
    return tuple(int(round(fg[i] * a + bg[i] * (1 - a))) for i in range(3))


def color_dist(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]))


_NAMED = {"black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0), "green": (0, 128, 0),
          "blue": (0, 0, 255), "yellow": (255, 255, 0), "orange": (255, 165, 0), "purple": (128, 0, 128),
          "pink": (255, 192, 203), "brown": (165, 42, 42), "gray": (128, 128, 128), "grey": (128, 128, 128),
          "silver": (192, 192, 192), "maroon": (128, 0, 0), "navy": (0, 0, 128), "teal": (0, 128, 128),
          "olive": (128, 128, 0), "lime": (0, 255, 0), "aqua": (0, 255, 255), "cyan": (0, 255, 255),
          "fuchsia": (255, 0, 255), "magenta": (255, 0, 255)}


def parse_color(s):
    """CSS 颜色 → ((r, g, b), alpha)；none / 渐变 / 看不懂的返回 None。"""
    if s is None:
        return None
    s = str(s).strip().lower()
    if s in ("", "none", "transparent", "currentcolor"):
        return None
    if s in _NAMED:
        return _NAMED[s], 1.0
    m = re.match(r"#([0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})$", s)
    if m:
        h = m.group(1)
        if len(h) == 3:
            return tuple(int(c * 2, 16) for c in h), 1.0
        if len(h) == 8:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)), int(h[6:8], 16) / 255.0
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)), 1.0
    m = re.match(r"rgba?\(([^)]+)\)$", s)
    if m:
        parts = [p.strip() for p in re.split(r"[,/ ]+", m.group(1)) if p.strip()]
        vals = []
        for p in parts[:3]:
            vals.append(float(p[:-1]) * 2.55 if p.endswith("%") else float(p))
        a = 1.0
        if len(parts) > 3:
            a = float(parts[3][:-1]) / 100 if parts[3].endswith("%") else float(parts[3])
        return tuple(int(round(min(255, max(0, v)))) for v in vals), min(1.0, max(0.0, a))
    return None


# ------------------------------------------------------------------ 位图
class Bitmap:
    """RGB 位图。px 是 bytes，行优先，每像素 3 字节。"""

    __slots__ = ("w", "h", "px")

    def __init__(self, w, h, px=None):
        self.w, self.h = int(w), int(h)
        self.px = bytes(px) if px is not None else bytes(self.w * self.h * 3)

    # ---- 读写
    @classmethod
    def load(cls, path):
        if _PIL is not None:
            im = _PIL.open(path)
            if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
                im = im.convert("RGBA")
                im = _PIL.alpha_composite(_PIL.new("RGBA", im.size, (255, 255, 255, 255)), im)
            im = im.convert("RGB")
            return cls(im.width, im.height, im.tobytes())
        return cls._load_png(path)

    def save(self, path):
        if _PIL is not None:
            _PIL.frombytes("RGB", (self.w, self.h), self.px).save(path)
            return
        raw = bytearray()
        stride = self.w * 3
        for y in range(self.h):
            raw.append(0)
            raw += self.px[y * stride:(y + 1) * stride]

        def chunk(tag, body):
            return len(body).to_bytes(4, "big") + tag + body + zlib.crc32(tag + body).to_bytes(4, "big")

        png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))
        with open(path, "wb") as f:
            f.write(png)

    @classmethod
    def _load_png(cls, path):
        d = open(path, "rb").read()
        if d[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("%s 不是 PNG" % path)
        pos, idat, ihdr, plte, trns = 8, bytearray(), None, None, None
        while pos + 8 <= len(d):
            ln = int.from_bytes(d[pos:pos + 4], "big")
            tag, body = d[pos + 4:pos + 8], d[pos + 8:pos + 8 + ln]
            if tag == b"IHDR":
                ihdr = struct.unpack(">IIBBBBB", body)
            elif tag == b"IDAT":
                idat += body
            elif tag == b"PLTE":
                plte = body
            elif tag == b"tRNS":
                trns = body
            elif tag == b"IEND":
                break
            pos += 12 + ln
        w, h, depth, ctype, _, _, interlace = ihdr
        if depth != 8 or interlace != 0:
            raise ValueError("%s：只支持 8 位非交错 PNG（depth=%d interlace=%d）" % (path, depth, interlace))
        ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
        if not ch:
            raise ValueError("%s：不支持的 PNG 颜色类型 %d" % (path, ctype))
        raw = zlib.decompress(bytes(idat))
        stride = w * ch
        out = bytearray(w * h * 3)
        prev = bytearray(stride)
        p = 0
        for y in range(h):
            ft = raw[p]
            p += 1
            line = bytearray(raw[p:p + stride])
            p += stride
            if ft == 1:
                for i in range(ch, stride):
                    line[i] = (line[i] + line[i - ch]) & 255
            elif ft == 2:
                for i in range(stride):
                    line[i] = (line[i] + prev[i]) & 255
            elif ft == 3:
                for i in range(stride):
                    a = line[i - ch] if i >= ch else 0
                    line[i] = (line[i] + ((a + prev[i]) >> 1)) & 255
            elif ft == 4:
                for i in range(stride):
                    a = line[i - ch] if i >= ch else 0
                    b = prev[i]
                    c = prev[i - ch] if i >= ch else 0
                    q = a + b - c
                    pa, pb, pc = abs(q - a), abs(q - b), abs(q - c)
                    line[i] = (line[i] + (a if (pa <= pb and pa <= pc) else (b if pb <= pc else c))) & 255
            o = y * w * 3
            if ctype == 2:
                out[o:o + w * 3] = line
            elif ctype == 6:
                for x in range(w):
                    a = line[x * 4 + 3] / 255.0
                    out[o + x * 3:o + x * 3 + 3] = bytes(
                        int(round(line[x * 4 + k] * a + 255 * (1 - a))) for k in range(3))
            elif ctype == 0:
                for x in range(w):
                    v = line[x]
                    out[o + x * 3:o + x * 3 + 3] = bytes((v, v, v))
            elif ctype == 4:
                for x in range(w):
                    a = line[x * 2 + 1] / 255.0
                    v = int(round(line[x * 2] * a + 255 * (1 - a)))
                    out[o + x * 3:o + x * 3 + 3] = bytes((v, v, v))
            else:
                for x in range(w):
                    k = line[x]
                    rgb, a = plte[k * 3:k * 3 + 3], (trns[k] / 255.0 if trns and k < len(trns) else 1.0)
                    out[o + x * 3:o + x * 3 + 3] = bytes(int(round(rgb[j] * a + 255 * (1 - a))) for j in range(3))
            prev = line
        return cls(w, h, out)

    # ---- 像素
    def get(self, x, y):
        i = (y * self.w + x) * 3
        return self.px[i], self.px[i + 1], self.px[i + 2]

    def mut(self):
        self.px = bytearray(self.px)
        return self

    def set(self, x, y, rgb):
        i = (y * self.w + x) * 3
        self.px[i], self.px[i + 1], self.px[i + 2] = rgb[0], rgb[1], rgb[2]

    def fill_rect(self, x0, y0, x1, y1, rgb):
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(self.w, int(x1)), min(self.h, int(y1))
        row = bytes(rgb) * max(0, x1 - x0)
        for y in range(y0, y1):
            i = (y * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def rect(self, x0, y0, x1, y1, rgb, t=1):
        self.fill_rect(x0, y0, x1, y0 + t, rgb)
        self.fill_rect(x0, y1 - t, x1, y1, rgb)
        self.fill_rect(x0, y0, x0 + t, y1, rgb)
        self.fill_rect(x1 - t, y0, x1, y1, rgb)

    # ---- 变换
    def crop(self, x0, y0, x1, y1):
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(self.w, int(x1)), min(self.h, int(y1))
        if x1 <= x0 or y1 <= y0:
            return Bitmap(1, 1)
        out = bytearray()
        for y in range(y0, y1):
            i = (y * self.w + x0) * 3
            out += self.px[i:i + (x1 - x0) * 3]
        return Bitmap(x1 - x0, y1 - y0, out)

    def resize(self, w, h):
        w, h = max(1, int(w)), max(1, int(h))
        if (w, h) == (self.w, self.h):
            return self
        if _PIL is not None:
            im = _PIL.frombytes("RGB", (self.w, self.h), self.px).resize((w, h), _PIL.BOX)
            return Bitmap(w, h, im.tobytes())
        src, out = self.px, bytearray(w * h * 3)
        for y in range(h):
            y0, y1 = y * self.h // h, max(y * self.h // h + 1, (y + 1) * self.h // h)
            for x in range(w):
                x0, x1 = x * self.w // w, max(x * self.w // w + 1, (x + 1) * self.w // w)
                r = g = b = 0
                for yy in range(y0, y1):
                    i = (yy * self.w + x0) * 3
                    e = (yy * self.w + x1) * 3
                    r += sum(src[i:e:3])
                    g += sum(src[i + 1:e:3])
                    b += sum(src[i + 2:e:3])
                n = (y1 - y0) * (x1 - x0)
                o = (y * w + x) * 3
                out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
        return Bitmap(w, h, out)

    def to_gray(self):
        out = bytearray(self.w * self.h * 3)
        for i in range(0, len(self.px), 3):
            v = int(lum(self.px[i:i + 3]))
            out[i] = out[i + 1] = out[i + 2] = v
        return Bitmap(self.w, self.h, out)


_FONT3x5 = {"0": ("111", "101", "101", "101", "111"), "1": ("010", "110", "010", "010", "111"),
            "2": ("111", "001", "111", "100", "111"), "3": ("111", "001", "111", "001", "111"),
            "4": ("101", "101", "111", "001", "001"), "5": ("111", "100", "111", "001", "111"),
            "6": ("111", "100", "111", "101", "111"), "7": ("111", "001", "010", "010", "010"),
            "8": ("111", "101", "111", "101", "111"), "9": ("111", "101", "111", "001", "111"),
            "-": ("000", "000", "111", "000", "000")}


def draw_label(bmp, x, y, s, rgb=(255, 0, 0), k=3, bg=(255, 255, 255)):
    """用内置 3×5 点阵字画一串数字（标注元素序号用），不依赖字体。"""
    bmp.mut()
    w = len(s) * 4 * k
    bmp.fill_rect(x - k, y - k, x + w + k, y + 7 * k, bg)
    for n, ch in enumerate(s):
        rows = _FONT3x5.get(ch)
        if not rows:
            continue
        for j, row in enumerate(rows):
            for i, c in enumerate(row):
                if c == "1":
                    bmp.fill_rect(x + n * 4 * k + i * k, y + j * k, x + n * 4 * k + (i + 1) * k, y + (j + 1) * k, rgb)


# ------------------------------------------------------------------ 渲染
_BROWSERS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
             os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
             "/Applications/Chromium.app/Contents/MacOS/Chromium",
             "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium",
             "/usr/bin/chromium-browser", "/usr/bin/microsoft-edge"]
_TOOLS = (("resvg", ("resvg",)), ("rsvg-convert", ("rsvg-convert",)), ("inkscape", ("inkscape",)),
          ("magick", ("magick",)), ("cairosvg", ("cairosvg",)))


def find_browser():
    for p in _BROWSERS:
        if os.path.isfile(p):
            return p
    for n in ("chrome", "msedge", "chromium", "google-chrome", "chromium-browser", "microsoft-edge"):
        w = shutil.which(n)
        if w:
            return w
    return None


def find_renderer():
    """浏览器之外的最佳渲染器：返回 (名字, 可执行文件或 None)。都没有返回 None。"""
    for name, (exe,) in _TOOLS:
        if name == "cairosvg":
            try:
                __import__("cairosvg")
                return name, None
            except Exception:
                continue
        w = shutil.which(exe)
        if w:
            return name, w
    return None


def svg_size(text):
    """SVG 的画布尺寸：优先 viewBox，其次 width / height 属性。"""
    head = text[:text.find(">") + 1] if "<svg" in text else ""
    m = re.search(r'viewBox="\s*([-\d.,\s]+)"', head)
    nums = [float(v) for v in re.findall(r"[-+]?\d*\.?\d+", m.group(1))] if m else []
    if len(nums) == 4:
        return nums[2], nums[3]
    def attr(name):
        m = re.search(r'\b%s="\s*([\d.]+)\s*(?:px)?"' % name, head)
        return float(m.group(1)) if m else None
    w, h = attr("width"), attr("height")
    if w and h:
        return w, h
    raise ValueError("SVG 根元素缺少 viewBox 或像素宽高，无法确定画布尺寸")


def _document(text, default=(800, 600)):
    """把文件内容规范成一段以 <svg 开头的文档：去掉 XML 声明 / DOCTYPE；没有根元素就包一层。"""
    text = text.lstrip("\ufeff \t\r\n")
    text = re.sub(r"^<\?xml[^>]*\?>\s*", "", text)
    text = re.sub(r"^<!DOCTYPE[^>]*(\[[^\]]*\])?>\s*", "", text, flags=re.S)
    if "<svg" not in text[:400]:
        w, h = default
        text = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %s %s">%s</svg>' % (w, h, text)
    return text


def _page(text, base_dir, css="", script="", size=None):
    base = os.path.dirname(os.path.abspath(base_dir))
    uri = "file:///" + quote(base.replace("\\", "/"), safe="/:%") + "/"
    w, h = size or svg_size(text)
    return ("<!doctype html><html><head><meta charset='utf-8'><base href=\"%s\"><style>"
            "html,body{margin:0;padding:0;background:#fff}body>svg{display:block;width:%spx;height:%spx}%s</style>"
            "</head><body>%s%s</body></html>" % (uri, R.num(w), R.num(h), css, text, script))


def _url(path):
    return "file:///" + quote(path.replace("\\", "/"), safe="/:%")


def _browser_run(exe, url, args, timeout):
    prof = tempfile.mkdtemp(prefix="forge-profile-")
    cmd = [exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
           "--no-default-browser-check", "--disable-extensions", "--user-data-dir=" + prof] + args + [url]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
    finally:
        shutil.rmtree(prof, ignore_errors=True)


def _tmp_html(text, base_dir, css, script, size):
    d = tempfile.mkdtemp(prefix="forge-page-")
    hp = os.path.join(d, "page.html")
    write_text(hp, _page(text, base_dir, css, script, size))
    return d, hp


def render(svg_path, png_path, scale=1.0, css="", timeout=90):
    """SVG → PNG。返回渲染后端名字；一个渲染器都没有时抛 RuntimeError。
    浏览器优先（文字、字体、CSS、<use> 的处理与真实显示一致）。"""
    text = _document(read_text(svg_path))
    w, h = svg_size(text)
    W, H = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    exe = find_browser()
    if exe:
        d, hp = _tmp_html(text, svg_path, css, "", (W, H))      # 页面里的 svg 也要放到 W×H，否则窗口变大了图还停在原尺寸
        shot = os.path.join(d, "shot.png")
        try:
            rc, out, err = _browser_run(exe, _url(hp),
                                        ["--force-device-scale-factor=1", "--window-size=%d,%d" % (W, H),
                                         "--virtual-time-budget=1500", "--screenshot=" + shot], timeout)
            if not os.path.isfile(shot):
                raise RuntimeError("浏览器渲染失败（rc=%s）：%s" % (rc, (err or out)[-400:]))
            bmp = Bitmap.load(shot)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        if (bmp.w, bmp.h) != (W, H):                      # 窗口尺寸被浏览器钳制时，裁 / 补到精确尺寸
            fixed = Bitmap(W, H, bytes([255]) * (W * H * 3))
            cw, chh = min(W, bmp.w), min(H, bmp.h)
            fixed.mut()
            for y in range(chh):
                i = (y * bmp.w) * 3
                o = (y * W) * 3
                fixed.px[o:o + cw * 3] = bmp.px[i:i + cw * 3]
            bmp = fixed
        bmp.save(png_path)
        return os.path.basename(exe)
    r = find_renderer()
    if not r:
        raise RuntimeError("没有找到渲染器：需要 Chrome / Edge / Chromium，或 resvg / rsvg-convert / inkscape / "
                           "ImageMagick / cairosvg 中的任意一个")
    name, exe2 = r
    os.makedirs(os.path.dirname(os.path.abspath(png_path)), exist_ok=True)
    if name == "cairosvg":
        import cairosvg
        cairosvg.svg2png(bytestring=text.encode("utf-8"), write_to=png_path, scale=scale, output_width=W, output_height=H)
    elif name == "resvg":
        subprocess.run([exe2, "--width", str(W), "--height", str(H), "-o", png_path, svg_path], check=True, timeout=timeout)
    elif name == "rsvg-convert":
        subprocess.run([exe2, "-w", str(W), "-h", str(H), "-o", png_path, svg_path], check=True, timeout=timeout)
    elif name == "inkscape":
        subprocess.run([exe2, svg_path, "--export-type=png", "--export-filename=" + png_path,
                        "--export-width=%d" % W, "--export-height=%d" % H], check=True, timeout=timeout, capture_output=True)
    else:
        subprocess.run([exe2, "-background", "none", "-density", str(int(96 * scale)), svg_path, png_path],
                       check=True, timeout=timeout, capture_output=True)
    return name


MEASURE_JS = r"""
<script>
(function () {
  function done(data) {
    var s = document.createElement('script');
    s.type = 'application/json'; s.id = 'forge-metrics'; s.textContent = JSON.stringify(data);
    document.body.appendChild(s);
  }
  function run() {
    var out = [];
    try {
      var root = document.querySelector('svg');
      var rr = root.getBoundingClientRect();
      var vb = (root.viewBox && root.viewBox.baseVal && root.viewBox.baseVal.width)
             ? root.viewBox.baseVal : { x: 0, y: 0, width: rr.width, height: rr.height };
      var sx = rr.width / vb.width, sy = rr.height / vb.height;
      function ux(x) { return vb.x + (x - rr.left) / sx; }
      function uy(y) { return vb.y + (y - rr.top) / sy; }
      function inv(m) { var d = m.a * m.d - m.b * m.c;
        return { a: m.d / d, b: -m.b / d, c: -m.c / d, d: m.a / d, e: (m.c * m.f - m.d * m.e) / d, f: (m.b * m.e - m.a * m.f) / d }; }
      function mul(m, n) { return { a: m.a * n.a + m.c * n.b, b: m.b * n.a + m.d * n.b, c: m.a * n.c + m.c * n.d,
        d: m.b * n.c + m.d * n.d, e: m.e * n.a + m.f * n.c + n.e, f: m.e * n.b + m.f * n.d + n.f }; }
      var RI = inv(root.getScreenCTM());
      var counts = {}, unv = {};
      // 祖先上的矩形裁剪框：getBoundingClientRect 不看 clip-path，裁掉的部分其实不可见。
      // 根 svg 的视口不算——越出画布正是要报的。只认算得准的：clipPath 里单个 rect、inset()、
      // 内层 svg / foreignObject 的 overflow；其它形状记为「未检查」，包围盒不动。
      function clipOf(el) {
        var box = null;
        for (var p = el.parentElement; p && p !== root; p = p.parentElement) {
          var at = p.tagName.toLowerCase(), cs2 = getComputedStyle(p), cp = cs2.clipPath, r2 = null, what = '';
          if (cp && cp !== 'none') {
            var m = /^\s*url\(\s*["']?#([^"'()]+)["']?\s*\)\s*$/.exec(cp);
            if (m) {
              var src = document.getElementById(m[1]);
              var kids = src ? Array.prototype.filter.call(src.children, function (k) { return /^(rect|circle|ellipse|line|polyline|polygon|path|text|use)$/.test(k.tagName.toLowerCase()); }) : [];
              if (src && kids.length === 1 && kids[0].tagName.toLowerCase() === 'rect' && !src.getAttribute('transform') &&
                  !kids[0].getAttribute('transform') && !kids[0].getAttribute('clip-path')) {
                try {
                  var a = kids[0], rx = a.x.baseVal.value, ry = a.y.baseVal.value, rw = a.width.baseVal.value, rh = a.height.baseVal.value;
                  if ((src.getAttribute('clipPathUnits') || 'userSpaceOnUse') === 'objectBoundingBox') {
                    var ob = p.getBBox(); rx = ob.x + rx * ob.width; ry = ob.y + ry * ob.height; rw *= ob.width; rh *= ob.height;
                  }
                  var CT = p.getScreenCTM();
                  if (CT) {
                    var c0x = CT.a * rx + CT.c * ry + CT.e, c0y = CT.b * rx + CT.d * ry + CT.f;
                    var c1x = CT.a * (rx + rw) + CT.c * (ry + rh) + CT.e, c1y = CT.b * (rx + rw) + CT.d * (ry + rh) + CT.f;
                    r2 = { left: Math.min(c0x, c1x), top: Math.min(c0y, c1y), right: Math.max(c0x, c1x), bottom: Math.max(c0y, c1y) };
                  }
                } catch (e) { what = 'clip-path=url(#' + m[1] + ')'; }
              } else { what = 'clip-path=url(#' + m[1] + ')（不是单个矩形）'; }
            } else if (/^inset\(/.test(cp)) {
              var nums = cp.slice(6, -1).match(/[\d.]+(px|%)?/g) || [], pr = p.getBoundingClientRect();
              if (nums.length && pr.width + pr.height > 0) {
                var val = function (s, whole) { return s.indexOf('%') >= 0 ? parseFloat(s) / 100 * whole : parseFloat(s) || 0; };
                var t = val(nums[0], pr.height), rt = nums.length > 1 ? val(nums[1], pr.width) : t;
                var b = nums.length > 2 ? val(nums[2], pr.height) : t, l = nums.length > 3 ? val(nums[3], pr.width) : rt;
                r2 = { left: pr.left + l, top: pr.top + t, right: pr.right - rt, bottom: pr.bottom - b };
              }
            } else { what = 'clip-path=' + cp.slice(0, 24); }
          } else if ((at === 'svg' || at === 'foreignobject') && cs2.overflow !== 'visible') {
            r2 = p.getBoundingClientRect();
          }
          if (r2) {
            box = box ? { left: Math.max(box.left, r2.left), top: Math.max(box.top, r2.top), right: Math.min(box.right, r2.right), bottom: Math.min(box.bottom, r2.bottom) } : r2;
          } else if (what) {
            var key = what + '|' + (p.id || at);
            if (!unv[key]) unv[key] = { clip: what, owner: p.id || at, n: 0 };
            unv[key].n++;
          }
        }
        return box;
      }
      var els = root.querySelectorAll('rect,circle,ellipse,line,polyline,polygon,path,text,image,use,g');
      for (var i = 0; i < els.length; i++) {
        var el = els[i], tag = el.tagName.toLowerCase();
        counts[tag] = (counts[tag] || 0) + 1;
        var skip = false;
        for (var p = el.parentElement; p && p !== root; p = p.parentElement) {
          var at = p.tagName.toLowerCase();
          if (at === 'defs' || at === 'symbol' || at === 'clipPath' || at === 'mask' || at === 'marker' || at === 'pattern') { skip = true; break; }
        }
        if (skip) continue;
        var cs = getComputedStyle(el);
        if (cs.display === 'none' || cs.visibility === 'hidden') continue;
        var r = el.getBoundingClientRect(), cb = null;
        try { cb = clipOf(el); } catch (e) { cb = null; }
        if (cb) {                                    // 与裁剪框求交；完全被裁掉的记 hidden
          r = { left: Math.max(r.left, cb.left), top: Math.max(r.top, cb.top), right: Math.min(r.right, cb.right), bottom: Math.min(r.bottom, cb.bottom) };
        }
        var x0 = ux(r.left), y0 = uy(r.top), x1 = ux(r.right), y1 = uy(r.bottom);
        var sw = 0;
        if (tag !== 'text' && tag !== 'g' && cs.stroke !== 'none') {
          try { var M = mul(RI, el.getScreenCTM()); sw = (parseFloat(cs.strokeWidth) || 0) * Math.sqrt(Math.abs(M.a * M.d - M.b * M.c)); } catch (e) { sw = 0; }
          if (!isFinite(sw)) sw = 0;
        }
        var hidden = !!cb && (x1 - x0 < 0.01 && y1 - y0 < 0.01);
        if (!hidden && x1 - x0 + sw < 0.01 && y1 - y0 + sw < 0.01) continue;
        out.push({ tag: tag, id: el.id || '', cls: el.getAttribute('class') || '', n: counts[tag],
          bbox: [x0 - sw / 2, y0 - sw / 2, x1 + sw / 2, y1 + sw / 2], hidden: hidden, node: el,
          fill: cs.fill, fillOpacity: cs.fillOpacity, opacity: cs.opacity, stroke: cs.stroke, strokeWidth: cs.strokeWidth,
          strokeWidthUser: isFinite(sw) ? sw : 0,
          fontSize: cs.fontSize, fontWeight: cs.fontWeight, text: tag === 'text' ? el.textContent : '',
          href: el.getAttribute('href') || el.getAttribute('xlink:href') || '' });
      }
      for (var i = 0; i < out.length; i++) if (out[i].tag === 'g') {   // 组的框 = 它里面看得见的图元裁剪后的并集
        var u = null;
        for (var j = 0; j < out.length; j++) if (j !== i && out[j].tag !== 'g' && !out[j].hidden && out[i].node.contains(out[j].node)) {
          var b = out[j].bbox; u = u ? [Math.min(u[0], b[0]), Math.min(u[1], b[1]), Math.max(u[2], b[2]), Math.max(u[3], b[3])] : b.slice();
        }
        if (u) out[i].bbox = u; else out[i].hidden = true;
      }
      for (var i = 0; i < out.length; i++) delete out[i].node;
      var unverified = []; for (var k in unv) unverified.push(unv[k]);
      done({ vw: vb.width, vh: vb.height, els: out, unverified: unverified });
    } catch (err) { done({ error: String(err) }); }
  }
  if (document.fonts && document.fonts.ready) { document.fonts.ready.then(run); } else { run(); }
})();
</script>"""


def measure(svg_path, css="", timeout=60):
    """让浏览器回传每个元素的真实包围盒（画布坐标）。没有浏览器返回 None。"""
    exe = find_browser()
    if not exe:
        return None
    text = _document(read_text(svg_path))
    size = svg_size(text)
    d, hp = _tmp_html(text, svg_path, css, MEASURE_JS, size)
    try:
        rc, out, err = _browser_run(exe, _url(hp),
                                    ["--window-size=%d,%d" % (max(64, int(size[0])), max(64, int(size[1]))),
                                     "--virtual-time-budget=3000", "--dump-dom"], timeout)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    m = re.search(r'<script type="application/json" id="forge-metrics">(.*?)</script>', out, re.S)
    if not m:
        raise RuntimeError("浏览器没有返回测量结果：%s" % (err or out)[-400:])
    return json.loads(m.group(1))


def render_variants(svg_path, hide, timeout=90):
    """一次浏览器调用渲染同一个 SVG 的 len(hide) 个变体：第 i 个把 hide[i] 里的选择器隐藏（visibility:hidden）。
    给逐像素比较用：隐藏 text 看「文字背后是什么」，再隐藏某个图元看「它的墨迹在哪」。
    变体上下堆在一页里、一次截图后切开；窗口被浏览器钳制时抛 RuntimeError，调用方退回逐个 render()。"""
    exe = find_browser()
    if not exe:
        raise RuntimeError("需要浏览器")
    text = _document(read_text(svg_path))
    w, h = svg_size(text)
    W, H = max(1, int(round(w))), max(1, int(round(h)))
    base = os.path.dirname(os.path.abspath(svg_path))
    uri = "file:///" + quote(base.replace("\\", "/"), safe="/:%") + "/"
    css = "".join(", ".join(".v%d %s" % (i, s.strip()) for s in sel.split(",")) + "{visibility:hidden !important}"
                  for i, sel in enumerate(hide) if sel)
    page = ("<!doctype html><html><head><meta charset='utf-8'><base href=\"%s\"><style>"
            "html,body{margin:0;padding:0;background:#fff}.v{display:block;width:%spx;height:%spx;overflow:hidden}"
            ".v>svg{display:block;width:%spx;height:%spx}%s</style></head><body>%s</body></html>" % (
                uri, R.num(w), R.num(h), R.num(w), R.num(h), css,
                "".join('<div class="v v%d">%s</div>' % (i, text) for i in range(len(hide)))))
    d = tempfile.mkdtemp(prefix="forge-page-")
    hp, shot = os.path.join(d, "page.html"), os.path.join(d, "shot.png")
    write_text(hp, page)
    try:
        rc, out, err = _browser_run(exe, _url(hp), ["--force-device-scale-factor=1", "--window-size=%d,%d" % (W, H * len(hide)),
                                                     "--virtual-time-budget=1500", "--screenshot=" + shot], timeout)
        if not os.path.isfile(shot):
            raise RuntimeError("浏览器渲染失败（rc=%s）：%s" % (rc, (err or out)[-400:]))
        bmp = Bitmap.load(shot)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if bmp.w < W or bmp.h < H * len(hide):
        raise RuntimeError("浏览器窗口被钳制到 %d×%d，放不下 %d 个变体" % (bmp.w, bmp.h, len(hide)))
    return [Bitmap(W, H, b"".join(bmp.px[((i * H + y) * bmp.w) * 3:((i * H + y) * bmp.w + W) * 3] for y in range(H)))
            for i in range(len(hide))]


# ------------------------------------------------------------------ 静态解析（无浏览器时的近似）
_NS = "{http://www.w3.org/2000/svg}"
_SKIP = {"defs", "symbol", "clipPath", "mask", "marker", "pattern", "style", "title", "desc", "metadata",
         "foreignObject", "script", "animate", "animateTransform", "set", "textPath", "filter", "linearGradient",
         "radialGradient", "pattern"}
_DRAW = {"rect", "circle", "ellipse", "line", "polyline", "polygon", "path", "text", "image", "use", "g"}
_UNSEEN_TAGS = {"filter": "filter 滤镜", "mask": "mask 遮罩", "clipPath": "clipPath 裁剪", "pattern": "pattern 图案填充",
                "foreignObject": "foreignObject 内嵌 HTML", "textPath": "textPath 路径文字", "animate": "animate 动画",
                "animateTransform": "animateTransform 动画", "set": "set 动画"}
_INHERIT = ("fill", "stroke", "stroke-width", "font-size", "font-weight", "font-family", "text-anchor",
            "letter-spacing", "visibility")
_CSS_PROPS = ("fill", "stroke", "stroke-width", "font-size", "font-weight", "font-family", "text-anchor",
              "letter-spacing", "opacity", "fill-opacity", "visibility", "display")


def _num(s, default=0.0):
    if s is None:
        return default
    m = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", str(s))
    return float(m.group(0)) if m else default


def _length(s, ref, default=0.0):
    if s is None:
        return default
    s = str(s).strip()
    if s.endswith("%"):
        return _num(s) / 100.0 * ref
    if s.endswith(("em", "rem")):
        return _num(s) * 16.0
    return _num(s, default)


def _ident():
    return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _mul(m, n):
    a1, b1, c1, d1, e1, f1 = m
    a2, b2, c2, d2, e2, f2 = n
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2, a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def _apply(m, x, y):
    a, b, c, d, e, f = m
    return a * x + c * y + e, b * x + d * y + f


def _box(m, x, y, w, h):
    pts = [_apply(m, x, y), _apply(m, x + w, y), _apply(m, x, y + h), _apply(m, x + w, y + h)]
    return [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]


def _matrix(s):
    m = _ident()
    if not s:
        return m
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", s):
        v = [float(x) for x in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", args)]
        if name == "translate":
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale":
            sx = v[0] if v else 1
            sy = v[1] if len(v) > 1 else sx
            t = (sx, 0, 0, sy, 0, 0)
        elif name == "rotate":
            a = math.radians(v[0] if v else 0)
            ca, sa = math.cos(a), math.sin(a)
            t = (ca, sa, -sa, ca, 0, 0)
            if len(v) == 3:
                cx, cy = v[1], v[2]
                t = _mul(_mul((1, 0, 0, 1, cx, cy), t), (1, 0, 0, 1, -cx, -cy))
        elif name == "skewx":
            t = (1, 0, math.tan(math.radians(v[0] if v else 0)), 1, 0, 0)
        elif name == "skewy":
            t = (1, math.tan(math.radians(v[0] if v else 0)), 0, 1, 0, 0)
        elif name == "matrix" and len(v) >= 6:
            t = tuple(v[:6])
        else:
            continue
        m = _mul(m, t)
    return m


_CMDS = set("MmLlHhVvCcSsQqTtAaZz")


def _arc_points(x1, y1, rx, ry, phi_deg, fa, fs, x2, y2):
    """SVG 弧（端点参数化）→ 弧上的采样点（含两端点），用于求包围盒。
    按 SVG 实现注记 F.6.5 先换算成圆心参数化，再沿弧每 4° 取一个点。"""
    if rx <= 0 or ry <= 0 or (x1 == x2 and y1 == y2):
        return [(x1, y1), (x2, y2)]
    phi = math.radians(phi_deg)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = x1p * x1p / (rx * rx) + y1p * y1p / (ry * ry)
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = math.sqrt(max(0.0, (rx * rx * ry * ry - den) / (den or 1e-12)))
    if fa == fs:
        coef = -coef
    cxp, cyp = coef * rx * y1p / ry, -coef * ry * x1p / rx
    cx, cy = cp * cxp - sp * cyp + (x1 + x2) / 2.0, sp * cxp + cp * cyp + (y1 + y2) / 2.0
    ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry          # 起点半径向量（椭圆坐标）
    th1 = math.degrees(math.atan2(uy, ux))              # 起始角：从 x 轴转向半径向量
    vx, vy = (-x1p - cxp) / rx, (-y1p - cyp) / ry       # 终点半径向量
    dth = math.degrees(math.atan2(ux * vy - uy * vx, ux * vx + uy * vy))
    if not fs and dth > 0:
        dth -= 360
    elif fs and dth < 0:
        dth += 360
    n = max(2, int(abs(dth) / 4) + 1)
    return [(cp * rx * math.cos(math.radians(th1 + dth * i / n)) - sp * ry * math.sin(math.radians(th1 + dth * i / n)) + cx,
             sp * rx * math.cos(math.radians(th1 + dth * i / n)) + cp * ry * math.sin(math.radians(th1 + dth * i / n)) + cy)
            for i in range(n + 1)]


def _quad_ext(p0, p1, p2):
    """二次贝塞尔在 x、y 方向取极值的点。"""
    out = []
    for i in range(2):
        d = p0[i] - 2 * p1[i] + p2[i]
        if abs(d) > 1e-12:
            t = (p0[i] - p1[i]) / d
            if 0 < t < 1:
                out.append(tuple((1 - t) ** 2 * p0[k] + 2 * (1 - t) * t * p1[k] + t * t * p2[k] for k in range(2)))
    return out


def _cubic_ext(p0, p1, p2, p3):
    """三次贝塞尔在 x、y 方向取极值的点（解导数的二次方程）。"""
    out = []
    for i in range(2):
        a = -p0[i] + 3 * p1[i] - 3 * p2[i] + p3[i]
        b = 2 * (p0[i] - 2 * p1[i] + p2[i])
        c = -p0[i] + p1[i]
        roots = [] if abs(a) < 1e-12 else (lambda disc: [] if disc < 0 else
                                           [(-b - math.sqrt(disc)) / (2 * a), (-b + math.sqrt(disc)) / (2 * a)])(b * b - 4 * a * c)
        if abs(a) < 1e-12 and abs(b) > 1e-12:
            roots = [-c / b]
        for t in roots:
            if 0 < t < 1:
                out.append(tuple((1 - t) ** 3 * p0[k] + 3 * (1 - t) ** 2 * t * p1[k] + 3 * (1 - t) * t * t * p2[k] + t ** 3 * p3[k]
                                 for k in range(2)))
    return out


def _path_bbox(d):
    toks = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", d or "")
    i, cur, start, cmd, prev = 0, (0.0, 0.0), (0.0, 0.0), None, None
    xs, ys = [], []

    def push(x, y):
        xs.append(x)
        ys.append(y)

    def take(n):
        nonlocal i
        v = [float(toks[i + k]) for k in range(n)]
        i += n
        return v

    while i < len(toks):
        t = toks[i]
        if t in _CMDS:
            cmd = t
            i += 1
            if cmd in "Zz":
                cur = start
                push(*cur)
                prev = None
            continue
        rel, c = cmd.islower(), (cmd or "L").upper()
        try:
            if c == "M":
                x, y = take(2)
                cur = (cur[0] + x, cur[1] + y) if rel else (x, y)
                start = cur
                cmd = "l" if rel else "L"
                push(*cur)
                prev = None
            elif c == "L":
                x, y = take(2)
                cur = (cur[0] + x, cur[1] + y) if rel else (x, y)
                push(*cur)
                prev = None
            elif c == "H":
                x = take(1)[0]
                cur = (cur[0] + x if rel else x, cur[1])
                push(*cur)
                prev = None
            elif c == "V":
                y = take(1)[0]
                cur = (cur[0], cur[1] + y if rel else y)
                push(*cur)
                prev = None
            elif c in ("C", "S", "Q", "T"):
                n = 6 if c == "C" else (4 if c in "SQ" else 2)
                v = take(n)
                pts = [(v[k], v[k + 1]) for k in range(0, n, 2)]
                if rel:
                    pts = [(cur[0] + p[0], cur[1] + p[1]) for p in pts]
                cubic = c in ("C", "S")
                if c in ("C", "Q"):
                    ctrl = pts[:-1]
                else:                                   # S / T：第一个控制点是上一段末控制点关于当前点的对称
                    ctrl = [(cur if prev is None or prev[0] != ("C" if cubic else "Q") else
                             (2 * cur[0] - prev[1][0], 2 * cur[1] - prev[1][1]))] + pts[:-1]
                end = pts[-1]
                push(*cur)
                push(*end)
                for p in (_cubic_ext(cur, ctrl[0], ctrl[1], end) if cubic else _quad_ext(cur, ctrl[0], end)):
                    push(*p)
                prev, cur = (("C" if cubic else "Q"), ctrl[-1]), end
            elif c == "A":
                v = take(7)
                end = (cur[0] + v[5], cur[1] + v[6]) if rel else (v[5], v[6])
                for p in _arc_points(cur[0], cur[1], abs(v[0]), abs(v[1]), v[2], int(round(v[3])), int(round(v[4])), end[0], end[1]):
                    push(*p)
                cur, prev = end, None
            else:
                i += 1
        except (IndexError, ValueError):
            break
    if not xs:
        return None
    return [min(xs), min(ys), max(xs), max(ys)]


def _css_rules(root, unseen):
    rules = []
    for st in root.iter(_NS + "style"):
        css = re.sub(r"/\*.*?\*/", "", "".join(st.itertext()), flags=re.S)
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
            decls = {}
            for d in m.group(2).split(";"):
                if ":" in d:
                    k, v = d.split(":", 1)
                    decls[k.strip().lower()] = v.strip()
            for sel in m.group(1).split(","):
                sel = sel.strip()
                if sel and decls:
                    rules.append((sel, decls))
    for sel, decls in rules:
        if not re.match(r"^(?:\*|[a-zA-Z][\w-]*)?(?:[.#][\w-]+)?$", sel):
            unseen.add("CSS 里的复杂选择器（%s…）未解析" % sel[:24])
        for k in decls:
            if k not in _CSS_PROPS and k in ("transform", "font", "font-variant", "filter", "mix-blend-mode"):
                unseen.add("CSS 属性 %s 未解析" % k)
    return rules


def _match_rules(rules, tag, eid, cls):
    hits = []
    for sel, decls in rules:
        m = re.match(r"^(?:\*|([a-zA-Z][\w-]*))?(?:#([\w-]+))?(?:\.([\w-]+))?$", sel)
        if not m:
            continue
        t, i, c = m.groups()
        if (t and t.lower() != tag) or (i and i != eid) or (c and c not in cls):
            continue
        hits.append(((1 if i else 0, 1 if c else 0, 1 if t else 0), decls))
    hits.sort(key=lambda h: h[0])
    out = {}
    for _, decls in hits:
        out.update(decls)
    return out


def parse_static(svg_path, default=(800, 600)):
    """不依赖浏览器的近似解析：元素包围盒、颜色、字号；文字宽度用估算。
    返回 dict(w, h, els, unseen)。unseen 列出它看不懂的东西——这些必须如实告诉使用者。"""
    text = _document(read_text(svg_path), default)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise ValueError("SVG 的 XML 不合法：%s" % e)
    W, H = svg_size(text)
    unseen, order, counter = set(), [], {}
    ids = {}
    for node in root.iter():
        tag = node.tag.replace(_NS, "") if isinstance(node.tag, str) else ""
        if node.get("id"):
            ids[node.get("id")] = node
        if tag in _UNSEEN_TAGS and tag not in ("linearGradient", "radialGradient", "pattern"):
            unseen.add(_UNSEEN_TAGS[tag])
        if tag in ("linearGradient", "radialGradient", "pattern"):
            unseen.add("渐变 / 图案填充（%s）" % tag)
        for k in ("filter", "mask", "clip-path"):
            if node.get(k):
                unseen.add("属性 %s=%s" % (k, node.get(k)))
        if tag in _DRAW:
            counter[tag] = counter.get(tag, 0) + 1
            order.append((node, tag, counter[tag]))
    rules = _css_rules(root, unseen)
    els = []
    by_node = {id(n): (n, t, k) for n, t, k in order}

    def props_of(node, tag, eid, cls):
        p = {}
        for k in ("fill", "stroke", "stroke-width", "font-size", "font-weight", "font-family", "text-anchor",
                  "letter-spacing", "opacity", "fill-opacity", "visibility", "display"):
            if node.get(k) is not None:
                p[k] = node.get(k)
        p.update(_match_rules(rules, tag, eid, cls))
        for d in (node.get("style") or "").split(";"):
            if ":" in d:
                k, v = d.split(":", 1)
                p[k.strip().lower()] = v.strip()
        return p

    def local_bbox(node, m):
        """元素自身（含子树）的几何包围盒，不考虑样式。供 <use> 解析引用。"""
        tag = node.tag.replace(_NS, "") if isinstance(node.tag, str) else ""
        a = node.attrib
        m = _mul(m, _matrix(a.get("transform")))
        if tag in _SKIP:
            return None
        boxes = [shape_bbox(node, tag, m)]
        for ch in node:
            b = local_bbox(ch, m)
            if b:
                boxes.append(b)
        boxes = [b for b in boxes if b]
        if not boxes:
            return None
        return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]

    def shape_bbox(node, tag, m):
        a = node.attrib
        if tag == "rect":
            x, y = _length(a.get("x"), W), _length(a.get("y"), H)
            return _box(m, x, y, _length(a.get("width"), W), _length(a.get("height"), H))
        if tag in ("circle", "ellipse"):
            cx, cy = _length(a.get("cx"), W), _length(a.get("cy"), H)
            rx = _length(a.get("r" if tag == "circle" else "rx"), W)
            ry = _length(a.get("r" if tag == "circle" else "ry"), H)
            return _box(m, cx - rx, cy - ry, 2 * rx, 2 * ry)
        if tag == "line":
            pts = [_apply(m, _length(a.get("x1"), W), _length(a.get("y1"), H)), _apply(m, _length(a.get("x2"), W), _length(a.get("y2"), H))]
            return [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]
        if tag in ("polyline", "polygon"):
            v = [float(x) for x in re.findall(r"[-+]?\d*\.?\d+", a.get("points", ""))]
            pts = [_apply(m, v[k], v[k + 1]) for k in range(0, len(v) - 1, 2)]
            return [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)] if pts else None
        if tag == "path":
            b = _path_bbox(a.get("d"))
            return _box(m, b[0], b[1], b[2] - b[0], b[3] - b[1]) if b else None
        if tag == "image":
            x, y = _length(a.get("x"), W), _length(a.get("y"), H)
            return _box(m, x, y, _length(a.get("width"), W), _length(a.get("height"), H))
        if tag == "text":
            fs = font_size(node)
            boxes, x, y, tw_all = [], _length(a.get("x"), W), _length(a.get("y"), H), 0.0
            weight = _num(a.get("font-weight"), 400) if (a.get("font-weight") or "").strip().isdigit() else (700 if "bold" in (a.get("font-weight") or "") else 400)
            track = _num(a.get("letter-spacing"))
            lines = [(node.text or "", x, y)]
            for sp in node:
                if sp.tag == _NS + "tspan":
                    sx = _length(sp.get("x"), W, x) if sp.get("x") is not None else x + _length(sp.get("dx"), W)
                    sy = _length(sp.get("y"), H, y) if sp.get("y") is not None else y + _length(sp.get("dy"), H)
                    x, y = sx, sy
                    lines.append(("".join(sp.itertext()), x, y))
            for s, x, y in lines:
                if not s.strip():
                    continue
                s = re.sub(r"\s+", " ", s).strip()
                tw = _length(a.get("textLength"), W) if a.get("textLength") else R.text_width(s, fs, weight, track)
                anchor = (a.get("text-anchor") or "").strip()
                x0 = x - (tw if anchor == "end" else tw / 2 if anchor == "middle" else 0)
                boxes.append(_box(m, x0, y - 0.80 * fs, tw, 1.02 * fs))
                tw_all += tw
            return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)] if boxes else None
        return None

    def font_size(node):
        fs = node.get("font-size") or "16"
        v = _num(fs, 16)
        if str(fs).strip().endswith(("em", "rem", "%")):
            unseen.add("font-size 用了相对单位（%s），按 16px 估算" % fs)
            v = _num(fs, 1) * 16
        return v

    def walk(node, m, inh, alpha, fill_alpha):
        for ch in node:
            tag = ch.tag.replace(_NS, "") if isinstance(ch.tag, str) else ""
            if tag in _SKIP:
                continue
            a = ch.attrib
            eid, cls = a.get("id", ""), a.get("class", "") or ""
            p = props_of(ch, tag, eid, cls)
            if str(p.get("display", "")).strip() == "none" or str(p.get("visibility", "")).strip() == "hidden":
                continue
            m2 = _mul(m, _matrix(a.get("transform")))
            inh2 = dict(inh)
            for k in _INHERIT:
                if k in p:
                    inh2[k] = p[k]
            if tag == "use":
                ref = ids.get((a.get("href") or a.get("xlink:href") or "").lstrip("#"))
                if ref is None:
                    unseen.add("<use> 引用了不存在的 id")
                    continue
                b = local_bbox(ref, _mul(m2, (1, 0, 0, 1, _length(a.get("x"), W), _length(a.get("y"), H))))
                if b:
                    els.append(dict(tag="use", id=eid, cls=cls, n=by_node[id(ch)][2], bbox=b, fill=str(inh2.get("fill", "#000")),
                                    fillOpacity=str(fill_alpha * _num(p.get("fill-opacity"), 1)), opacity=str(alpha * _num(p.get("opacity"), 1)),
                                    stroke="none", strokeWidth="0", fontSize="16px", fontWeight="400", text="",
                                    href=a.get("href") or a.get("xlink:href") or ""))
                continue
            op, fo = alpha * _num(p.get("opacity"), 1.0), fill_alpha * _num(p.get("fill-opacity"), 1.0)
            if tag == "text":
                b = shape_bbox(ch, "text", m2)
                if b:
                    fs = _num(inh2.get("font-size", "16"), 16)
                    if str(inh2.get("font-size", "")).strip().endswith(("em", "rem", "%")):
                        unseen.add("font-size 用了相对单位，按 16px 估算")
                        fs = 16
                    wgt = inh2.get("font-weight", "400")
                    fw = "700" if ("bold" in str(wgt) or _num(wgt, 400) >= 600) else "400"
                    els.append(dict(tag="text", id=eid, cls=cls, n=by_node[id(ch)][2], bbox=b, fill=str(inh2.get("fill", "#000")),
                                    fillOpacity=str(fo), opacity=str(op), stroke=str(inh2.get("stroke", "none")),
                                    strokeWidth=str(inh2.get("stroke-width", "1")), fontSize="%spx" % R.num(fs), fontWeight=fw,
                                    text=re.sub(r"\s+", " ", "".join(ch.itertext())).strip(), href=""))
                walk(ch, m2, inh2, alpha, fill_alpha)
                continue
            if tag == "g":
                start = len(els)
                walk(ch, m2, inh2, alpha * _num(p.get("opacity"), 1.0), fill_alpha * _num(p.get("fill-opacity"), 1.0))
                boxes = [e["bbox"] for e in els[start:]]
                if boxes:                                   # 组也产出一条记录（排在子元素之前），选择器 g:id 才找得到
                    els.insert(start, dict(tag="g", id=eid, cls=cls, n=by_node[id(ch)][2], bbox=[
                        min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)],
                        fill="none", fillOpacity="1", opacity=str(alpha), stroke="none", strokeWidth="0",
                        fontSize="16px", fontWeight="400", text="", href=""))
                continue
            if tag not in _DRAW:
                continue
            b = shape_bbox(ch, tag, m2)
            sw = _num(inh2.get("stroke-width", "1"), 1) if str(inh2.get("stroke", "none")).strip().lower() not in ("", "none") else 0
            if b and tag != "text":
                if b[2] - b[0] < 1e-6 or b[3] - b[1] < 1e-6:          # 线段等零面积图元：按描边宽度撑开
                    b = [b[0] - sw / 2, b[1] - sw / 2, b[2] + sw / 2, b[3] + sw / 2]
            if b:
                fill = inh2.get("fill", "#000")
                if "url(" in str(fill):
                    unseen.add("渐变 / 图案填充")
                k = math.sqrt(abs(m2[0] * m2[3] - m2[1] * m2[2]))            # 线宽随变换缩放（放大 4 倍的图标线宽是 8）
                els.append(dict(tag=tag, id=eid, cls=cls, n=by_node[id(ch)][2], bbox=b, fill=str(fill),
                                fillOpacity=str(fo), opacity=str(op), stroke=str(inh2.get("stroke", "none")),
                                strokeWidth=str(inh2.get("stroke-width", "1")), strokeWidthUser=str(sw * k),
                                fontSize="16px", fontWeight="400", text="", href=""))
            if tag == "image":
                unseen.add("<image> 位图（内容无法检查）")
            walk(ch, m2, inh2, alpha, fill_alpha)

    walk(root, _ident(), {}, 1.0, 1.0)
    return dict(w=W, h=H, els=els, unseen=sorted(unseen))


# ------------------------------------------------------------------ 元素模型
def normalize(data, source):
    """浏览器 / 静态解析的原始记录 → 统一的元素列表。
    每项：key, id, tag, cls, bbox[x0,y0,x1,y1], fill(rgb|None), alpha, stroke(rgb|None), sw, font(px|None), text, href"""
    out = []
    for r in data.get("els", []):
        f = parse_color(r.get("fill"))
        if r["tag"] == "line":                          # <line> 永远不会被填充：计算样式里的默认黑色不是画出来的颜色
            f = None
        s = parse_color(r.get("stroke"))
        fs = r.get("fontSize") or ""
        font = _num(fs, None) if fs else None
        out.append(dict(key=r.get("id") or "%s#%s" % (r["tag"], r.get("n", 0)), id=r.get("id", ""), tag=r["tag"],
                        cls=r.get("cls", ""), bbox=[float(v) for v in r["bbox"]], hidden=bool(r.get("hidden")),
                        fill=f[0] if f and r["tag"] not in ("use", "g") else None,   # <use>/<g> 自己的 fill 不代表画出来的颜色
                        alpha=(f[1] if f else 1.0) * _num(r.get("fillOpacity"), 1.0) * _num(r.get("opacity"), 1.0),
                        stroke=s[0] if s else None, sw=_num(r.get("strokeWidthUser"), _num(r.get("strokeWidth"), 0.0)), font=font,
                        text=(r.get("text") or "").strip(), href=r.get("href", ""), source=source))
    return out


def mark_background(els, W, H, fallback=(255, 255, 255)):
    """满版底色不算"元素"；返回背景色。
    贴边通栏（横向或纵向贯通到两边的 rect）单独记 is_band：它豁免越界与边距，但仍留在元素表里——
    色带上的字要按色带的颜色算对比度，整个剔掉反而出假错。"""
    bg = fallback
    for e in els:
        x0, y0, x1, y1 = e["bbox"]
        #    只认 rect：点阵、等值线这类 path 的包围盒也盖满画布，但里面大半是空的，不是底色
        if e["tag"] == "rect" and e["fill"] and (x1 - x0) * (y1 - y0) >= 0.90 * W * H \
                and x0 <= 0.02 * W and y0 <= 0.02 * H and x1 >= 0.98 * W and y1 >= 0.98 * H:
            e["is_bg"], e["is_band"] = True, False
            bg = composite(e["fill"], bg, e["alpha"])
        else:
            e.setdefault("is_bg", False)
            e["is_band"] = bool(e["tag"] == "rect" and e["fill"] and e["alpha"] > 0 and
                                ((x0 <= 0.02 * W and x1 >= 0.98 * W) or (y0 <= 0.02 * H and y1 >= 0.98 * H)))
    return bg


def area(b):
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def inter(a, b):
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def art_overlap(tb, o):
    """文字框 tb 与图元 o 的"画面"相交的面积。无填充的矩形框（边框）只有边带是画面，
    内部是空的——不能因为框住了文字就算相交。"""
    box = o["bbox"]
    if o["tag"] == "rect" and not o["fill"] and o["sw"] > 0:
        t = o["sw"] / 2.0 + 0.5
        inner = [box[0] + t, box[1] + t, box[2] - t, box[3] - t]
        return max(0.0, inter(tb, box) - (inter(tb, inner) if inner[2] > inner[0] and inner[3] > inner[1] else 0.0))
    return inter(tb, box)


def same_bucket(a, b):
    """两个颜色是否落在同一个 16 级颜色桶里（渲染出来的颜色与属性写的颜色未必逐位相同）。"""
    return bool(a and b) and (a[0] >> 4, a[1] >> 4, a[2] >> 4) == (b[0] >> 4, b[1] >> 4, b[2] >> 4)


def ink_box(e):
    """包围盒路径下估的墨迹范围：文字框是字体的整行高（约 1.3–1.45em），墨迹只占中间。
    上下各收 15% 再做相交测试。这是等 F9（measureText 的 actualBoundingBox）落地前的权宜办法。"""
    x0, y0, x1, y1 = e["bbox"]
    dy = 0.15 * (y1 - y0)
    return [x0, y0 + dy, x1, y1 - dy]


def inside(a, b, tol=0.5):
    return a[0] >= b[0] - tol and a[1] >= b[1] - tol and a[2] <= b[2] + tol and a[3] <= b[3] + tol


def gap(a, b):
    dx = max(0.0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0.0, max(a[1], b[1]) - min(a[3], b[3]))
    return math.hypot(dx, dy)


def union(boxes):
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


_TAGS = {"rect", "circle", "ellipse", "line", "polyline", "polygon", "path", "text", "image", "use", "g"}


def select(els, sel):
    """选择器：#id · g:id（组 id）· .class · tag · tag.class · text · *。
    不带前缀又不是标签名的名字（如 art）按 id 处理。找不到返回 None。"""
    sel = (sel or "").strip()
    if sel in ("*", "all"):
        return [e for e in els if e["tag"] != "g"]
    if sel.startswith("#"):
        return [e for e in els if e["id"] == sel[1:]]
    if sel.startswith("g:"):
        return [e for e in els if e["id"] == sel[2:]]
    if sel.startswith("."):
        return [e for e in els if sel[1:] in e["cls"].split()]
    m = re.match(r"^([a-zA-Z][\w-]*)(?:\.([\w-]+))?$", sel)
    if m and m.group(1) in _TAGS:
        return [e for e in els if e["tag"] == m.group(1) and (not m.group(2) or m.group(2) in e["cls"].split())]
    hit = [e for e in els if e["id"] == sel]
    return hit or None


def _backdrop(text_el, els, bg):
    """文字正后方的颜色与"容器"。返回 (背景色, 容器元素或 None, 文字落在容器内的比例)。
    容器 = 绘制顺序在文字之前、实色、盖住文字面积一半以上的最上层图元；完整包住文字的图元逐层合成成背景。"""
    base, container, cover = bg, None, 0.0
    ta = area(text_el["bbox"]) or 1.0
    for e in els:
        if e is text_el:
            break
        if e["tag"] in ("text", "g", "use") or e.get("is_bg") or not e["fill"] or e["alpha"] <= 0:
            continue
        ov = inter(text_el["bbox"], e["bbox"]) / ta
        if ov >= 0.5:
            container, cover = e, ov
        if inside(text_el["bbox"], e["bbox"], 1.0):
            base = composite(e["fill"], base, e["alpha"])
    if container is not None and not inside(text_el["bbox"], container["bbox"], 1.0):
        base = composite(container["fill"], bg, container["alpha"])     # 容器没包住文字：以它为底，伸出的部分另行报告
    return base, container, cover


DEFAULT_RULES = dict(min_contrast=4.5, min_contrast_large=3.0, margin=0.04, max_colors=5, max_elements=300,
                     max_bytes=256 * 1024, min_font=12, grid=0, bleed=[])


# ------------------------------------------------------------------ spec 校验
# 写进 spec 却没有被检查的东西必须明说：静默忽略等于没查，而使用者会以为查过了。
ASSERT_TYPES = {                      # 断言类型 → (必需参数, 可选参数)；a 对所有类型可选（默认 *）
    "inside": ((), ("b", "tol")), "outside": ((), ("b", "tol")), "gap": (("min",), ("b",)),
    "inset": (("min",), ("b", "sides", "tol")), "align": ((), ("b", "edge", "tol")), "order": ((), ("b", "dir")),
    "size_min": ((), ("min_w", "min_h")), "count": ((), ("min", "max", "n")),
    "font_min": (("min",), ()), "font_max": (("max",), ()), "stroke_in": (("values",), ()), "pair_gap": (("min",), ("b",)),
}
ASSERT_FREE = {"why", "note", "notes", "comment", "desc", "description"}     # 说明性字段：给人读，不参与检查
ASSERT_ANY_OF = {"size_min": ("min_w", "min_h"), "count": ("min", "max", "n")}   # 至少给一个，否则恒成立
ASSERT_NUM = {"min", "max", "min_w", "min_h", "tol"}
ASSERT_ENUM = {"sides": ("left", "top", "right", "bottom"), "edge": ("left", "center", "right", "top", "middle", "bottom"),
               "dir": ("above", "below", "left-of", "right-of")}
SPEC_TOP = {"use", "canvas", "rules", "assert", "forbid", "extra", "asset", "budget", "name", "title", "version", "notes", "description"}
SPEC_NEAR = {"assertions": "assert", "asserts": "assert", "checks": "assert", "validations": "assert", "constraints": "assert",
             "uses": "use", "rule": "rules", "forbids": "forbid", "forbidden": "forbid", "canvases": "canvas"}


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_assert(a, extra=None):
    """一条断言按写的能不能查。能查返回 None；不能查返回原因。extra 是已加载的钩子（load_extra）。"""
    if not isinstance(a, dict):
        return "断言不是对象：%r" % (a,)
    typ = a.get("type")
    hook = extra or {}
    if typ not in ASSERT_TYPES and typ not in hook.get("checks", {}):
        close = difflib.get_close_matches(str(typ), list(ASSERT_TYPES) + list(hook.get("checks", {})), 2, 0.5)
        return "没识别的类型「%s」%s——这条没查" % (typ, "（相近的：%s）" % " / ".join(close) if close else "")
    req, opt = ASSERT_TYPES.get(typ) or hook["params"].get(typ) or ((), ())
    if typ not in ASSERT_TYPES and typ not in hook["params"]:
        return None                                        # 钩子类型没声明参数表：只认类型，不校验参数
    label = "断言「%s %s」" % (a.get("a", "*"), typ)
    if typ not in ASSERT_TYPES:                            # 钩子类型：b 由基础规范解析成包围盒传给函数，不用声明
        req, opt = req, tuple(opt) + (() if "b" in opt else ("b",))
    unknown = [k for k in a if k not in ("type", "a") and k not in req and k not in opt and k not in ASSERT_FREE]
    if unknown:
        parts = []
        for k in unknown:
            others = [t for t, (r, o) in ASSERT_TYPES.items() if k in r or k in o]
            parts.append("「%s」不是 %s 的参数（它用 %s%s）" % (k, typ, " / ".join(req + opt) or "无参数",
                                                       "；「%s」是 %s 的参数" % (k, " / ".join(others)) if others else ""))
        return "%s：%s——这条没查" % (label, "；".join(parts))
    missing = [k for k in req if k not in a]
    if missing:
        return "%s：缺必需参数 %s——这条没查" % (label, " / ".join(missing))
    if typ in ASSERT_ANY_OF and not any(k in a for k in ASSERT_ANY_OF[typ]):
        return "%s：%s 至少给一个，否则恒成立、等于没查" % (label, " / ".join(ASSERT_ANY_OF[typ]))
    for k in req + opt:
        if k in a:
            if k in ASSERT_NUM and not _is_num(a[k]):
                return "%s：参数 %s 应该是数字，现在是 %r——这条没查" % (label, k, a[k])
            if k in ASSERT_ENUM:                                   # 单个值或数组都行："above" / ["bottom", "left"]
                vals = a[k] if isinstance(a[k], list) else [a[k]]
                if [s for s in vals if s not in ASSERT_ENUM[k]]:
                    return "%s：参数 %s 只认 %s，现在是 %r——这条没查" % (label, k, " / ".join(ASSERT_ENUM[k]), a[k])
            if k == "values" and (not isinstance(a[k], list) or not all(_is_num(v) for v in a[k])):
                return "%s：参数 values 应该是数字数组，现在是 %r——这条没查" % (label, a[k])
            if k in ("a", "b") and not isinstance(a[k], str):
                return "%s：选择器 %s 应该是字符串，现在是 %r——这条没查" % (label, k, a[k])
    return None


def _side_file(a, base):
    """断言的参数里有没有指着磁盘上一个文件的（钩子去读的几何、指标）。有就返回 (参数名, 路径)。
    只认字符串值、带扩展名、不含空白、按相对 spec 所在目录或绝对路径找得到的；选择器、枚举值不会被当成文件。"""
    for k, v in a.items():
        if k in ("type", "a", "b") or not isinstance(v, str) or "." not in v or v.startswith("#") or " " in v:
            continue
        p = v if os.path.isabs(v) else os.path.join(base, v)
        if os.path.isfile(p):
            return k, p
    return None


def validate_spec(spec, extra=None):
    """spec 校验。返回 dict(issues, skip, total, unchecked, declared)：skip 是没法按写的查的断言序号（unchecked 带原因，
    给表头报数用），total 是断言总数，declared 是读了外部文件的断言序号。
    级别：断言查不了 → error（只有把断言写到能查，这条要求才算数）；rules / canvas 里没被读取的键 → warn；
    纯说明性的未知顶层键 → info；断言读外部文件 → info（查了，但核对的可能只是生成器的声明值）。
    extra 是已加载的钩子：它注册的断言类型算认识。"""
    issues, skip, total, unchecked, declared = [], set(), 0, [], []
    if not isinstance(spec, dict):
        return dict(issues=[dict(sev="error", code="E_SPEC", el=None, msg="spec.json 的顶层应该是对象，现在是 %s" % type(spec).__name__)],
                    skip=skip, total=total, unchecked=unchecked)

    def add(sev, code, msg):
        issues.append(dict(sev=sev, code=code, msg=msg, el=None))

    for k in spec:
        if k in SPEC_TOP or k.startswith("_"):
            continue
        target = SPEC_NEAR.get(k) or (difflib.get_close_matches(k, ["assert", "use", "canvas", "rules", "forbid"], 1, 0.75) or [None])[0]
        if target == "assert":
            n = len(spec[k]) if isinstance(spec[k], list) else 0
            add("error", "E_SPEC", "顶层键「%s」应该是「assert」——%s一条都没查" % (k, "这 %d 条断言" % n if n else "断言"))
            total, unchecked = n, [dict(i=i, why="没识别") for i in range(n)]
        elif target:
            add("error", "E_SPEC", "顶层键「%s」应该是「%s」" % (k, target))
        else:
            add("info", "I_SPEC", "顶层键「%s」没有被任何检查读取（只是说明）" % k)
    rules = spec.get("rules")
    if rules is not None and not isinstance(rules, dict):
        add("error", "E_SPEC", "rules 应该是对象，现在是 %s" % type(rules).__name__)
    if isinstance(rules, dict):
        unk = [k for k in rules if k not in DEFAULT_RULES]
        if unk:
            add("warn", "W_SPEC", "rules 里的 %s 没有任何规则读取（可用：%s）" % (" / ".join(unk), " / ".join(DEFAULT_RULES)))
    canvas = spec.get("canvas")
    if isinstance(canvas, dict):
        unk = [k for k in canvas if k not in ("w", "h", "bg")]
        if unk:
            add("warn", "W_SPEC", "canvas 里的 %s 没有被读取——canvas 只认 w / h / bg，写别的画布尺寸核对不会执行" % " / ".join(unk))
    asserts = spec.get("assert")
    if asserts is None:
        return dict(issues=issues, skip=skip, total=total, unchecked=unchecked, declared=declared)
    if not isinstance(asserts, list):
        add("error", "E_SPEC", "assert 应该是数组，现在是 %s" % type(asserts).__name__)
        return dict(issues=issues, skip=skip, total=total, unchecked=unchecked, declared=declared)
    base = os.path.dirname(spec.get("_path") or "")
    for n, a in enumerate(asserts):
        bad = _check_assert(a, extra)
        if bad:
            add("error", "E_ASSERT_SPEC", "第 %d 条，%s" % (n + 1, bad))
            skip.add(n)
            unchecked.append(dict(i=n, why="没识别"))
        elif isinstance(a, dict) and _side_file(a, base):
            side = _side_file(a, base)
            declared.append(n)
            add("info", "I_SIDE_FILE", "第 %d 条断言「%s %s」读了外部文件 %s（参数 %s）：验证器不知道这个文件是谁写的；"
                                     "它若由生成器导出，核对的就是声明值，不是渲染结果" % (
                                         n + 1, a.get("a", "*"), a.get("type"), os.path.basename(side[1]), side[0]))
    return dict(issues=issues, skip=skip, total=len(asserts), unchecked=unchecked, declared=declared)


# ------------------------------------------------------------------ --extra 钩子
class Ctx:
    """交给钩子函数的帮手。钩子只用这里列出来的东西——它们写进了 references/interface.md，是承诺过的接口；
    forgekit 的其它内部函数随时会变。"""
    def __init__(self, els, W, H, safe, pixels=None, pixels_out=None):
        self.els, self.W, self.H, self.safe = els, W, H, safe
        self.pixels, self.pixels_out = pixels or {}, pixels_out or {}
        self.issues, self.pending = [], []

    def add(self, sev, code, msg, el=None):
        """报一条问题。sev 是 error / warn / info，含义与内置规则相同；code 用 E_ / W_ / I_ 开头。"""
        self.issues.append(dict(sev=sev, code=code, msg=msg, el=el))

    def not_checked(self, why):
        """这条断言没法查（比如对象不存在）时调用：表头会把它算进「没查」，不会当成通过。"""
        self.pending.append(why)

    def select(self, sel):
        """选择器 → 元素列表（写法与 spec 相同：#id · g:组 · .class · tag · * · 裸 id）。选不到返回 []。"""
        return select(self.els, sel) or []

    def bbox(self, sel):
        """选择器选中元素的包围盒并集；canvas / safe 是特殊名。选不到返回 None。"""
        if sel == "canvas":
            return [0, 0, self.W, self.H]
        if sel == "safe":
            return list(self.safe)
        hit = self.select(sel)
        return union([e["bbox"] for e in hit]) if hit else None

    def ink(self, key):
        """某条文字的实测墨迹框（像素层才有），没有返回 None。"""
        return (self.pixels.get(key) or {}).get("box")

    inter, inside, gap, area = staticmethod(inter), staticmethod(inside), staticmethod(gap), staticmethod(area)


def load_extra(paths):
    """加载钩子：一个 Python 文件，给 spec 的 assert 注册新的断言类型。文件里可以有三样东西——
      CHECKS  = {类型: 函数}                      函数 (A, bbox_b, a, ctx) → 用 ctx.add() 报问题
      PARAMS  = {类型: (必需参数, 可选参数)}       让 validate_spec 像内置断言一样校验参数
      METRICS = 函数(issues, info) → {指标名: 数值}   给 forge log 的前后对比加指标
    它和 gen.py 是同一级信任：这是项目自己的代码。哪个文件加载不了、想覆盖内置类型，都记进 errors
    （调用方报成 E_SPEC）——不悄悄跳过，那等于断言没查。"""
    out = dict(checks={}, params={}, metrics=[], errors=[])
    for n, path in enumerate(paths or ()):
        tag = os.path.basename(str(path))
        try:
            if not os.path.isfile(path):
                raise ValueError("找不到文件 %s" % path)
            name = "forge_extra_%d" % n
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            checks = getattr(module, "CHECKS", None)
            if not isinstance(checks, dict) or not checks or not all(isinstance(k, str) and callable(v) for k, v in checks.items()):
                raise ValueError("里面没有 CHECKS = {类型: 函数}")
            clash = sorted(set(checks) & (set(ASSERT_TYPES) | set(out["checks"])))
            if clash:
                raise ValueError("类型 %s 与内置类型重名——钩子只能加新类型，不能覆盖内置的" % " / ".join(clash))
            params = getattr(module, "PARAMS", {}) or {}
            for k, v in params.items():
                if k not in checks or not (isinstance(v, (tuple, list)) and len(v) == 2 and
                                           all(isinstance(x, str) for x in list(v[0]) + list(v[1]))):
                    raise ValueError("PARAMS 里的 %s 应该是 (必需参数, 可选参数) 两个字符串元组，并且是 CHECKS 里有的类型" % k)
            metrics = getattr(module, "METRICS", None)
            metrics = [] if metrics is None else ([metrics] if callable(metrics) else list(metrics))
            if not all(callable(f) for f in metrics):
                raise ValueError("METRICS 应该是函数或函数列表")
            out["checks"].update(checks)
            out["params"].update(dict((k, (tuple(v[0]), tuple(v[1]))) for k, v in params.items()))
            out["metrics"] += metrics
        except Exception as e:                             # 语法错、导入错、格式不对：都算这个钩子没加载
            out["errors"].append("%s（%s）：%s" % (tag, type(e).__name__, e))
    return out


def run_rules(els, W, H, spec=None, source="browser", unseen=(), pixels=None, svg_bytes=None, skip=(), unverified=(),
              pixels_out=None, extra=None):
    """硬规则 + spec 里的逐图断言。返回 (issues, info)。
    sev: error 必须修；warn 逐条判断；info 只报数，供评审参考。不打总分——分数会把不同性质的问题混成一个数。
    pixels：浏览器模式下每条文字的墨迹统计（text_pixels()），有时对比度 / 伸出容器 / 压花纹 / outside 按像素定，包围盒只做预筛。
    pixels_out：outside 断言里「文字墨迹 × B 的墨迹」的重叠像素数，按 B 的选择器分组。
    skip：validate_spec 判定没法查的断言序号；info.unchecked 记下每条没查的断言和原因，表头要如实报。
    unverified：measure() 报回来的算不准的裁剪（W_CLIP_UNCHECKED）。
    extra：已加载的 --extra 钩子（load_extra），它注册的断言类型在 assert 里照常可用。"""
    spec = spec or {}
    rules = dict(DEFAULT_RULES)
    rules.update(spec.get("rules") or {})
    pixels = pixels or {}
    issues, info = [], {}
    fg = [e for e in els if not e.get("is_bg") and e["tag"] != "g"]
    bg = spec.get("_bg", (255, 255, 255))
    margin = rules["margin"] * min(W, H)
    safe = [margin, margin, W - margin, H - margin]
    ctx = Ctx(els, W, H, safe, pixels, pixels_out)

    def add(sev, code, msg, el=None):
        issues.append(dict(sev=sev, code=code, msg=msg, el=el))

    for u in unseen:
        add("warn", "W_UNSEEN", "静态解析看不懂：%s（结论可能不准，装个浏览器可消除）" % u)
    for u in unverified:
        add("warn", "W_CLIP_UNCHECKED", "裁剪 %s（在 %s 上）不是算得准的形状：%d 个元素的可见范围没有计入——越界、边距、相交的结论可能偏严" % (
            u.get("clip"), u.get("owner"), u.get("n")), None)

    bleed = set()
    for sel in rules.get("bleed") or []:              # 故意出血的元素（满版画面等）：豁免越界与边距，连同其内部的所有图元
        for e in select(els, sel) or []:
            bleed.add(e["key"])
            bleed |= {o["key"] for o in els if o["tag"] != "text" and inside(o["bbox"], e["bbox"], 16.0)}
    approx = source == "static"

    def fit(e):
        """静态模式下文字宽度是估算的（留了 6% 余量）：估算的不确定度不能变成错误，两侧各让 3%。"""
        x0, y0, x1, y1 = e["bbox"]
        if approx and e["tag"] in ("text", "g"):
            dx = 0.03 * (x1 - x0)
            return [x0 + dx, y0, x1 - dx, y1]
        return e["bbox"]

    for e in fg:
        if e["key"] in bleed or e.get("is_band") or e.get("hidden"):
            continue
        x0, y0, x1, y1 = fit(e)
        if x0 < -0.5 or y0 < -0.5 or x1 > W + 0.5 or y1 > H + 0.5:
            add("error", "E_OUT", "%s 越出画布 [%s]" % (e["key"], _fmt(e["bbox"])), e["key"])
        elif x0 < safe[0] - 0.5 or y0 < safe[1] - 0.5 or x1 > safe[2] + 0.5 or y1 > safe[3] + 0.5:
            add("warn", "W_MARGIN", "%s 进入安全边距 %.0fpx 内 [%s]" % (e["key"], margin, _fmt(e["bbox"])), e["key"])

    texts = [e for e in fg if e["tag"] == "text"]
    order = {e["key"]: n for n, e in enumerate(fg)}    # 绘制顺序：越靠后越在上面
    for e in texts:
        if e.get("hidden"):
            add("warn", "W_CLIP_HIDDEN", "「%s」被裁剪完全遮住，看不见" % _t(e), e["key"])
    texts = [e for e in texts if not e.get("hidden")]
    for i, a in enumerate(texts):
        for b in texts[i + 1:]:
            # 这里仍按排版盒判。试过改用像素层的墨迹框，在模板海报的两行紧排标题上误报 20%：
            # 一条文字的排版盒里会伸进相邻行的字顶，"原图减去文字图"分不清是谁的墨迹。等 F9（按基线逐行取墨迹）再改。
            ov = inter(a["bbox"], b["bbox"])
            small = min(area(a["bbox"]), area(b["bbox"])) or 1.0
            oy = min(a["bbox"][3], b["bbox"][3]) - max(a["bbox"][1], b["bbox"][1])       # 纵向交叠
            em = min(a["font"] or 16, b["font"] or 16)
            # 文字包围盒是字体的整行高（约 1.3em），紧排的标题行天然相交；交叠超过半个字高才是真撞上
            if ov > 0.10 * small and oy > 0.5 * em:
                add("error", "E_TEXT_OVERLAP", "文字「%s」与「%s」重叠 %.0f%%" % (_t(a), _t(b), 100 * ov / small), [a["key"], b["key"]])

    for e in texts:
        if e["font"] and e["font"] < rules["min_font"]:
            add("warn", "W_SMALL_FONT", "「%s」字号 %.0fpx 小于下限 %.0fpx" % (_t(e), e["font"], rules["min_font"]), e["key"])
        if not e["fill"]:
            add("warn", "W_TEXT_FILL", "「%s」的文字颜色无法确定（渐变或未设置）" % _t(e), e["key"])
            continue
        p = pixels.get(e["key"])
        need = rules["min_contrast_large"] if (e["font"] or 0) >= 24 else rules["min_contrast"]
        if p is not None and not p.get("ink"):             # 像素层：原图与去文字图在它的位置上完全一样
            dom = p.get("dom")
            if dom and R.contrast(composite(e["fill"], dom, e["alpha"]), dom) < need:
                add("error", "E_CONTRAST", "「%s」与背后的颜色相同（对比度 %.2f < %.1f，%s 对 %s）——在渲染图里看不见" % (
                    _t(e), R.contrast(composite(e["fill"], dom, e["alpha"]), dom), need,
                    R.rgb_to_hex(composite(e["fill"], dom, e["alpha"])), R.rgb_to_hex(dom)), e["key"])
            else:
                add("warn", "W_TEXT_INVISIBLE", "「%s」在渲染图里看不见：被后画的图元盖住了（它所在的位置是 %s）" % (
                    _t(e), R.rgb_to_hex(dom) if dom else "未知颜色"), e["key"])
            continue
        back, container, cover = _backdrop(e, els, bg)
        if p:                                               # 像素层：对比度按墨迹下实际的颜色算（F3）
            back = p["dom"]
            worst, worst_c = None, None
            for c_rgb in p["colors"]:
                ratio = R.contrast(composite(e["fill"], c_rgb, e["alpha"]), c_rgb)
                if worst is None or ratio < worst:
                    worst, worst_c = ratio, c_rgb
            c = worst if worst is not None else R.contrast(composite(e["fill"], back, e["alpha"]), back)
            e["contrast"], e["backdrop"] = round(c, 2), back
            if c < need:
                add("error", "E_CONTRAST", "「%s」对比度 %.2f < %.1f（%s 对 %s）" % (
                    _t(e), c, need, R.rgb_to_hex(composite(e["fill"], worst_c, e["alpha"])), R.rgb_to_hex(worst_c)), e["key"])
            if p["spill"] > 0.02:                           # 墨迹跨在几种平色底上 = 伸出了容器，不依赖容器的包围盒
                parts = "、".join("%.0f%% 在 %s 上" % (100 * s, R.rgb_to_hex(c_)) for c_, s in p["flat_ink"][:3])
                dark = [c_ for c_, s in p["flat_ink"][1:3] if R.contrast(composite(e["fill"], c_, e["alpha"]), c_) < need]
                code, sev = ("E_TEXT_SPILL", "error") if p["spill"] > 0.15 else ("W_TEXT_SPILL", "warn")
                add(sev, code, "「%s」跨在几种底色上：%s%s" % (
                    _t(e), parts, "；落在 %s 上的部分看不清" % " ".join(R.rgb_to_hex(c_) for c_ in dark) if dark else ""), e["key"])
        else:
            col = composite(e["fill"], back, e["alpha"])
            c = R.contrast(col, back)
            e["contrast"], e["backdrop"] = round(c, 2), back
            if c < need:
                add("error", "E_CONTRAST", "「%s」对比度 %.2f < %.1f（%s 对 %s）" % (_t(e), c, need, R.rgb_to_hex(col), R.rgb_to_hex(back)), e["key"])
            if container is not None and cover < 0.995:
                out = 100 * (1 - cover)
                spilled = "" if R.contrast(composite(e["fill"], bg, e["alpha"]), bg) >= need else "；伸出部分落在 %s 上，看不清" % R.rgb_to_hex(bg)
                code, sev = ("E_TEXT_SPILL", "error") if out > 15 else ("W_TEXT_SPILL", "warn")
                add(sev, code, "「%s」伸出了 %s（%.0f%% 在外面）%s" % (_t(e), container["key"], out, spilled), e["key"])
        if e["alpha"] < 0.6:
            add("warn", "W_TEXT_ALPHA", "「%s」不透明度只有 %.0f%%" % (_t(e), 100 * e["alpha"]), e["key"])
        cands, near = [], []
        tb = (p or {}).get("box") or ink_box(e)             # 有像素层用实测墨迹框，没有就用收过的字框
        floor = 0 if p else 0.05 * (area(tb) or 1)          # 像素层已经确认有花纹，预筛只要沾边就行
        for o in fg:
            if o["tag"] == "text" or o.get("is_bg") or o.get("is_band"):
                continue
            if art_overlap(tb, o) <= floor:
                continue
            near.append(o)
            if o is container or (container is not None and order[o["key"]] < order[container["key"]]):
                continue                               # 容器本身、以及面板下面的图元，不算压在文字上
            cands.append(o["key"])
        e["art_cands"] = cands
        if p:
            if p["art"] > 0.01:                             # 墨迹里压在非平色像素上的比例；1% 以下当抗锯齿
                # 候选按颜色对：墨迹下实际出现的颜色，去找同色的图元。只按包围盒猜会指错元素（圆的框 vs 穿过去的斜线）。
                hits = p["art_ink"]
                by_color = [o["key"] for o in near
                            if any(same_bucket(o.get("fill"), c_) or same_bucket(o.get("stroke"), c_) for c_, n in hits)]
                shown = by_color or cands
                add("info", "I_TEXT_OVER_ART", "「%s」约 %.0f%% 的墨迹压在花纹上（%s；候选：%s）——collide 可看具体颜色" % (
                    _t(e), 100 * p["art"], " ".join("%s×%dpx" % (R.rgb_to_hex(c_), n) for c_, n in hits[:3]),
                    " ".join(shown[:6]) or "比包围盒小的线或点"), [e["key"]] + shown[:6])
        elif cands:
            add("info", "I_TEXT_OVER_ART", "「%s」的包围盒与 %d 个图元相交（%s）——是否压在花纹上要用 collide() 看像素" % (
                _t(e), len(cands), " ".join(cands[:8]) + (" …" if len(cands) > 8 else "")), [e["key"]] + cands)
        use = (spec.get("use") or {}).get("must_work_at") or []
        for size in use:
            k = min(float(size[0]) / W, float(size[1]) / H)
            px = (e["font"] or 0) * k
            if px < 7:
                add("error", "E_TINY_AT_USE", "「%s」缩到 %s×%s 时只有 %.1fpx，看不清" % (_t(e), size[0], size[1], px), e["key"])
            elif px < 10:
                add("warn", "W_SMALL_AT_USE", "「%s」缩到 %s×%s 时只有 %.1fpx" % (_t(e), size[0], size[1], px), e["key"])

    hidden_shapes = [e["key"] for e in fg if e["tag"] != "text" and e.get("hidden")]
    if hidden_shapes:
        add("info", "I_CLIP_HIDDEN", "%d 个图元被裁剪完全遮住：%s%s" % (len(hidden_shapes), " ".join(hidden_shapes[:6]),
                                                            " …" if len(hidden_shapes) > 6 else ""), None)
    shapes = [e for e in fg if e["tag"] != "text" and not e.get("is_band")]     # 色带是背景，不计入图元与调色板
    bands = [e for e in fg if e.get("is_band")]
    info["bands"] = [R.rgb_to_hex(composite(e["fill"], bg, e["alpha"])) for e in bands]
    cols = {}
    for e in shapes:
        if e["fill"] and not e.get("hidden"):
            cols.setdefault(tuple(e["fill"]), e["key"])
    if len(cols) > rules["max_colors"]:
        add("warn", "W_PALETTE", "用了 %d 种填充色，超过上限 %d：%s" % (len(cols), rules["max_colors"], " ".join(R.rgb_to_hex(c) for c in cols)), None)
    if len(shapes) > rules["max_elements"]:
        add("warn", "W_COUNT", "图元 %d 个，超过上限 %d——逐点成元素是失控：合并成一条 path 或干脆删掉" % (len(shapes), rules["max_elements"]), None)
    if svg_bytes and svg_bytes > rules["max_bytes"]:     # 体积与个数是两回事：一条 path 也能有几百 KB
        kb = lambda v: ("%.1f" if v < 10 * 1024 else "%.0f") % (v / 1024.0)
        add("warn", "W_BYTES", "文件 %s KB，超过上限 %s KB——坐标最多两位小数、合并图元、别嵌位图" % (
            kb(svg_bytes), kb(rules["max_bytes"])), None)
    if rules["grid"]:
        g, off = float(rules["grid"]), 0
        for e in shapes:
            x0, y0, x1, y1 = e["bbox"]
            if all(abs(v - round(v / g) * g) > 1.0 for v in (x0, y0)) and all(abs(v - round(v / g) * g) > 1.0 for v in (x1, y1)):
                off += 1
        if off:
            add("info", "I_GRID", "%d/%d 个图元没有吸附到 %gpx 网格" % (off, len(shapes), g), None)

    # ---- 供评审参考的客观侧写
    fonts = sorted({round(e["font"], 1) for e in texts if e["font"]}, reverse=True)
    info["fonts"] = fonts
    if texts:
        # 最大字号与最宽文字是两件事（序号「01」字号最大，标题最宽），都报，不替评审者选
        share = lambda e: (e["bbox"][2] - e["bbox"][0]) / W
        big = max(texts, key=lambda e: (e["font"] or 0, share(e)))
        wide = max(texts, key=lambda e: (share(e), e["font"] or 0))
        info["largest_font"] = dict(key=big["key"], font=big["font"], share=round(share(big), 3))
        info["widest"] = dict(key=wide["key"], font=wide["font"], share=round(share(wide), 3))
        #    倍数是「最大字号 ÷ 次级字号」。次级 = 比最大字号小两成以上的最大一档：最宽的文字可能就是副标题本身，
        #    拿它自己那一档当分母，会报出「1.2 倍」这种没有意义的数
        rest = [f for f in fonts if f < 0.8 * (big["font"] or 0)]
        info["type_ratio"] = round(big["font"] / rest[0], 2) if rest and rest[0] else None
        info["dominant"] = "%s 宽度占画布 %.0f%%" % (wide["key"], 100 * share(wide))
        info["dominant_share"] = info["widest"]["share"]
    info["shape_count"] = len(shapes)
    info["reuse"] = ""
    if shapes:
        ws = sorted({round(e["bbox"][2] - e["bbox"][0]) for e in shapes})
        hs = sorted({round(e["bbox"][3] - e["bbox"][1]) for e in shapes})
        info["reuse"] = "宽度 %d 种、高度 %d 种" % (len(ws), len(hs))
    info["palette"] = " ".join(R.rgb_to_hex(c) for c in list(cols)[:12])
    info["bg"] = R.rgb_to_hex(bg)
    info["source"] = source

    # ---- spec.assert：与生成器一起写的逐图断言
    info["unchecked"] = []
    for n, a in enumerate(spec.get("assert") or []):
        if n in skip:                                    # validate_spec 已经报过原因（没识别）
            continue
        typ = a.get("type", "") if isinstance(a, dict) else ""
        name = "%s %s %s" % (a.get("a") or "*", {"inside": "在…之内", "outside": "不碰", "gap": "间距≥%s" % a.get("min"),
                                        "inset": "在…之内且边距≥%s" % a.get("min"), "align": "对齐", "order": "位于…",
                                        "size_min": "不小于", "count": "数量", "font_min": "字号≥%s" % a.get("min"),
                                        "font_max": "字号≤%s" % a.get("max"), "stroke_in": "线宽∈%s" % a.get("values"),
                                        "pair_gap": "逐对间距≥%s" % a.get("min")}.get(typ, typ), a.get("b", ""))
        try:
            A = select(els, a.get("a", "*"))
            if A is None:
                add("error", "E_ASSERT", "断言「%s」里的选择器无法识别：%s" % (name, a.get("a")))
                continue
            if extra and typ in extra["checks"]:          # 钩子注册的断言类型
                ctx.issues, ctx.pending = [], []
                try:
                    extra["checks"][typ](A, ctx.bbox(a["b"]) if a.get("b") else None, a, ctx)
                except Exception as ex:                   # 钩子是别人的代码：出错要报出来，不能让 check 跟着崩
                    add("error", "E_EXTRA", "钩子检查 %s 运行出错：%s——这条没查" % (typ, ex), None)
                    info["unchecked"].append(dict(i=n, why="钩子出错"))
                    continue
                issues.extend(ctx.issues)
                info["unchecked"].extend(dict(i=n, why=w) for w in ctx.pending)
                continue
            if typ in ("inside", "outside", "gap", "inset", "align", "order"):
                B = a.get("b", "canvas")
                if B in ("canvas", "safe"):
                    bbox_b = [0, 0, W, H] if B == "canvas" else safe
                    Bsel = None
                else:
                    Bsel = select(els, B)
                    if not Bsel:
                        add("info", "I_ASSERT_ABSENT", "断言「%s」：%s 不存在，这条没有对象可查（确认 id 没写错）" % (name, B))
                        info["unchecked"].append(dict(i=n, why="对象不存在"))
                        continue
                    bbox_b = union([e["bbox"] for e in Bsel])
                if not A:
                    add("error", "E_ASSERT", "断言「%s」：找不到 %s" % (name, a.get("a")))
                if typ == "outside" and Bsel and B in (pixels_out or {}):
                    # 像素层：文字按墨迹像素判——文字的墨迹与 B 的墨迹有没有重叠；抗锯齿边缘留 4px
                    pm, left = pixels_out[B], []
                    for e in A:
                        if e["tag"] == "text" and e["key"] in pm:
                            if pm[e["key"]] > max(float(a.get("tol", 0.0)), 4):
                                add("error", "E_ASSERT_OUTSIDE", "%s 有 %d px 墨迹压在 %s 上" % (e["key"], pm[e["key"]], B), e["key"])
                        else:
                            left.append(e)
                    A = left
                    if not A:
                        continue
                for e in A:
                    if typ == "inside" and not inside(fit(e), bbox_b, float(a.get("tol", 0.5))):
                        add("error", "E_ASSERT_INSIDE", "%s 没有完整落在 %s 内 [%s]" % (e["key"], B, _fmt(e["bbox"])), e["key"])
                    elif typ == "outside" and inter(fit(e), bbox_b) > float(a.get("tol", 0.0)):
                        add("error", "E_ASSERT_OUTSIDE", "%s 与 %s 重叠 %.0fpx²（允许 ≤ %g）" % (e["key"], B, inter(fit(e), bbox_b), a.get("tol", 0.0)), e["key"])
                    elif typ == "gap":
                        d = gap(e["bbox"], bbox_b)
                        if d < float(a.get("min", 0)):
                            hint = ""
                            if inside(e["bbox"], bbox_b, 0.5):    # 嵌套的两个框 gap 恒为 0：多半是想写「带内边距的包含」
                                hint = "——%s 已经在 %s 里面，gap 恒为 0。想表达「带内边距的包含」改用 inset；想让两者分开，那是版面错了" % (e["key"], B)
                            add("error", "E_ASSERT_GAP", "%s 与 %s 的间距 %.0f < %s%s" % (e["key"], B, d, a.get("min"), hint), e["key"])
                    elif typ == "inset":
                        sides = a.get("sides") or ["left", "top", "right", "bottom"]
                        if not inside(fit(e), bbox_b, float(a.get("tol", 0.5))):
                            add("error", "E_ASSERT_INSET", "%s 没有完整落在 %s 内 [%s]——inset 要求 a 在 b 里面" % (e["key"], B, _fmt(e["bbox"])), e["key"])
                        else:
                            eb = fit(e)
                            d = {"left": eb[0] - bbox_b[0], "top": eb[1] - bbox_b[1], "right": bbox_b[2] - eb[2], "bottom": bbox_b[3] - eb[3]}
                            for s in sides:
                                if d[s] < float(a.get("min", 0)):
                                    add("error", "E_ASSERT_INSET", "%s 距 %s 的%s边 %.0fpx < %s" % (
                                        e["key"], B, {"left": "左", "top": "上", "right": "右", "bottom": "下"}.get(s, s), d[s], a.get("min")), e["key"])
                    elif typ == "align":
                        edge, tol = a.get("edge", "left"), float(a.get("tol", 1.0))
                        va = {"left": e["bbox"][0], "center": (e["bbox"][0] + e["bbox"][2]) / 2, "right": e["bbox"][2],
                              "top": e["bbox"][1], "middle": (e["bbox"][1] + e["bbox"][3]) / 2, "bottom": e["bbox"][3]}[edge]
                        vb = {"left": bbox_b[0], "center": (bbox_b[0] + bbox_b[2]) / 2, "right": bbox_b[2],
                              "top": bbox_b[1], "middle": (bbox_b[1] + bbox_b[3]) / 2, "bottom": bbox_b[3]}[edge]
                        if abs(va - vb) > tol:
                            add("error", "E_ASSERT_ALIGN", "%s 与 %s 的 %s 边差 %.0fpx（容差 %gpx）" % (e["key"], B, edge, abs(va - vb), tol), e["key"])
                    elif typ == "order":
                        d = a.get("dir", "above")
                        ok = {"above": e["bbox"][3] <= bbox_b[1] + 0.5, "below": e["bbox"][1] >= bbox_b[3] - 0.5,
                              "left-of": e["bbox"][2] <= bbox_b[0] + 0.5, "right-of": e["bbox"][0] >= bbox_b[2] - 0.5}[d]
                        if not ok:
                            add("error", "E_ASSERT_ORDER", "%s 不在 %s 的 %s" % (e["key"], B, d), e["key"])
            elif not A:
                add("error", "E_ASSERT", "断言「%s」：找不到 %s" % (name, a.get("a")))
            elif typ == "pair_gap":
                # 按行配对：id 里第一个连字符后的部分相同即为一对（val-3 配 bar-3）
                suffix = lambda e: e["id"].split("-", 1)[-1] if "-" in e["id"] else e["key"].split("#", 1)[-1]
                mates = {}
                for e in select(els, a.get("b", "*")) or []:
                    mates.setdefault(suffix(e), []).append(e)
                for e in A:
                    mate = mates.get(suffix(e))
                    if not mate:
                        add("error", "E_ASSERT_PAIR", "%s 找不到配对元素（按 id 中第一个连字符后的部分配对）" % e["key"], e["key"])
                        continue
                    d = min(gap(e["bbox"], m["bbox"]) for m in mate)
                    if d < float(a.get("min", 0)):
                        add("error", "E_ASSERT_GAP", "%s 与 %s 的间距 %.0f < %s" % (e["key"], mate[0]["key"], d, a.get("min")), e["key"])
            elif typ == "size_min":
                lo = " / ".join("%s≥%s" % (n, a.get(k)) for k, n in (("min_w", "宽"), ("min_h", "高")) if k in a)
                for e in A:
                    w, h = e["bbox"][2] - e["bbox"][0], e["bbox"][3] - e["bbox"][1]
                    short = "、".join(n for k, n, v in (("min_w", "宽", w), ("min_h", "高", h)) if v < float(a.get(k, 0)))
                    if short:
                        add("error", "E_ASSERT_SIZE", "%s 尺寸 %.0f×%.0f：%s小于下限（%s）" % (e["key"], w, h, short, lo), e["key"])
            elif typ == "count":
                lo, hi = int(a.get("min", a.get("n", len(A)))), int(a.get("max", a.get("n", len(A))))
                if not lo <= len(A) <= hi:
                    add("error", "E_ASSERT_COUNT", "%s 数量 %d，不在 [%d, %d]" % (a.get("a"), len(A), lo, hi))
            elif typ in ("font_min", "font_max"):
                for e in A:
                    if e["tag"] != "text" or e["font"] is None:      # 只有文字有字号；图元带着继承来的计算值，不算
                        continue
                    if (typ == "font_min" and e["font"] < float(a.get("min", 0))) or (typ == "font_max" and e["font"] > float(a.get("max", 1e9))):
                        add("error", "E_ASSERT_FONT", "%s 字号 %.0fpx 不满足 %s" % (e["key"], e["font"], name), e["key"])
            elif typ == "stroke_in":
                for e in A:
                    if e["sw"] > 0 and not any(abs(e["sw"] - float(v)) < 0.05 for v in a.get("values", [])):
                        add("error", "E_ASSERT_STROKE", "%s 线宽 %.2f，不在 %s 里" % (e["key"], e["sw"], a.get("values")), e["key"])
            else:
                add("error", "E_ASSERT", "未知断言类型 %s" % typ)
        except KeyError as ex:
            add("error", "E_ASSERT", "断言「%s」缺少参数 %s" % (name, ex))
    return issues, info


def _fmt(b):
    return " ".join("%.0f" % v for v in b)


def _t(e):
    s = e.get("text", "")
    return s if len(s) <= 12 else s[:11] + "…"


def selector_css(sel):
    """选择器 → CSS 选择器（给 isolate / collide 用）。写法与 select() 相同。"""
    sel = (sel or "").strip()
    if sel in ("*", "all", ""):
        return "svg *"
    if sel.startswith("#"):
        return sel
    if sel.startswith("g:"):
        return "#" + sel[2:] + ", #" + sel[2:] + " *"
    if sel.startswith("."):
        return sel
    if re.match(r"^[a-zA-Z][\w-]*$", sel) and sel not in _TAGS:
        return "#" + sel
    return sel


# ------------------------------------------------------------------ 像素层
def text_pixels(g, full, no_text, masks=None):
    """逐条文字统计墨迹下面是什么（F3）。包围盒会说谎：稀疏的大 path、斜线、圆，框里大部分是空的。
    墨迹 = 原图与去文字图不同的像素。墨迹框里占比 ≥15% 的颜色算「平色底」，其余算「花纹」。
    返回 (stats, over)：stats[文字 key] = dict(ink, box, dom, colors, flat_ink, art, art_ink, spill)；
    ink=0 表示这条文字在渲染图里看不见（此时 dom 是它所在位置的底色）。
    over[B][文字 key] = 墨迹与 B 的墨迹重叠的像素数（masks 是「去文字再去 B」的渲染结果）。"""
    masks = masks or {}
    stats, over = {}, dict((m, {}) for m in masks)
    k = full.w / float(g["W"] or full.w)
    W, F, N, M = full.w, full.px, no_text.px, dict((m, b.px) for m, b in masks.items())
    if len(F) != len(N) or any(len(P) != len(F) for P in M.values()):
        return stats, over

    def diff(A, B, i):
        return max(abs(A[i] - B[i]), abs(A[i + 1] - B[i + 1]), abs(A[i + 2] - B[i + 2])) > 24

    def tally(x0, y0, x1, y1):
        """区域里各颜色桶的像素数，以及每个桶里最常见的真实颜色——桶中心只是近似，报给人看要用真色。"""
        counts, rep = {}, {}
        for y in range(y0, y1 + 1):
            r = y * W * 3
            for x in range(x0, x1 + 1):
                i = r + x * 3
                c = (N[i], N[i + 1], N[i + 2])
                q = (c[0] >> 4, c[1] >> 4, c[2] >> 4)
                counts[q] = counts.get(q, 0) + 1
                d = rep.setdefault(q, {})
                d[c] = d.get(c, 0) + 1
        return counts, dict((q, max(d.items(), key=lambda kv: kv[1])[0]) for q, d in rep.items())

    for e in g["els"]:
        if e["tag"] != "text" or e.get("hidden"):
            continue
        x0, y0, x1, y1 = e["bbox"]
        px0, py0 = max(0, int(x0 * k)), max(0, int(y0 * k))
        px1 = min(W - 1, max(px0, int(math.ceil(x1 * k)) - 1))
        py1 = min(full.h - 1, max(py0, int(math.ceil(y1 * k)) - 1))
        ink = []
        for y in range(py0, py1 + 1):
            r = y * W * 3
            for x in range(px0, px1 + 1):
                if diff(F, N, r + x * 3):
                    ink.append((x, y))
        if not ink:
            counts, rep = tally(px0, py0, px1, py1)
            stats[e["key"]] = dict(ink=0, dom=rep[max(counts, key=counts.get)] if counts else None)
            continue
        xs, ys = [p[0] for p in ink], [p[1] for p in ink]
        bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
        counts, rep = tally(bx0, by0, bx1, by1)
        total, n_ink = (bx1 - bx0 + 1) * (by1 - by0 + 1), float(len(ink))
        for m in masks:                                   # 每条有墨迹的文字都登记：在表里 = 按像素判过（哪怕重叠为 0）
            over[m][e["key"]] = 0
        buckets = sorted(counts.items(), key=lambda kv: -kv[1])
        flats = set(q for q, n in buckets if n >= 0.15 * total)
        flat_ink, art_ink, art = {}, {}, 0
        for x, y in ink:
            i = (y * W + x) * 3
            q = (N[i] >> 4, N[i + 1] >> 4, N[i + 2] >> 4)
            if q in flats:
                flat_ink[q] = flat_ink.get(q, 0) + 1
            else:
                art += 1
                art_ink[q] = art_ink.get(q, 0) + 1
            for m, P in M.items():
                if diff(N, P, i):
                    over[m][e["key"]] = over[m].get(e["key"], 0) + 1
        dom = buckets[0][0]
        stats[e["key"]] = dict(
            ink=n_ink, box=[bx0 / k, by0 / k, (bx1 + 1) / k, (by1 + 1) / k], dom=rep[dom],
            colors=[rep[q] for q, n in buckets if n >= 0.04 * total],       # 占比 ≥4% 的颜色（真色），对比度逐个算
            flat_ink=sorted(((rep[q], v / n_ink) for q, v in flat_ink.items()), key=lambda t: -t[1]),
            art=art / n_ink, spill=sum(v for q, v in flat_ink.items() if q != dom) / n_ink,
            art_ink=sorted(((rep[q], v) for q, v in art_ink.items() if v >= 3), key=lambda t: -t[1]))   # 墨迹下的花纹：颜色与像素数
    return stats, over


# ------------------------------------------------------------------ 图像分析
_RAMP = " .:-=+*#%@"


def border_bg(bmp):
    """用四条边的众数色估计背景色。"""
    counts = {}
    for x in range(0, bmp.w, max(1, bmp.w // 64)):
        for y in (0, bmp.h - 1):
            c = bmp.get(x, y)
            k = (c[0] >> 3, c[1] >> 3, c[2] >> 3)
            counts[k] = counts.get(k, 0) + 1
    for y in range(0, bmp.h, max(1, bmp.h // 64)):
        for x in (0, bmp.w - 1):
            c = bmp.get(x, y)
            k = (c[0] >> 3, c[1] >> 3, c[2] >> 3)
            counts[k] = counts.get(k, 0) + 1
    k = max(counts.items(), key=lambda kv: kv[1])[0]
    return (k[0] * 8 + 4, k[1] * 8 + 4, k[2] * 8 + 4)


def ascii_art(bmp, cols=72, bg=None, region=None):
    """把渲染结果画成字符画：亮度差越大字符越重。给纯文本模型看大致版面。"""
    if region:
        bmp = bmp.crop(*region)
    rows = max(1, int(round(cols * bmp.h / bmp.w / 2.0)))
    small = bmp.resize(cols, rows)
    bg = bg or border_bg(small)
    lines, used = [], set()
    for y in range(rows):
        s = ""
        for x in range(cols):
            ink = min(1.0, color_dist(small.get(x, y), bg) / 200.0)
            ch = _RAMP[min(len(_RAMP) - 1, int(ink * len(_RAMP)))]
            used.add(ch)
            s += ch
        lines.append(s.rstrip())
    return dict(cols=cols, rows=rows, bg=bg, lines=lines, cell_w=bmp.w / float(cols), cell_h=bmp.h / float(rows),
                has_ink=len(used - {" "}) > 0)


def ink_stats(bmp, bg=None, grid=(4, 4), thresh=28):
    """墨量、分区墨量、有效色数、亮度熵、边缘密度。只描述，不判罪——阈值没有校准样本就没有意义。"""
    bg = bg or border_bg(bmp)
    orig, w, h = bmp, bmp.w, bmp.h
    if w * h > 400000:                                    # 大图先降采样再做逐像素统计
        k = math.sqrt(w * h / 400000.0)
        bmp = bmp.resize(int(w / k), int(h / k))
        w, h = bmp.w, bmp.h
    px = bmp.px
    ink = bytearray(w * h)
    n_ink, hist, colors = 0, [0] * 16, {}
    cells = [[0, 0] for _ in range(grid[0] * grid[1])]
    for y in range(h):
        cy = min(grid[1] - 1, y * grid[1] // h)
        for x in range(w):
            p = y * w + x
            i = p * 3
            c = (px[i], px[i + 1], px[i + 2])
            cx = min(grid[0] - 1, x * grid[0] // w)
            cell = cells[cy * grid[0] + cx]
            cell[1] += 1
            if color_dist(c, bg) > thresh:
                ink[p] = 1
                n_ink += 1
                cell[0] += 1
                hist[min(15, int(lum(c)) >> 4)] += 1
                colors.setdefault((c[0] >> 4, c[1] >> 4, c[2] >> 4), 0)
                colors[(c[0] >> 4, c[1] >> 4, c[2] >> 4)] += 1
    ent = 0.0
    for c in hist:
        if c:
            q = c / float(n_ink)
            ent -= q * math.log(q, 2)
    edges = dense = 0
    for p in range(w * h):
        if not ink[p]:
            continue
        x, y = p % w, p // w
        if x + 1 < w and ink[p + 1]:
            edges += 1
            dense += abs(lum(px[p * 3:p * 3 + 3]) - lum(px[p * 3 + 3:p * 3 + 6])) > 40
        if y + 1 < h and ink[p + w]:
            edges += 1
            dense += abs(lum(px[p * 3:p * 3 + 3]) - lum(px[p * 3 + w * 3:p * 3 + w * 3 + 3])) > 40
    return dict(bg=bg, ink=n_ink / float(w * h), cells=[round(c[0] / float(c[1] or 1), 3) for c in cells],
                grid=list(grid), colors=sum(1 for v in colors.values() if v > 0.002 * w * h),
                entropy=round(ent, 2), edge=round(dense / float(max(1, edges)), 3), size=[orig.w, orig.h],
                analysis=[w, h])


def diff_stats(a, b, grid=(8, 8)):
    """两张渲染结果的差异：哪些格子变了、变了多少。回答"我刚才那一刀改到了哪里"。"""
    if (a.w, a.h) != (b.w, b.h):
        b = b.resize(a.w, a.h)
    if a.w * a.h > 400000:
        k = math.sqrt(a.w * a.h / 400000.0)
        a, b = a.resize(int(a.w / k), int(a.h / k)), b.resize(int(a.w / k), int(a.h / k))
    w, h = a.w, a.h
    cells, changed = [[0.0, 0, 0] for _ in range(grid[0] * grid[1])], 0
    for y in range(h):
        cy = min(grid[1] - 1, y * grid[1] // h)
        for x in range(w):
            p = y * w + x
            d = color_dist(a.px[p * 3:p * 3 + 3], b.px[p * 3:p * 3 + 3])
            c = cells[cy * grid[0] + min(grid[0] - 1, x * grid[0] // w)]
            c[0] += d
            c[1] += d > 24
            c[2] += 1
            changed += d > 24
    hot = [(i % grid[0], i // grid[0], round(c[1] / float(c[2]), 3)) for i, c in enumerate(cells) if c[1] / float(c[2]) > 0.01]
    return dict(changed=round(changed / float(w * h), 4), cells=hot, grid=list(grid),
                bounds=_hot_bounds(hot, grid) if hot else None)


def _hot_bounds(hot, grid):
    xs = [h[0] for h in hot]
    ys = [h[1] for h in hot]
    return [min(xs) / float(grid[0]), min(ys) / float(grid[1]), (max(xs) + 1) / float(grid[0]), (max(ys) + 1) / float(grid[1])]


def _gray_bytes(bmp, w, h):
    s = bmp.resize(w, h).to_gray()                      # 先缩小再转灰度：亮度对 RGB 是线性的，结果只差舍入；
    return [lum(s.px[i:i + 3]) for i in range(0, len(s.px), 3)]   # 反过来做的话每对图都要全分辨率转一遍灰度，成批出图时跑不完


def similarity(a, b):
    """两图的相似度（都只是参考量，最终以看图或用户判断为准）：
    struct：16×16 亮度缩略图的相关系数（版面层面像不像）；dhash：梯度符号一致率（对整体明暗不敏感）；
    ncd：归一化压缩距离（算法信息论里的通用相似度，0 = 一样，1 = 无关）。"""
    ga, gb = _gray_bytes(a, 16, 16), _gray_bytes(b, 16, 16)

    def z(v):
        m = sum(v) / len(v)
        s = math.sqrt(sum((x - m) ** 2 for x in v) / len(v)) or 1e-9
        return [(x - m) / s for x in v]

    za, zb = z(ga), z(gb)
    struct = sum(x * y for x, y in zip(za, zb)) / len(za)
    ha, hb = _gray_bytes(a, 9, 8), _gray_bytes(b, 9, 8)

    def dhash(v):
        return [1 if v[r * 9 + c] > v[r * 9 + c + 1] else 0 for r in range(8) for c in range(8)]

    same = sum(1 for x, y in zip(dhash(ha), dhash(hb)) if x == y) / 64.0
    ta, tb = bytes(int(v) for v in _gray_bytes(a, 32, 32)), bytes(int(v) for v in _gray_bytes(b, 32, 32))
    ca, cb, cab = len(zlib.compress(ta, 9)), len(zlib.compress(tb, 9)), len(zlib.compress(ta + tb, 9))
    return dict(struct=round(struct, 3), dhash=round(same, 3), ncd=round((cab - min(ca, cb)) / float(max(ca, cb) or 1), 3))


def seam_ratio(bmp):
    """无缝检测。返回 x / y 两个方向的接缝比：≈1 或更小 = 看不出缝，明显大于 1.3 = 有缝。
    接缝的定义：跨接缝的差异是纹理内部从未出现过的离群值。两层量法取较大者——
    ① 逐像素：接缝那一对列（行）的差异 ÷ 接缝两侧邻近各 w 对的差异均值（局部基线，抓渐变、错位、硬边）；
    ② 条带：按三种尺度把瓦片分条，跨接缝两条的均值差 ÷ 内部相邻条带均值差的最大值
       （抓特征大小 / 位置的跳变；点阵这类"边缘本身是空白"的纹理只有这层看得见）。
    差异本身低于 1.5/255 的不参与比较（没有可见的缝可言）。"""
    def strip_means(axis, w):
        n, out = (bmp.w if axis == 0 else bmp.h) // w, []
        for k in range(n):
            s = 0.0
            if axis == 0:
                for x in range(k * w, (k + 1) * w):
                    for y in range(bmp.h):
                        s += lum(bmp.get(x, y))
                out.append(s / float(w * bmp.h))
            else:
                for y in range(k * w, (k + 1) * w):
                    for x in range(bmp.w):
                        s += lum(bmp.get(x, y))
                out.append(s / float(w * bmp.w))
        return out

    def pair_diff(axis, a, b):
        n = bmp.h if axis == 0 else bmp.w
        t = 0.0
        for i in range(n):
            t += color_dist(bmp.get(a, i) if axis == 0 else bmp.get(i, a), bmp.get(b, i) if axis == 0 else bmp.get(i, b))
        return t / n

    res = {}
    for axis, name in ((0, "x"), (1, "y")):
        n = bmp.w if axis == 0 else bmp.h
        seam = pair_diff(axis, n - 1, 0)
        w = max(2, n // 12)
        near = [pair_diff(axis, i, i + 1) for i in list(range(n - 1 - w, n - 1)) + list(range(0, w))]
        base = sum(near) / float(len(near))
        ratio = (seam / base if base > 1e-6 else (99.0 if seam > 1.5 else 0.0)) if seam > 1.5 else 0.0
        for width in sorted({max(1, n // 24), max(1, n // 12), max(1, n // 6)}):
            m, k = strip_means(axis, width), (bmp.w if axis == 0 else bmp.h) // width
            jump = abs(m[-1] - m[0])
            inner = sorted(abs(m[i] - m[i + 1]) for i in range(k - 1))
            big = inner[-max(3, len(inner) // 8):]                  # 内部最大的那几次跳变：接缝不该比它们还显眼
            top = sum(big) / float(len(big)) if big else 0.0
            if jump > 1.5:
                ratio = max(ratio, jump / top if top > 1e-6 else 99.0)
        res[name] = round(ratio, 2)
    return res


def overlay(bmp, items, scale=1.0, box=(255, 0, 0)):
    """在渲染图上画出元素序号与包围盒——把"看到的区域"和"要改的元素"对上号。
    items: [(序号, key, bbox, kind)]，序号与 table 命令一致。"""
    out = Bitmap(bmp.w, bmp.h, bmp.px).mut()
    k = max(1, int(round(scale)))
    for n, key, bbox, kind in items:
        x0, y0, x1, y1 = [v * scale for v in bbox]
        out.rect(x0, y0, x1, y1, box, t=k)
        if kind == "text":
            draw_label(out, x0, max(0, y0 - 10 * max(1, scale / 2)), str(n), (255, 0, 0), k=max(1, int(scale / 2)))
    return out


def contact_sheet(bmps, cols=4, cell_w=360, gap=10):
    """拼图总览：一批图放在一张图里比较统一性与差异性。"""
    if not bmps:
        raise ValueError("没有图")
    ratio = max(b.h / float(b.w) for b in bmps)
    cell_h = max(1, int(round(cell_w * ratio)))
    rows = (len(bmps) + cols - 1) // cols
    sheet = Bitmap(cols * cell_w + (cols + 1) * gap, rows * cell_h + (rows + 1) * gap).mut()
    sheet.fill_rect(0, 0, sheet.w, sheet.h, (229, 229, 229))
    for n, b in enumerate(bmps):
        k = min(cell_w / float(b.w), cell_h / float(b.h))
        t = b.resize(max(1, int(b.w * k)), max(1, int(b.h * k))).mut()
        x = gap + (n % cols) * (cell_w + gap)
        y = gap + (n // cols) * (cell_h + gap)
        for yy in range(t.h):
            o = ((y + yy) * sheet.w + x) * 3
            i = yy * t.w * 3
            sheet.px[o:o + t.w * 3] = t.px[i:i + t.w * 3]
        draw_label(sheet, x + 6, y + 6, str(n + 1), (255, 0, 0), k=3)
    return sheet
