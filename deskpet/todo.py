"""待辦提醒。時間解析與重複規則移植自 AIchanDesk（MIT）。資料存在 settings["todos"]。"""
import datetime
import re
import uuid


def parse_when(text, now=None):
    """9:30、930、9點半、下午3點、15.30、3pm、30秒後、30分鐘後、1小時後、明天下午2點……
    回傳 datetime（已經過了就算明天）；看不懂回傳 None；空白回傳 False。"""
    now = now or datetime.datetime.now()
    from .assets.pack import to_trad
    t = to_trad(text.strip().lower())                  # 簡體輸入（10分钟后、下午3点）先轉繁體再解析
    if not t:
        return False
    t = t.translate(str.maketrans("０１２３４５６７８９：．", "0123456789:."))
    t = t.replace(" ", "")
    m = re.fullmatch(r"\+?(?:(\d+(?:\.\d+)?)個?(?:小時|鐘頭|hr|h))?(?:(\d+(?:\.\d+)?)(?:分鐘|分|min|m))?"
                     r"(?:(\d+(?:\.\d+)?)(?:秒鐘|秒|sec|s))?後?", t)
    if m and any(m.groups()):
        secs = round(float(m.group(1) or 0) * 3600 + float(m.group(2) or 0) * 60 + float(m.group(3) or 0))
        return (now + datetime.timedelta(seconds=max(1, secs))).replace(microsecond=0)
    m = re.fullmatch(r"\+(\d+)", t)
    if m:
        return (now + datetime.timedelta(minutes=int(m.group(1)))).replace(microsecond=0)
    days = 0
    for k, dd in (("大後天", 3), ("後天", 2), ("明天", 1), ("明早", 1), ("今天", 0), ("今晚", 0)):
        if t.startswith(k):
            days, t = dd, t[len(k):]
            if k == "明早":
                t = "早上" + t
            if k == "今晚":
                t = "晚上" + t
            break
    pm = am = False
    for k in ("下午", "晚上", "傍晚", "pm", "p.m."):
        if k in t:
            pm, t = True, t.replace(k, "")
    for k in ("早上", "上午", "清晨", "am", "a.m."):
        if k in t:
            am, t = True, t.replace(k, "")
    noon = "中午" in t
    night = "凌晨" in t or "半夜" in t
    t = t.replace("中午", "").replace("凌晨", "").replace("半夜", "")
    m = re.fullmatch(r"(\d{1,2})(?:[:.點時](\d{1,2})?)?(分)?(半)?", t)
    if m:
        hh = int(m.group(1))
        mm = 30 if m.group(4) else int(m.group(2) or 0)
    else:
        m = re.fullmatch(r"(\d{1,2})(\d{2})", t)
        if not m:
            return None
        hh, mm = int(m.group(1)), int(m.group(2))
    if pm and hh < 12:
        hh += 12
    if (am or night) and hh == 12:
        hh = 0
    if noon and hh < 6:
        hh += 12
    if hh > 23 or mm > 59:
        return None
    due = now.replace(hour=hh, minute=mm, second=0, microsecond=0) + datetime.timedelta(days=days)
    if due <= now:
        due += datetime.timedelta(days=1)
    return due


REPEATS = [("none", "不重複"), ("daily", "每天"), ("weekdays", "平日（一～五）"), ("weekend", "週末"), ("weekly", "每週")]


def repeat_ok(day, rep):
    wd = day.weekday()
    return rep in ("daily", "weekly", "none") or (rep == "weekdays" and wd < 5) or (rep == "weekend" and wd >= 5)


def first_due(due, rep):
    while not repeat_ok(due, rep):
        due += datetime.timedelta(days=1)
    return due


def next_due(due, rep, now=None):
    now = now or datetime.datetime.now()
    step = datetime.timedelta(days=7 if rep == "weekly" else 1)
    due += step
    while due <= now or not repeat_ok(due, rep):
        due += step
    return due


def when_text(at):
    now = datetime.datetime.now()
    d = (at.date() - now.date()).days
    day = "今天" if d == 0 else "明天" if d == 1 else "後天" if d == 2 else f"{at.month}/{at.day}"
    return f"{day} {at:%H:%M}"


def left_text(secs):
    secs = max(0, int(secs))
    if secs < 60:
        return f"{secs} 秒"
    if secs < 3600:
        return f"{secs // 60} 分鐘"
    h, m = divmod(secs // 60, 60)
    return f"{h} 小時 {m} 分" if m else f"{h} 小時"


class Todos:
    """待辦清單；World 每 2 秒呼叫 tick()。"""

    def __init__(self, world):
        self.world = world
        world.settings.setdefault("todos", [])

    @property
    def items(self):
        return self.world.settings["todos"]

    def add(self, text, when_text_, who=None, repeat="none"):
        """回傳 (成功與否, 訊息)。"""
        text = text.strip()
        if not text:
            return False, "要提醒什麼呢？"
        at = parse_when(when_text_)
        if at is None:
            return False, "看不懂這個時間：試試 9:30、下午3點、30分鐘後、明天早上8點"
        td = {"id": uuid.uuid4().hex[:8], "text": text, "who": who, "repeat": repeat, "done": False,
              "time": when_text_.strip(), "warned": False}
        if at:
            td["at"] = first_due(at, repeat).isoformat(timespec="seconds")
            td["long"] = (datetime.datetime.fromisoformat(td["at"]) - datetime.datetime.now()).total_seconds() > 600
        self.items.append(td)
        self.world.settings.save()
        return True, (f"好，{when_text(datetime.datetime.fromisoformat(td['at']))} 提醒你" if at else "記下來了")

    def remove(self, tid):
        self.world.settings["todos"] = [t for t in self.items if t["id"] != tid]
        self.world.settings.save()

    def set_done(self, tid, done=True):
        for t in self.items:
            if t["id"] == tid:
                t["done"] = done
                self.world.settings.save()
                if done:
                    self.world.praise_done(t)
                return

    def tick(self):
        now = datetime.datetime.now()
        changed = False
        for t in self.items:
            if t.get("done") or not t.get("at"):
                continue
            at = datetime.datetime.fromisoformat(t["at"])
            left = (at - now).total_seconds()
            if 0 < left <= 300 and not t.get("warned") and t.get("long", True):
                t["warned"] = True
                changed = True
                self.world.remind(t, soon=True)
            if left <= 0:
                self.world.remind(t)
                if t.get("repeat", "none") != "none":
                    t["at"] = next_due(at, t["repeat"], now).isoformat(timespec="seconds")
                    t["warned"] = False
                else:
                    t["at"] = None
                    t["fired"] = True
                changed = True
        if changed:
            self.world.settings.save()

    def sorted(self):
        def key(t):
            at = t.get("at")
            return (t.get("done", False), at is None, at or "")
        return sorted(self.items, key=key)
