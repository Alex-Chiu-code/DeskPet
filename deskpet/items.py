"""丟給大家的食物：會掉下來、停在視窗或工作列上，可以用滑鼠拿起來直接餵。"""
import math
import random
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import win32

# (名字, emoji, 上色, 分類, 動作關鍵字)：每種食物只對應「真的在吃／做這個東西」的動畫。
# 角色包裡有這些動作才會出現在她的餵食選單；碰到沒有動畫的食物她不會吃。
FOOD_TABLE = [
    ("白飯", "🍚", None, "主食", ("吃白饭",)),
    ("飯糰", "🍙", None, "主食", ("捏饭团",)),
    ("早餐", "🍳", None, "主食", ("吃早餐",)),
    ("午餐便當", "🍱", None, "主食", ("吃午餐",)),
    ("晚餐", "🍛", None, "主食", ("吃晚餐",)),
    ("餃子", "🥟", None, "主食", ("吃饺子", "包饺子", "擀饺子皮")),
    ("麵", "🍜", None, "主食", ("吃长寿面", "煮泡面", "甩拉面")),
    ("火鍋", "🍲", None, "主食", ("涮火锅",)),
    ("熱粥", "🥣", None, "主食", ("吃腊八粥", "喝汤吹凉")),
    ("粽子", "🍙", (86, 140, 60), "主食", ("吃粽子",)),
    ("大閘蟹", "🦀", None, "主食", ("吃大闸蟹",)),
    ("烤魚", "🐟", None, "主食", ("挑鱼刺",)),
    ("玉米", "🌽", None, "主食", ("啃玉米",)),
    ("烤地瓜", "🍠", None, "主食", ("烤红薯",)),
    ("番茄醬", "🍅", None, "主食", ("挤番茄酱",)),
    ("鹽", "🧂", None, "主食", ("撒盐调味",)),
    ("月餅", "🥮", None, "點心", ("中秋赏月吃月饼",)),
    ("蛋糕", "🍰", None, "點心", ("切蛋糕", "蛋糕裱花")),
    ("重陽糕", "🧁", None, "點心", ("吃重阳糕",)),
    ("年糕", "🍘", None, "點心", ("吃年糕",)),
    ("湯圓", "🍡", (245, 240, 232), "點心", ("吃汤圆",)),
    ("青團", "🍡", (96, 150, 70), "點心", ("吃青团",)),
    ("糖葫蘆", "🍡", None, "點心", ("吃糖葫芦", "举糖葫芦")),
    ("零食", "🍿", None, "點心", ("大口吃零食", "偷吃零食被抓住")),
    ("巧克力", "🍫", None, "點心", ("分巧克力", "掰巧克力")),
    ("布丁", "🍮", None, "點心", ("吸布丁",)),
    ("冰淇淋", "🍦", None, "點心", ("吃冰淇淋融化", "舔冰淇淋球")),
    ("刨冰", "🍧", None, "點心", ("刨冰屑",)),
    ("餅乾", "🍪", None, "點心", ("烤饼干",)),
    ("脆餅", "🥠", None, "點心", ("咬脆饼",)),
    ("蜂蜜", "🍯", None, "點心", ("舀蜂蜜",)),
    ("Token", "💠", None, "點心", ("吃Token",)),
    ("西瓜", "🍉", None, "水果", ("吃西瓜",)),
    ("橘子", "🍊", None, "水果", ("剥橘子",)),
    ("栗子", "🌰", None, "水果", ("剥栗子",)),
    ("咖啡", "☕", None, "飲料", ("手冲咖啡", "手摇磨咖啡", "闻咖啡豆")),
    ("熱可可", "🥛", None, "飲料", ("冲可可",)),
    ("飲料", "🥤", None, "飲料", ("摇汽水瓶", "雪克杯摇奶茶")),
    ("乾杯", "🥂", None, "飲料", ("举杯敬酒",)),
]
CLASSES = ["主食", "點心", "水果", "飲料"]
FOODS = [(n, e) for n, e, _, _, _ in FOOD_TABLE]
FOOD_CLASS = {n: c for n, _, _, c, _ in FOOD_TABLE}
FOOD_KW = {n: k for n, _, _, _, k in FOOD_TABLE}
FOOD_TINT = {n: t for n, _, t, _, _ in FOOD_TABLE if t}


def food_actions(pack, name):
    return [aid for aid in pack.actions if any(kw in aid for kw in FOOD_KW.get(name, ()))]


def food_action(pack, name):
    """這個角色包吃這種食物要播哪個動作；沒有就回 None（她不會吃）。"""
    hits = food_actions(pack, name)
    return random.choice(hits) if hits else None


def foods_for(pack):
    """這個角色包有動畫的食物（依表的順序）。"""
    return [n for n, *_ in FOOD_TABLE if food_actions(pack, n)]


EMOJI = dict(FOODS)
LIFETIME = 90                       # 秒：沒人吃就消失
_img_cache = {}


