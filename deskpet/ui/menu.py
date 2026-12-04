"""右鍵選單（繁體）。常用的放這裡，其他在控制面板。"""
import tkinter as tk

import ctypes
import time

from ..config import SIZES
from ..items import CLASSES, FOOD_TABLE


_anchor = None


is_open = False
on_raise = None                                           # World 設成 restack：選單彈出前把疊放順序排回來


def popup_menu(menu, x, y):
    """彈出右鍵選單，點選單以外的地方會自動關掉。

    Windows 的彈出選單只有在「前景程式」底下才會在點別處時關閉；桌寵的視窗不搶焦點，所以要先把前景
    交給一個看不見的錨點視窗（剛被你點過，Windows 允許），選單關掉後，如果前景還停在錨點上，就還給原本的程式。"""
    global _anchor, is_open
    user32 = ctypes.windll.user32
    root = menu.winfo_toplevel()
    if _anchor is None or not _anchor.winfo_exists():
        _anchor = tk.Toplevel(root)
        _anchor.overrideredirect(True)
        _anchor.geometry("1x1+-32000+-32000")
        _anchor.attributes("-alpha", 0.0)
        _anchor.update_idletasks()
    hwnd = user32.GetParent(_anchor.winfo_id()) or _anchor.winfo_id()
    prev = user32.GetForegroundWindow()
    user32.SetForegroundWindow(hwnd)
    if on_raise:                                          # 換前景時 Windows 會重排我們的視窗（陽台可能跑到角色上面）
        on_raise()
    is_open = True                                        # 選單開著：不要重新置頂（不然角色會蓋住選單）
    try:
        menu.tk_popup(int(x), int(y))
    finally:
        is_open = False
        menu.grab_release()
    user32.PostMessageW(hwnd, 0, 0, 0)                    # WM_NULL：讓選單正確收尾
    if prev and prev != hwnd and user32.IsWindow(prev) and user32.GetForegroundWindow() == hwnd:
        user32.SetForegroundWindow(prev)                  # 把前景還給你原本在用的程式
    if on_raise:                                          # 還前景時 Windows 又會重排一次：最後再排回來
        on_raise()
        root.after(50, on_raise)


