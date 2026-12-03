"""台詞、時段、節日（時段與節日判斷移植自 AIchanDesk）。"""
import datetime
import json
import random

from .config import DATA_DIR

GENERIC = {
    "idle": ["在呢～", "今天也辛苦了", "要不要休息一下？", "嘿嘿～", "（東張西望）"],
    "pat": ["嘿嘿～", "好舒服～", "再摸一下嘛"],
    "happy": ["好開心！", "耶～"],
    "surprised": ["哇！", "嚇我一跳！"],
    "sleeping": ["Zzz……", "呼……"],
    "wake": ["嗯？", "我沒睡著喔！"],
    "drag": ["放我下來～", "好高！"],
    "land": ["著地！", "呼～"],
    "dizzy": ["頭好暈……", "天旋地轉……"],
    "fly": ["飛高高～！", "咻——！"],
    "catch": ["接住了！", "嘿嘿，被你接住了", "呼～得救了"],
    "annoyed": ["哼！", "不要一直戳啦！"],
    "bye": ["掰掰～", "下次見！"],
    "welcome": ["歡迎回來！", "你回來啦～"],
    "meal": ["該吃飯囉！"],
    "late": ["很晚了，早點睡喔"],
}

PERIODS = [(5, 11, "morning"), (11, 14, "noon"), (14, 18, "afternoon"), (18, 23, "evening"),
           (23, 26, "night"), (2, 5, "dawn")]
LUNAR = {
    2026: {"spring": (2, 17), "lantern": (3, 3), "dragonboat": (6, 19), "midautumn": (9, 25)},
    2027: {"spring": (2, 6), "lantern": (2, 20), "dragonboat": (6, 9), "midautumn": (9, 15)},
    2028: {"spring": (1, 26), "lantern": (2, 9), "dragonboat": (5, 28), "midautumn": (10, 3)},
    2029: {"spring": (2, 13), "lantern": (2, 27), "dragonboat": (6, 16), "midautumn": (9, 22)},
    2030: {"spring": (2, 3), "lantern": (2, 17), "dragonboat": (6, 5), "midautumn": (9, 12)},
}
TIME_LINES = [
    (0, 5, ["現在{t}了，你還不睡覺！", "都{t}了，明天會起不來喔", "這麼晚了還醒著？{t}了耶"]),
    (5, 9, ["早安！現在{t}，吃早餐了嗎？", "{t}了，今天也要加油喔"]),
    (9, 11.5, ["{t}了，今天的進度還順利嗎？", "{t}，喝杯水吧～"]),
    (11.5, 13.5, ["{t}了，該吃午餐囉！", "{t}，午餐想吃什麼？"]),
    (13.5, 15, ["{t}了，吃飽飯會不會想睡？", "{t}，打起精神來～"]),
    (15, 16.5, ["{t}了，要不要來點下午茶？", "{t}，休息一下眼睛吧"]),
    (16.5, 18, ["{t}了，今天快結束囉，加油！"]),
    (18, 20, ["{t}了，晚餐想吃什麼？", "{t}，吃晚餐了嗎？"]),
    (20, 22.5, ["{t}了，今天辛苦了", "{t}，要不要放鬆一下？"]),
    (22.5, 24, ["{t}了，差不多該準備睡覺囉", "都{t}了，別熬夜喔"]),
]


def festival_today():
    d = datetime.date.today()
    md = (d.month, d.day)
    if md == (1, 1):
        return "fest_newyear"
    if md == (10, 31):
        return "fest_halloween"
    if md in ((12, 24), (12, 25)):
        return "fest_christmas"
    lun = LUNAR.get(d.year, {})
    if "spring" in lun and 0 <= (d - datetime.date(d.year, *lun["spring"])).days < 7:
        return "fest_spring"
    for k in ("lantern", "dragonboat", "midautumn"):
        if lun.get(k) == md:
            return "fest_" + k
    return None


def period_now():
    h = datetime.datetime.now().hour
    hh = h + 24 if h < 2 else h
    for a, b, name in PERIODS:
        if a <= hh < b:
            return name
    return "dawn"


def meal_period():
    h = datetime.datetime.now().hour
    return "morning" if 5 <= h < 10 else "noon" if 10 <= h < 15 else "evening"


def time_text(now=None):
    now = now or datetime.datetime.now()
    h, m = now.hour, now.minute
    part = ("半夜" if h == 0 else "凌晨" if h < 5 else "早上" if h < 11 else "中午" if h < 13
            else "下午" if h < 18 else "晚上")
    h12 = 12 if h == 0 else (h if h <= 12 else h - 12)
    tail = "點半" if 25 <= m < 45 else "點多" if m >= 45 else "點"
    return f"{part} {h12} {tail}"


def fill(text):
    """把台詞裡的 {h}（例：凌晨 1）、{t}（例：凌晨 1 點半）換成現在時間。"""
    if not text or "{" not in text:
        return text
    now = datetime.datetime.now()
    t = time_text(now)
    return text.replace("{t}", t).replace("{h}", t.rsplit(" ", 1)[0])


def time_line():
    now = datetime.datetime.now()
    hf = now.hour + now.minute / 60
    for a, b, opts in TIME_LINES:
        if a <= hf < b:
            return random.choice(opts).format(t=time_text(now))
    return None