def food_image(name, size):
    key = (name, size)
    if key not in _img_cache:
        try:
            f = ImageFont.truetype("seguiemj.ttf", int(size * .8))
        except OSError:
            f = ImageFont.load_default()
        im = Image.new("RGBA", (size + 8, size + 8), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((4, 4), EMOJI.get(name, "🍙"), font=f, embedded_color=True)
        bb = im.getbbox()
        if bb:
            im = im.crop(bb)
        if name in FOOD_TINT:                        # 沒有專屬 emoji 的（粽子、青團、湯圓）：重新上色
            from PIL import ImageOps
            a = im.getchannel("A")
            g = ImageOps.colorize(ImageOps.autocontrast(im.convert("L")), (30, 30, 30), FOOD_TINT[name],
                                  mid=tuple(int(c * .8) for c in FOOD_TINT[name]))
            g.putalpha(a)
            im = g
        shadow = Image.new("RGBA", (im.width + 6, im.height + 6), (0, 0, 0, 0))   # 淡淡的影子，比較立體
        a = im.getchannel("A").point(lambda v: v * 0.35)
        shadow.paste((0, 0, 0, 255), (4, 5), a)
        shadow = shadow.filter(ImageFilter.GaussianBlur(2))
        shadow.alpha_composite(im, (1, 0))
        _img_cache[key] = shadow
    return _img_cache[key]


class Item:
    def __init__(self, world, name, x, y):
        self.world = world
        self.name = name
        self.x, self.y = float(x), float(y)            # 底部中心
        self.vx = 0.0
        self.vy = 0.0
        self.state = "air"                              # air / rest / held
        self.alive = True
        self.tries = {}                  # 哪隻走過來幾次了（走不到就放棄）
        self.born = time.perf_counter()
        self.acc = 0.0
        self.img = food_image(name, max(34, int(world.sprite_h * .2)))
        self.win = tk.Toplevel(world.root)
        self.win.overrideredirect(True)
        self.win.geometry("1x1+-2000+-2000")
        self.lw = win32.LayeredWindow(self.win)
        self.lw.show(self.img, *self.pos())
        self.lw.topmost()
        self.press = None
        self.trail = []
        self.win.bind("<ButtonPress-1>", self.on_press)
        self.win.bind("<B1-Motion>", self.on_motion)
        self.win.bind("<ButtonRelease-1>", self.on_release)

    def pos(self):
        return self.x - self.img.width / 2, self.y - self.img.height

    def on_press(self, e):
        self.press = (e.x_root - self.x, e.y_root - self.y)
        self.state = "held"
        self.trail = [(time.perf_counter(), e.x_root, e.y_root)]

    def on_motion(self, e):
        if self.press:
            self.x, self.y = e.x_root - self.press[0], e.y_root - self.press[1]
            now = time.perf_counter()
            self.trail = [p for p in self.trail if now - p[0] < .1] + [(now, e.x_root, e.y_root)]
            self.lw.move(*self.pos())
            self.world.wake_loop()

    def on_release(self, e):
        if not self.press:
            return
        self.press = None
        pet = self.world.pet_at(e.x_root, e.y_root)
        if pet is not None and pet.can_eat() and self.name in pet.foods:
            self.world.set_focus(pet)
            self.remove()
            pet.eat(self.name, handed=True)
            return
        (t0, x0, y0), (t1, x1, y1) = self.trail[0], self.trail[-1]
        sec = max(1 / 60, t1 - t0)
        self.vx = max(-30, min(30, (x1 - x0) / sec / 30 * .5))
        self.vy = max(-30, min(30, (y1 - y0) / sec / 30 * .5))
        self.state = "air"
        self.born = time.perf_counter()
        self.world.wake_loop()

    def update(self, dt):
        if not self.alive:
            return
        if self.state == "rest":
            if self.world.floor_at(self.x, self.y) > self.y + 2:     # 腳下的視窗不見了
                self.state = "air"
            elif time.perf_counter() - self.born > LIFETIME:
                return self.remove()
        if self.state != "air":
            return
        steps = max(1, math.ceil(dt))
        h = dt / steps
        for _ in range(steps):
            if self.state != "air":
                break
            prev_y = self.y
            self.vy += .8 * h
            self.x += self.vx * h
            self.y += self.vy * h
            L, R = self.world.span()
            if not (L + 20 <= self.x <= R - 20):
                self.x = max(L + 20, min(self.x, R - 20))
                self.vx = -self.vx * .5
            floor = self.world.floor_at(self.x, prev_y)
            if self.y >= floor:
                self.y = floor
                if self.vy > 6:
                    self.vy = -self.vy * .3
                    self.vx *= .6
                else:
                    self.vx = self.vy = 0
                    self.state = "rest"
        self.lw.move(*self.pos())

    def moving(self):
        return self.state in ("air", "held")

    def set_hidden(self, on):
        self.lw.set_visible(not on)
        if not on:
            self.lw.show(self.img, *self.pos())

    def remove(self):
        if self.alive:
            self.alive = False
            self.lw.free()
            self.win.destroy()
            if self in self.world.items:
                self.world.items.remove(self)

    def dist(self, pet):
        return math.hypot(pet.x - self.x, pet.y - self.y)
