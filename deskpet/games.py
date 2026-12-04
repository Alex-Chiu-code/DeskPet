"""小遊戲：在她旁邊浮出可以直接點的選項，倒數揭曉，輸贏有反應動畫，可以連續玩好幾局並記分。

猜拳、猜糖果、比大小、骰寶、高低牌、寵物賽跑是互動式的；今日運勢、今天吃什麼是一句話就回答的。
猜拳、猜糖果、比大小：贏家抽水 5%。骰寶、高低牌、賽跑：賠率本身就含莊家優勢，不另外抽水。
"""
import datetime
import hashlib
import math
import random
import time

from .config import SIZES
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
    locked = False                           # True：連右鍵選單都不給開（例如賽跑中）

    def __init__(self, world, pet):
        self.world, self.pet = world, pet
        self.score = [0, 0]                  # [你, 她]
        self.rounds = 0
        self.alive = True
        self.bet = 0.0                       # 這局的賭注
        self.net = 0.0                       # 這場輸贏多少 token
        self.shown = []                      # 揭曉用的大圖示
        self.choice = None                   # 現在浮著的選項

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

        opts = [("go", "💠", f"下注 {fmt(self.bet)}", "primary")]
        if self.bet < cap:
            opts += [("up", "➕", f"加 1 BB（+{fmt(bb)}）"), ("x2", "⏫", f"翻倍（{fmt(min(cap, self.bet * 2))}）"),
                     ("max", "💰", f"全下（{fmt(cap)}）" if cap >= bal else f"押上限（{fmt(cap)}）")]
        self.ask(f"這局押多少？\n💠 資產 {fmt(bal)}\n1 BB＝{fmt(bb)}・一局最多 {MAX_BB} BB\n（點旁邊取消）",
                 opts, pick)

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

    def payout(self, ret):
        """照「拿回多少」結算（賠率自帶莊家優勢的遊戲用，不另外抽水）。ret＝0 就是輸光。
        回傳 (她的角度的結果, 要顯示的文字)。"""
        b, eco = self.bet, self.world.eco
        net = ret - b
        if net > 1e-9:
            eco.earn(net, "bet_won")
            self.net += net
            eco.save(force=True)
            return "lose", f"\n💠 你贏了 +{fmt(net)}"
        if net < -1e-9:
            paid = min(-net, eco.balance)
            eco.pay(paid, "bet_lost")
            self.net -= paid
            eco.save(force=True)
            return "win", f"\n💠 −{fmt(paid)}（剩 {fmt(eco.balance)}）"
        return "draw", "\n💠 籌碼退回"

    def ask(self, text, options, on_pick, layout="column"):
        if not self.ok():
            return
        self.pet.say(text, secs=20)
        self.prompt = text
        if self.choice is not None:
            self.choice.close()
        self.choice = ChoiceSet(self.world, self.pet, options, lambda k: self.alive and on_pick(k), layout,
                                timeout=20, on_cancel=lambda t: self.alive and self.cancelled(t))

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
        if self.choice is not None and self.choice.alive:   # 遊戲結束：還浮著的選項一起收掉
            self.choice.close()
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
    def free_side(self):
        """選項（一直排）不會出現的那一邊：選項往空間大的一邊排，圖示就放另一邊。"""
        p = self.pet
        work = self.world.monitor_work(self.world.monitor_index(p.x, p.y))
        return "left" if p.x < (work[0] + work[2]) / 2 else "right"

    def show(self, emoji, label, side, ms=3200, theme=None, slot=0):
        """在她左邊／右邊浮出一個大圖示（滑鼠穿透），過一陣子自己消失。slot＝往外再排第幾個。"""
        p = self.pet
        kk = max(.9, min(1.3, p.h / 220))
        ch = Chip(self.world, theme or p.theme, emoji, label, kk, on_click=None, big=True)
        w, h = ch.size
        work = self.world.monitor_work(self.world.monitor_index(p.x, p.y))
        x = p.x + (p.h * .3 + w / 2 + 6 + slot * (w + 8)) * (-1 if side == "left" else 1)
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

    def react(self, outcome, text=None, anim=True):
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
        if anim:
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


