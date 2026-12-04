"""整個桌面：主迴圈、多螢幕、視窗平台、全螢幕（遊戲）偵測、熱鍵、聊天、食物、待辦、陪讀。

省資源的原則：
- 待機時只在動畫換幀時醒來（12fps）；走路 30Hz；拖曳才 60Hz。
- 偵測到全螢幕遊戲：全部藏起來、停掉主迴圈與音效、釋放動畫快取，只剩每 2 秒一次的輕量檢查。
"""
import datetime
import queue
import random
import sys
import time
import tkinter as tk
import winreg
from pathlib import Path

from . import games, i18n, win32
from .assets.cache import ClipCache
from .assets.pack import discover
from .config import WALK_SPEED, Settings
from .items import Item
from .lines import load_dialogs, time_line
from .balcony import Balcony
from .economy import FEED_COST, Economy, fmt
from .love import Love
from .pet import LOGIC_HZ, Pet
from .platforms import Platforms
from .todo import Todos
from .ui.menu import PetMenu

MAX_PETS = 6
VK_CONTROL, VK_MENU, VK_P = 0x11, 0x12, 0x50
STUDY_MIN = 25


class World:
    def __init__(self):
        self.settings = Settings()
        self.settings.setdefault("climb", True)
        self.settings.setdefault("hourly", True)
        i18n.set_lang(self.settings.get("lang", i18n.DEFAULT))
        i18n.install_tk()                    # 一定要在建立任何 Tk 元件之前
        self.root = tk.Tk()
        self.root.withdraw()
        self.packs = discover(self.settings.pets_dir)
        if not self.packs:
            raise SystemExit(f"找不到角色包：{self.settings.pets_dir}")
        self.cache = ClipCache(self.packs, self.settings["cache_mb"], self.settings.get("disk_cache_mb", 300))
        self.mons = win32.monitors()
        self.pets = []
        self.items = []
        self.choices = []                 # 桌面上的選項泡泡（小遊戲）
        self.tickers = []                 # 每格要更新的東西（賽跑）
        self.chips = []                   # 浮在桌面上的遊戲選項、揭曉圖示（永遠疊在最上面）
        self.balconies = []               # 小陽台
        self._focus = None                # 最後一個你主動互動的角色
        self.platforms = Platforms(self)
        self.love = Love(self)
        self.eco = Economy(self)
        self.todos = Todos(self)
        self.games = games
        self.menu = PetMenu(self)
        from .ui import menu as _menu
        _menu.on_raise = self.restack
        self.panel = None
        self.dialogs = load_dialogs()
        self.ui_queue = queue.SimpleQueue()
        self.loop_id = None
        self.loop_at = 0.0               # 主迴圈下一次預定什麼時候跑
        self.last = time.perf_counter()
        self.game_hidden = False          # 因為全螢幕程式而藏起來
        self.manual_hidden = False        # Ctrl+Alt+P
        self.hotkey_down = False
        self.user_away = 0.0
        self.was_away = False
        self.last_hour = datetime.datetime.now().hour
        self.next_chat = time.perf_counter() + random.uniform(25, 50)
        self.next_top = 0
        self.study_until = 0.0
        self.tray = None

        for bx, by, bw in self.settings.get("balconies", []):
            try:
                self.balconies.append(Balcony(self, bx, by, bw))
            except (TypeError, ValueError):
                pass
        saved = [p for p in self.settings["pets"] if p.get("pack") in self.packs][:MAX_PETS]
        if not saved:
            first = "claude" if "claude" in self.packs else next(iter(self.packs))
            saved = [{"pack": first, "monitor": 0}]
        for i, p in enumerate(saved):
            self.root.after(300 + i * 700, lambda p=p: self._restore_pet(p))
        self.root.after(30, self.loop)
        self.root.after(2000, self.slow_poll)

    # ------------------------------------------------------------ 螢幕與地面
    @property
    def sprite_h(self):
        return self.settings.sprite_h

    def monitor_work(self, i):
        return self.mons[max(0, min(i, len(self.mons) - 1))][0]

    def monitor_index(self, x, y=None):
        best, bd = 0, None
        for i, (work, mon) in enumerate(self.mons):
            if work[0] <= x < work[2]:
                if y is None or work[1] - 400 <= y <= work[3] + 400:
                    return i
                d = 0
            else:
                d = min(abs(x - work[0]), abs(x - work[2]))
            if bd is None or d < bd:
                best, bd = i, d
        return best

    def ground_at(self, x, y=None):
        """x 這個位置的工作列上緣。"""
        cands = [w for w, _ in self.mons if w[0] <= x < w[2]]
        if not cands:
            return self.monitor_work(self.monitor_index(x))[3]
        if y is not None:                                   # 上下排列的螢幕：挑腳底下面最近的
            below = [w for w in cands if w[3] >= y - 2]
            if below:
                return min(w[3] for w in below)
        return max(w[3] for w in cands)

    def floor_info(self, x, y=None):
        """(地面高度, 站在哪個視窗上或 None)。視窗頂端、小陽台也算地面。"""
        ground = self.ground_at(x, y)
        if y is None:
            return ground, None
        for b in self.balconies:
            if b.holds_x(x) and y - 2 <= b.y < ground:
                ground = b.y
        return self.platforms.floor(x, y, ground)

    def balcony_at(self, x, y):
        return next((b for b in self.balconies if b.holds_x(x) and abs(y - b.y) < 3), None)

    # ------------------------------------------------------------ 小陽台
    def limit_say(self, what, n, cap):
        p = self.focus
        if p is not None:
            p.say(f"{what}已經有 {n} 個了（上限 {cap}）\n可以在「設定」調整上限", secs=3.5)

    def add_balcony(self, x=None, y=None):
        cap = int(self.settings.get("max_balconies", 3))
        if len(self.balconies) >= cap:              # 到上限了：不新增
            self.limit_say("小陽台", len(self.balconies), cap)
            return None
        p = self.focus
        mon = self.monitor_index(p.x, p.y) if p else 0
        work = self.monitor_work(mon)
        n = len(self.balconies)
        if x is None:
            x = (work[0] + work[2]) / 2 + (0, -1, 1)[n % 3] * self.sprite_h * 2.8   # 第一個在正中間
        if y is None:
            y = work[1] + (work[3] - work[1]) * .45 + (n // 3) * self.sprite_h * .6
        b = Balcony(self, x, y)
        b.move_to(x, y)
        self.balconies.append(b)
        self.restack()
        self.save_pets()
        if p is not None and p.balcony is None and p.state in ("idle", "act", "walk", "sleep", "edge"):
            p.say("哇，有陽台！拖我進去看看～", secs=3)
        return b

    def remove_balcony(self, b):
        if b not in self.balconies:
            return
        self.balconies.remove(b)
        for p in self.pets:
            if p.balcony is b:                     # 裡面的角色跳下來，落地後恢復自由行動
                p.leave_balcony(say=False)
        b.destroy()
        self.save_pets()
        self.wake_loop()

    def restack(self):
        """疊放順序：陽台在最下面，食物、角色、泡泡在上面。"""
        from .ui import menu as _menu
        if _menu.is_open:                                    # 右鍵選單開著：選單要在最上面，關掉後再排
            return
        for b in self.balconies:
            b.lw.topmost()
        for it in self.items:
            it.lw.topmost()
        for p in sorted(self.pets, key=lambda p: p.y):      # 腳比較低（比較靠前）的疊在上面
            p.lw.topmost()
        for p in self.pets:
            p.blw.topmost()
        for ch in self.chips:
            ch.lw.topmost()

    def _restore_pet(self, d):
        p = self.add_pet(d["pack"], d.get("monitor", 0))
        i = d.get("balcony")
        if p is not None and isinstance(i, int) and 0 <= i < len(self.balconies):
            b = self.balconies[i]
            p.x = b.free_spot()                     # 從陽台正上方掉下來，就會住進去

    def floor_at(self, x, y=None):
        return self.floor_info(x, y)[0]

    def span(self):
        return min(w[0] for w, _ in self.mons), max(w[2] for w, _ in self.mons)

    def walk_mult(self):
        return WALK_SPEED.get(self.settings["speed"], 1.0)

    def sound_on(self):
        return self.settings["sfx"] and not self.settings["quiet"]

    def pet_at(self, x, y):
        for p in reversed(self.pets):
            c = p.clip
            if c and p.x + c.ox <= x <= p.x + c.ox + c.w and p.y + c.oy <= y <= p.y:
                return p
        return None

    def right_click(self, p, x, y):
        """右鍵：疊在一起時只開最上面那一隻的選單；選單剛關掉時排隊進來的右鍵（點別隻關選單）不再開新的。"""
        if time.perf_counter() - self.menu.closed_at < .35:
            return
        top = next((q for q in sorted(self.pets, key=lambda q: q.y, reverse=True) if q.hit(x, y)), p)
        self.set_focus(top)
        self.menu.popup(top, x, y)
        self.restack()                               # 選單關掉後：遊戲選項、泡泡回到最上層

    def own_hwnds(self):
        out = {b.lw.hwnd for b in self.balconies}
        for p in self.pets:
            out.add(p.lw.hwnd)
            out.add(p.blw.hwnd)
        for it in self.items:
            out.add(it.lw.hwnd)
        return out

    # ------------------------------------------------------------ 角色
    def add_pet(self, pack_id, monitor=0, x=None, guest=False):
        if len(self.pets) >= MAX_PETS or pack_id not in self.packs:
            return None
        existing = self.find(pack_id)
        if existing:
            return existing
        p = Pet(self, self.packs[pack_id], x=x, monitor=monitor)
        p.guest = guest
        self.pets.append(p)
        if self.paused():
            p.set_hidden(True)
        self.save_pets()
        self.wake_loop()
        self.refresh_panel()
        return p

    def set_focus(self, p):
        """你主動碰了她（拖曳、點擊、右鍵、滾輪、餵食）：之後面板、丟食物、提醒都以她為對象。"""
        self._focus = p
        if self.panel is not None and self.panel.alive:
            self.panel.on_focus(p)

    @property
    def focus(self):
        """互動對象：最後一個主動互動、而且還在場的；沒有就用最後叫出來的；都沒有回傳 None。"""
        if self._focus in self.pets:
            return self._focus
        self._focus = None
        return self.pets[-1] if self.pets else None

    def find(self, pack_id):
        return next((p for p in self.pets if p.pack.id == pack_id), None)

    def remove_pet(self, p, bye=True):
        if p not in self.pets:
            return
        if bye and not p.hidden:
            p.say(p.data.line("bye"), secs=1.6)
            self.root.after(1500, lambda: self._drop(p))
        else:
            self._drop(p)

    def _drop(self, p):
        if p in self.pets:
            self.pets.remove(p)
            p.destroy()
            self.save_pets()
            self.cache.evict()
            self.refresh_panel()

    def swap_pet(self, p, pack_id):
        x, mon = p.x, self.monitor_index(p.x, p.y)
        self._drop(p)
        self.add_pet(pack_id, mon, x=x)

    def move_to_monitor(self, p, i):
        if p.game is not None:
            p.game.end(quiet=True)
        p.balcony = None
        w = self.monitor_work(i)
        p.x = random.uniform(w[0] + 150, w[2] - 150)
        p.y = w[1] + 40
        p.vx = p.vy = 0.0
        p.state, p.plat, p.edge, p.soft = "air", None, None, True
        self.save_pets()
        self.wake_loop()

    def save_pets(self):
        pets = []
        for p in self.pets:
            if p.guest:
                continue
            d = {"pack": p.pack.id, "monitor": self.monitor_index(p.x, p.y)}
            if p.balcony in self.balconies:
                d["balcony"] = self.balconies.index(p.balcony)
            pets.append(d)
        self.settings["pets"] = pets
        self.settings["balconies"] = [[round(b.x), round(b.y), b.w] for b in self.balconies]
        self.settings.save()

    def set_size(self, name):
        self.settings["size"] = name
        self.settings.save()
        h = self.sprite_h
        self.cache.clear_size(h)
        for p in self.pets:
            p.set_size(h)
        self.wake_loop()

    def set_setting(self, key, val):
        s = self.settings
        s[key] = val
        s.save()
        if key in ("sfx", "quiet") and not self.sound_on():
            for p in self.pets:
                p.stop_sound()
        if key == "volume":
            for p in self.pets:
                if p.player:
                    p.player.volume(val)
        if key in ("hide_fullscreen", "hide_only_that_monitor"):
            self.check_fullscreen()
        if key == "cache_mb":
            self.cache.budget = val * 1024 * 1024
            self.cache.evict()
        if key == "disk_cache_mb":
            self.cache.disk_mb = val
        if key == "climb":
            self.platforms.refresh(force=True)
        if key == "size":
            self.set_size(val)
        if key == "lang":
            self.set_lang(val)

    def set_lang(self, code):
        """換介面語言：泡泡、選項之後畫的都會換；控制面板重開一次讓整頁換掉。"""
        i18n.set_lang(code)
        from .render import clear_bubble_cache
        clear_bubble_cache()
        for p in self.pets:
            if p.bubble:
                p.say(p.bubble, secs=max(1.0, p.bubble_until - time.perf_counter()))
        if self.panel is not None and self.panel.alive:
            tab = self.panel.current_tab()
            self.panel.close()
            self.root.after(50, lambda: self.open_panel(tab))

    def gather(self):
        """把大家叫回主螢幕。"""
        for p in self.pets:
            self.move_to_monitor(p, 0)

    # ------------------------------------------------------------ 食物
    def drop_food(self, name, x=None, y=None):
        if self.paused():
            return False
        cap = int(self.settings.get("max_items", 10))
        alive = [it for it in self.items if it.alive]
        if len(alive) >= cap:                       # 到上限了：不丟、也不扣 token
            self.limit_say("畫面上的食物", len(alive), cap)
            return False
        if not self.eco.pay(FEED_COST, "spent_food"):
            p = self.focus
            if p is not None:
                p.say(f"token 不夠了……（要 {FEED_COST}，只剩 {fmt(self.eco.balance)}）", secs=3)
            return False
        if x is None:
            p = self.focus
            if p is not None:
                x = p.x + random.choice((-1, 1)) * random.uniform(p.h * .35, p.h * .8)
                y = p.top - 120
            else:
                x, y = win32.cursor_pos()
        L, R = self.span()
        x = max(L + 30, min(R - 30, x))
        work = self.monitor_work(self.monitor_index(x))
        y = max(work[1] + 40, y if y is not None else work[1] + 60)
        self.items.append(Item(self, name, x, y))
        self.wake_loop()
        return True

    def foods_present(self):
        """在場的角色有動畫的食物（聯集，依食物表順序）。"""
        from .items import FOOD_TABLE
        have = set().union(*(p.foods for p in self.pets)) if self.pets else set()
        return [n for n, *_ in FOOD_TABLE if n in have]

    def food_near(self, p, reach):
        """p 走一次就碰得到的食物（同一層地面、沒放棄過）。"""
        best = None
        for it in self.items:
            if (it.alive and it.state == "rest" and abs(it.y - p.y) < 12 and abs(it.x - p.x) <= reach
                    and it.name in p.foods and it.tries.get(id(p), 0) < 3):
                if best is None or abs(it.x - p.x) < abs(best.x - p.x):
                    best = it
        return best

    def check_food_touch(self):
        """碰到食物的角色會把它吃掉（食物被回收）；同時被兩隻碰到，先算到的吃。"""
        for it in list(self.items):
            if not it.alive or it.state == "held":
                continue
            for p in self.pets:
                if p.touches(it):
                    it.remove()
                    p.eat(it.name)
                    for o in self.pets:
                        if o is not p and o.state == "walk" and abs(o.x - it.x) < o.walk_reach() + o.h * .2:
                            o.say(random.choice(["被搶走了……", "嗚，慢了一步", "哼，下次換我"]), secs=2)
                    break

    # ------------------------------------------------------------ 陪讀、待辦
    def studying(self):
        return time.perf_counter() < self.study_until

    def start_study(self, minutes=STUDY_MIN):
        self.study_until = time.perf_counter() + minutes * 60
        self.study_min = minutes
        for p in self.pets:
            p.touch()
            if p.state in ("idle", "act", "walk", "sleep"):
                p.state = "idle"
                p.act("work", "think", "idle_extra")
            p.say(p.data.line("study_start") or f"陪你專心 {minutes} 分鐘！", secs=4)
        self.refresh_panel()

    def stop_study(self, finished=False):
        if not self.study_until:
            return
        self.study_until = 0.0
        for p in self.pets:
            if finished:
                p.act("happy", "stretch", "click")
                p.say(p.data.line("study_end") or "辛苦了！休息一下吧", secs=6)
                self.love.add(p, 5, "study")
        if finished and self.paused():
            self.notify("陪讀時間到了！起來休息一下吧")
        self.refresh_panel()

    def remind(self, t, soon=False):
        text = (f"再 5 分鐘：{t['text']}" if soon else f"⏰ {t['text']}")
        if self.paused():
            self.notify(text)
            return
        who = t.get("who")
        p = self.find(who) if who else None
        if p is None and who and who in self.packs:
            p = self.add_pet(who)
            if p:
                self.root.after(3500, lambda: self._say_remind(p, text, soon))
                return
        if p is None:
            p = self.focus
        if p is None:
            self.notify(text)
            return
        self._say_remind(p, text, soon)

    def _say_remind(self, p, text, soon):
        if p not in self.pets:
            return
        p.touch()
        if p.state in ("sleep", "edge"):
            p.state = "idle"
            p.edge = None
        p.act("greet", "surprised", "click")
        tail = "" if soon else "\n" + (p.data.line("remind") or "時間到囉！")
        p.say(text + tail, secs=15 if not soon else 7)

    def praise_done(self, t):
        p = self.focus
        if p is None:
            return
        p.act("happy", "click")
        p.say(f"完成「{t['text']}」了！好棒～", secs=4)
        self.love.add(p, 2, "todo")

    def notify(self, text):
        if self.tray:
            try:
                self.tray.notify(text, "DeskPet")
            except Exception:
                pass

    # ------------------------------------------------------------ 主迴圈
    def poll_cache(self):
        for key in self.cache.poll():
            for p in self.pets:
                p.on_loaded(key)

    def needs_platforms(self):
        """有角色站在視窗上、在空中、在走路，或畫面上有食物，才需要知道視窗在哪。"""
        if self.items:
            return True
        return any(p.plat or p.state in ("air", "walk", "drag") for p in self.pets)

    def wake_loop(self):
        if self.loop_id is not None and not self.paused():
            self.root.after_cancel(self.loop_id)
            self.loop_id = self.root.after(1, self.loop)
            self.loop_at = time.perf_counter()

    def nudge(self):
        """拖曳中的滑鼠事件：電競滑鼠一秒上千個事件，每個都重畫會比螢幕還快、畫面一直換旋轉角度看起來像撕裂。
        下一格本來就快到了就不用提早，照 FPS 設定的節奏畫就好。"""
        frame = 1 / max(30, self.settings.get("motion_fps", 60))
        if self.loop_at - time.perf_counter() > frame:
            self.wake_loop()

    def paused(self):
        return self.game_hidden or self.manual_hidden

    def loop(self):
        self.loop_id = None
        if self.paused():
            return
        now = time.perf_counter()
        dt = min(4.0, (now - self.last) * LOGIC_HZ)
        self.last = now
        self.poll_cache()
        if self.needs_platforms():                   # 只在可能用到視窗平台時才列舉視窗
            self.platforms.refresh()
        for t in list(self.tickers):
            t.tick(now)
        for p in list(self.pets):
            p.follow_plat()
            p.update(now, dt)
            p.render(now)
        for it in list(self.items):
            it.update(dt)
        if self.items:
            self.check_food_touch()
        for c in list(self.choices):
            c.update()
        if now >= self.next_chat:
            self.next_chat = now + random.uniform(35, 80)
            self.try_chat()
        if now >= self.next_top:                     # 偶爾重新置頂（工作列可能蓋過來）
            self.next_top = now + 5
            self.restack()
        self.love.flush()
        states = {p.state for p in self.pets}
        fast = max(10, int(1000 / self.settings.get("motion_fps", 60)))
        moving = "drag" in states or "air" in states or "race" in states or any(it.moving() for it in self.items)
        if moving:
            delay = fast                             # 拖曳、丟擲、掉落：照設定的 FPS
        elif ("walk" in states or self.cache.pending
              or any(p.state == "edge" and p.edge_moving for p in self.pets)):   # 貼邊停好後就不用 30Hz
            delay = 33
        else:                                        # 等到下一次換幀
            delay = 83
            for p in self.pets:
                if p.clip:
                    nxt = (int((now - p.t0) * p.clip.fps) + 1) / p.clip.fps + p.t0
                    delay = min(delay, max(10, int((nxt - now) * 1000) + 2))   # 時鐘都對齊，大家同一刻換幀
            if any(p.plat for p in self.pets):       # 站在視窗上：要跟得上視窗移動
                delay = min(delay, 50)
            if self.choices:                         # 有遊戲選項：要抓得到「點旁邊取消」
                delay = min(delay, 50)
        win32.high_res_timer(moving)                 # 只有動作進行中才提高計時精度
        self.loop_id = self.root.after(delay, self.loop)
        self.loop_at = time.perf_counter() + delay / 1000

    # ------------------------------------------------------------ 輕量輪詢
    def fast_poll(self):
        """熱鍵 Ctrl+Alt+P 的備用做法：系統熱鍵註冊失敗時才用輪詢。"""
        down = win32.key_down(VK_CONTROL) and win32.key_down(VK_MENU) and win32.key_down(VK_P)
        if down and not self.hotkey_down:
            self.toggle_hidden()
        self.hotkey_down = down
        while True:
            try:
                fn = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            fn()
        self.root.after(120, self.fast_poll)

    def slow_poll(self):
        """每 2 秒：全螢幕偵測、螢幕變化、離開電腦、整點、待辦、陪讀。"""
        try:
            mons = win32.monitors()
            if mons != self.mons:
                self.mons = mons
                L, R = self.span()
                for p in self.pets:
                    if not (L - p.h <= p.x <= R + p.h):
                        self.move_to_monitor(p, 0)
            self.check_fullscreen()
            self.eco.accrue()                       # 程式開著就有收益（藏起來也算）
            self.todos.tick()
            if self.study_until and not self.studying():
                self.stop_study(finished=True)
            if not self.paused():
                self.check_away()
                self.check_hour()
        finally:
            self.root.after(2000, self.slow_poll)

    def check_fullscreen(self):
        fs = win32.fullscreen_monitor(self.own_hwnds()) if self.settings["hide_fullscreen"] else None
        if fs and not self.settings["hide_only_that_monitor"]:
            if not self.game_hidden:
                self.game_hidden = True
                self.apply_hidden()
            return
        if self.game_hidden:
            self.game_hidden = False
            self.apply_hidden()
        if not self.manual_hidden:                  # 只藏遊戲那個螢幕上的
            for p in self.pets:
                inside = bool(fs) and fs[0] <= p.x < fs[2] and fs[1] <= p.y <= fs[3] + 50
                if inside != p.hidden:
                    p.set_hidden(inside)

    def toggle_hidden(self):
        self.manual_hidden = not self.manual_hidden
        self.apply_hidden()

    def apply_hidden(self):
        hide = self.paused()
        for p in self.pets:
            p.set_hidden(hide)
        for it in self.items:
            it.set_hidden(hide)
        for b in self.balconies:
            b.set_hidden(hide)
        if hide:
            win32.high_res_timer(False)
            for c in list(self.choices):
                c.cancel()
            for p in self.pets:
                if p.game is not None:
                    p.game.end(quiet=True)
            if self.loop_id is not None:
                self.root.after_cancel(self.loop_id)
                self.loop_id = None
            self.cache.trim(set().union(*(p.pin_keys() for p in self.pets)) if self.pets else set())
        else:
            for p in self.pets:
                p.request_idle()
                if p.clip is None or p.clip.key not in self.cache.clips:
                    p.clip = None
                    if p.state not in ("edge", "air", "sleep"):
                        p.idle()
            self.last = time.perf_counter()
            if self.loop_id is None:
                self.loop_id = self.root.after(10, self.loop)

    def check_away(self):
        self.user_away = win32.idle_seconds()
        if self.user_away > 600 and not self.was_away and not self.studying():
            self.was_away = True
            for p in self.pets:
                if p.state in ("idle", "act"):
                    p.sleep()
        elif self.user_away < 5 and self.was_away:
            self.was_away = False
            for i, p in enumerate(self.pets):
                if p.state == "sleep":
                    self.root.after(i * 600, lambda p=p: p.wake("welcome"))

    def check_hour(self):
        h = datetime.datetime.now().hour
        if h != self.last_hour:
            self.last_hour = h
            awake = [p for p in self.pets if p.state in ("idle", "walk")]
            if awake and not self.settings["quiet"] and self.settings.get("hourly", True):
                text = time_line()
                if text:
                    random.choice(awake).say(text, secs=6)

    # ------------------------------------------------------------ 聊天
    def try_chat(self):
        if not self.settings["chat"] or self.settings["quiet"] or len(self.pets) < 2 or self.studying():
            return
        free = [p for p in self.pets if p.state in ("idle",) and not p.talking and not p.hidden and p.game is None]
        if len(free) < 2:
            return
        random.shuffle(free)
        for a in free:
            near = [b for b in free if b is not a and abs(b.x - a.x) < 420 and abs(b.y - a.y) < 80]
            if not near:
                continue
            ids = {p.pack.id: p for p in [a] + near}
            ids.setdefault("dsh", ids.get("dsh1"))
            fits = [d for d in self.dialogs if "*" not in d["who"] and all(ids.get(w) for w in d["who"])]
            if fits and random.random() < .7:
                d = random.choice(fits)
                cast = {w: ids[w] for w in d["who"]}
            else:
                gen = [d for d in self.dialogs if "*" in d["who"]]
                if not gen:
                    return
                d = random.choice(gen)
                cast = {"a": a, "b": near[0]}
            if len(set(id(p) for p in cast.values())) < len(cast):
                continue
            self.run_dialog(d, cast)
            return

    def run_dialog(self, d, cast):
        for p in cast.values():
            p.talking = True
            p.touch()
        names = {k: p.data.name for k, p in cast.items()}

        def step(i):
            if i >= len(d["lines"]) or any(p not in self.pets or p.state in ("drag", "air") for p in cast.values()):
                for p in cast.values():
                    p.talking = False
                    if p in self.pets:
                        self.love.add(p, 1, "chat")
                return
            who, role, text = d["lines"][i]
            p = cast.get(who)
            if p is None:
                return step(i + 1)
            other = next((q for q in cast.values() if q is not p), p)
            p.face = "right" if other.x > p.x else "left"
            try:
                text = text.format(a=names.get("a", ""), b=names.get("b", ""))
            except (KeyError, IndexError, ValueError):
                pass
            if role and p.roles.has(role):
                p.act(role)
            p.say(text, secs=3.4)
            self.root.after(3300, lambda: step(i + 1))

        step(0)

    # ------------------------------------------------------------ 面板
    def open_panel(self, tab=None):
        from .ui.panel import Panel
        if self.panel is None or not self.panel.alive:
            self.panel = Panel(self)
        self.panel.show(tab)

    def refresh_panel(self):
        if self.panel is not None and self.panel.alive:
            self.panel.refresh()

    # ------------------------------------------------------------ 開機啟動
    RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

    def autostart_cmd(self):
        from .config import FROZEN
        if FROZEN:
            return f'"{Path(sys.argv[0]).resolve()}"'
        exe = sys.executable.replace("python.exe", "pythonw.exe")
        from .config import BASE
        return f'"{exe}" "{BASE / "main.py"}"'

    def autostart(self):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY) as k:
                return bool(winreg.QueryValueEx(k, "DeskPet")[0])
        except OSError:
            return False

    def set_autostart(self, on):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                if on:
                    winreg.SetValueEx(k, "DeskPet", 0, winreg.REG_SZ, self.autostart_cmd())
                else:
                    winreg.DeleteValue(k, "DeskPet")
        except OSError:
            pass

    # ------------------------------------------------------------ 結束
    def quit(self):
        win32.high_res_timer(False)
        self.eco.accrue()
        self.eco.save(force=True)
        self.love.flush(force=True)
        self.save_pets()
        for p in list(self.pets):
            p.destroy()
        for it in list(self.items):
            it.remove()
        for c in list(self.choices):
            c.close()
        for b in list(self.balconies):
            b.destroy()
        if self.panel is not None and self.panel.alive:
            self.panel.close()
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
        self.root.quit()

    def run(self):
        from .ui.tray import start_tray
        self.tray = start_tray(self)
        if not (self.tray and self.tray.register_hotkey()):   # 系統熱鍵：不用每 120ms 檢查鍵盤
            self.root.after(120, self.fast_poll)
        self.root.mainloop()
