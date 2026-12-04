"""畫圖小工具：說話泡泡（樣式移植自 AIchanDesk make_bubble）、旋轉。"""
import math

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import FONT_DIR
from .i18n import simplified, tr


class Text:
    """依字挑字型：粉圓體 → 微軟正黑 → 符號 → 彩色 emoji。
    簡體介面：粉圓體缺很多簡體字（混兩種字型很難看），主字型改用微軟雅黑（明體改宋體）。"""
    CHAINS = ((str(FONT_DIR / "jf-openhuninn-2.1.ttf"), "msjh.ttc", "arial.ttf"), ("msjh.ttc", "mingliu.ttc"),
              ("seguisym.ttf",), ("seguiemj.ttf",))
    CHAINS_SC = (("msyh.ttc", "msjh.ttc", "arial.ttf"), ("msyh.ttc", "simsun.ttc", "msjh.ttc"),
                 ("seguisym.ttf",), ("seguiemj.ttf",))

    def __init__(self, primary=None, primary_sc=None):
        self.fonts = {}
        self.has = {}
        if primary:                                    # 換主字型（例如千問用明體）
            self.CHAINS = ((primary,) + Text.CHAINS[0],) + Text.CHAINS[1:]
        if primary_sc:
            self.CHAINS_SC = ((primary_sc,) + Text.CHAINS_SC[0],) + Text.CHAINS_SC[1:]

    def chains(self):
        return self.CHAINS_SC if simplified() else self.CHAINS

    def font(self, idx, size):
        key = (simplified(), idx, size)
        if key not in self.fonts:
            f = None
            for name in self.chains()[idx]:
                try:
                    f = ImageFont.truetype(name, size)
                    break
                except OSError:
                    continue
            self.fonts[key] = f or ImageFont.load_default()
        return self.fonts[key]

    @staticmethod
    def _sig(font, ch, emoji=False):
        im = Image.new("RGBA", (40, 40))
        ImageDraw.Draw(im).text((4, 4), ch, font=font, fill=(255, 255, 255, 255), embedded_color=emoji)
        return im.tobytes()

    def pick(self, ch, size):
        has = self.has.setdefault(simplified(), {})
        if ch not in has:
            choice = 0
            if ord(ch) > 0x2000 and not ch.isspace():
                for idx in (0, 1, 2, 3):
                    f = self.font(idx, 20)
                    if self._sig(f, ch, idx == 3) != self._sig(f, "\U0010FFFD", idx == 3):
                        choice = idx
                        break
            has[ch] = choice
        idx = has[ch]
        return self.font(idx, size), idx == 3

    def width(self, d, s, size):
        return sum(d.textlength(c, font=self.pick(c, size)[0]) for c in s if c not in "️‍")

    def draw(self, d, xy, s, size, fill):
        x, y = xy
        asc, desc = self.font(0, size).getmetrics()
        base = y + (asc - desc) / 2
        for c in s:
            if c in "️‍":
                continue
            f, emoji = self.pick(c, size)
            d.text((x, base), c, font=f, fill=fill, embedded_color=emoji, anchor="ls")
            x += d.textlength(c, font=f)


TEXT = Text()


TEXT_MING = Text("mingliu.ttc", "simsun.ttc")

# 每隻角色的泡泡風格：底色、框色、字色、形狀、裝飾、字型
THEMES = {
    "claude": dict(fill=(255, 248, 236), border=(232, 163, 61), text=(90, 58, 34), shape="round", deco="flower"),
    "dsh": dict(fill=(236, 244, 255), border=(59, 91, 181), text=(34, 50, 94), shape="cloud", deco="bubbles"),
    "dsh1": dict(fill=(236, 244, 255), border=(59, 91, 181), text=(34, 50, 94), shape="cloud", deco="bubbles"),
    "gpt": dict(fill=(246, 248, 251), border=(122, 143, 168), text=(47, 58, 72), shape="round", deco="dragon"),
    "gemini": dict(fill=(245, 240, 255), border=(123, 92, 214), text=(59, 42, 107), shape="round", deco="cat_ears"),
    "glm": dict(fill=(239, 246, 251), border=(75, 90, 138), text=(36, 44, 74), shape="round", deco="fox_ears"),
    "qwen": dict(fill=(251, 245, 230), border=(140, 47, 47), text=(58, 42, 26), shape="scroll", deco="seal",
                 font="ming", seal="問"),
    "grok": dict(fill=(43, 34, 64), border=(212, 160, 23), text=(255, 243, 196), shape="round", deco="stars"),
    "kimi": dict(fill=(255, 240, 246), border=(200, 100, 155), text=(90, 35, 64), shape="lace", deco="sparkle"),
}


def theme_for(pack_id, accent, override=None):
    t = dict(fill=(255, 253, 248), border=tuple(accent), text=(58, 42, 37), shape="round", deco=None)
    t.update(THEMES.get(pack_id, {}))
    for k, v in (override or {}).items():
        t[k] = tuple(v) if isinstance(v, list) else v
    return t