class SicBo(Game):
    """骰寶：三顆骰子。大／小（豹子通殺）賠 1 倍、押點數出現幾顆賠幾倍、任意豹子賠 30 倍。"""
    NAME = "骰寶"
    BETS = {"big": "大", "small": "小", "triple": "豹子"}

    def play_round(self):
        self.ask("骰寶！押什麼？\n三顆加起來 11～17 是大、4～10 是小\n（三顆一樣是豹子，大小都算輸）",
                 [("big", "🔺", "大 ×2"), ("small", "🔻", "小 ×2"), ("num", "🎯", "押點數"),
                  ("triple", "🐆", "豹子 ×31")], self.pick)

    def pick(self, k):
        if k == "num":
            return self.ask("押哪個點數？\n出現 1 顆 ×2、2 顆 ×3、3 顆 ×4",
                            [(str(i), "", f"{DICE[i - 1]} {i} 點") for i in range(1, 7)],
                            lambda n: self.shake(int(n)))
        self.shake(k)

    @staticmethod
    def returns(kind, dice):
        """押 1 拿回幾倍（含本金）。"""
        s, triple = sum(dice), dice[0] == dice[1] == dice[2]
        if kind == "big":
            return 2 if s >= 11 and not triple else 0
        if kind == "small":
            return 2 if s <= 10 and not triple else 0
        if kind == "triple":
            return 31 if triple else 0
        n = dice.count(kind)
        return 1 + n if n else 0

    def shake(self, kind):
        p = self.pet
        dice = [random.randint(1, 6) for _ in range(3)]
        outcome, money = self.payout(self.bet * self.returns(kind, dice))
        what = self.BETS.get(kind) or f"{kind} 點"
        p.say(f"你押「{what}」！\n搖～搖～搖～", secs=3)
        shake = [a for a in p.pack.actions if "骰" in a]
        if shake:                                     # 小克有搖骰盅的動作
            p.state = "act"
            p.play(shake[0], sound=False)
        else:
            p.act("think", "idle_extra")
        ch = self.show("🎲🎲🎲", "骰寶", self.free_side(), ms=8000)

        def spin(i=0):
            if not self.ok() or ch not in self.shown:
                return
            if i < 16:
                ch.set("".join(random.choice(DICE) for _ in range(3)), "骰寶")
                return self.world.root.after(70 + i * 9, lambda: spin(i + 1))
            s = sum(dice)
            tag = "豹子！" if dice[0] == dice[1] == dice[2] else ("大" if s >= 11 else "小")
            ch.set("".join(DICE[d - 1] for d in dice), f"{s} 點 {tag}")
            self.later(700, lambda: (p.idle(), self.react(outcome, f"{' '.join(map(str, dice))}，共 {s} 點，{tag}"
                                                                   f"\n你押「{what}」{money}")))
        self.world.root.after(600, spin)


RANKS = "A 2 3 4 5 6 7 8 9 10 J Q K".split()
SUITS = "♠♥♦♣"
HILO_EDGE = .95            # 賠率打 95 折＝莊家優勢


def hilo_return(k):
    """下一張有 k 種點數會贏（一樣大算平手、彩金不變）：猜對時彩金變成幾倍。"""
    return HILO_EDGE * 12 / k if k else 0.0


