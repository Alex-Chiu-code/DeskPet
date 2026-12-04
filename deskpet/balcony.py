"""小陽台：可以放在螢幕任何地方的平台。

- 拖曳陽台＝搬家（裡面的角色一起移動）；拖左右兩端＝調整寬度；右鍵＝加寬／縮窄／取消。
- 角色被放在陽台上就待在裡面：不會走路、跳躍、撿食物，也不會被撞出去，只會原地做動作；拖出來才會離開。
- 位置會記在設定裡，下次開啟時還原。
"""
import random
import tkinter as tk

from PIL import Image, ImageDraw

from . import win32

WOOD = (178, 124, 82)
WOOD_DARK = (120, 78, 48)
WOOD_LIGHT = (206, 158, 112)


def draw_balcony(w, rail_h, slab=16, bracket=30):
    """畫陽台：後面的欄杆（角色會站在它前面）、木地板、兩端的小盆栽、下面的支架。
    回傳 (圖, 地板在圖中的 y)。"""
    pad = 10
    floor_y = pad + rail_h
    H = floor_y + slab + bracket + 4
    im = Image.new("RGBA", (w, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # 支架
    for bx in (int(w * .18), int(w * .82)):
        d.polygon([(bx - 10, floor_y + slab), (bx + 10, floor_y + slab), (bx, floor_y + slab + bracket)],
                  fill=WOOD_DARK)
    # 欄杆（在角色後面）
    top = pad + 4
    d.rounded_rectangle((4, top, w - 4, top + 9), radius=4, fill=WOOD, outline=WOOD_DARK)
    n = max(4, (w - 20) // 26)
    for i in range(n + 1):
        x = 10 + i * (w - 20) / n
        d.rectangle((x - 3, top + 8, x + 3, floor_y), fill=WOOD_LIGHT, outline=WOOD_DARK)
    d.rectangle((4, floor_y - 12, w - 4, floor_y - 7), fill=WOOD, outline=WOOD_DARK)
    # 地板
    d.rounded_rectangle((0, floor_y, w - 1, floor_y + slab), radius=5, fill=WOOD, outline=WOOD_DARK, width=2)
    for x in range(30, w - 10, 34):
        d.line((x, floor_y + 3, x, floor_y + slab - 3), fill=WOOD_DARK, width=1)
    d.line((4, floor_y + 4, w - 5, floor_y + 4), fill=WOOD_LIGHT, width=2)
    # 兩端的小盆栽
    for px in (18, w - 18):
        d.polygon([(px - 9, floor_y - 16), (px + 9, floor_y - 16), (px + 7, floor_y), (px - 7, floor_y)],
                  fill=(196, 96, 64), outline=(140, 60, 40))
        for dx, dy, r in ((-6, -24, 7), (5, -26, 8), (0, -33, 7)):
            d.ellipse((px + dx - r, floor_y + dy - r, px + dx + r, floor_y + dy + r), fill=(96, 158, 84),
                      outline=(60, 110, 54))
        d.ellipse((px - 3, floor_y - 38, px + 3, floor_y - 32), fill=(250, 190, 210))
    return im, floor_y


class Balcony:
    def __init__(self, world, x, y, w=None):
        """x：中心；y：地板（角色腳底）的螢幕座標。"""
        self.world = world
        h = world.sprite_h
        self.w = self.clamp_w(w or h * 2.4)
        self.img, self.floor_off = draw_balcony(self.w, int(h * .42))
        self.x, self.y = float(x), float(y)
        self.alive = True
        self.win = tk.Toplevel(world.root)
        self.win.overrideredirect(True)
        self.win.geometry("1x1+-2000+-2000")
        self.lw = win32.LayeredWindow(self.win)
        self.lw.show(self.img, *self.pos())
        self._cursor = None
        self.press = None
        self.mode = "move"                            # move / left / right（拖哪一端調寬度）
        self.win.bind("<Motion>", self.on_hover)
        self.win.bind("<Enter>", lambda e: self.world.restack())
        self.win.bind("<ButtonPress-1>", self.on_press)
        self.win.bind("<B1-Motion>", self.on_motion)
        self.win.bind("<ButtonRelease-1>", self.on_release)
        self.win.bind("<ButtonPress-3>", self.on_menu)

    # ---------- 幾何
    def pos(self):
        return int(self.x - self.w / 2), int(self.y - self.floor_off)

    @property
    def pad(self):
        return 28 + self.world.sprite_h * .12

    def inner(self):
        """角色可以站的左右範圍。"""
        return self.x - self.w / 2 + self.pad, self.x + self.w / 2 - self.pad

    def holds_x(self, x):
        a, b = self.inner()
        return a <= x <= b

    def pets(self):
        return [p for p in self.world.pets if p.balcony is self]

    def free_spot(self):
        """找一個沒人站的位置。"""
        a, b = self.inner()
        taken = [p.x for p in self.pets()]
        best, gap = (a + b) / 2, -1
        for i in range(9):
            x = a + (b - a) * i / 8
            g = min((abs(x - t) for t in taken), default=1e9)
            if g > gap:
                best, gap = x, g
        return best

    # ---------- 寬度
    def clamp_w(self, w):
        h = self.world.sprite_h
        return int(max(h * 1.2, min(h * 8, w)))

    def set_width(self, w, keep="center"):
        """調整寬度；keep＝center/left/right 表示哪一邊不動。裡面的角色會被收進新的範圍。"""
        w = self.clamp_w(w)
        if w == self.w:
            return
        left, right = self.x - self.w / 2, self.x + self.w / 2
        self.w = w
        if keep == "left":
            self.x = left + w / 2
        elif keep == "right":
            self.x = right - w / 2
        work = self.world.monitor_work(self.world.monitor_index(self.x, self.y))
        self.x = max(work[0] + w / 2, min(work[2] - w / 2, self.x))
        self.img, self.floor_off = draw_balcony(self.w, int(self.world.sprite_h * .42))
        self.lw.show(self.img, *self.pos())
        a, b = self.inner()
        for p in self.pets():
            p.x = min(max(p.x, a), b)
        self.world.wake_loop()

    def edge_zone(self, x_root):
        """滑鼠在陽台的哪一段：left / right（兩端 18px 內）或 move。"""
        x0 = self.x - self.w / 2
        rel = x_root - x0
        if rel < 18:
            return "left"
        if rel > self.w - 18:
            return "right"
        return "move"

    def on_hover(self, e):
        if self.press is None:
            cur = "sb_h_double_arrow" if self.edge_zone(e.x_root) != "move" else "fleur"
            if cur == self._cursor:
                return
            self._cursor = cur
            try:
                self.win.configure(cursor=cur)
            except tk.TclError:
                pass
            self.world.restack()                       # 換游標會讓 Windows 把陽台抬到最上面：排回角色後面

    # ---------- 搬動
    def move_to(self, x, y):
        work = self.world.monitor_work(self.world.monitor_index(x, y))
        x = max(work[0] + self.w / 2, min(work[2] - self.w / 2, x))
        y = max(work[1] + self.world.sprite_h * 1.1, min(work[3] - 40, y))
        dx, dy = x - self.x, y - self.y
        self.x, self.y = x, y
        for p in self.pets():                          # 裡面的角色一起走
            p.x += dx
            p.y += dy
        self.lw.move(*self.pos())
        self.world.wake_loop()

    def on_press(self, e):
        self.world.restack()
        self.press = (e.x_root - self.x, e.y_root - self.y)
        self.mode = self.edge_zone(e.x_root)

    def on_motion(self, e):
        if not self.press:
            return
        if self.mode == "left":                        # 拖左端：右端不動
            right = self.x + self.w / 2
            self.set_width(right - e.x_root, keep="right")
        elif self.mode == "right":                     # 拖右端：左端不動
            left = self.x - self.w / 2
            self.set_width(e.x_root - left, keep="left")
        else:
            self.move_to(e.x_root - self.press[0], e.y_root - self.press[1])

    def on_release(self, e):
        if self.press:
            self.press = None
            self.world.restack()
            self.world.save_pets()

    def on_menu(self, e):
        m = tk.Menu(self.world.root, tearoff=0)
        f = self.world.focus
        if f is not None and f.balcony is not self:
            m.add_command(label=f"把{f.data.name}放進來", command=lambda: f.put_on_balcony(self))
        step = self.world.sprite_h * .6
        m.add_command(label="加寬", command=lambda: (self.set_width(self.w + step), self.world.save_pets()))
        m.add_command(label="縮窄", command=lambda: (self.set_width(self.w - step), self.world.save_pets()))
        m.add_command(label="（也可以直接拖陽台的左右兩端調整寬度）", state="disabled")
        m.add_separator()
        n = len(self.pets())
        m.add_command(label="取消這個陽台" + (f"（{n} 隻會回到自由行動）" if n else ""),
                      command=lambda: self.world.remove_balcony(self))
        from .ui.menu import popup_menu
        popup_menu(m, e.x_root, e.y_root)

    # ---------- 其他
    def set_hidden(self, on):
        self.lw.set_visible(not on)
        if not on:
            self.lw.show(self.img, *self.pos())

    def destroy(self):
        self.alive = False
        self.lw.free()
        try:
            self.win.destroy()
        except tk.TclError:
            pass

    def greet_line(self):
        return random.choice(["陽台好舒服～", "這裡風景不錯！", "曬太陽～", "我就待在這裡囉"])