def _star(d, cx, cy, r, fill, points=4, inner=.38):
    pts = []
    for i in range(points * 2):
        a = math.pi / points * i - math.pi / 2
        rr = r if i % 2 == 0 else r * inner
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    d.polygon(pts, fill=fill)


def make_bubble(text, theme, kk=1.0, name=None, maxw=240):
    """畫一個有角色風格的說話泡泡（尾巴朝下、置中）。"""
    T = TEXT_MING if theme.get("font") == "ming" else TEXT
    fill, border, ink = tuple(theme["fill"]), tuple(theme["border"]), tuple(theme["text"])
    shape, deco = theme.get("shape", "round"), theme.get("deco")
    size = int(15 * kk)
    maxw = int(maxw * kk)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lines = []
    for para in text.split("\n"):
        cur = ""
        for ch in para:
            if T.width(d, cur + ch, size) > maxw - 24:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        lines.append(cur)
    lh = int(21 * kk)
    tw = max(T.width(d, ln, size) for ln in lines)
    padx, pady = int(12 * kk), int(8 * kk)
    nh = int(17 * kk) if name else 0
    extra = 16 * kk if deco == "seal" else 0
    bw = int(max(tw + 2 * padx + extra, (T.width(d, name, int(11 * kk)) + 34 * kk) if name else 0,
                 (64 if deco in ("cat_ears", "fox_ears") else 40) * kk))
    bh = int(lh * len(lines) + 2 * pady + (nh * .35 if name else 0))
    ears = deco in ("cat_ears", "fox_ears")
    top = int((16 if ears else 5) * kk + nh / 2)
    side = int((11 if shape == "scroll" else 6 if shape == "cloud" else 3) * kk) + 2
    tail = int(10 * kk)
    bot = int((7 if shape in ("cloud", "lace") else 3) * kk)
    W, H = bw + 2 * side, top + bh + tail + bot + 2
    x0, y0, x1, y1 = side, top, side + bw, top + bh
    r = int(12 * kk)
    S = 2                                            # 先畫兩倍大再縮小：邊緣比較平滑

    def s_(*v):
        return [c * S for c in v]

    mask = Image.new("L", (W * S, H * S), 0)
    m = ImageDraw.Draw(mask)
    if shape == "scroll":
        m.rectangle(s_(x0, y0, x1, y1), fill=255)
        for rx in (x0, x1):                          # 卷軸兩端的軸
            m.rounded_rectangle(s_(rx - side + 2, y0 - 4 * kk, rx + side * .35, y1 + 4 * kk), radius=4 * S, fill=255)
    else:
        m.rounded_rectangle(s_(x0, y0, x1, y1), radius=r * S, fill=255)
    if shape == "cloud":                             # 上下緣一顆一顆的雲
        step = int(18 * kk)
        for cx_ in range(x0 + r, x1 - r + 1, step):
            m.ellipse(s_(cx_ - step * .6, y0 - step * .35, cx_ + step * .6, y0 + step * .55), fill=255)
            m.ellipse(s_(cx_ - step * .6, y1 - step * .55, cx_ + step * .6, y1 + step * .35), fill=255)
    if shape == "lace":                              # 女僕圍裙的蕾絲下緣
        step = int(10 * kk)
        for cx_ in range(x0 + r, x1 - r + 1, step):
            m.ellipse(s_(cx_ - step * .55, y1 - step * .5, cx_ + step * .55, y1 + step * .5), fill=255)
    cx = W / 2
    m.polygon(s_(cx - 7 * kk, y1 - 2, cx + 7 * kk, y1 - 2, cx, y1 + tail), fill=255)
    ear_pts = []
    if ears:
        hgt = (15 if deco == "cat_ears" else 19) * kk
        half = (10 if deco == "cat_ears" else 8) * kk
        for ex in (x0 + bw * .2, x1 - bw * .2):
            pts = (ex - half, y0 + 6 * kk, ex + half, y0 + 6 * kk, ex + (2 if ex < cx else -2) * kk, y0 - hgt)
            m.polygon(s_(*pts), fill=255)
            ear_pts.append(pts)
    bwid = 2 * S
    outline = mask.filter(ImageFilter.MaxFilter(2 * bwid + 1))
    big = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    big.paste(border + (255,), mask=outline)
    big.paste(fill + (250,), mask=mask)
    g = ImageDraw.Draw(big)
    for pts in ear_pts:                              # 耳朵內側
        ex0, ey0, ex1, ey1, tx, ty = pts
        inner = (255, 200, 215) if deco == "cat_ears" else (255, 255, 255)
        g.polygon(s_(ex0 + (ex1 - ex0) * .3, ey0 - 2 * kk, ex1 - (ex1 - ex0) * .3, ey0 - 2 * kk,
                     tx, ty + (ey0 - ty) * .4), fill=inner)
    if shape == "scroll":
        roll = tuple(max(0, int(c * .9)) for c in fill)
        for rx in (x0, x1):
            g.rounded_rectangle(s_(rx - side + 4, y0 - 2 * kk, rx + side * .35 - 2, y1 + 2 * kk), radius=3 * S,
                                fill=roll + (255,), outline=border + (255,), width=S)
    if deco == "dragon":                             # 白龍：內側細框
        g.rounded_rectangle(s_(x0 + 4 * kk, y0 + 4 * kk, x1 - 4 * kk, y1 - 4 * kk), radius=(r - 3) * S,
                            outline=border + (110,), width=S)
    img = big.resize((W, H), Image.Resampling.LANCZOS)
    d = ImageDraw.Draw(img)
    # ---- 裝飾
    if deco == "flower":
        fx, fy, pr = x0 + 6 * kk, y0 + 3 * kk, 4 * kk
        for i in range(5):
            a = math.tau * i / 5
            px, py = fx + math.cos(a) * pr, fy + math.sin(a) * pr
            d.ellipse((px - pr, py - pr, px + pr, py + pr), fill=(255, 214, 140, 255), outline=border + (255,))
        d.ellipse((fx - 2.5 * kk, fy - 2.5 * kk, fx + 2.5 * kk, fy + 2.5 * kk), fill=border + (255,))
    elif deco == "bubbles":
        for bx_, by_, br in ((x1 - 10 * kk, y1 + 7 * kk, 3.5 * kk), (x1 - 3 * kk, y1 + 2 * kk, 2.5 * kk),
                             (x0 + 4 * kk, y0 - 2 * kk, 3 * kk)):
            d.ellipse((bx_ - br, by_ - br, bx_ + br, by_ + br), outline=border + (220,), width=max(1, int(kk)),
                      fill=(255, 255, 255, 200))
    elif deco == "dragon":
        d.polygon([(cx - 5 * kk, y0), (cx, y0 - 5 * kk), (cx + 5 * kk, y0), (cx, y0 + 5 * kk)], fill=border + (255,))
    elif deco == "stars":
        for sx, sy, sr in ((x0 + 6 * kk, y0 + 5 * kk, 6 * kk), (x1 - 7 * kk, y1 - 6 * kk, 5 * kk),
                           (x1 - 18 * kk, y0 + 4 * kk, 3 * kk)):
            _star(d, sx, sy, sr, border + (255,))
    elif deco == "sparkle":
        _star(d, x1 - 6 * kk, y0 + 4 * kk, 7 * kk, (255, 210, 90, 255))
        _star(d, x1 - 15 * kk, y0 + 10 * kk, 3.5 * kk, border + (255,))
    elif deco == "seal":                             # 千問：紅色印章
        sw = 15 * kk
        sx, sy = x1 - sw - 5 * kk, y1 - sw - 4 * kk
        d.rounded_rectangle((sx, sy, sx + sw, sy + sw), radius=2, fill=(190, 40, 40, 230))
        TEXT_MING.draw(d, (sx + sw * .14, sy + sw / 2), theme.get("seal", "印"), int(sw * .72), (255, 240, 230, 255))
    # ---- 名牌（好幾隻在場時才顯示）
    ty0 = y0 + pady
    if name:
        nsz = int(11 * kk)
        nw = T.width(d, name, nsz) + 12 * kk
        nx = x0 + (16 if deco in ("flower", "stars") else 8) * kk
        if ears:                                     # 名牌放在左耳右邊，不要壓到耳朵
            nx = x0 + bw * .2 + 12 * kk
        d.rounded_rectangle((nx, y0 - nh / 2, nx + nw, y0 + nh / 2), radius=nh / 2, fill=border + (255,))
        T.draw(d, (nx + 6 * kk, y0), name, nsz, fill + (255,))
        ty0 += nh * .35
    for i, ln in enumerate(lines):
        T.draw(d, (x0 + padx, ty0 + i * lh + lh / 2), ln, size, ink + (255,))
    return img