class HiLo(Game):
    """高低牌：猜下一張比這張大還是小。猜對彩金乘上賠率，可以一直猜下去，也可以隨時收手；猜錯就沒了。"""
    NAME = "高低牌"

    def __init__(self, world, pet):
        super().__init__(world, pet)
        self.pot = 0.0
        self.steps = 0
        self.card = None
        self.card_chip = None

    def play_round(self):
        eco = self.world.eco
        self.bet = min(self.bet, eco.balance)
        eco.pay(self.bet, "bet_lost")                 # 先收下注，收手時再把彩金還你
        eco.save(force=True)
        self.net -= self.bet
        self.pot, self.steps = self.bet, 0
        self.deal(None, self.draw())

    def card_theme(self):
        """牌：白底黑字（不管她的泡泡是什麼顏色都看得清楚）。"""
        return {**self.pet.theme, "fill": (255, 255, 255), "text": (25, 25, 25)}

    @staticmethod
    def draw():
        r = random.randint(1, 13)
        return r, random.choice(SUITS) + RANKS[r - 1]

    def deal(self, text, card):
        self.card = card
        if self.card_chip is not None:
            self._drop_shown(self.card_chip)
        self.card_chip = self.show(card[1], "這張", self.free_side(), ms=600000, theme=self.card_theme())
        r = card[0]
        opts = []
        for key, emo, name, k in (("hi", "⬆", "比它大", 13 - r), ("lo", "⬇", "比它小", r - 1)):
            m = hilo_return(k)
            if m >= 1.1:                              # 幾乎穩贏的那邊賠率不到 1.1，不開放
                opts.append((key, emo, f"{name} ×{m:.2f}"))
        opts.append(("swap", "🔄", "換一張"))
        if self.steps:
            opts.append(("cash", "💰", f"收手，拿 {fmt(self.pot)}"))
        head = f"{text}\n" if text else ""
        self.ask(f"{head}這張是 {card[1]}，下一張會比它大還是小？\n（一樣大算平手）彩金 {fmt(self.pot)}",
                 opts, self.guess)

    def guess(self, k):
        if k == "swap":
            return self.deal("換一張～", self.draw())
        if k == "cash":
            return self.cash_out()
        r = self.card[0]
        m = hilo_return(13 - r if k == "hi" else r - 1)
        nxt = self.draw()
        self.pet.say("下一張是……", secs=2)
        self.later(800, lambda: self.show(nxt[1], "下一張", self.free_side(), ms=1500, theme=self.card_theme(), slot=1))
        if nxt[0] == r:
            return self.later(2000, lambda: self.deal(f"{nxt[1]}，一樣大！平手，彩金留著", nxt))
        if (nxt[0] > r) == (k == "hi"):
            self.pot *= m
            self.steps += 1
            return self.later(2000, lambda: self.deal(f"{nxt[1]}，猜對了！彩金變成 {fmt(self.pot)}", nxt))
        lost, self.pot = self.bet, 0.0
        self.later(1800, lambda: self.react("win", f"{nxt[1]}……猜錯了\n💠 −{fmt(lost)}（剩 {fmt(self.world.eco.balance)}）"))

    def cash_out(self, quiet=False):
        pot, self.pot = self.pot, 0.0
        if pot <= 0:
            return
        eco = self.world.eco
        eco.earn(pot, "bet_won")
        eco.save(force=True)
        self.net += pot
        if quiet:
            return
        gain = pot - self.bet
        self.react("lose" if gain > 0 else "draw", f"收手！拿回 {fmt(pot)}\n💠 這局 {'+' if gain >= 0 else '−'}{fmt(abs(gain))}")

    def end(self, quiet=False):
        if self.alive and self.pot > 0:               # 中途不玩了：彩金照樣給你
            self.cash_out(quiet=True)
        super().end(quiet)


RACE_SECS = 9.0            # 平均速度跑完全程大約幾秒
RACE_EDGE = .95            # 賠率打 95 折＝莊家優勢
RACE_N = 4                 # 固定幾隻參賽（場上不夠就臨時請人來湊）
RACE_DT = 1 / 60
RACE_SPREAD = 2.0          # 第一名到最後一名最多差幾秒
RACE_TAU = .3              # 換段時速度大約幾秒內變過去（不要突然加速、煞車）


def _race_curve(speeds):
    """照每一段的速度倍率模擬一次（含起跑加速、平順換段），回傳每 RACE_DT 秒的位置（0～1）和到終點的時間。"""
    K = len(speeds)
    base = 1 / RACE_SECS
    a = 1 - math.exp(-RACE_DT / RACE_TAU)
    d, v, out = 0.0, 0.0, [0.0]
    while d < 1:
        target = speeds[min(K - 1, int(d * K))] * base
        v += (target - v) * a
        prev, d = d, d + v * RACE_DT
        out.append(min(d, 1.0))
        if d >= 1:
            t = (len(out) - 2 + (1 - prev) / (d - prev)) * RACE_DT
            return out, t
    return out, len(out) * RACE_DT