# 動作名稱關鍵字 → 角色台詞的 key（沿用 AIchanDesk 的台詞分類）
KW_KEYS = [
    (("哼歌", "唱歌", "唱"), ("hum",)), (("舞",), ("happy", "proud")), (("哈欠",), ("yawn",)),
    (("伸懒腰",), ("stretch",)), (("写代码", "记录", "写", "清点", "归档"), ("writing",)),
    (("思考",), ("thinking",)), (("书", "读"), ("reading",)), (("画", "描", "绘", "水彩"), ("drawing",)),
    (("生气", "傲娇", "鼓腮", "跺脚"), ("annoyed", "puffed")), (("吓", "惊讶"), ("surprised", "oops")),
    (("开心", "雀跃", "跃动", "狂喜", "庆祝"), ("happy",)), (("小憩", "沉眠", "瞌睡"), ("sleeping",)),
    (("挥手", "屈膝礼"), ("greeting",)),
]
CAT_KEYS = {
    "才艺表演": ("proud", "happy"), "才艺": ("proud", "happy"), "玩耍": ("happy",), "娱乐休闲": ("happy", "hum"),
    "工作状态": ("writing", "thinking"), "工作职业": ("writing",), "待机": ("idle",), "小动作": ("idle",),
    "碎碎念": ("thinking", "idle"), "日常起居": ("stretch", "yawn"), "起居": ("stretch", "yawn"),
    "情绪反应": ("surprised",), "情绪": ("surprised",),
}
# 角色自己沒有對應台詞時用的通用句
CAT_LINES = {
    "才艺表演": ["看我表演～", "這招練了好久！", "掌聲在哪裡？", "嘿嘿，厲害吧"],
    "才艺": ["看我表演～", "這招練了好久！", "嘿嘿，厲害吧"],
    "玩耍": ["好好玩～", "一起玩嘛！", "再一次再一次！"],
    "娱乐休闲": ["放鬆一下～", "好開心～", "偷懶一下下"],
    "吃喝": ["好香喔～", "開動！", "肚子餓了……"], "吃什么": ["好香喔～", "開動！"],
    "时节": ["季節的味道～", "這個時候最適合了", "嘿嘿，應景一下"],
    "手工节日": ["手作時間～", "慢慢做，做漂亮一點", "完成了！你看你看"],
    "运动健身": ["一、二、一、二！", "流汗的感覺真好", "你也起來動一動吧"],
    "工作状态": ["認真工作中……", "嗯……這裡要再想想", "今天也要加油"],
    "工作职业": ["今天換我上班！", "專業的來了", "請多指教～"],
    "日常起居": ["整理一下～", "生活要有儀式感"], "起居": ["整理一下～", "生活要有儀式感"],
    "情绪反应": ["欸！？", "心情好複雜……"], "情绪": ["欸！？", "心情好複雜……"],
    "小动作": ["（發呆）", "嗯～", "好無聊喔……"], "待机": ["（發呆）", "嗯～"], "碎碎念": ["（碎碎念）", "嗯……"],
    "魔法特效": ["變！", "看好囉～魔法！"], "特效": ["變！", "看好囉～"],
    "换装造型": ["好看嗎？", "換個造型～"], "礼仪致意": ["請多指教～"], "礼仪": ["請多指教～"],
    "余额": ["錢包……還好嗎？", "要省一點了"], "模仿动物": ["嗷嗚～", "像不像？"],
    "龙族特性": ["龍族的力量！", "嗷——"], "转向": ["嗯？"], "移动": ["走走～"],
}
STUDY_POKE = ["加油～", "再一下下就好", "專心專心", "你好認真喔", "我也在努力喔"]
DRAG_LONG = ["要拎到什麼時候啦～", "放我下來啦！", "手好痠……", "我、我會暈的……"]


def _rgb(hexs):
    try:
        hexs = hexs.lstrip("#")
        return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, AttributeError):
        return (138, 127, 214)


class CharData:
    def __init__(self, pack):
        d = {}
        try:
            d = json.loads((DATA_DIR / "characters" / f"{pack.id}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        self.name = d.get("name") or pack.name
        self.accent = _rgb(d.get("accent", "#8a7fd6"))
        self.greeting = d.get("greeting") or "嗨～"
        self.lines = d.get("lines") or {}
        self.roles = d.get("roles") or {}
        self.bubble = d.get("bubble") or {}

    def line(self, key):
        opts = self.lines.get(key) or GENERIC.get(key)
        return fill(random.choice(opts)) if opts else None

    def own(self, key):
        """角色自己有寫這個 key 的台詞才回傳（不用通用句）。"""
        opts = self.lines.get(key)
        return fill(random.choice(opts)) if opts else None

    def comment(self, action):
        """做某個動作時說什麼：先找名字對得上的，再找分類；一半機率用角色自己的、一半用通用句。"""
        keys = []
        for kws, ks in KW_KEYS:
            if any(k in action.id for k in kws):
                keys += ks
        keys += CAT_KEYS.get(action.category, ())
        own = [self.own(k) for k in keys if self.lines.get(k)]
        generic = CAT_LINES.get(action.category)
        if own and (not generic or random.random() < .6):
            return random.choice(own)
        return random.choice(generic) if generic else None


def load_dialogs():
    try:
        return json.loads((DATA_DIR / "dialogs.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
