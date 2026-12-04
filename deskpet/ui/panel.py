"""控制面板：大家、動作圖鑑（可預覽）、待辦、小遊戲、紀錄、設定。

關掉面板就把預覽與圖片全部放掉；面板開著但縮小時也不更新預覽。
"""
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, ttk

from PIL import Image, ImageTk

from .. import advice
from ..i18n import tr, ui_font
from ..config import SIZES, WALK_SPEED
from ..items import FOODS
from ..lines import CharData
from ..love import TITLES, progress
from ..todo import REPEATS, left_text, when_text

TABS = ["大家", "掛機", "動作圖鑑", "待辦", "小遊戲", "紀錄", "設定"]
PREVIEW_H = 200
BG = "#fbf8f3"
STAT_NAMES = [("pat", "摸頭"), ("feed", "餵食"), ("hug", "抱抱"), ("game", "小遊戲"), ("study", "陪讀"),
              ("todo", "完成待辦")]


class Panel:
    def __init__(self, world):
        self.world = world
        self.alive = True
        self.win = tk.Toplevel(world.root)
        self.win.title("DeskPet 控制面板")
        self.win.geometry("860x620")
        self.win.minsize(720, 520)
        self.win.configure(bg=BG)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        base = tkfont.nametofont("TkDefaultFont")
        base.configure(family=ui_font(), size=10)
        tkfont.nametofont("TkTextFont").configure(family=ui_font(), size=10)
        self.big = tkfont.Font(family=ui_font(), size=12, weight="bold")
        st = ttk.Style(self.win)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure(".", background=BG, font=base)
        st.configure("TNotebook.Tab", padding=(14, 6))
        st.configure("Treeview", rowheight=24)
        st.configure("Love.Horizontal.TProgressbar", troughcolor="#efe6dc", background="#e8739b")
        self.nb = ttk.Notebook(self.win)
        self.nb.pack(fill="both", expand=True, padx=8, pady=8)
        self.tabs = {}
        for name in TABS:
            f = ttk.Frame(self.nb, padding=10)
            self.nb.add(f, text=name)
            self.tabs[name] = f
        self.imgs = {}
        self.preview = None              # (pack_id, action_id)
        self.preview_t0 = 0
        self.preview_img = None
        self.build_everyone()
        self.build_idle()
        self.build_gallery()
        self.build_todo()
        self.build_games()
        self.build_records()
        self.build_settings()
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.on_tab())
        self.tick()

    # ------------------------------------------------------------ 共用
    def show(self, tab=None):
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()
        if tab in self.tabs:
            self.nb.select(self.tabs[tab])
        self.refresh()

    def close(self):
        self.alive = False
        self.preview = None
        self.imgs.clear()
        self.preview_img = None
        try:
            self.win.destroy()
        except tk.TclError:
            pass

    def current_tab(self):
        try:
            sel = str(self.nb.select())                   # 用元件找分頁名（顯示的文字可能已經轉成簡體）
            return next((k for k, f in self.tabs.items() if str(f) == sel), None)
        except tk.TclError:
            return None

    def on_tab(self):
        self.refresh()

    def refresh(self):
        if not self.alive:
            return
        t = self.current_tab()
        if t == "大家":
            self.fill_everyone()
        elif t == "掛機":
            self.fill_idle(full=True)
        elif t == "待辦":
            self.fill_todo()
        elif t == "小遊戲":
            self.fill_games()
        elif t == "紀錄":
            self.fill_records()

    def tick(self):
        """面板自己的計時：預覽動畫、待辦剩餘時間。縮小或關掉時不做事。"""
        if not self.alive:
            return
        try:
            iconic = self.win.state() == "iconic"
        except tk.TclError:
            return
        delay = 500
        if not iconic:
            t = self.current_tab()
            if t == "動作圖鑑" and self.preview:
                self.draw_preview()
                delay = 83
            elif t == "掛機":
                self.fill_idle()
            elif t == "待辦":
                now = time.perf_counter()
                if now - getattr(self, "_todo_t", 0) > 5:
                    self._todo_t = now
                    self.fill_todo()
        self.win.after(delay, self.tick)

    def avatar(self, pid, size=48):
        key = (pid, size)
        if key not in self.imgs:
            pk = self.world.packs[pid]
            try:
                im = Image.open(pk.avatar).convert("RGBA")
                bb = im.getbbox()
                if bb:
                    im = im.crop(bb)
                im.thumbnail((size, size))
                canvas = Image.new("RGBA", (size, size), BG)
                canvas.alpha_composite(im, ((size - im.width) // 2, (size - im.height) // 2))
                self.imgs[key] = ImageTk.PhotoImage(canvas)
            except (OSError, TypeError, AttributeError):
                self.imgs[key] = None
        return self.imgs[key]

    def name(self, pid):
        return tr(CharData(self.world.packs[pid]).name)     # 下拉選單的值也用這個，比對時兩邊一致

    # ------------------------------------------------------------ 大家
    def build_everyone(self):
        f = self.tabs["大家"]
        self.ev_list = ttk.Frame(f)
        self.ev_list.pack(fill="both", expand=True)
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(8, 0))
        ttk.Button(bar, text="把大家叫回主螢幕", command=self.world.gather).pack(side="left")
        ttk.Button(bar, text="新增小陽台", command=self.world.add_balcony).pack(side="left", padx=(6, 0))
        self.study_btn = ttk.Button(bar, text="陪我讀書 25 分鐘", command=self.toggle_study)
        self.study_btn.pack(side="left", padx=6)
        ttk.Label(bar, text="　丟食物：").pack(side="left")
        self.food_var = tk.StringVar()
        self.food_cb = ttk.Combobox(bar, textvariable=self.food_var, width=10, state="readonly")
        self.food_cb.pack(side="left")
        self.food_map = {}                             # 下拉選單顯示的字（可能是簡體）→ 食物名稱
        ttk.Button(bar, text="丟！", command=lambda: self.food_var.get() in self.food_map and self.world.drop_food(
            self.food_map[self.food_var.get()])).pack(
            side="left", padx=4)
        ttk.Button(bar, text="全部藏起來", command=self.world.toggle_hidden).pack(side="right")
        self.ev_adv = ttk.Label(f, foreground="#8a7d70")
        self.ev_adv.pack(anchor="w", pady=(6, 0))

    def fill_everyone(self):
        for c in self.ev_list.winfo_children():
            c.destroy()
        w = self.world
        present = {p.pack.id: p for p in w.pets}
        for i, pid in enumerate(w.packs):
            row = ttk.Frame(self.ev_list, padding=(4, 3))
            row.grid(row=i // 2, column=i % 2, sticky="ew", padx=4)
            self.ev_list.columnconfigure(i % 2, weight=1)
            img = self.avatar(pid)
            tk.Label(row, image=img, bg=BG).pack(side="left") if img else None
            info = ttk.Frame(row)
            info.pack(side="left", fill="x", expand=True, padx=6)
            lv, title, frac = progress(w.love.points(pid))
            ttk.Label(info, text=f"{self.name(pid)}　Lv{lv} {title}", font=self.big if pid in present else None).pack(
                anchor="w")
            pb = ttk.Progressbar(info, style="Love.Horizontal.TProgressbar", length=150, maximum=1.0)
            pb["value"] = frac
            pb.pack(anchor="w", pady=2)
            btns = ttk.Frame(row)
            btns.pack(side="right")
            if pid in present:
                p = present[pid]
                ttk.Button(btns, text="摸頭", width=5, command=lambda p=p: p.click(p.x, p.y - p.h * .85)).pack(side="left")
                ttk.Button(btns, text="回家", width=5, command=lambda p=p: w.remove_pet(p)).pack(side="left", padx=2)
            else:
                ttk.Button(btns, text="叫出來", width=7, command=lambda pid=pid: w.add_pet(pid),
                           state="normal" if len(w.pets) < 6 else "disabled").pack(side="left")
        self.study_btn.configure(text="結束陪讀" if w.studying() else "陪我讀書 25 分鐘")
        n = advice.recommend(w.settings["cache_mb"], w.sprite_h)[0]
        over = len(w.pets) > n
        self.ev_adv.configure(text=f"目前 {len(w.pets)} 隻，依你的設定建議 {n} 隻以內" +
                              ("（超過了：動作會比較常重新載入，可在「設定」調高記憶體上限）" if over else ""),
                              foreground="#c0702b" if over else "#8a7d70")
        emo = dict(FOODS)
        self.food_map = {f"{emo[n]} {tr(n)}": n for n in w.foods_present()}
        opts = list(self.food_map)
        self.food_cb.configure(values=opts)
        if self.food_var.get() not in opts:
            self.food_var.set(opts[0] if opts else "")

    def toggle_study(self):
        if self.world.studying():
            self.world.stop_study()
        else:
            self.world.start_study()
        self.fill_everyone()

    # ------------------------------------------------------------ 掛機（虛擬顯卡）
    def build_idle(self):
        f = self.tabs["掛機"]
        top = ttk.Frame(f)
        top.pack(fill="x")
        self.id_bal = ttk.Label(top, font=(ui_font(), 20, "bold"))
        self.id_bal.pack(side="left")
        self.id_rate = ttk.Label(top, foreground="#5a6f3a", font=(ui_font(), 11))
        self.id_rate.pack(side="left", padx=12, pady=(8, 0))
        mid = ttk.Frame(f)
        mid.pack(fill="x", pady=8)
        self.id_card = tk.Label(mid, bg=BG)
        self.id_card.pack(side="left")
        box = ttk.Frame(mid)
        box.pack(side="left", fill="both", expand=True, padx=12)
        self.id_name = ttk.Label(box, font=self.big)
        self.id_name.pack(anchor="w")
        self.id_info = ttk.Label(box, foreground="#8a7d70")
        self.id_info.pack(anchor="w", pady=(0, 6))
        self.id_oc_btn = ttk.Button(box, command=self.buy_oc)
        self.id_oc_btn.pack(fill="x")
        self.id_oc_pb = ttk.Progressbar(box, maximum=1.0, style="Love.Horizontal.TProgressbar")
        self.id_oc_pb.pack(fill="x", pady=(2, 0))
        self.id_oc_eta = ttk.Label(box, foreground="#8a7d70")
        self.id_oc_eta.pack(anchor="w", pady=(0, 6))
        self.id_up_btn = ttk.Button(box, command=self.buy_upgrade)
        self.id_up_btn.pack(fill="x")
        self.id_up_pb = ttk.Progressbar(box, maximum=1.0, style="Love.Horizontal.TProgressbar")
        self.id_up_pb.pack(fill="x", pady=(2, 0))
        self.id_up_eta = ttk.Label(box, foreground="#8a7d70")
        self.id_up_eta.pack(anchor="w")
        cols = ("year", "prod", "price", "state")
        self.id_tree = ttk.Treeview(f, columns=cols, show="tree headings", height=7)
        self.id_tree.heading("#0", text="顯卡")
        self.id_tree.column("#0", width=240)
        for c, lab, wd in (("year", "年份", 60), ("prod", "每秒產出（未超頻）", 150), ("price", "價格", 120),
                           ("state", "狀態", 90)):
            self.id_tree.heading(c, text=lab)
            self.id_tree.column(c, width=wd)
        self.id_tree.pack(fill="both", expand=True)
        ttk.Label(f, text="只有開著 DeskPet 時才會有收益（藏起來、玩遊戲時也算）。摸頭、抱抱、小遊戲、陪讀、完成待辦也會賺一點；"
                          "餵食 60 token；賭局的基本注 BB＝目前顯卡 10 秒的產出，一局最多 100 BB，贏家抽水 5%，資產不到 1 BB 不能玩。", foreground="#8a7d70",
                  wraplength=800, justify="left").pack(anchor="w", pady=(6, 0))
        self._idle_tier = None

    def fill_idle(self, full=False):
        from ..economy import GPUS, dur, fmt, price_of, prod_of
        from .gpuart import gpu_card
        e = self.world.eco
        self.id_bal.configure(text=f"💠 {fmt(e.balance)} token")
        self.id_rate.configure(text=f"每秒 +{fmt(e.production())}　·　賭局 BB {fmt(e.bb())}")
        name, year, kind = GPUS[e.tier]
        if full or self._idle_tier != (e.tier, e.oc):
            self._idle_tier = (e.tier, e.oc)
            self.imgs["gpu"] = ImageTk.PhotoImage(gpu_card(name, year, kind, e.oc))
            self.id_card.configure(image=self.imgs["gpu"])
            self.id_name.configure(text=f"{name}　（第 {e.tier + 1} / {len(GPUS)} 張）")
            self.id_info.configure(text=f"{year} 年　超頻 {e.oc}/10（每級 +15%）")
            t = self.id_tree
            t.delete(*t.get_children())
            for i, (n, y, _) in enumerate(GPUS):
                st = "▶ 使用中" if i == e.tier else "✓ 用過" if i <= e.d["best_tier"] else "🔒"
                t.insert("", "end", text=f"{i + 1:>2}. {n}", values=(y, fmt(prod_of(i)), fmt(price_of(i)) if i else "—", st))
            t.see(t.get_children()[min(len(GPUS) - 1, e.tier + 2)])
        oc = e.oc_cost()
        if oc is None:
            self.id_oc_btn.configure(text="超頻已經到頂了（Lv10）", state="disabled")
            self.id_oc_pb["value"], eta = 1.0, ""
        else:
            self.id_oc_btn.configure(text=f"超頻 Lv{e.oc} → Lv{e.oc + 1}（產出 +15%）　花 {fmt(oc)}",
                                     state="normal" if e.can_pay(oc) else "disabled")
            self.id_oc_pb["value"] = min(1.0, e.balance / oc)
            w = e.eta(oc)
            eta = "現在就買得起！" if w == 0 else f"照目前產出還要約 {dur(w)}"
        self.id_oc_eta.configure(text=eta)
        up = e.next_cost()
        if up is None:
            self.id_up_btn.configure(text="已經是最新的顯卡了！", state="disabled")
            self.id_up_pb["value"], eta = 1.0, "恭喜，全部收集完成"
        else:
            nxt = GPUS[e.tier + 1][0]
            self.id_up_btn.configure(text=f"換成 {nxt}（產出 ×3，超頻歸零）　花 {fmt(up)}",
                                     state="normal" if e.can_pay(up) else "disabled")
            self.id_up_pb["value"] = min(1.0, e.balance / up)
            w = e.eta(up)
            eta = "現在就買得起！" if w == 0 else f"照目前產出還要約 {dur(w)}"
        self.id_up_eta.configure(text=eta)

    def buy_oc(self):
        if self.world.eco.do_oc():
            p = self.world.focus
            if p:
                p.act("happy", "click")
                p.say(f"超頻成功！Lv{self.world.eco.oc}", secs=3)
        self.fill_idle(full=True)

    def buy_upgrade(self):
        from ..economy import fmt
        e = self.world.eco
        if e.do_upgrade():
            p = self.world.focus
            if p:
                p.act("happy", "click")
                p.say(f"新顯卡！{e.gpu} 到手～\n每秒 +{fmt(e.production())}", secs=5)
        self.fill_idle(full=True)

    # ------------------------------------------------------------ 動作圖鑑
    def build_gallery(self):
        f = self.tabs["動作圖鑑"]
        left = ttk.Frame(f)
        left.pack(side="left", fill="both", expand=True)
        top = ttk.Frame(left)
        top.pack(fill="x")
        ttk.Label(top, text="角色：").pack(side="left")
        self.gal_pack = tk.StringVar()
        names = [f"{self.name(pid)}（{pid}）" for pid in self.world.packs]
        self.gal_ids = list(self.world.packs)
        cb = ttk.Combobox(top, textvariable=self.gal_pack, values=names, state="readonly", width=22)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.fill_gallery())
        ttk.Label(top, text="　搜尋：").pack(side="left")
        self.gal_q = tk.StringVar()
        e = ttk.Entry(top, textvariable=self.gal_q, width=14)
        e.pack(side="left")
        e.bind("<KeyRelease>", lambda ev: self.fill_gallery())
        self.gal_tree = ttk.Treeview(left, show="tree", selectmode="browse")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.gal_tree.yview)
        self.gal_tree.configure(yscrollcommand=sb.set)
        self.gal_tree.pack(side="left", fill="both", expand=True, pady=(6, 0))
        sb.pack(side="left", fill="y", pady=(6, 0))
        self.gal_tree.bind("<<TreeviewSelect>>", lambda e: self.on_gallery_pick())
        self.gal_tree.bind("<Double-1>", lambda e: self.perform())
        right = ttk.Frame(f, width=320)
        right.pack(side="left", fill="y", padx=(10, 0))
        self.pv_label = tk.Label(right, bg="#f3ece3", width=300, height=280, text="選一個動作來預覽",
                                 font=(ui_font(), 10), fg="#8a7d70")
        self.pv_label.pack(pady=(0, 6))
        self.pv_info = ttk.Label(right, text="", wraplength=300, justify="left")
        self.pv_info.pack(anchor="w")
        self.pv_btn = ttk.Button(right, text="讓她做這個動作", command=self.perform)
        self.pv_btn.pack(fill="x", pady=6)
        ttk.Label(right, text="提示：點兩下也可以直接讓她做。\n♪ 代表有音效。", foreground="#8a7d70").pack(anchor="w")
        f = self.world.focus
        pid = f.pack.id if f else self.gal_ids[0]
        self.gal_pack.set(names[self.gal_ids.index(pid)])
        self.fill_gallery()

    def gal_pid(self):
        try:
            return self.gal_ids[[f"{self.name(p)}（{p}）" for p in self.gal_ids].index(self.gal_pack.get())]
        except ValueError:
            return self.gal_ids[0]

    def fill_gallery(self):
        t = self.gal_tree
        t.delete(*t.get_children())
        pk = self.world.packs[self.gal_pid()]
        q = self.gal_q.get().strip()
        cats = {}
        for a in pk.actions.values():
            if q and q not in a.label and q not in a.id and q not in a.category_label:
                continue
            cats.setdefault(a.category_label, []).append(a)
        for cat in sorted(cats):
            node = t.insert("", "end", text=f"{cat}（{len(cats[cat])}）", open=bool(q))
            for a in sorted(cats[cat], key=lambda a: a.label):
                t.insert(node, "end", iid=f"a::{a.id}", text=a.label + ("  ♪" if a.audio else ""))
        present = self.world.find(pk.id) is not None
        self.pv_btn.configure(text="讓她做這個動作" if present else f"叫{self.name(pk.id)}出來做這個動作")

    def on_gallery_pick(self):
        sel = self.gal_tree.selection()
        if not sel or not sel[0].startswith("a::"):
            return
        aid = sel[0][3:]
        pid = self.gal_pid()
        a = self.world.packs[pid].actions[aid]
        self.preview = (pid, aid)
        self.preview_t0 = time.perf_counter()
        self.world.cache.request(pid, aid, PREVIEW_H, urgent=0)
        self.pv_info.configure(text=f"{a.label}\n分類：{a.category_label}　{a.count} 幀　"
                                    f"約 {a.count / a.fps:.0f} 秒" + ("\n有音效 ♪" if a.audio else ""))
        self.pv_label.configure(image="", text="載入中……")

    def draw_preview(self):
        pid, aid = self.preview
        c = self.world.cache.get((pid, aid, PREVIEW_H))
        if c is None:
            if self.world.paused():
                self.world.poll_cache()                 # 主迴圈停了：自己收
            return
        i = int((time.perf_counter() - self.preview_t0) * c.fps) % len(c.frames)
        im = Image.frombytes("RGBA", (c.w, c.h), c.frames[i], "raw", "BGRa")
        if im.width > 300 or im.height > 280:
            im.thumbnail((300, 280))
        canvas = Image.new("RGBA", (300, 280), "#f3ece3")
        canvas.alpha_composite(im, ((300 - im.width) // 2, 280 - im.height - 6))
        self.preview_img = ImageTk.PhotoImage(canvas)
        self.pv_label.configure(image=self.preview_img, text="", width=300, height=280)

    def perform(self):
        if not self.preview:
            return
        pid, aid = self.preview
        p = self.world.find(pid) or self.world.add_pet(pid)
        if p is None:
            return
        if p.state in ("idle", "act", "walk", "sleep", "edge"):
            self.world.menu.do_action(p, aid)
        else:
            p.say("等我落地再說～", secs=2)
        self.fill_gallery()

    # ------------------------------------------------------------ 待辦
    def build_todo(self):
        f = self.tabs["待辦"]
        form = ttk.Frame(f)
        form.pack(fill="x")
        ttk.Label(form, text="事項").grid(row=0, column=0, sticky="w")
        ttk.Label(form, text="時間").grid(row=0, column=1, sticky="w", padx=(6, 0))
        ttk.Label(form, text="誰來提醒").grid(row=0, column=2, sticky="w", padx=(6, 0))
        ttk.Label(form, text="重複").grid(row=0, column=3, sticky="w", padx=(6, 0))
        self.td_text = tk.StringVar()
        self.td_when = tk.StringVar()
        self.td_who = tk.StringVar(value=tr("隨便一隻"))
        self.td_rep = tk.StringVar(value=tr(REPEATS[0][1]))
        e = ttk.Entry(form, textvariable=self.td_text, width=28)
        e.grid(row=1, column=0, sticky="ew")
        e.bind("<Return>", lambda ev: self.add_todo())
        e2 = ttk.Entry(form, textvariable=self.td_when, width=16)
        e2.grid(row=1, column=1, padx=(6, 0))
        e2.bind("<Return>", lambda ev: self.add_todo())
        self.td_who_cb = ttk.Combobox(form, textvariable=self.td_who, state="readonly", width=14)
        self.td_who_cb.grid(row=1, column=2, padx=(6, 0))
        ttk.Combobox(form, textvariable=self.td_rep, values=[tr(r[1]) for r in REPEATS], state="readonly",
                     width=12).grid(row=1, column=3, padx=(6, 0))
        ttk.Button(form, text="新增", command=self.add_todo).grid(row=1, column=4, padx=(6, 0))
        form.columnconfigure(0, weight=1)
        self.td_msg = ttk.Label(f, text="時間可以打：9:30、930、9點半、下午3點、30分鐘後、45秒後、明天早上8點；空白＝不提醒",
                                foreground="#8a7d70")
        self.td_msg.pack(anchor="w", pady=4)
        quick = ttk.Frame(f)
        quick.pack(fill="x")
        ttk.Label(quick, text="提醒我：").pack(side="left")
        for mins in (5, 10, 25, 60):
            ttk.Button(quick, text=f"{mins} 分鐘後", command=lambda m=mins: self.quick(m)).pack(side="left", padx=2)
        cols = ("when", "left", "text", "who", "rep")
        self.td_tree = ttk.Treeview(f, columns=cols, show="headings", selectmode="browse")
        for c, lab, wd in (("when", "時間", 110), ("left", "還有", 90), ("text", "事項", 280), ("who", "誰提醒", 90),
                           ("rep", "重複", 90)):
            self.td_tree.heading(c, text=lab)
            self.td_tree.column(c, width=wd, anchor="w")
        self.td_tree.tag_configure("done", foreground="#aaa")
        self.td_tree.pack(fill="both", expand=True, pady=6)
        self.td_tree.bind("<Double-1>", lambda e: self.toggle_done())
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Button(bar, text="完成／取消完成", command=self.toggle_done).pack(side="left")
        ttk.Button(bar, text="刪除", command=self.del_todo).pack(side="left", padx=4)
        ttk.Button(bar, text="清掉已完成的", command=self.clear_done).pack(side="left")

    def who_options(self):
        return [tr("隨便一隻")] + [f"{self.name(pid)}（{pid}）" for pid in self.world.packs]

    def fill_todo(self):
        self.td_who_cb.configure(values=self.who_options())
        import datetime
        t = self.td_tree
        sel = t.selection()
        t.delete(*t.get_children())
        now = datetime.datetime.now()
        reps = dict(REPEATS)
        for td in self.world.todos.sorted():
            at = td.get("at")
            if at:
                dt = datetime.datetime.fromisoformat(at)
                when, left = when_text(dt), left_text((dt - now).total_seconds())
            else:
                when, left = ("已提醒" if td.get("fired") else "—"), ""
            who = self.name(td["who"]) if td.get("who") in self.world.packs else "隨便一隻"
            t.insert("", "end", iid=td["id"], values=(when, "完成 ✓" if td.get("done") else left,
                                                       td["text"], who, reps.get(td.get("repeat", "none"), "")),
                     tags=("done",) if td.get("done") else ())
        if sel and t.exists(sel[0]):
            t.selection_set(sel[0])

    def add_todo(self):
        who = self.td_who.get()
        pid = who[who.rfind("（") + 1:-1] if "（" in who else None
        rep = next((k for k, v in REPEATS if tr(v) == self.td_rep.get()), "none")
        ok, msg = self.world.todos.add(self.td_text.get(), self.td_when.get(), who=pid, repeat=rep)
        self.td_msg.configure(text=msg, foreground="#3a7d44" if ok else "#c0392b")
        if ok:
            self.td_text.set("")
            self.td_when.set("")
            self.fill_todo()

    def quick(self, mins):
        ok, msg = self.world.todos.add(self.td_text.get() or f"{mins} 分鐘到了", f"{mins}分鐘後")
        self.td_msg.configure(text=msg, foreground="#3a7d44" if ok else "#c0392b")
        self.td_text.set("")
        self.fill_todo()

    def selected_todo(self):
        sel = self.td_tree.selection()
        return next((t for t in self.world.todos.items if sel and t["id"] == sel[0]), None)

    def toggle_done(self):
        td = self.selected_todo()
        if td:
            self.world.todos.set_done(td["id"], not td.get("done"))
            self.fill_todo()

    def del_todo(self):
        td = self.selected_todo()
        if td:
            self.world.todos.remove(td["id"])
            self.fill_todo()

    def clear_done(self):
        for td in [t for t in self.world.todos.items if t.get("done")]:
            self.world.todos.remove(td["id"])
        self.fill_todo()

    # ------------------------------------------------------------ 小遊戲
    def build_games(self):
        f = self.tabs["小遊戲"]
        top = ttk.Frame(f)
        top.pack(fill="x")
        ttk.Label(top, text="跟誰玩：").pack(side="left")
        self.gm_who = tk.StringVar()
        self.gm_cb = ttk.Combobox(top, textvariable=self.gm_who, state="readonly", width=20)
        self.gm_cb.pack(side="left")
        g = self.world.games
        self.gm_info = ttk.Label(f, foreground="#5a6f3a")
        self.gm_info.pack(anchor="w", pady=(4, 0))
        rows = [
            ("跟她玩（選項會浮在她旁邊，直接點）", [
                ("✊ 猜拳", lambda p: g.play(self.world, p, "rps")),
                ("🍬 猜糖果", lambda p: g.play(self.world, p, "candy")),
                ("🎲 比大小", lambda p: g.play(self.world, p, "dice"))]),
            ("賭場（賠率已含莊家優勢，不另外抽水）", [
                ("🐆 骰寶", lambda p: g.play(self.world, p, "sicbo")),
                ("🃏 高低牌", lambda p: g.play(self.world, p, "hilo")),
                ("🏃 寵物賽跑", lambda p: g.play(self.world, p, "race"))]),
            ("其他", [("今日運勢", lambda p: g.fortune(self.world, p)),
                     ("今天吃什麼", lambda p: g.what_to_eat(self.world, p))]),
        ]
        for title, btns in rows:
            fr = ttk.LabelFrame(f, text=title, padding=8)
            fr.pack(fill="x", pady=4)
            for lab, fn in btns:
                ttk.Button(fr, text=lab, command=lambda fn=fn: self.play(fn)).pack(side="left", padx=3)
        fr = ttk.LabelFrame(f, text="「今天吃什麼」的清單（一行一個）", padding=8)
        fr.pack(fill="both", expand=True, pady=4)
        self.foods_txt = tk.Text(fr, height=6, font=(ui_font(), 10))
        self.foods_txt.pack(fill="both", expand=True)
        ttk.Button(fr, text="儲存清單", command=self.save_foods).pack(anchor="e", pady=(4, 0))
        self.foods_txt.insert("1.0", "\n".join(self.world.settings.get("foods") or g.DEFAULT_FOODS))

    def label_of(self, p):
        return f"{tr(p.data.name)}（{p.pack.id}）"

    def fill_games(self):
        opts = [self.label_of(p) for p in self.world.pets]
        self.gm_cb.configure(values=opts)
        f = self.world.focus
        self.gm_who.set(self.label_of(f) if f else "")
        from ..economy import fmt
        e = self.world.eco
        from ..economy import MAX_BB
        ok = e.balance >= e.bb()
        self.gm_info.configure(text=f"資產 {fmt(e.balance)} token・基本注 BB {fmt(e.bb())}（{e.gpu} 10 秒的產出）・"
                                    f"一局上限 {MAX_BB} BB・猜拳／猜糖果／比大小贏家抽水 5%" + ("" if ok else "　⚠ 資產不到 1 BB，不能玩"),
                               foreground="#5a6f3a" if ok else "#c0392b")

    def on_focus(self, p):
        """換了互動對象：小遊戲的「跟誰玩」、圖鑑的角色都跟著換。"""
        if not self.alive:
            return
        try:
            self.gm_who.set(self.label_of(p))
            names = [f"{self.name(x)}（{x}）" for x in self.gal_ids]
            if p.pack.id in self.gal_ids and self.gal_pid() != p.pack.id:
                self.gal_pack.set(names[self.gal_ids.index(p.pack.id)])
                self.fill_gallery()
        except tk.TclError:
            pass

    def play(self, fn):
        who = self.gm_who.get()
        pid = who[who.rfind("（") + 1:-1] if "（" in who else None
        p = self.world.find(pid) if pid else None
        p = p or self.world.focus                      # 選的那隻不在了：改用互動對象
        if p is None:
            return
        self.world.set_focus(p)
        if p.state in ("drag", "air"):
            return p.say("等我一下！", secs=2)
        if p.state == "edge":
            p.leave_edge()
        if p.state == "sleep":
            p.state = "idle"
        fn(p)

    def save_foods(self):
        foods = [l.strip() for l in self.foods_txt.get("1.0", "end").splitlines() if l.strip()]
        self.world.set_setting("foods", foods)

    # ------------------------------------------------------------ 紀錄
    def build_records(self):
        f = self.tabs["紀錄"]
        self.rec_head = ttk.Label(f, font=self.big)
        self.rec_head.pack(anchor="w")
        self.rec_stats = ttk.Label(f, justify="left")
        self.rec_stats.pack(anchor="w", pady=6)
        cols = ("lv", "title", "pts", "next")
        self.rec_tree = ttk.Treeview(f, columns=cols, show="tree headings", height=10)
        self.rec_tree.heading("#0", text="角色")
        self.rec_tree.column("#0", width=200)
        for c, lab, wd in (("lv", "等級", 60), ("title", "稱號", 120), ("pts", "好感度", 80), ("next", "下一級還要", 100)):
            self.rec_tree.heading(c, text=lab)
            self.rec_tree.column(c, width=wd)
        self.rec_tree.pack(fill="both", expand=True)
        ttk.Label(f, text="稱號：" + " → ".join(TITLES), foreground="#8a7d70", wraplength=760).pack(anchor="w", pady=4)

    def fill_records(self):
        from ..love import LEVELS, level_of
        L = self.world.love
        self.rec_head.configure(text=f"我們認識第 {L.days_known()} 天了")
        st = self.world.settings["stats"]
        today = L.today()
        from ..economy import fmt
        d = self.world.eco.d
        self.rec_stats.configure(
            text="今天：" + "　".join(f"{n} {today.get(k, 0)}" for k, n in STAT_NAMES) + "\n"
                 "全部：" + "　".join(f"{n} {st.get(k, 0)}" for k, n in STAT_NAMES) + "\n"
                 f"token：掛機賺 {fmt(d['earned_idle'])}　互動賺 {fmt(d['earned_play'])}　"
                 f"賭局贏 {fmt(d['bet_won'])}／輸 {fmt(d['bet_lost'])}（抽水 {fmt(d.get('rake', 0))}）　"
                 f"食物花 {fmt(d['spent_food'])}　"
                 f"顯卡花 {fmt(d['spent_gpu'])}")
        t = self.rec_tree
        t.delete(*t.get_children())
        for pid in sorted(self.world.packs, key=lambda p: -L.points(p)):
            pts = L.points(pid)
            lv = level_of(pts)
            nxt = LEVELS[lv + 1] - pts if lv + 1 < len(LEVELS) else "—"
            t.insert("", "end", text=self.name(pid), image=self.avatar(pid, 20) or "",
                     values=(f"Lv{lv + 1}", TITLES[lv], pts, nxt))

    # ------------------------------------------------------------ 設定
    def build_settings(self):
        """兩欄：左邊外觀與聲音、數量上限；右邊效能、素材與記憶體。全部要在預設大小的視窗裡看得到。"""
        f = self.tabs["設定"]
        w, s = self.world, self.world.settings
        self._vars = []
        f.columnconfigure(0, weight=1, uniform="col")
        f.columnconfigure(1, weight=1, uniform="col")
        hint = "#8a7d70"

        def box(title, col, r):
            fr = ttk.LabelFrame(f, text=title, padding=(10, 6))
            fr.grid(row=r, column=col, sticky="nsew", padx=4, pady=3)
            return fr

        def row(fr, r, label, widget):
            ttk.Label(fr, text=label).grid(row=r, column=0, sticky="w", pady=2)
            widget.grid(row=r, column=1, sticky="w", pady=2, padx=(8, 0))

        def combo(fr, r, label, key, values, cast=str, on=None):
            v = tk.StringVar(value=str(s[key]))
            cb = ttk.Combobox(fr, textvariable=v, values=[str(x) for x in values], state="readonly", width=8)
            cb.bind("<<ComboboxSelected>>", lambda e: (on or (lambda x: w.set_setting(key, x)))(cast(v.get())))
            self._vars.append(v)
            row(fr, r, label, cb)

        def check(fr, r, label, key, default=True):
            v = tk.BooleanVar(value=bool(s.get(key, default)))
            ttk.Checkbutton(fr, text=label, variable=v, command=lambda: w.set_setting(key, v.get())).grid(
                row=r, column=0, columnspan=2, sticky="w", pady=1)
            self._vars.append(v)

        def note(fr, r, text):
            ttk.Label(fr, text=text, foreground=hint, wraplength=360, justify="left").grid(
                row=r, column=0, columnspan=2, sticky="w")

        # ---- 左欄
        a = box("外觀與聲音", 0, 0)
        combo(a, 0, "大小", "size", list(SIZES), on=w.set_size)
        combo(a, 1, "走路速度", "speed", list(WALK_SPEED))
        check(a, 2, "動作音效", "sfx")
        vol = tk.DoubleVar(value=s["volume"])
        sc = ttk.Scale(a, from_=0, to=1, variable=vol, length=150,
                       command=lambda v: w.set_setting("volume", round(float(v), 2)))
        self._vars.append(vol)
        row(a, 3, "音量", sc)
        check(a, 4, "安靜模式（不說話、不出聲）", "quiet", False)
        check(a, 5, "角色之間聊天", "chat")
        check(a, 6, "整點報時、提醒吃飯", "hourly")
        check(a, 7, "會跳到視窗上面走來走去", "climb")
        from ..i18n import LANGS
        names = list(LANGS.values())
        lv = tk.StringVar(value=LANGS.get(s.get("lang"), names[0]))
        lcb = ttk.Combobox(a, textvariable=lv, values=names, state="readonly", width=8)   # 語言名稱用各自的寫法，不轉
        lcb.bind("<<ComboboxSelected>>", lambda e: w.set_setting(
            "lang", next(k for k, n in LANGS.items() if n == lv.get())))
        self._vars.append(lv)
        row(a, 8, "語言", lcb)

        b = box("數量上限", 0, 1)
        combo(b, 0, "小陽台", "max_balconies", [1, 2, 3, 5, 8, 10], cast=int)
        combo(b, 1, "畫面上的食物", "max_items", [5, 10, 20, 30, 50], cast=int)
        note(b, 2, "調低不會刪掉已經有的，只是不能再新增（食物放一陣子會自己消失）。")

        # ---- 右欄
        c = box("流暢度與效能", 1, 0)
        combo(c, 0, "拖曳、丟擲、掉落的 FPS", "motion_fps", [30, 60, 90], cast=int)
        note(c, 1, "只在拖曳、丟擲、掉落那一兩秒用到，平常待機不受影響。螢幕 144Hz 以上建議 90。")
        check(c, 2, "全螢幕（遊戲、影片）時躲起來，並停止所有動畫與音效", "hide_fullscreen")
        check(c, 3, "　只躲遊戲那個螢幕上的（另一個螢幕照常）", "hide_only_that_monitor", False)
        combo(c, 4, "動畫記憶體上限（MB）", "cache_mb", [128, 256, 512, 1024], cast=int)
        combo(c, 5, "磁碟快取上限（MB）", "disk_cache_mb", [300, 600, 1200, 2400], cast=int)
        auto = tk.BooleanVar(value=w.autostart())
        self._vars.append(auto)
        ttk.Checkbutton(c, text="開機自動啟動", variable=auto, command=lambda: w.set_autostart(auto.get())).grid(
            row=6, column=0, columnspan=2, sticky="w", pady=1)

        d = box("素材與記憶體", 1, 1)
        self.dir_lbl = ttk.Label(d, text=str(s.pets_dir), foreground=hint, wraplength=360, justify="left")
        self.dir_lbl.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Button(d, text="更換素材資料夾…（重新啟動後生效）", command=self.pick_dir).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(2, 4))
        self.mem_lbl = ttk.Label(d, foreground=hint)
        self.mem_lbl.grid(row=2, column=0, columnspan=2, sticky="w")
        self.adv_lbl = ttk.Label(f, foreground="#5a6f3a", wraplength=800, justify="left")
        self.adv_lbl.grid(row=2, column=0, columnspan=2, sticky="w", padx=6, pady=(4, 0))
        self.update_mem()

    def update_mem(self):
        if not self.alive:
            return
        used = self.world.cache.used() / 1024 / 1024
        self.mem_lbl.configure(text=f"目前動畫快取：{used:.0f} MB（{len(self.world.cache.clips)} 段動作）")
        s = self.world.settings
        self.adv_lbl.configure(text="建議：" + advice.text(s["cache_mb"], s["size"], len(self.world.pets))
                               + f"\n這個記憶體上限下各大小的建議：{advice.table(s['cache_mb'])}")
        self.win.after(3000, self.update_mem)

    def pick_dir(self):
        d = filedialog.askdirectory(parent=self.win, title="選擇 aboutme-pets 的 pets 資料夾")
        if d:
            self.world.set_setting("pets_dir", d)
            self.dir_lbl.configure(text=d + "（重新啟動後生效）")
