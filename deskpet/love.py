"""好感度（10 級，每級有稱號）與互動統計。資料存在 settings["love"]、settings["stats"]。"""
import datetime
import time

LEVELS = [0, 10, 30, 60, 100, 160, 240, 340, 460, 600]
TITLES = ["初次見面", "認識", "熟悉", "朋友", "好朋友", "摯友", "知己", "家人", "心靈相通", "永遠在一起"]
PAT_DAILY_CAP = 30                     # 摸頭一天最多加這麼多，避免狂點刷分


def level_of(points):
    lv = 0
    for i, need in enumerate(LEVELS):
        if points >= need:
            lv = i
    return lv


def progress(points):
    """(等級 1~10, 稱號, 這一級的進度 0~1)"""
    lv = level_of(points)
    if lv + 1 < len(LEVELS):
        a, b = LEVELS[lv], LEVELS[lv + 1]
        frac = (points - a) / (b - a)
    else:
        frac = 1.0
    return lv + 1, TITLES[lv], frac


class Love:
    def __init__(self, world):
        self.world = world
        s = world.settings
        s.setdefault("love", {})
        s.setdefault("stats", {})
        s.setdefault("first_day", datetime.date.today().isoformat())
        self.dirty_at = 0

    def points(self, pack_id):
        return self.world.settings["love"].get(pack_id, 0)

    def add(self, pet, n, kind=None):
        """回傳是否升級。"""
        s = self.world.settings
        today = datetime.date.today().isoformat()
        st = s["stats"]
        if kind:
            st[kind] = st.get(kind, 0) + 1
            day = st.setdefault("days", {}).setdefault(today, {})
            day[kind] = day.get(kind, 0) + 1
            if kind == "pat":
                if day[kind] > PAT_DAILY_CAP:
                    n = 0
        if len(st.get("days", {})) > 60:                 # 只留最近 60 天
            for k in sorted(st["days"])[:-60]:
                del st["days"][k]
        eco = getattr(self.world, "eco", None)
        if eco is not None and kind:
            eco.reward(kind)
        if n <= 0:
            self.mark()
            return False
        before = level_of(self.points(pet.pack.id))
        s["love"][pet.pack.id] = self.points(pet.pack.id) + n
        after = level_of(s["love"][pet.pack.id])
        self.mark()
        if after > before:
            text = f"♥ 好感度 Lv{after + 1}「{TITLES[after]}」\n" + (pet.data.line("levelup") or "")
            self.world.root.after(3500, lambda: pet in self.world.pets and pet.say(text, secs=5))
            return True
        return False

    def mark(self):
        """延遲存檔：互動很頻繁，不要每次都寫磁碟。"""
        self.dirty_at = self.dirty_at or time.perf_counter()

    def flush(self, force=False):
        if self.dirty_at and (force or time.perf_counter() - self.dirty_at > 10):
            self.dirty_at = 0
            self.world.settings.save()

    def days_known(self):
        try:
            d0 = datetime.date.fromisoformat(self.world.settings["first_day"])
        except (KeyError, ValueError):
            return 1
        return (datetime.date.today() - d0).days + 1

    def today(self):
        return self.world.settings["stats"].get("days", {}).get(datetime.date.today().isoformat(), {})
