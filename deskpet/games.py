"""小遊戲：在她旁邊浮出可以直接點的選項，倒數揭曉，輸贏有反應動畫，可以連續玩好幾局並記分。

猜拳、猜糖果、比大小是互動式的；今日運勢、今天吃什麼是一句話就回答的。
"""
import datetime
import hashlib
import random

from .economy import MAX_BB, RAKE, fmt
from .ui.choices import Chip, ChoiceSet

HANDS = {"rock": ("✊", "石頭"), "scissors": ("✌", "剪刀"), "paper": ("✋", "布")}
BEATS = {"rock": "scissors", "scissors": "paper", "paper": "rock"}
DICE = "⚀⚁⚂⚃⚄⚅"
FORTUNES = [
    ("大吉", "今天做什麼都順利！", "happy"),
    ("中吉", "會有小小的好事發生喔", "happy"),
    ("小吉", "平平穩穩，也是一種幸福", "click"),
    ("吉", "保持笑容，好運就會來", "click"),
    ("末吉", "慢慢來，晚一點會變好", "think"),
    ("凶", "今天小心一點……我會陪著你的", "surprised"),
]
LUCKY = ["紅色", "藍色", "黃色", "綠色", "紫色", "粉紅色", "白色", "橘色"]
DEFAULT_FOODS = ["拉麵", "便當", "滷肉飯", "牛肉麵", "壽司", "咖哩飯", "義大利麵", "水餃", "炒飯", "麥當勞",
                 "火鍋", "鹹酥雞", "披薩", "粥", "三明治", "沙拉"]


