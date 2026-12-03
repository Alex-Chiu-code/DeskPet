"""一隻桌寵：動畫時鐘、狀態機、物理、滑鼠互動、說話泡泡、動作音效。

座標一律用螢幕實際像素；(x, y) 是腳底中心點。
"""
import math
import random
import time
import tkinter as tk

from PIL import Image

from . import win32
from .lines import CharData, festival_today, meal_period, period_now
from .lines import DRAG_LONG, STUDY_POKE, time_line
from .render import bubble_image, rotate_raw, theme_for
from .roles import Roles

LOGIC_HZ = 30
GRAVITY = 0.8                 # 每邏輯格（1/30 秒）
THROW = 0.55
SLEEP_AFTER = 8 * 60          # 沒人理她多久會想睡


class Pet:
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
        w.bind("<ButtonPress-3>", lambda e: (world.set_focus(self), world.menu.popup(self, e.x_root, e.y_root)))
        w.bind("<MouseWheel>", self.on_wheel)

        self.drag_act = self.roles.pick("drag", "surprised") or pack.idle_id
        self.play(self.drag_act, loop=True)
        for k in self.pin_keys():
            self.world.cache.pinned.add(k)
        self.request_idle()

    # ------------------------------------------------------------ 動畫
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
        i = int((now - self.t0) * c.fps)
        s = min(self.start, n - 1)
        if self.loop:
            return s + i % max(1, n - s)
        return min(s + i, n - 1)

    def clip_done(self, now):
        return (not self.loop and self.clip is not None and self.want is None
                and self.start + int((now - self.t0) * self.clip.fps) >= len(self.clip.frames))

    # ------------------------------------------------------------ 狀態
    def idle(self):
        self.state = "idle"
        self.target_x = None
        self.goal = None
        self.play(self.pack.idle_id, loop=True, sound=False)
        self.next_think = time.perf_counter() + random.uniform(6, 14)
        self.food_check = time.perf_counter() + 0.6

    def act(self, *roles, line=None, then=None):
        """播一段一次性的動作，播完回待機。"""
        if self.state in ("drag", "air"):
            return
        a = self.play_role(*roles, then=then)
        self.state = "act"
        if line:
            self.say(self.data.line(line))
        return a

    def goto(self, tx, then=None):
        """走到 tx（追食物、走出螢幕邊）：跑步那一段會一直循環，到了就做 then。"""
        if self.state in ("drag", "air", "edge") or self.balcony is not None or self.game is not None:
            return False
        if not self.roles.has("walk") or abs(tx - self.x) < 25:
            self.goal = None
            if then:
                then()
            return True
        self.goal = (tx, then)
        self.walk("right" if tx > self.x else "left", keep_goal=True)
        return True

    def walk(self, direction=None, keep_goal=False):
        """走一段：整段走路動畫從頭播，只有「腳在跑」的那幾幀會移動，跑完原地收尾再回待機。"""
        wid = self.roles.pick("walk")
        if not keep_goal:
            self.goal = None
        if not wid or self.balcony is not None or self.game is not None:
            return
        L, R = self.world.span()
        if direction is None:
            room_l, room_r = self.x - L, R - self.x
            direction = "right" if random.random() < room_r / max(1, room_l + room_r) else "left"
        self.face = direction
        self.state = "walk"
        self.play(wid, loop=False, flip=self.pack.actions[wid].facing != direction, sound=False)

    def sleep(self):
        if self.state in ("drag", "air"):
            return
        self.next_state_line = time.perf_counter() + random.uniform(20, 35)
        self.state = "sleep"
        self.play_role("sleep", "idle", loop=True, sound=False)
        self.say(self.data.line("sleeping"))

    def wake(self, line="wake"):
        self.last_touch = time.perf_counter()
        self.act("wake", "surprised", "click", line=line)

    def greet(self):
        fest = festival_today()
        if fest and self.roles.has(fest):
            self.act(fest, line=fest if self.data.lines.get(fest) else "happy")
        else:
            key = "greet_" + period_now()
            self.act("greet", "happy", "click")
            self.say(self.data.line(key) or self.data.greeting)

    def busy(self):
        """玩遊戲中：不能拖、不能戳。回傳 True 表示這次操作要忽略。"""
        if self.game is None:
            return False
        now = time.perf_counter()
        if now > self.next_busy_line:
            self.next_busy_line = now + 4
            self.say(random.choice(["先玩完這局嘛～", "遊戲還沒結束喔！", "專心專心～"]), secs=2)
        return True

    def poke(self):
        if self.busy():
            return
        self.touch()
        if self.state == "sleep":
            return self.wake()
        self.act("surprised", "click", line="surprised")

    def touch(self):
        self.last_touch = time.perf_counter()

    # ------------------------------------------------------------ 每格更新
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

    def comment(self, aid, chance=1.0):
        """依動作說一句（依角色的台詞風格）。"""
        if not aid or aid not in self.pack.actions or random.random() > chance or self.talking:
            return
        text = self.data.comment(self.pack.actions[aid])
        if text:
            self.say(text)

    def chatter(self):
        """平常的碎碎念：依時間、好感度、狀態換著說。"""
        import datetime
        from .love import level_of
        h = datetime.datetime.now().hour
        lv = level_of(self.world.love.points(self.pack.id)) + 1
        r = random.random()
        if self.world.studying():
            return random.choice(STUDY_POKE) if r < .5 else (self.data.own("study_poke") or random.choice(STUDY_POKE))
        if h < 5 and r < .35:
            return self.data.line("late")
        if r < .15:
            return time_line()
        if lv >= 4 and r < .32:
            return self.data.own("love") or self.data.line("idle")
        return self.data.line("idle")

    def think(self, now):
        self.next_think = now + random.uniform(12, 25)
        if self.world.studying():                           # 陪讀：乖乖待著做事
            self.next_think = now + random.uniform(20, 35)
            return self.act("work", "think", "idle_extra")
        if now - self.last_touch > SLEEP_AFTER and random.random() < .35:
            return self.sleep()
        r = random.random()
        if self.balcony is not None:                        # 在陽台上：只做原地的動作
            if r < .55:
                self.comment(self.act("idle_extra", "perform"), .35)
            elif r < .75:
                self.comment(self.act("perform", "idle_extra"), .5)
            return
        if r < .12 and self.world.settings.get("climb", True) and self.try_climb():
            return
        if r < .40 and self.roles.has("walk"):
            self.walk()
        elif r < .70:
            self.comment(self.act("idle_extra", "perform"), .35)
        elif r < .82:
            self.comment(self.act("perform", "idle_extra"), .5)

    def try_climb(self):
        """跳到附近的視窗上面。"""
        opts = self.world.platforms.reachable(self.x, self.y, max_up=self.h * 2.6)
        if not opts:
            return False
        tx, top, hwnd = random.choice(opts)
        self.jump_to(tx, top)
        self.say(random.choice(["嘿咻！", "跳上去～", "上面看得比較遠！"]))
        return True

    def jump_to(self, tx, top):
        up = self.y - top + 50
        vy0 = -math.sqrt(2 * GRAVITY * up)
        t = -vy0 / GRAVITY + math.sqrt(2 * 50 / GRAVITY)
        self.state, self.soft = "air", True
        self.plat = None
        self.vy = vy0
        self.vx = max(-14, min(14, (tx - self.x) / t))
        self.face = "right" if tx > self.x else "left"
        self.world.wake_loop()

    def update_walk(self, dt):
        c = self.clip
        wid = self.roles.pick("walk")
        if self.want is not None or c is None or self.clip_act != wid:
            return                                          # 走路動畫還沒載好：先站著等
        now = time.perf_counter()
        a, b, mult = c.moving if c.moving else (0, len(c.frames), 1.0)
        i = int((now - self.t0) * c.fps)
        if self.goal is not None and i >= b and b - a > 4:  # 還沒到：跑步那段再來一次
            self.t0 += (b - a) / c.fps
            i -= b - a
        if self.clip_done(now):
            return self.idle()
        if not (a <= i < b):                                # 起步、收尾：原地
            return
        speed = self.pack.walk_speed * (self.h / 260) * self.world.walk_mult() * mult / LOGIC_HZ
        step = speed * dt * (2.4 if self.goal else 1.0)
        d = 1 if self.face == "right" else -1
        if self.goal is not None:
            tx, then = self.goal
            if abs(tx - self.x) <= step:
                self.x = tx
                self.goal = None
                self.idle()
                if then:
                    then()
                return
        L, R = self.world.span()
        nx = self.x + d * step
        if not (L + self.margin() <= nx <= R - self.margin()):   # 走到盡頭：停在原地把動畫播完
            self.goal = None
            return
        floor = self.world.floor_at(nx, self.y)
        if floor > self.y + 4:                              # 走到比較低的螢幕：掉下去
            self.x = nx
            self.state, self.vx, self.vy = "air", 2.0 * d, 0.0
        elif floor < self.y - 30:                           # 隔壁螢幕比較高：跳上去
            self.state, self.soft = "air", True
            self.vx = 3.5 * d
            self.vy = -math.sqrt(2 * GRAVITY * (self.y - floor + 60))
        else:
            self.x = nx
            self.y = min(self.y, floor)

    def update_air(self, dt):
        """連續時間的物理：每一幀照實際經過的時間推進（每小步不超過 1/30 秒），
        所以 60、90 FPS 時位置也是每一幀都更新，不會一格一格跳。"""
        self.plat = self.plat_rect = None
        steps = max(1, math.ceil(dt))
        h = dt / steps
        for _ in range(steps):
            if self.state != "air":
                return
            prev_y = self.y
            self.vy += GRAVITY * h
            self.x += self.vx * h
            self.y += self.vy * h
            L, R = self.world.span()
            m = self.margin()
            if self.x <= L + m or self.x >= R - m:
                side = "left" if self.x <= L + m else "right"
                self.x = max(L + m, min(self.x, R - m))
                if abs(self.vx) > 12 and self.thrown and not self.greet_pending:   # 你用力丟到螢幕邊：貼住
                    work = self.world.monitor_work(self.world.monitor_index(self.x, self.y))
                    ground = self.world.ground_at(self.x, self.y)
                    self.y = max(work[1] + self.h * .9, min(ground, self.y))   # 撞到哪裡就貼在哪裡
                    self.vx = self.vy = self.theta = self.impact = 0.0
                    self.soft = False
                    return self.enter_edge(side)
                self.vx = -self.vx * 0.6
            if abs(self.vx) > 6:                             # 撞到地上的別隻
                for o in self.world.pets:
                    if (o is not self and o.state in ("idle", "walk", "act", "sleep")
                            and abs(o.x - self.x) < self.h * .22 and abs(o.y - self.y) < self.h * .6):
                        o.knocked(self.vx)
                        self.vx *= 0.3
            if abs(self.vx) > 10 or self.vy < -12:
                self.theta += self.vx * 0.006 * h
            else:
                self.theta = ((self.theta + math.pi) % math.tau - math.pi) * 0.85 ** h
            ceil = self.world.monitor_work(self.world.monitor_index(self.x))[1] + self.h * .9
            if self.y < ceil and self.vy < 0:                # 撞到螢幕頂端：彈回來
                self.y = ceil
                self.vy = -self.vy * 0.3
            floor = self.world.floor_at(self.x, prev_y)
            if self.y >= floor:
                self.y = floor
                if self.vy > 7:
                    self.impact = max(self.impact, self.vy)
                    self.vy = -self.vy * 0.35
                    self.vx *= 0.7
                else:
                    return self.land()

    def land(self):
        hard = self.impact > 16 and not self.soft
        self.soft = False
        self.impact = self.vx = self.vy = 0.0
        self.theta = 0.0
        self.state = "idle"
        thrown, self.thrown = self.thrown, False
        self.update_plat()
        b = self.world.balcony_at(self.x, self.y)
        if b is not None:                                   # 落在陽台上：住進去
            new = self.balcony is not b
            self.balcony = b
            self.plat = self.plat_rect = None
            self.angry_after_land = False
            self.idle()
            if new:
                self.say(b.greet_line(), secs=2.5)
                self.world.save_pets()
            self.greet_pending = False
            return
        self.balcony = None
        L, R = self.world.span()
        m = self.margin() + 30
        if thrown and not self.greet_pending and self.plat is None and (self.x <= L + m or self.x >= R - m):
            return self.enter_edge("left" if self.x <= L + m else "right")
        if self.angry_after_land:
            self.angry_after_land = False
            self.act("angry", "surprised", line="bump")
            return
        if not hard and not self.greet_pending:
            o = self.hug_target()
            if o is not None:
                return self.hug(o)
        if hard:
            self.act("land_hard", line="dizzy")
        else:
            self.idle()
            if self.greet_pending:
                self.greet_pending = False
                self.greet()
            elif random.random() < .4:
                self.say(self.data.line("land"))

    # ------------------------------------------------------------ 平台、貼邊、抱抱、撞飛
    def update_plat(self):
        _, self.plat = self.world.floor_info(self.x, self.y)
        self.plat_rect = win32.window_rect(self.plat) if self.plat else None

    def follow_plat(self):
        """站在視窗上：視窗動了就跟著動；不見了就掉下去。"""
        if not self.plat or self.state in ("drag", "air", "edge"):
            return
        r = win32.window_rect(self.plat)
        if r is None:
            self.plat = self.plat_rect = None
            self.state, self.vx, self.vy = "air", 0.0, 0.0
            self.world.wake_loop()
            return
        if self.plat_rect and r != self.plat_rect:
            self.x += r[0] - self.plat_rect[0]
            self.y += r[1] - self.plat_rect[1]
            self.plat_rect = r
            self.world.platforms.moved(self.plat, r)
            self.world.wake_loop()
        elif self.plat_rect is None:
            self.plat_rect = r

    def put_on_balcony(self, b):
        """直接把她放到陽台上（選單用）。"""
        if self.game is not None:
            self.game.end(quiet=True)
        self.edge = None
        self.goal = None
        self.plat = self.plat_rect = None
        self.balcony = None
        self.x = b.free_spot()                              # 先找空位，再佔位（不然連放兩隻會疊在一起）
        self.balcony = b
        self.y = b.y - self.h * .6
        self.vx = self.vy = 0.0
        self.soft = True
        self.thrown = False
        self.state = "air"
        self.say(b.greet_line(), secs=2.5)
        self.world.set_focus(self)
        self.world.wake_loop()

    def leave_balcony(self, say=True):
        """離開陽台：輕輕跳下去，落地後就能自由走動。"""
        b = self.balcony
        if b is None:
            return
        self.balcony = None
        self.goal = None
        self.state, self.vx, self.vy = "air", random.choice((-2.0, 2.0)), -6.0
        if b in self.world.balconies:                       # 陽台還在：往比較近的那一端跳出去，不要又落回陽台
            left, right = b.x - b.w / 2, b.x + b.w / 2
            tx = left - self.h * .3 if self.x - left < right - self.x else right + self.h * .3
            self.vx = max(-14.0, min(14.0, (tx - self.x) / (2 * 6 / GRAVITY)))
        self.soft, self.thrown = True, False
        self.next_think = time.perf_counter() + random.uniform(3, 6)
        if say:
            self.say(random.choice(["出去走走～", "下去囉！", "嘿咻！"]), secs=2)
        self.world.save_pets()
        self.world.wake_loop()

    def enter_edge(self, side):
        self.plat = self.plat_rect = None
        self.state = "edge"
        self.edge = side
        self.face = "right" if side == "left" else "left"
        self.goal = None
        self.peeking = False
        self.play(self.pack.idle_id, loop=True, sound=False)
        self.say(random.choice(["躲起來～", "（貼在邊邊）", "你看不到我～"]))

    def update_edge(self, dt):
        L, R = self.world.span()
        w = self.clip.w if self.clip else self.h * .8
        mx, my = win32.cursor_pos()
        near = abs(mx - self.x) < self.h * 1.1 and self.top - 80 < my < self.y + 40
        if near and not self.peeking:
            self.peeking = True
            now = time.perf_counter()
            if now > self.next_peek_line:
                self.next_peek_line = now + 12
                self.say(self.data.line("edge_peek") or "（偷看）", secs=2.5)
        elif not near:
            self.peeking = False
        show = .85 if self.peeking else .55                 # 露出多少身體
        tx = (L - w / 2 + w * show) if self.edge == "left" else (R + w / 2 - w * show)
        self.x += (tx - self.x) * min(1.0, .25 * dt)

    def margin(self):
        """離螢幕邊至少這麼遠，身體才不會跑出去。"""
        return self.h * .32

    def leave_edge(self):
        if self.state != "edge":
            return
        L, R = self.world.span()
        self.state = "idle"
        self.edge = None
        self.x = L + self.h * .45 if self.x < (L + R) / 2 else R - self.h * .45
        if self.world.floor_at(self.x, self.y) > self.y + 4:   # 貼在半空中：輕輕跳離牆面再落地
            self.state, self.soft, self.thrown = "air", True, False
            self.vx = 4.0 if self.face == "right" else -4.0
            self.vy = -5.0
            self.world.wake_loop()
            return
        self.goto(self.x + (self.h if self.face == "right" else -self.h))

    def hug_target(self):
        for o in self.world.pets:
            if (o is not self and o.state in ("idle", "act", "walk") and abs(o.x - self.x) < self.h * .3
                    and abs(o.y - self.y) < 6 and o.game is None):
                return o
        return None

    def hug(self, o):
        self.x = o.x + (self.h * .32 if self.x >= o.x else -self.h * .32)
        for p in (self, o):
            p.act("happy", "click")
            p.say(p.data.line("hug") or "抱抱～", secs=3)
            self.world.love.add(p, 2, "hug" if p is self else None)

    def knocked(self, vx):
        if self.state == "edge" or self.balcony is not None or self.game is not None:
            return
        self.state = "air"
        self.plat = None
        self.goal = None
        self.vx = vx * .8
        self.vy = -9
        self.soft = True
        self.angry_after_land = True
        self.say(self.data.line("bump") or "好痛！", secs=2)
        self.world.wake_loop()

    # ------------------------------------------------------------ 吃東西
    def can_eat(self):
        return self.state not in ("drag", "air", "edge") and not self.talking

    def touches(self, item):
        """食物碰到她的身體了沒。"""
        if self.state not in ("idle", "walk", "act") or self.talking or self.hidden or item.name not in self.foods:
            return False
        return abs(item.x - self.x) < self.h * .24 and self.top - 10 <= item.y <= self.y + 10

    def walk_reach(self):
        """走一次（一段走路動畫）能走多遠。"""
        wid = self.roles.pick("walk")
        if not wid:
            return 0.0
        c = self.world.cache.get((self.pack.id, wid, self.h))
        a, b, mult = c.moving if c and c.moving else (25, 95, 1.0)
        fps = c.fps if c else 12.0
        speed = self.pack.walk_speed * (self.h / 260) * self.world.walk_mult() * mult
        return speed * (b - a) / fps

    def seek_food(self, now):
        """閒下來時：食物在走一次的範圍內就走過去撿（碰到就會吃掉）。陽台上不會去撿。"""
        self.food_check = now + 1.0
        if self.balcony is not None:
            return False
        it = self.world.food_near(self, self.walk_reach() + self.h * .2)
        if it is None:
            return False
        it.tries[id(self)] = it.tries.get(id(self), 0) + 1
        if random.random() < .5:
            self.say(random.choice(["咦，有吃的！", "那是什麼～", "我看到了！"]), secs=1.5)
        self.walk("right" if it.x > self.x else "left")
        return True

    def eat(self, name, handed=False):
        from .items import food_action
        self.touch()
        self.goal = None
        self.state = "idle"
        aid = food_action(self.pack, name)
        if aid:
            self.state = "act"
            self.play(aid)
        else:
            self.act("eat_" + meal_period(), "eat", "happy")
        key = f"feed_{name}"
        line = self.data.line(key) if self.data.lines.get(key) else self.data.line("feed")
        self.say(line or "好吃～", secs=3)
        self.world.love.add(self, 4 if handed else 3, "feed")

    # ------------------------------------------------------------ 滑鼠
    def on_press(self, e):
        self.world.set_focus(self)
        if self.busy():                                     # 玩遊戲中：拎不起來
            self.press = None
            return
        self.press = (e.x_root, e.y_root)
        self.dragging = False
        self.grab = (e.x_root - self.x, e.y_root - self.y)
        self.trail = [(time.perf_counter(), e.x_root, e.y_root)]
        if self.state == "air":                             # 空中接住她
            self.touch()
            self.dragging = True
            self.drag_ang = max(-28, min(28, math.degrees(-self.theta)))
            self.state = "drag"
            self.vx = self.vy = self.theta = self.impact = 0.0
            self.play(self.drag_act, loop=True, sound=False)
            self.say(self.data.line("catch"))
            self.world.wake_loop()

    def on_motion(self, e):
        if not self.press:
            return
        if not self.dragging and math.hypot(e.x_root - self.press[0], e.y_root - self.press[1]) > 5:
            self.dragging = True
            self.touch()
            self.drag_t0 = time.perf_counter()
            self.next_state_line = 0.0
            self.edge = None
            self.plat = None
            self.balcony = None
            self.goal = None
            self.state = "drag"
            self.stop_sound()
            self.play(self.drag_act, loop=True, sound=False)
            self.say(self.data.line("drag"))
        if self.dragging:
            nx, ny = e.x_root - self.grab[0], e.y_root - self.grab[1]
            self.drag_ang = max(-28, min(28, self.drag_ang + (self.x - nx) * 0.35))
            self.x, self.y = nx, ny
            now = time.perf_counter()
            self.trail.append((now, e.x_root, e.y_root))
            self.trail = [p for p in self.trail if now - p[0] < 0.12]
            self.world.wake_loop()

    def on_release(self, e):
        if not self.press:
            return
        self.press = None
        if self.dragging:
            self.dragging = False
            t0, x0, y0 = self.trail[0]
            t1, x1, y1 = self.trail[-1]
            sec = max(1 / 60, t1 - t0)
            self.vx = max(-45, min(45, (x1 - x0) / sec / LOGIC_HZ * THROW))
            self.vy = max(-38, min(40, (y1 - y0) / sec / LOGIC_HZ * THROW))
            self.state = "air"
            self.thrown = True                              # 是你丟的：撞到螢幕邊會貼住
            self.soft = abs(self.vx) < 6 and abs(self.vy) < 6       # 輕輕放手：軟著陸、不會頭暈
            self.theta = math.radians(-self.drag_ang)
            self.drag_ang = 0.0
            if self.vy < -15:
                self.say(self.data.line("fly"))
            self.world.wake_loop()
            return
        self.click(e.x_root, e.y_root)

    def click(self, mx, my):
        if self.busy():
            return
        now = time.perf_counter()
        self.touch()
        if self.state == "sleep":
            return self.wake()
        if self.state == "edge":
            self.say(random.choice(["被抓到了！", "嘿嘿，出來了～"]))
            return self.leave_edge()
        self.clicks = [t for t in self.clicks if now - t < 4] + [now]
        if len(self.clicks) >= 6:
            self.clicks = []
            return self.act("angry", "surprised", line="annoyed")
        lx, ly = mx - self.x, my - self.y
        hx0, hy0, hx1, hy1 = (self.clip.region if self.clip else {}).get("head", (0, 0, 0, 0))
        if hx0 <= lx <= hx1 and hy0 <= ly <= hy1:
            self.act("click_head", "click", "happy", line="pat")
        else:
            self.act("click_body", "click", "surprised", line="pat")
        self.world.love.add(self, 1, "pat")

    def on_double(self, e):
        if self.busy():
            return
        self.touch()
        if self.state == "edge":
            return self.leave_edge()
        self.act("happy", "click", line="happy")

    def on_wheel(self, e):
        self.world.set_focus(self)
        if self.busy():
            return
        self.touch()
        if self.state in ("drag", "edge"):
            return
        if e.delta > 0:                                     # 往上滾：飛高高
            self.state = "air"
            self.thrown = True
            self.plat = None
            self.balcony = None
            self.vy = min(self.vy, 0) - 16
            if random.random() < .5:
                self.say(self.data.line("fly"))
        elif self.state == "air":                           # 空中往下滾：壓下去
            self.vy = max(self.vy, 0) + 20
        self.world.wake_loop()

    # ------------------------------------------------------------ 說話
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

    # ------------------------------------------------------------ 畫面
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