def race_plan(n, rng=random):
    """產生一場比賽：每隻在每段的速度先抽好；第一名到最後一名的差距壓在 2 秒內（名次不變）；
    領先者沒換過兩次就整組重抽（這個條件對每隻都一樣，所以每隻贏的機率還是相同）。
    回傳 (curves, warps, finish_times)：第 i 隻在 t 秒的位置＝curve_i(t / warp_i)。"""
    for _ in range(80):
        K = rng.randint(5, 7)
        sims = [_race_curve([rng.uniform(.7, 1.3) for _ in range(K)]) for _ in range(n)]
        T = [t for _, t in sims]
        lo, hi = min(T), max(T)
        spread = min(hi - lo, RACE_SPREAD)
        T2 = [lo + (t - lo) * (spread / (hi - lo) if hi > lo else 0) for t in T]
        warps = [t2 / t for t2, t in zip(T2, T)]
        curves = [c for c, _ in sims]
        changes, leader, t = 0, None, 1.0
        while t < lo:
            pos = [race_pos(curves[i], warps[i], t) for i in range(n)]
            best = max(range(n), key=pos.__getitem__)
            if leader is not None and best != leader:
                changes += 1
            leader = best
            t += .1
        if changes >= 2 or n < 2:
            break
    return curves, warps, T2


def race_pos(curve, warp, t):
    x = t / warp / RACE_DT
    i = int(x)
    if i >= len(curve) - 1:
        return 1.0
    return curve[i] + (curve[i + 1] - curve[i]) * (x - i)