class Game:
    """一場遊戲（可以好幾局）。子類別實作 round()。"""
    NAME = "遊戲"

    def __init__(self, world, pet):
        self.world, self.pet = world, pet
        self.score = [0, 0]                  # [你, 她]
        self.rounds = 0
        self.alive = True
        self.bet = 0.0                       # 這局的賭注
        self.net = 0.0                       # 這場輸贏多少 token
        self.shown = []                      # 揭曉用的大圖示

    # ---------- 流程
    def start(self):
        p = self.pet
        if p.state in ("drag", "air"):
            p.say("等我落地再玩～", secs=2)
            return
        if getattr(p, "game", None):
            p.game.end(quiet=True)
        if not self.can_play():
            return self.no_money()
        if p.state == "edge":
            p.leave_edge()
        p.touch()
        p.game = self
        p.goal = None
        p.idle()
        self.round()

    # ---------- 下注
    def round(self):
        self.bet_phase(self.play_round)

    def can_play(self):
        """資產不到 1 BB 就不能玩。"""
        eco = self.world.eco
        return eco.balance >= eco.bb()

    def no_money(self):
        eco = self.world.eco
        self.pet.say(f"資產不到 1 BB 不能玩喔～\n（有 {fmt(eco.balance)}，BB 是 {fmt(eco.bb())}）\n先去掛機賺一點再來！",
                     secs=5)

    def bet_phase(self, then):
        """每局開始前下注：基本注 BB＝目前顯卡 10 秒的產出；加注、翻倍、押到上限。
        一局最多押 100 BB，也不能超過全部資產；資產不到 1 BB 就不能開局。"""
        eco = self.world.eco
        bal, bb = eco.balance, eco.bb()
        if bal < bb:
            self.no_money()
            return self.end(quiet=True)
        cap = min(bal, bb * MAX_BB)
        self.bet = max(bb, min(cap, self.bet or bb))

        def pick(k):
            if k == "go":
                return then()
            if k == "up":
                self.bet = min(cap, self.bet + bb)
            elif k == "x2":
                self.bet = min(cap, self.bet * 2)
            elif k == "max":
                self.bet = cap
            self.bet_phase(then)

        opts = [("go", "✅", f"下注 {fmt(self.bet)}")]
        if self.bet < cap:
            opts += [("up", "➕", f"加注 +{fmt(bb)}"), ("x2", "✖", "翻倍"),
                     ("max", "💰", "全下" if cap >= bal else f"押上限 {MAX_BB} BB")]
        self.ask(f"這局押多少？\n資產 {fmt(bal)}・BB {fmt(bb)}・上限 {fmt(bb * MAX_BB)}", opts, pick)

    def settle(self, outcome):
        """一選完就結算（不等動畫），回傳要顯示的輸贏文字。outcome 是她的角度。"""
        b, eco = self.bet, self.world.eco
        if b <= 0:
            return ""
        if outcome == "lose":
            win = b * (1 - RAKE)                    # 抽水 5%
            eco.earn(win, "bet_won")
            eco.d["rake"] = eco.d.get("rake", 0.0) + b * RAKE
            self.net += win
            eco.save(force=True)
            return f"\n💠 你贏了 +{fmt(win)}（抽水 {fmt(b * RAKE)}）"
        if outcome == "win":
            paid = min(b, eco.balance)
            eco.pay(paid, "bet_lost")
            self.net -= paid
            eco.save(force=True)
            return f"\n💠 −{fmt(paid)}（剩 {fmt(eco.balance)}）"
        return "\n💠 平手，籌碼退回"

    def ask(self, text, options, on_pick, layout="column"):
        if not self.ok():
            return
        self.pet.say(text, secs=20)
        ChoiceSet(self.world, self.pet, options, on_pick, layout, timeout=20, on_cancel=self.cancelled)

    def ok(self):
        p = self.pet
        if not self.alive:
            return False
        if p not in self.world.pets or p.state in ("drag", "air", "edge") or p.hidden:
            self.end(quiet=True)
            return False
        return True

    def later(self, ms, fn):
        self.world.root.after(ms, lambda: self.ok() and fn())

    def again(self):
        if not self.can_play():
            self.no_money()
            return self.later(5000, self.end)
        self.ask(f"你 {self.score[0]} : {self.score[1]} 我\n再一局？",
                 [("again", "🔁", "再一局"), ("stop", "👋", "不玩了")],
                 lambda k: self.round() if k == "again" else self.end())

    def cancelled(self, timeout):
        if self.alive and self.pet in self.world.pets and self.pet.state not in ("drag", "air"):
            self.pet.say("你不理我了啦……" if timeout else "不玩了嗎……", secs=3)
        self.end(quiet=True)

    def end(self, quiet=False):
        if not self.alive:
            return
        self.alive = False
        self.clear_shown()
        p = self.pet
        if getattr(p, "game", None) is self:
            p.game = None
        if not quiet and self.rounds and p in self.world.pets:
            a, b = self.score
            tail = "你好強！" if a > b else "嘿嘿，我贏了～" if b > a else "平分秋色！"
            money = "" if not self.net else (f"\n這場你贏了 {fmt(self.net)} token" if self.net > 0
                                             else f"\n這場你輸了 {fmt(-self.net)} token")
            p.say(f"{self.NAME}結束！你 {a} : {b} 我\n{tail}{money}", secs=6)

    # ---------- 揭曉
    def show(self, emoji, label, side, ms=3200):
        """在她左邊／右邊浮出一個大圖示（滑鼠穿透），過一陣子自己消失。"""
        p = self.pet
        kk = max(.9, min(1.3, p.h / 220))
        ch = Chip(self.world, p.theme, emoji, label, kk, on_click=None, big=True)
        w, h = ch.size
        work = self.world.monitor_work(self.world.monitor_index(p.x, p.y))
        x = p.x + (p.h * .3 + w / 2 + 6) * (-1 if side == "left" else 1)
        x = max(work[0] + w / 2, min(work[2] - w / 2, x))
        ch.place(x, p.y - p.h * .55)
        self.shown.append(ch)
        self.world.root.after(ms, lambda: self._drop_shown(ch))
        return ch

    def _drop_shown(self, ch):
        if ch in self.shown:
            self.shown.remove(ch)
            ch.destroy()

    def clear_shown(self):
        for ch in list(self.shown):
            self._drop_shown(ch)

    def react(self, outcome, text=None):
        """outcome 是從她的角度：win / lose / draw。"""
        p = self.pet
        self.rounds += 1
        if outcome == "win":
            self.score[1] += 1
            role, key, fallback = ("happy", "click"), "rps_win", "我贏了！"
        elif outcome == "lose":
            self.score[0] += 1
            role, key, fallback = ("angry", "surprised"), "rps_lose", "嗚……你贏了"
        else:
            role, key, fallback = ("click", "happy"), "rps_draw", "平手！"
        p.act(*role)
        line = p.data.own(key) or fallback
        p.say(f"{text}\n{line}" if text else line, secs=4)
        self.world.love.add(p, 2, "game")
        self.later(2600, self.again)


