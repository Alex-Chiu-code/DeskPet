"""桌面上直接點的選項泡泡：浮在角色旁邊，風格跟她的說話泡泡一樣。

ChoiceSet 跟著角色位置走；她被拎起來、丟出去、藏起來，或太久沒選，就自動收掉。
"""
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter

from .. import win32
from ..i18n import tr
from ..render import TEXT, TEXT_MING


_color_ok = {}


def _color_emoji(text, size):
    """這串圖示彩色 emoji 字型都有的話，回傳那個字型（遊戲圖示要彩色的，不要黑白符號）。"""
    from PIL import ImageFont
    try:
        f = ImageFont.truetype("seguiemj.ttf", size)
    except OSError:
        return None
    if any(ch.isascii() and ch.isalnum() for ch in text):   # 有數字／英文（牌面）：用一般字型，不然數字會畫不出來
        return None
    for ch in text:
        if ch not in _color_ok:
            _color_ok[ch] = TEXT._sig(f, ch, True) != TEXT._sig(f, "􏿽", True)
        if not _color_ok[ch]:
            return None
    return f


def _lum(c):
    return .299 * c[0] + .587 * c[1] + .114 * c[2]


def make_chip(emoji, label, theme, kk=1.0, hover=False, big=False, min_w=0, primary=False):
    """一顆選項膠囊：大大的圖示＋文字。hover 時框加粗、底色變亮、浮起來一點。
    min_w：至少多寬（一排選項對齊用，內容靠左）；primary：主要選項，用她的代表色實心填滿。"""
    T = TEXT_MING if theme.get("font") == "ming" else TEXT
    label = tr(label)
    fill, border, ink = tuple(theme["fill"]), tuple(theme["border"]), tuple(theme["text"])
    if primary:
        fill = border
        border = tuple(int(c * .72) for c in border)
        ink = (255, 255, 255) if _lum(fill) < 175 else (30, 30, 30)
    esz = int((44 if big else 24) * kk)
    tsz = int(13 * kk)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    ef = _color_emoji(emoji, esz) if emoji else None
    glyph = None
    if emoji and not ef:                                   # 不是彩色 emoji（牌、骰子點數）：先畫出來量實際大小
        tmp = Image.new("RGBA", (int(esz * 1.4 * len(emoji)) + 20, int(esz * 2.4)), (0, 0, 0, 0))
        T.draw(ImageDraw.Draw(tmp), (10, esz * 1.2), emoji, esz, ink + (255,))
        bb = tmp.getbbox()
        glyph = tmp.crop(bb) if bb else None
    ew = (d.textlength(emoji, font=ef) if ef else (glyph.width if glyph else 0)) if emoji else 0
    tw = T.width(d, label, tsz) if label else 0
    padx, pady = int(10 * kk), int(6 * kk)
    gap = int(6 * kk) if emoji and label else 0
    w = max(int(ew + gap + tw + 2 * padx), int(min_w))
    h = int(max(esz * 1.15, tsz * 1.4, glyph.height * 1.2 if glyph else 0) + 2 * pady)
    lift = int(3 * kk) if hover else 0
    W, H = w + 8, h + 10
    S = 2
    mask = Image.new("L", (W * S, H * S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((4 * S, (4 - lift) * S, (4 + w) * S, (4 - lift + h) * S),
                                           radius=h * S // 2, fill=255)
    bwid = (3 if hover else 2) * S
    outline = mask.filter(ImageFilter.MaxFilter(2 * bwid + 1))
    shadow = mask.filter(ImageFilter.GaussianBlur(4 * S)).point(lambda v: v * (.45 if hover else .3))
    big_img = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    big_img.paste((0, 0, 0, 255), (0, 3 * S), shadow)
    big_img.paste(border + (255,), mask=outline)
    f = tuple(min(255, int(c + (255 - c) * .5)) for c in fill) if hover else fill
    big_img.paste(f + (252,), mask=mask)
    img = big_img.resize((W, H), Image.Resampling.LANCZOS)
    d = ImageDraw.Draw(img)
    x, cy = 4 + padx, 4 - lift + h / 2
    if emoji:
        if ef:
            d.text((x, cy), emoji, font=ef, embedded_color=True, anchor="lm")
        elif glyph:
            img.alpha_composite(glyph, (int(x), int(cy - glyph.height / 2)))
        x += ew + gap
    if label:
        T.draw(d, (x, cy), label, tsz, ink + (255,))
    return img


class Chip:
    """一顆浮在桌面上的膠囊。on_click=None 就是純顯示（滑鼠穿透），例如揭曉時她出的拳。"""

    def __init__(self, world, theme, emoji, label, kk, on_click=None, big=False, primary=False):
        self.world = world
        self.theme, self.kk, self.big = theme, kk, big
        self.primary, self.min_w = primary, 0
        self.on_click = on_click
        self.win = tk.Toplevel(world.root)
        self.win.overrideredirect(True)
        self.win.geometry("1x1+-2000+-2000")
        self.lw = win32.LayeredWindow(self.win, click_through=on_click is None)
        world.chips.append(self)
        self.hover = False
        self.pos = None
        self.set(emoji, label)
        if on_click:
            self.win.bind("<Enter>", lambda e: self._hover(True))
            self.win.bind("<Leave>", lambda e: self._hover(False))
            self.win.bind("<ButtonRelease-1>", lambda e: self.on_click())
        self.lw.topmost()

    def set(self, emoji, label):
        self.emoji, self.label = emoji, label
        a = (self.theme, self.kk)
        k = dict(big=self.big, min_w=self.min_w, primary=self.primary)
        self.imgs = (make_chip(emoji, label, *a, False, **k),
                     make_chip(emoji, label, *a, True, **k) if self.on_click else None)
        if self.pos:
            self.place(*self.pos, force=True)

    def set_min_w(self, w):
        if w != self.min_w:
            self.min_w = w
            self.set(self.emoji, self.label)

    def contains(self, x, y):
        if not self.pos:
            return False
        w, h = self.size
        return abs(x - self.pos[0]) <= w / 2 and abs(y - self.pos[1]) <= h / 2

    @property
    def size(self):
        return self.imgs[0].size

    def _hover(self, on):
        self.hover = on
        if self.pos:
            self.place(*self.pos, force=True)

    def place(self, cx, cy, force=False):
        img = self.imgs[1] if self.hover and self.imgs[1] else self.imgs[0]
        x, y = int(cx - img.width / 2), int(cy - img.height / 2)
        if force or self.pos is None:
            self.lw.show(img, x, y)
        else:
            self.lw.move(x, y)
        self.pos = (cx, cy)

    def destroy(self):
        if self in self.world.chips:
            self.world.chips.remove(self)
        self.lw.free()
        try:
            self.win.destroy()
        except tk.TclError:
            pass


class ChoiceSet:
    """一組選項，跟著角色。layout：column＝排在她旁邊一直排；sides＝左右各一個（左手／右手）。
    選項是 (key, 圖示, 文字) 或 (key, 圖示, 文字, "primary")。點選項以外的地方（她身上除外）就算取消。"""

    def __init__(self, world, pet, options, on_pick, layout="column", timeout=20, on_cancel=None):
        self.world, self.pet = world, pet
        self.on_pick, self.on_cancel = on_pick, on_cancel
        self.layout = layout
        self.t_open = time.perf_counter()
        self.deadline = self.t_open + timeout
        kk = max(.9, min(1.3, pet.h / 220))
        self.chips = [Chip(world, pet.theme, o[1], o[2], kk, on_click=lambda k=o[0]: self.pick(k),
                           primary=len(o) > 3 and o[3] == "primary") for o in options]
        if layout != "sides":                                    # 一直排：同樣寬、靠左對齊，比較整齊
            wmax = max(ch.size[0] for ch in self.chips) - 8
            for ch in self.chips:
                ch.set_min_w(wmax)
        win32.key_hit(0x01)                                      # 清掉開選單之前的點擊紀錄
        win32.key_hit(0x02)
        self.alive = True
        world.choices.append(self)
        self.update()

    def positions(self):
        p = self.pet
        cy = p.y - p.h * .5
        hw = p.h * .3
        work = self.world.monitor_work(self.world.monitor_index(p.x, p.y))
        out = []
        if self.layout == "sides" and len(self.chips) == 2:
            for i, ch in enumerate(self.chips):
                w = ch.size[0]
                out.append((p.x - hw - w / 2 - 6 if i == 0 else p.x + hw + w / 2 + 6, cy))
        else:
            right = p.x < (work[0] + work[2]) / 2                # 往空間比較大的那一邊排
            gap = 6
            total = sum(ch.size[1] for ch in self.chips) + gap * (len(self.chips) - 1)
            y = min(cy - total / 2, work[3] - total - 6)          # 整排都要在螢幕裡（不要被工作列吃掉）
            y = max(work[1] + 6, y)
            for ch in self.chips:
                w, h = ch.size
                out.append((p.x + (hw + w / 2 + 6) * (1 if right else -1), y + h / 2))
                y += h + gap
        return [(max(work[0] + ch.size[0] / 2, min(work[2] - ch.size[0] / 2, x)), y)
                for (x, y), ch in zip(out, self.chips)]

    def update(self):
        if not self.alive:
            return
        p = self.pet
        if p not in self.world.pets or p.state in ("drag", "air", "edge") or p.hidden or self.world.paused():
            return self.cancel()
        now = time.perf_counter()
        if now > self.deadline:
            return self.cancel(timeout=True)
        if self.clicked_away(now):
            return self.cancel()
        for ch, (x, y) in zip(self.chips, self.positions()):
            ch.place(x, y)

    def clicked_away(self, now):
        """點了選項以外的地方（不是點她、不是點其他浮著的選項）。"""
        hit = win32.key_hit(0x01) | win32.key_hit(0x02)
        if not hit or now - self.t_open < .3:
            return False
        x, y = win32.cursor_pos()
        if any(ch.contains(x, y) for ch in self.world.chips):
            return False
        if any(p.hit(x, y) for p in self.world.pets):
            return False
        return True

    def pick(self, key):
        if self.alive:
            self.close()
            self.on_pick(key)

    def cancel(self, timeout=False):
        if self.alive:
            self.close()
            if self.on_cancel:
                self.on_cancel(timeout)

    def close(self):
        self.alive = False
        for ch in self.chips:
            ch.destroy()
        if self in self.world.choices:
            self.world.choices.remove(self)
