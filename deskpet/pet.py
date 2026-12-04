"""一隻桌寵：建立視窗、動畫時鐘與播放、每格更新、畫面、說話泡泡、動作音效。

其他行為分在 mixin：pet_life（生活）、pet_motion（移動）、pet_input（滑鼠）。

座標一律用螢幕實際像素；(x, y) 是腳底中心點。
"""
import math
import random
import time
import tkinter as tk

from PIL import Image

from . import win32
from .lines import DRAG_LONG, CharData
from .pet_const import GRAVITY, LOGIC_HZ, SLEEP_AFTER, THROW
from .pet_input import InputMixin
from .pet_life import LifeMixin
from .pet_motion import MotionMixin
from .render import bubble_image, rotate_raw, theme_for
from .roles import Roles

__all__ = ["Pet", "LOGIC_HZ", "GRAVITY", "THROW", "SLEEP_AFTER"]   # 常數也從這裡轉出給其他模組


class Pet(LifeMixin, MotionMixin, InputMixin):
    def __init__(self, world, pack, x=None, monitor=0):
        self.world = world
        self.pack = pack
        self.data = CharData(pack)
        self.roles = Roles(pack, self.data.roles)
        self.theme = theme_for(pack.id, self.data.accent, self.data.bubble)
        self.next_state_line = 0.0
        self.drag_t0 = 0.0
        from .items import foods_for
        self.foods = foods_for(pack)              # 她有動畫的食物
        self.h = world.sprite_h
        work = world.monitor_work(monitor)
        self.x = x if x is not None else random.uniform(work[0] + 150, work[2] - 150)
        self.y = work[1] + 40
        self.vx = self.vy = 0.0
        self.theta = 0.0
        self.impact = 0.0
        self.state = "air"            # idle / walk / act / drag / air / sleep
        self.face = random.choice(("left", "right"))
        self.target_x = None
        self.clip = None
        self.clip_act = None
        self.t0 = time.perf_counter()
        self.loop = True
        self.then = None
        self.want = None              # 還在載入的動作
        self.sig = None
        self.next_think = time.perf_counter() + random.uniform(4, 9)
        self.next_talk = time.perf_counter() + random.uniform(30, 80)
        self.last_touch = time.perf_counter()
        self.clicks = []
        self.player = None
        self.press = None
        self.dragging = False
        self.grab = (0.0, 0.0)
        self.trail = []
        self.drag_ang = 0.0
        self.hidden = False
        self.talking = False          # 正在跟別隻聊天
        self.rot_off = (0, 0)
        self.game = None              # 正在玩的小遊戲
        self.guest = False            # 臨時來參加賽跑的（不存進設定，跑完就回去）
        self.race_frame = None        # 賽跑中：由比賽決定播哪一幀（腳步跟著速度）
        self.balcony = None           # 待在哪個小陽台上
        self.thrown = False           # 是不是被你丟出去的（只有這樣才會貼邊）
        self.next_busy_line = 0.0
        self.start = 0                # 從第幾幀開始播（跳過開頭不動的部分）
        self.food_check = 0.0
        self.flip = False             # 左右翻面：畫的時候才翻，不另外存一份
        self.air_acc = 0.0
        self.soft = True              # 剛出場從上面掉下來：輕輕落地
        self.greet_pending = True
        self.top = 0
        self.plat = None              # 站在哪個視窗上（hwnd）
        self.plat_rect = None
        self.edge = None              # 貼在哪一邊：left / right
        self.edge_moving = False
        self.peeking = False
        self.next_peek_line = 0
        self.goal = None              # (目標 x, 到了要做什麼)
        self.angry_after_land = False

        self.win = tk.Toplevel(world.root)
        self.win.overrideredirect(True)
        self.win.geometry("1x1+-2000+-2000")
        self.lw = win32.LayeredWindow(self.win)
        self.bwin = tk.Toplevel(world.root)
        self.bwin.overrideredirect(True)
        self.bwin.geometry("1x1+-2000+-2000")
        self.blw = win32.LayeredWindow(self.bwin, click_through=True)
        self.blw.set_visible(False)
        self.bubble = None
        self.bubble_until = 0
        self.bubble_img = None

        w = self.win
        w.bind("<ButtonPress-1>", self.on_press)
        w.bind("<B1-Motion>", self.on_motion)
        w.bind("<ButtonRelease-1>", self.on_release)
        w.bind("<Double-Button-1>", self.on_double)
        w.bind("<ButtonPress-2>", lambda e: (world.set_focus(self), self.poke()))
        w.bind("<ButtonPress-3>", lambda e: world.right_click(self, e.x_root, e.y_root))
        w.bind("<MouseWheel>", self.on_wheel)

        self.drag_act = self.roles.pick("drag", "surprised") or pack.idle_id
        self.play(self.drag_act, loop=True)
        for k in self.pin_keys():
            self.world.cache.pinned.add(k)
        self.request_idle()

    def idle_key(self):
        return (self.pack.id, self.pack.idle_id, self.h)

    def pin_keys(self):
        """常駐記憶體的動作：待機、被拎起來（拎起來要馬上有反應）。"""
        return {self.idle_key(), (self.pack.id, self.drag_act, self.h)}

    def request_idle(self):
        self.world.cache.request(self.pack.id, self.pack.idle_id, self.h, urgent=-1)
        self.world.cache.request(self.pack.id, self.drag_act, self.h, urgent=-1)

    def play(self, action_id, loop=False, then=None, flip=False, sound=True):
        if action_id is None or action_id not in self.pack.actions:
            action_id, loop = self.pack.idle_id, True
        key = (self.pack.id, action_id, self.h)
        clip = self.world.cache.request(self.pack.id, action_id, self.h)
        self.want = (key, action_id, loop, then, sound, flip)
        if clip is not None:
            self._start()
        elif self.clip is None or self.clip_act == self.pack.idle_id:
            pass                       # 先維持原本的畫面，等背景載好

    def play_role(self, *roles, loop=False, then=None, flip=False, sound=True):
        act = self.roles.pick(*roles, avoid=self.clip_act)
        self.play(act, loop=loop, then=then, flip=flip, sound=sound)
        return act

    def _start(self):
        key, action_id, loop, then, sound, flip = self.want
        clip = self.world.cache.get(key)
        if clip is None:
            return False
        self.want = None
        self.clip, self.clip_act, self.loop, self.then = clip, action_id, loop, then
        self.flip = flip
        walk = self.roles.map.get("walk") or []
        self.start = 0 if action_id == self.pack.idle_id or action_id in walk else clip.lead
        self.t0 = self.grid_time(clip.fps)
        self.sig = None
        self.stop_sound()
        act = self.pack.actions[action_id]
        if sound and act.audio and self.world.sound_on():
            try:
                self.player = win32.MediaPlayer(act.audio)
                self.player.volume(self.world.settings["volume"])
            except OSError:
                self.player = None
        return True

    @staticmethod
    def grid_time(fps):
        """動畫時鐘對齊共同的時間格：好幾隻同時在場時，主迴圈只要在同一個時間點醒來換幀。"""
        now = time.perf_counter()
        return math.floor(now * fps) / fps

    def on_loaded(self, key):
        if self.want and self.want[0] == key:
            self._start()

    def on_failed(self):
        if self.want and self.want[0] in self.world.cache.failed:
            self.want = None
            if self.state in ("act", "walk"):
                self.idle()

    def stop_sound(self):
        if self.player:
            self.player.close()
            self.player = None

    def frame_index(self, now):
        c = self.clip
        n = len(c.frames)
        if self.race_frame is not None and self.state == "race":
            return min(self.race_frame, n - 1)
        i = int((now - self.t0) * c.fps)
        s = min(self.start, n - 1)
        if self.loop:
            return s + i % max(1, n - s)
        return min(s + i, n - 1)

    def clip_done(self, now):
        return (not self.loop and self.clip is not None and self.want is None
                and self.start + int((now - self.t0) * self.clip.fps) >= len(self.clip.frames))

    def update(self, now, dt):
        """dt：經過的邏輯格數（1 = 1/30 秒）。"""
        if self.want and self.want[0] in self.world.cache.failed:
            self.on_failed()
        if self.state == "air":
            self.update_air(dt)
        elif self.state == "walk":
            self.update_walk(dt)
        elif self.state == "drag":
            self.drag_ang *= 0.85 ** dt
        elif self.state == "edge":
            self.update_edge(dt)
        elif self.state == "race":
            pass                                       # 賽跑中：位置由比賽控制
        else:
            b = self.balcony
            if b is not None:
                if b not in self.world.balconies:          # 陽台收起來了：掉下去
                    self.balcony = None
                else:
                    a, c = b.inner()
                    self.x = min(max(self.x, a), c)
                    self.y = b.y
            floor = self.world.floor_at(self.x, self.y)
            if floor > self.y + 2:                 # 腳下的視窗、陽台或螢幕不見了：掉下去
                self.state, self.vx, self.vy = "air", 0.0, 0.0
                self.balcony = None
            if self.state == "act" and self.clip_done(now):
                then, self.then = self.then, None
                self.idle()
                if then:
                    then()
            elif self.game is not None:
                pass                                   # 玩遊戲中：乖乖待著
            elif self.state == "idle" and now >= self.food_check and not self.talking and self.seek_food(now):
                pass
            elif self.state == "idle" and now >= self.next_think and not self.talking:
                self.think(now)
        if self.bubble and now > self.bubble_until:
            self.say(None)
        if now >= self.next_state_line and not self.talking and not self.bubble:
            if self.state == "sleep":
                self.next_state_line = now + random.uniform(25, 45)
                self.say(self.data.line("sleeping"), secs=3)
            elif self.state == "drag" and now - self.drag_t0 > 3.5:
                self.next_state_line = now + random.uniform(5, 8)
                self.say(self.data.own("spin") if random.random() < .4 and self.data.lines.get("spin")
                         else random.choice(DRAG_LONG), secs=2.5)
        if (now >= self.next_talk and self.state in ("idle", "walk") and not self.talking
                and self.game is None and not self.world.settings["quiet"]):
            study = self.world.studying()
            self.next_talk = now + (random.uniform(240, 360) if study else random.uniform(60, 150))
            text = self.chatter()
            if text:
                self.say(text)

    def say(self, text, secs=None):
        if text and self.world.settings["quiet"] and not self.talking:
            return
        self.bubble = text or None
        self.bubble_img = None
        if text:
            self.bubble_until = time.perf_counter() + (secs or min(7, 2.5 + len(text) * 0.15))
            kk = max(.9, min(1.4, self.h / 240))
            name = self.data.name if len(self.world.pets) > 1 else None
            self.bubble_img = bubble_image(text, self.theme, kk, name)
            self.sig = None
        else:
            self.blw.set_visible(False)

    def render(self, now):
        if self.hidden:
            return
        if self.clip is None:                              # 還在載入：先用待機動作頂著
            idle = self.world.cache.get(self.idle_key())
            if idle is None:
                return
            self.clip, self.clip_act, self.loop, self.t0 = idle, self.pack.idle_id, True, self.grid_time(idle.fps)
            self.flip = False
            self.start = 0
        c = self.clip
        idx = self.frame_index(now)
        ox = -(c.ox + c.w) if self.flip else c.ox
        ang = self.drag_ang if self.state == "drag" else (math.degrees(-self.theta) if self.state == "air" else 0)
        ang = round(ang) if abs(ang) >= 1 else 0
        x, y = round(self.x), round(self.y)
        sig = (id(c), idx, ang, self.flip)
        if sig != self.sig:
            data = c.frames[idx]
            if self.flip:
                data = Image.frombytes("RGBA", (c.w, c.h), data).transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes()
            if ang:
                if self.state == "drag":
                    px, py = self.grab[0] - ox, self.grab[1] - c.oy
                else:
                    px, py = c.w / 2, c.h / 2
                data, w, h, nx, ny = rotate_raw(data, c.w, c.h, ang, px, py)
                self.rot_off = (px + ox - nx, py + c.oy - ny)
                self.lw.show_raw(data, w, h, x + self.rot_off[0], y + self.rot_off[1])
            else:
                self.lw.show_raw(data, c.w, c.h, x + ox, y + c.oy)
            self.sig = sig
            self.top = y + c.oy + c.tops[idx]
            self.place_bubble(x, show=True)
        else:
            off = self.rot_off if ang else (ox, c.oy)
            self.lw.move(x + off[0], y + off[1])
            self.top = y + c.oy + c.tops[idx]
            self.place_bubble(x)

    def hit(self, x, y):
        """螢幕上 (x, y) 這一點有沒有點到她（看目前這一幀的那個像素是不是透明）。"""
        c = self.clip
        if c is None or self.hidden:
            return False
        ox = -(c.ox + c.w) if self.flip else c.ox
        lx, ly = int(x - (self.x + ox)), int(y - (self.y + c.oy))
        if not (0 <= lx < c.w and 0 <= ly < c.h):
            return False
        if self.flip:
            lx = c.w - 1 - lx
        idx = self.frame_index(time.perf_counter())
        return c.frames[idx][(ly * c.w + lx) * 4 + 3] > 24

    def place_bubble(self, x, show=False):
        if not self.bubble_img:
            return
        b = self.bubble_img
        work = self.world.monitor_work(self.world.monitor_index(x, self.y))
        bx = max(work[0] + 2, min(x - b.width / 2, work[2] - b.width - 2))
        by = max(work[1] + 2, self.top - b.height - 4)
        if show or not self.blw.visible:
            self.blw.set_visible(True)
            self.blw.show(b, bx, by)
        else:
            self.blw.move(bx, by)

    def set_hidden(self, on):
        self.hidden = on
        self.lw.set_visible(not on)
        if on:
            self.blw.set_visible(False)
            self.stop_sound()
        else:
            self.sig = None

    def set_size(self, h):
        self.world.cache.pinned.difference_update(self.pin_keys())
        self.h = h
        self.world.cache.pinned.update(self.pin_keys())
        act = self.clip_act or self.pack.idle_id
        flip = self.flip
        self.clip = None
        self.request_idle()
        self.play(act, loop=self.loop, flip=flip, sound=False)

    def destroy(self):
        if self.game is not None:
            self.game.end(quiet=True)
        self.stop_sound()
        self.world.cache.pinned.difference_update(self.pin_keys())
        self.lw.free()
        self.blw.free()
        self.win.destroy()
        self.bwin.destroy()