class Race(Game):
    """寵物賽跑：固定 4 隻（先找場上的角色，陽台上的也算；不夠才臨時請人來湊），押誰第一。
    賠率＝參賽數 × 0.95（每隻贏的機率一樣）。
    下注後全體傳送到螢幕左邊、縮成「小」（原本就是特小的維持特小），往右跑。
    從傳送到跑完都不能互動（只能按「跳過」）。跑完大家先待在終點；「再跑一場」用同一批選手，
    不玩了才把每隻放回賽跑前的位置、陽台和大小，臨時來的回去。"""
    NAME = "寵物賽跑"

    def __init__(self, world, pet):
        super().__init__(world, pet)
        self.runners, self.guests = [], []
        self.wids = {}
        self.layout = {}                              # 賽跑前的布置：結束時照原樣放回去
        self.chips = []
        self.running = False
        self.racing = False                           # 傳送到跑完：完全鎖住
        self.skipping = False
        self.lane = None

    @property
    def locked(self):
        return self.racing

    # ---------- 選手
    def gather(self):
        w, host = self.world, self.pet
        mon = w.monitor_index(host.x, host.y)
        others = [p for p in w.pets if p is not host and p.game is None and not p.hidden and p.state != "drag"
                  and not p.guest]           # 上一場臨時來、正要回去的不算
        random.shuffle(others)
        rs = others[:RACE_N - 1]
        need = RACE_N - 1 - len(rs)
        if need > 0:
            cands = [k for k in w.packs if w.find(k) is None and k != host.pack.id]
            random.shuffle(cands)
            for pid in cands[:need]:
                g = w.add_pet(pid, mon, guest=True)
                if g is not None and g not in rs and g is not host:
                    g.greet_pending = False
                    rs.append(g)
                    self.guests.append(g)
        rs.append(host)                               # 她跑最前面那條（貼著地面）
        for p in rs:
            p.game = self
            p.goal = None
        self.runners = rs

    def race_h(self):
        """賽跑用的大小：特小維持特小，其他一律用小。"""
        return min(self.world.sprite_h, SIZES["小"])

    def line_up(self):
        w = self.world
        host = self.pet
        mon = w.monitor_index(host.x, host.y)
        work = w.monitor_work(mon)
        h = self.race_h()
        n = len(self.runners)
        gap = h * .42                                 # 每條跑道錯開，至少每隻的頭都看得到
        ys = [work[3] - gap * (n - 1 - i) for i in range(n)]
        self.lane = (work[0] + h * .45, work[2] - h * .45, ys)
        for p, y in zip(self.runners, ys):
            if p not in self.layout and not p.guest:
                self.layout[p] = (p.x, p.y, p.h, p.balcony, p.face)
            if p.h != h:
                p.set_size(h)
            p.plat = p.edge = p.balcony = None
            p.state = "race"
            p.vx = p.vy = p.theta = 0.0
            p.x, p.y = self.lane[0], y
            p.face = "right"
            p.race_frame = None
            p.play(p.pack.idle_id, loop=True, sound=False)
            self.wids[p] = p.roles.pick("walk") or p.pack.idle_id
            w.cache.request(p.pack.id, self.wids[p], p.h)
        w.restack()
        w.wake_loop()

    def ready(self):
        c = self.world.cache
        return all(c.get((p.pack.id, self.wids[p], p.h)) is not None and c.get(p.idle_key()) is not None
                   for p in self.runners)

    def stop(self):
        """跑完（或中止）：停止計時、收掉旗子和跳過鈕、解除鎖定；選手先停在原地。"""
        w = self.world
        for p in self.runners:
            p.race_frame = None
            if p in w.pets and p.state == "race":
                p.play(p.pack.idle_id, loop=True, sound=False)
        self.racing = self.running = False
        if self in w.tickers:
            w.tickers.remove(self)
        for ch in self.chips:
            ch.destroy()
        self.chips = []
        w.wake_loop()

    def restore(self):
        """不玩了：每隻放回賽跑前的位置、陽台、大小；臨時來的請回去。"""
        w = self.world
        self.stop()
        for p in self.runners:
            if p not in w.pets:
                continue
            if p is not self.pet:
                p.game = None
            if p.guest:
                continue
            old = self.layout.get(p)
            if old is None:
                if p.state == "race":
                    p.state, p.vx, p.vy, p.soft = "air", 0.0, 0.0, True
                continue
            x, y, h, balcony, face = old
            if p.h != h:
                p.set_size(h)
            p.x, p.y, p.face = x, y, face
            p.vx = p.vy = 0.0
            p.plat = p.edge = None
            p.goal = None
            if balcony is not None and balcony in w.balconies:
                p.balcony = balcony
                p.state = "idle"
                p.idle()
            else:
                p.balcony = None
                p.state, p.soft, p.thrown = "air", True, False      # 原本站在視窗上或地上：輕輕落回去
        for g in self.guests:
            if g in w.pets:
                g.game = None
                w.remove_pet(g)
        self.runners, self.guests, self.layout = [], [], {}
        w.restack()
        w.save_pets()
        w.wake_loop()

    def ok(self):
        if self.alive and any(p not in self.world.pets or p.hidden for p in self.runners):
            self.end(quiet=True)
            return False
        return super().ok()

    # ---------- 流程
    def round(self):
        if not self.runners:                          # 再跑一場：同一批選手
            self.gather()
        if len(self.runners) < 2:
            self.pet.say("人不夠，跑不起來……", secs=3)
            return self.end(quiet=True)
        self.bet_phase(self.play_round)

    def play_round(self):
        n = len(self.runners)
        m = n * RACE_EDGE
        names = "、".join(p.data.name for p in self.runners)
        self.ask(f"選手：{names}\n押誰第一？（押中 ×{m:.2f}）",
                 [(str(i), "🏃", f"{p.data.name} ×{m:.2f}") for i, p in enumerate(self.runners)], self.go)

    def go(self, k):
        pick = self.runners[int(k)]
        n = len(self.runners)
        self.curves, self.warps, T = race_plan(n)
        self.win_i = min(range(n), key=T.__getitem__)
        self.t_end = max(T)
        self.outcome, self.money = self.payout(self.bet * n * RACE_EDGE if self.runners[self.win_i] is pick else 0)
        self.pick = pick
        self.skipping = False
        self.racing = True
        self.line_up()                                # 下注後全體傳送到起點
        x0, x1, ys = self.lane
        kk = max(.9, min(1.3, self.race_h() / 220))
        flag = Chip(self.world, self.pet.theme, "🏁", "終點", kk)
        flag.place(x1, ys[0] - self.race_h() * 1.05)
        skip = Chip(self.world, self.pet.theme, "⏩", "跳過", kk, on_click=self.skip)
        skip.place((x0 + x1) / 2, ys[0] - self.race_h() * 1.05)
        self.chips = [flag, skip]
        self.pet.say(f"你押 {pick.data.name}！\n各就各位……", secs=3)
        self.wait(lambda: (self.pet.say("預備……", secs=1.5), self.later(1200, self.start_run)))

    def wait(self, then, tries=0):
        if not self.ok():
            return
        if self.ready() or tries > 75:                # 走路動畫都載好了（最多等 15 秒）
            return then()
        self.world.root.after(200, lambda: self.wait(then, tries + 1))

    def start_run(self):
        self.pet.say("開跑！", secs=1.5)
        now = time.perf_counter()
        self.t0, self.last = now, now
        if self.skipping:                             # 還沒開跑就按了跳過
            self.t0 = now - self.t_end - .05
        self.phase = [0.0] * len(self.runners)
        self.leader = None
        self.next_cheer = now + 1.5
        self.running = True
        for p in self.runners:
            p.play(self.wids[p], loop=True, flip=p.pack.actions[self.wids[p]].facing != "right", sound=False)
        self.world.tickers.append(self)
        self.world.wake_loop()

    def skip(self):
        self.skipping = True
        if self.running:
            self.t0 = time.perf_counter() - self.t_end - .05

    def tick(self, now):
        if not self.running or not self.ok():
            return
        t = now - self.t0
        dt = max(0.0, now - self.last)
        self.last = now
        x0, x1, _ = self.lane
        D = x1 - x0
        pos = []
        for i, p in enumerate(self.runners):
            d = race_pos(self.curves[i], self.warps[i], t)
            pos.append(d)
            p.x = x0 + d * D
            c, wid = p.clip, self.wids[p]
            if d >= 1:
                if p.race_frame is not None or p.clip_act == wid:
                    p.race_frame = None
                    p.play(p.pack.idle_id, loop=True, sound=False)
                continue
            if c is None or p.clip_act != wid:
                continue
            a, b, mult = c.moving if c.moving else (0, len(c.frames), 1.0)
            v = (race_pos(self.curves[i], self.warps[i], t + .05) - d) / .05 * D      # 現在的速度（像素／秒）
            natural = max(1.0, p.pack.walk_speed * (p.h / 260) * mult)             # 這個走路動畫原本的步伐速度
            self.phase[i] += min(3.0, max(.6, v / natural)) * c.fps * dt            # 跑越快腳踩越快
            p.race_frame = a + int(self.phase[i]) % max(1, b - a)
        if t > 1 and now >= self.next_cheer:
            best = max(range(len(pos)), key=pos.__getitem__)
            if self.leader is not None and best != self.leader and pos[best] < .97:
                self.runners[best].say(random.choice(["超車！", "我領先啦～", "讓開讓開！", "嘿嘿，追上了"]), secs=1.4)
                self.next_cheer = now + 1.2
            self.leader = best
        if t >= self.t_end:
            self.finish()

    def finish(self):
        win = self.runners[self.win_i]
        self.stop()
        if win is not self.pet and win in self.world.pets:
            win.say(random.choice(["我第一！", "贏啦～", "耶！冠軍！"]), secs=3)
        got = "你押中了！" if win is self.pick else f"你押的 {self.pick.data.name} 沒跑贏～"
        self.later(600, lambda: self.react(self.outcome, f"🏁 {win.data.name} 第一名！\n{got}{self.money}"))

    def react(self, outcome, text=None, anim=False):
        """說話用押中／沒押中，不用她自己輸贏的台詞。"""
        p = self.pet
        self.rounds += 1
        if outcome == "lose":
            self.score[0] += 1
        elif outcome == "win":
            self.score[1] += 1
        p.say(text, secs=5)
        self.world.love.add(p, 2, "game")
        self.later(3000, self.again)

    def again(self):
        if not self.can_play():
            self.no_money()
            return self.later(5000, self.end)
        self.ask(f"押中 {self.score[0]} 次、沒中 {self.score[1]} 次\n再跑一場？",
                 [("again", "🔁", "再跑一場"), ("stop", "👋", "不玩了")],
                 lambda k: self.round() if k == "again" else self.end())

    def end(self, quiet=False):
        if not self.alive:
            return
        self.restore()
        super().end(quiet=True)
        if not quiet and self.rounds and self.pet in self.world.pets:
            money = "" if not self.net else (f"\n這場你贏了 {fmt(self.net)} token" if self.net > 0
                                             else f"\n這場你輸了 {fmt(-self.net)} token")
            self.pet.say(f"賽跑結束！押中 {self.score[0]} 次、沒中 {self.score[1]} 次{money}", secs=6)


GAMES = {"rps": RPS, "candy": Candy, "dice": Dice, "sicbo": SicBo, "hilo": HiLo, "race": Race}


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
