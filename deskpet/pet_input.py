"""桌寵的滑鼠互動：點擊、拖曳、丟擲、滾輪；玩遊戲中鎖定。"""
import math
import random
import time


from .pet_const import LOGIC_HZ, THROW


class InputMixin:
    """由 Pet 組合使用；self 就是 Pet。"""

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

    def on_press(self, e):
        self.world.set_focus(self)
        if self.world.chips:                                # 點了角色（她會浮到前面）：遊戲選項再疊回最上層
            self.world.root.after(1, self.world.restack)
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
            self.world.nudge()                      # 不是每個滑鼠事件都重畫：照 FPS 設定的節奏畫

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