_bubble_cache = {}


def clear_bubble_cache():
    _bubble_cache.clear()


def bubble_image(text, theme, kk, name):
    """同一句話、同一個角色風格就重用畫好的泡泡（最多記 48 個）。"""
    text, name = tr(text), tr(name)
    key = (text, tuple(sorted(theme.items())), round(kk, 2), name)
    img = _bubble_cache.pop(key, None)
    if img is None:
        img = make_bubble(text, theme, kk, name=name)
    _bubble_cache[key] = img
    while len(_bubble_cache) > 48:
        _bubble_cache.pop(next(iter(_bubble_cache)))
    return img


def rotate_raw(data, w, h, deg, px, py):
    """旋轉一幀（預乘 BGRA 也能直接轉）。(px, py) 是轉軸在原圖中的位置；
    回傳 (bytes, 新寬, 新高, 轉軸在新圖中的 x, y)。"""
    im = Image.frombytes("RGBA", (w, h), data)
    r = im.rotate(deg, resample=Image.Resampling.BILINEAR, expand=True)
    a = math.radians(deg)
    dx, dy = px - w / 2, py - h / 2
    nx = r.width / 2 + math.cos(a) * dx + math.sin(a) * dy
    ny = r.height / 2 - math.sin(a) * dx + math.cos(a) * dy
    return r.tobytes(), r.width, r.height, nx, ny
