"""桌寵的移動：走路、跳躍、空中物理、落地、站在視窗上、貼邊、被撞飛。"""
import math
import random
import time


from . import win32
from .pet_const import GRAVITY, LOGIC_HZ


class MotionMixin:
    """由 Pet 組合使用；self 就是 Pet。"""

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

    def try_climb(self):
        """跳到附近的視窗上面。"""
        self.world.platforms.refresh(force=True)            # 平常待機不列舉視窗，要跳之前才看一次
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
        self.edge_moving = abs(tx - self.x) > .5            # 還在探頭／縮回：主迴圈要跑快一點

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
