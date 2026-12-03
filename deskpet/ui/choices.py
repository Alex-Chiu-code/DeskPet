"""桌面上直接點的選項泡泡：浮在角色旁邊，風格跟她的說話泡泡一樣。

ChoiceSet 跟著角色位置走；她被拎起來、丟出去、藏起來，或太久沒選，就自動收掉。
"""
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter

from .. import win32
from ..render import TEXT, TEXT_MING


_color_ok = {}


def _color_emoji(text, size):
    """這串圖示彩色 emoji 字型都有的話，回傳那個字型（遊戲圖示要彩色的，不要黑白符號）。"""
    from PIL import ImageFont
    try:
        f = ImageFont.truetype("seguiemj.ttf", size)
    except OSError:
        return None
    for ch in text:
        if ch not in _color_ok:
            _color_ok[ch] = TEXT._sig(f, ch, True) != TEXT._sig(f, "􏿽", True)
        if not _color_ok[ch]:
            return None
    return f


def make_chip(emoji, label, theme, kk=1.0, hover=False, big=False):
    """一顆選項膠囊：大大的圖示＋文字。hover 時框加粗、底色變亮、浮起來一點。"""
    T = TEXT_MING if theme.get("font") == "ming" else TEXT
    fill, border, ink = tuple(theme["fill"]), tuple(theme["border"]), tuple(theme["text"])
    esz = int((44 if big else 24) * kk)
    tsz = int(13 * kk)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    ef = _color_emoji(emoji, esz) if emoji else None
    ew = (d.textlength(emoji, font=ef) if ef else T.width(d, emoji, esz)) if emoji else 0
    tw = T.width(d, label, tsz) if label else 0
    padx, pady = int(10 * kk), int(6 * kk)
    gap = int(6 * kk) if emoji and label else 0
    w = int(ew + gap + tw + 2 * padx)
    h = int(max(esz * 1.15, tsz * 1.4) + 2 * pady)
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
        else:
            T.draw(d, (x, cy), emoji, esz, ink + (255,))
        x += ew + gap
    if label:
        T.draw(d, (x, cy), label, tsz, ink + (255,))
    return img


class Chip:
    """一顆浮在桌面上的膠囊。on_click=None 就是純顯示（滑鼠穿透），例如揭曉時她出的拳。"""

    def __init__(self, world, theme, emoji, label, kk, on_click=None, big=False):
        self.world = world
        self.theme, self.kk, self.big = theme, kk, big
        self.on_click = on_click
        self.win = tk.Toplevel(world.root)
        self.win.overrideredirect(True)
        self.win.geometry("1x1+-2000+-2000")
        self.lw = win32.LayeredWindow(self.win, click_through=on_click is None)
        self.hover = False
        self.pos = None
        self.set(emoji, label)
        if on_click:
            self.win.bind("<Enter>", lambda e: self._hover(True))
            self.win.bind("<Leave>", lambda e: self._hover(False))
            self.win.bind("<ButtonRelease-1>", lambda e: self.on_click())
        self.lw.topmost()

    def set(self, emoji, label):
        self.imgs = (make_chip(emoji, label, self.theme, self.kk, False, self.big),
                     make_chip(emoji, label, self.theme, self.kk, True, self.big) if self.on_click else None)
        if self.pos:
            self.place(*self.pos, force=True)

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
        self.lw.free()
        try:
            self.win.destroy()
        except tk.TclError:
            pass


class ChoiceSet:
    """一組選項，跟著角色。layout：column＝排在她旁邊一直排；sides＝左右各一個（左手／右手）。"""

    def __init__(self, world, pet, options, on_pick, layout="column", timeout=20, on_cancel=None):
        self.world, self.pet = world, pet
        self.on_pick, self.on_cancel = on_pick, on_cancel
        self.layout = layout
        self.deadline = time.perf_counter() + timeout
        kk = max(.9, min(1.3, pet.h / 220))
        self.chips = [Chip(world, pet.theme, emo, label, kk, on_click=lambda k=key: self.pick(k))
                      for key, emo, label in options]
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
        if time.perf_counter() > self.deadline:
            return self.cancel(timeout=True)
        for ch, (x, y) in zip(self.chips, self.positions()):
            ch.place(x, y)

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