class RPS(Game):
    NAME = "猜拳"

    def play_round(self):
        first = self.rounds == 0
        self.ask("猜拳！你要出什麼？" if first else "再來！出什麼？",
                 [(k, e, n) for k, (e, n) in HANDS.items()], self.reveal)

    def reveal(self, mine):
        hers = random.choice(list(HANDS))
        outcome = "draw" if mine == hers else ("win" if BEATS[hers] == mine else "lose")
        money = self.settle(outcome)
        p = self.pet
        p.say("剪刀……", secs=1)
        self.later(550, lambda: p.say("石頭……", secs=1))

        def go():
            p.say("布！", secs=1)
            self.show(HANDS[mine][0], "你", "left")
            self.show(HANDS[hers][0], p.data.name, "right")
            self.later(700, lambda: self.react(outcome, f"你出{HANDS[mine][1]}，我出{HANDS[hers][1]}{money}"))
        self.later(1100, go)


class Candy(Game):
    NAME = "猜糖果"

    def play_round(self):
        p = self.pet
        magic = [a for a in p.pack.actions if "魔术" in a or "变鸽子" in a]
        if magic:                                     # 用變魔術的動作來藏糖果
            p.state = "act"
            p.play(random.choice(magic), sound=False)
        else:
            p.act("think", "idle_extra")
        self.ask("糖果藏好了～\n在哪隻手呢？", [("left", "👈", "左手"), ("right", "👉", "右手")], self.reveal,
                 layout="sides")

    def reveal(self, hand):
        real = random.choice(("left", "right"))
        money = self.settle("lose" if hand == real else "win")
        self.pet.idle()
        self.show("🍬", "在這裡！", real)
        self.show("✋", "", "right" if real == "left" else "left", ms=2200)
        side = "左" if real == "left" else "右"
        if hand == real:
            self.later(500, lambda: self.react("lose", f"被你猜中了！在{side}手{money}"))
        else:
            self.later(500, lambda: self.react("win", f"嘿嘿～在{side}手啦{money}"))


class Dice(Game):
    NAME = "比大小"

    def play_round(self):
        self.ask("來比大小！你先擲～" if self.rounds == 0 else "換你擲囉～", [("roll", "🎲", "擲骰子")], self.roll)

    def spin(self, ch, label, value, steps, then, i=0):
        """骰子轉一轉再停下來。"""
        if not self.ok() or ch not in self.shown:
            return
        if i < steps:
            ch.set(random.choice(DICE), label)
            self.world.root.after(70 + i * 8, lambda: self.spin(ch, label, value, steps, then, i + 1))
        else:
            ch.set(DICE[value - 1], f"{label} {value} 點")
            then()

    def roll(self, _):
        p = self.pet
        you, her = random.randint(1, 6), random.randint(1, 6)
        outcome = "draw" if you == her else ("win" if her > you else "lose")
        money = self.settle(outcome)
        mine = self.show("🎲", "你", "left", ms=6500)

        def her_turn():
            p.say("換我！", secs=2)
            shake = [a for a in p.pack.actions if "骰" in a]
            if shake:                                 # 小克有搖骰盅的動作
                p.state = "act"
                p.play(shake[0], sound=False)
            hers = self.show("🎲", p.data.name, "right", ms=5000)
            self.spin(hers, p.data.name, her, 14, lambda: self.later(400, result))

        def result():
            p.idle()
            self.react(outcome, f"你 {you} 點，我 {her} 點{money}")
        self.spin(mine, "你", you, 10, lambda: self.later(500, her_turn))


GAMES = {"rps": RPS, "candy": Candy, "dice": Dice}


def play(world, pet, kind):
    if world.paused():
        return
    GAMES[kind](world, pet).start()


# ---------------------------------------------------------------- 一句話的
def fortune(world, pet):
    """同一天、同一隻，結果固定。"""
    seed = f"{datetime.date.today().isoformat()}|{pet.pack.id}"
    h = int(hashlib.md5(seed.encode()).hexdigest(), 16)
    name, text, role = FORTUNES[h % len(FORTUNES)]
    color = LUCKY[(h // 7) % len(LUCKY)]
    pet.act(role, "click")
    pet.say(f"今日運勢：{name}\n{text}\n幸運色：{color}", secs=7)
    world.love.add(pet, 1, "game")


def what_to_eat(world, pet):
    foods = world.settings.get("foods") or DEFAULT_FOODS
    pet.act("happy", "click")
    pet.say(f"今天吃……「{random.choice(foods)}」怎麼樣？", secs=5)