class PetMenu:
    def __init__(self, world):
        self.world = world
        self._keep = []
        self.closed_at = 0.0

    def popup(self, pet, x, y):
        w, s = self.world, self.world.settings
        if pet.game is not None and pet.game.locked:      # 賽跑中：跑完才能互動
            pet.busy()
            return
        pet.touch()
        self._keep = []
        m = tk.Menu(w.root, tearoff=0)
        m.add_command(label=f"✿ {pet.data.name}　{self.love_text(pet)}", command=lambda: w.open_panel("大家"))
        from ..economy import fmt
        m.add_command(label=f"💠 {fmt(w.eco.balance)} token　（{w.eco.gpu}，每秒 +{fmt(w.eco.production())}）",
                      command=lambda: w.open_panel("掛機"))
        m.add_command(label="開啟控制面板", command=w.open_panel)
        m.add_separator()
        if pet.game is not None:                          # 玩遊戲中：只能結束遊戲（不能餵、不能搬走）
            g = pet.game
            m.add_command(label=f"🏳 結束{g.NAME}", command=lambda: g.end())
            return self.show(m, x, y)
        m.add_command(label="摸摸頭", command=lambda: pet.click(pet.x, pet.y - pet.h * .85))

        m.add_cascade(label="餵她吃（60 token）", menu=self.food_menu(m, lambda n: self.feed(pet, n), pet.foods))
        m.add_cascade(label="丟食物到旁邊（60 token）", menu=self.food_menu(m, w.drop_food, w.foods_present()))

        play = tk.Menu(m, tearoff=0)
        play.add_command(label="✊ 猜拳", command=lambda: w.games.play(w, pet, "rps"))
        play.add_command(label="🍬 猜糖果在哪隻手", command=lambda: w.games.play(w, pet, "candy"))
        play.add_command(label="🎲 比大小", command=lambda: w.games.play(w, pet, "dice"))
        play.add_command(label="🐆 骰寶", command=lambda: w.games.play(w, pet, "sicbo"))
        play.add_command(label="🃏 高低牌", command=lambda: w.games.play(w, pet, "hilo"))
        play.add_command(label="🏃 寵物賽跑", command=lambda: w.games.play(w, pet, "race"))
        play.add_separator()
        play.add_command(label="今日運勢", command=lambda: w.games.fortune(w, pet))
        play.add_command(label="今天吃什麼", command=lambda: w.games.what_to_eat(w, pet))
        play.add_separator()
        play.add_command(label="表演一段", command=lambda: pet.act("perform", "idle_extra", line="happy"))
        m.add_cascade(label="跟她玩", menu=play)

        acts = tk.Menu(m, tearoff=0)
        cats = {}
        for a in pet.pack.actions.values():
            cats.setdefault(a.category_label, []).append(a)
        for cat in sorted(cats):
            sub = tk.Menu(acts, tearoff=0)
            for a in sorted(cats[cat], key=lambda a: a.label):
                sub.add_command(label=a.label + (" ♪" if a.audio else ""), command=lambda a=a: self.do_action(pet, a.id))
            acts.add_cascade(label=f"{cat}（{len(cats[cat])}）", menu=sub)
        acts.add_separator()
        acts.add_command(label="在控制面板預覽全部動作…", command=lambda: w.open_panel("動作圖鑑"))
        m.add_cascade(label=f"做動作（{len(pet.pack.actions)}）", menu=acts)

        life = tk.Menu(m, tearoff=0)
        if w.studying():
            life.add_command(label="結束陪讀", command=w.stop_study)
        else:
            life.add_command(label="陪我讀書 25 分鐘", command=w.start_study)
        rem = tk.Menu(life, tearoff=0)
        for mins in (5, 10, 25, 60):
            rem.add_command(label=f"{mins} 分鐘後", command=lambda mins=mins: self.quick_remind(pet, mins))
        life.add_cascade(label="提醒我", menu=rem)
        life.add_command(label="待辦清單…", command=lambda: w.open_panel("待辦"))
        life.add_command(label="去睡覺" if pet.state != "sleep" else "叫她起床",
                         command=pet.sleep if pet.state != "sleep" else pet.wake)
        m.add_cascade(label="生活", menu=life)
        m.add_separator()

        here = w.monitor_index(pet.x, pet.y)
        call = tk.Menu(m, tearoff=0)
        present = {p.pack.id for p in w.pets}
        from ..advice import recommend
        rec = recommend(s["cache_mb"], w.sprite_h)[0]
        call.add_command(label=f"（依目前設定建議同時 {rec} 隻以內，現在 {len(w.pets)} 隻）", state="disabled")
        call.add_separator()
        for pid in w.packs:
            name = self.name_of(pid)
            if pid in present:
                call.add_command(label="✓ " + name, command=lambda pid=pid: w.remove_pet(w.find(pid)))
            else:
                call.add_command(label="　 " + name, command=lambda pid=pid: w.add_pet(pid, here),
                                 state="normal" if len(w.pets) < 6 else "disabled")
        m.add_cascade(label="叫誰來玩", menu=call)
        swap = tk.Menu(m, tearoff=0)
        for pid in w.packs:
            if pid not in present:
                swap.add_command(label=self.name_of(pid), command=lambda pid=pid: w.swap_pet(pet, pid))
        m.add_cascade(label="換成別人", menu=swap)
        if len(w.mons) > 1:
            mons = tk.Menu(m, tearoff=0)
            for i in range(len(w.mons)):
                mons.add_command(label=f"螢幕 {i + 1}" + ("（主）" if i == 0 else "") + ("　← 現在" if i == here else ""),
                                 command=lambda i=i: w.move_to_monitor(pet, i))
            m.add_cascade(label="移到螢幕", menu=mons)
        bal = tk.Menu(m, tearoff=0)
        if pet.balcony in w.balconies:
            bal.add_command(label="離開陽台（自由行動）", command=pet.leave_balcony)
            bal.add_command(label="取消這個陽台", command=lambda: w.remove_balcony(pet.balcony))
            bal.add_separator()
        cap = int(s.get("max_balconies", 3))
        bal.add_command(label=f"新增一個小陽台（{len(w.balconies)}/{cap}）", command=w.add_balcony,
                        state="normal" if len(w.balconies) < cap else "disabled")
        if w.balconies:
            bal.add_separator()
            for i, b in enumerate(w.balconies):
                here_b = "（她在這裡）" if pet.balcony is b else ""
                bal.add_command(label=f"把她放到陽台 {i + 1}{here_b}", command=lambda b=b: pet.put_on_balcony(b),
                                state="disabled" if here_b else "normal")
        m.add_cascade(label="小陽台", menu=bal)
        m.add_command(label="讓她回家", command=lambda: w.remove_pet(pet))
        m.add_separator()

        size = tk.Menu(m, tearoff=0)
        sv = self.var(tk.StringVar, s["size"])
        for name in SIZES:
            size.add_radiobutton(label=name, value=name, variable=sv, command=lambda n=name: w.set_size(n))
        m.add_cascade(label="大小", menu=size)
        qv = self.var(tk.BooleanVar, s["quiet"])
        m.add_checkbutton(label="安靜模式", variable=qv, command=lambda: w.set_setting("quiet", qv.get()))
        m.add_command(label="全部藏起來（Ctrl+Alt+P）", command=w.toggle_hidden)
        m.add_command(label="結束", command=w.quit)
        self.show(m, x, y)

    def show(self, m, x, y):
        try:
            popup_menu(m, x, y)
        finally:
            self.closed_at = time.perf_counter()

    def food_menu(self, parent, fn, names):
        """依分類列出 names 裡的食物；某一類沒有就不列。"""
        top = tk.Menu(parent, tearoff=0)
        for cls in CLASSES:
            items = [(n, e) for n, e, _, c, _ in FOOD_TABLE if c == cls and n in names]
            if not items:
                continue
            sub = tk.Menu(top, tearoff=0)
            for name, emo in items:
                sub.add_command(label=f"{emo} {name}", command=lambda n=name: fn(n))
            top.add_cascade(label=f"{cls}（{len(items)}）", menu=sub)
        return top

    def love_text(self, pet):
        from ..love import progress
        lv, title, _ = progress(self.world.love.points(pet.pack.id))
        return f"♥Lv{lv} {title}"

    def name_of(self, pid):
        from ..lines import CharData
        cd = CharData(self.world.packs[pid])
        return f"{cd.name}（{pid}）" if cd.name.lower() != pid else cd.name

    def var(self, cls, val):
        v = cls(value=val)
        self._keep.append(v)
        return v

    def feed(self, pet, name):
        from ..economy import FEED_COST, fmt
        eco = self.world.eco
        if not pet.can_eat():
            pet.say("等、等一下啦！", secs=2)
        elif not eco.pay(FEED_COST, "spent_food"):
            pet.say(f"token 不夠了……（要 {FEED_COST}，只剩 {fmt(eco.balance)}）", secs=3)
        else:
            pet.eat(name, handed=True)

    def quick_remind(self, pet, mins):
        ok, msg = self.world.todos.add(f"{mins} 分鐘到了", f"{mins}分鐘後", who=pet.pack.id)
        pet.say(msg if ok else "咦？沒記起來……", secs=3)
        self.world.refresh_panel()

    def do_action(self, pet, aid):
        pet.touch()
        if pet.state in ("drag", "air"):
            return
        if pet.state == "edge":
            pet.leave_edge()
        pet.goal = None
        pet.state = "act"
        pet.play(aid)
        pet.comment(aid, .7)
