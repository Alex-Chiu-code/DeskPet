"""桌寵的生活：待機時想做什麼、說話、睡覺、打招呼、陽台、抱抱、吃東西。"""
import random
import time


from .lines import festival_today, meal_period, period_now
from .lines import STUDY_POKE, time_line
from .pet_const import GRAVITY, SLEEP_AFTER


class LifeMixin:
    """由 Pet 組合使用；self 就是 Pet。"""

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

    def touch(self):
        self.last_touch = time.perf_counter()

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

    def can_eat(self):
        return self.state not in ("drag", "air", "edge") and not self.talking

    def touches(self, item):
        """食物碰到她的身體了沒。"""
        if (self.state not in ("idle", "walk", "act") or self.talking or self.hidden or self.game is not None
                or item.name not in self.foods):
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
