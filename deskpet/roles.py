"""邏輯角色 → 動作 id。

狀態機只說「我要 click_head」，這裡依分類＋名稱關鍵字幫每個角色包挑出對應的動作；
data/characters/<包>.json 的 "roles" 可以覆蓋（值為動作 id 的清單）。
"""
import random
import time

WS_ROLES = {"idle_extra", "perform", "eat"}     # 這些角色有很多動作：一段時間內固定幾個常做的
WS_SIZE = 5
WS_MINUTES = 20

IDLE_CATS = {"待机", "小动作", "碎碎念", "日常起居", "起居"}
PERFORM_CATS = {"才艺表演", "才艺", "玩耍", "娱乐休闲", "运动健身", "魔法特效", "特效", "模仿动物",
                "手工节日", "工作职业", "龙族特性", "情绪反应", "情绪", "换装造型", "礼仪致意", "礼仪"}
EAT_CATS = {"吃喝", "吃什么"}

# (角色, 只看這些分類（None = 全部）, 名稱關鍵字, 排除關鍵字)
RULES = [
    ("click_head", None, ("元气挥手", "开心跃动"), ()),
    ("click_body", None, ("挠痒", "害羞惊讶"), ()),
    ("click", None, ("点击回应",), ()),
    ("click", {"点击回应"}, ("",), ()),
    ("angry", None, ("生气", "傲娇", "鼓腮", "跺脚"), ()),
    ("surprised", None, ("被吓一跳", "惊讶", "吓"), ("恐怖",)),
    ("sleep", None, ("小憩", "沉眠", "打瞌睡", "晃神"), ("惊醒",)),
    ("wake", None, ("惊醒",), ()),
    ("yawn", None, ("哈欠",), ()),
    ("stretch", None, ("伸懒腰",), ()),
    ("happy", None, ("开心", "狂喜", "雀跃", "庆祝", "得意", "跃动"), ()),
    ("greet", None, ("挥手", "屈膝礼", "致意"), ()),
    ("dance", None, ("舞", "哼歌", "唱歌", "摇摆"), ("舞狮",)),
    ("work", {"工作状态"}, ("写代码", "忙碌", "思考", "记录", "清点"), ()),
    ("think", None, ("思考", "深度思考"), ()),
    ("eat_morning", None, ("早餐", "刷牙", "咖啡"), ()),
    ("eat_noon", None, ("午餐", "白饭", "泡面"), ()),
    ("eat_evening", None, ("晚餐", "饺子"), ()),
    ("eat", EAT_CATS, ("",), ()),
    ("fest_spring", None, ("福字", "舞狮", "红包", "年糕", "拜年", "灯笼", "饺子"), ()),
    ("fest_newyear", None, ("烟花", "礼花", "拆礼物"), ()),
    ("fest_lantern", None, ("汤圆", "孔明灯", "许愿灯", "灯笼"), ()),
    ("fest_dragonboat", None, ("粽子", "河灯"), ()),
    ("fest_midautumn", None, ("月饼", "赏月"), ()),
    ("fest_halloween", None, ("南瓜", "幽灵", "讨糖"), ()),
    ("fest_christmas", None, ("圣诞", "礼物", "雪人"), ()),
    ("fest_qixi", None, ("乞巧",), ()),
    ("fest_chongyang", None, ("茱萸",), ()),
    ("winter", None, ("雪", "暖手", "哈气"), ()),
    ("summer", None, ("纳凉", "蝉", "遮阳", "西瓜", "冰淇淋", "刨冰"), ()),
]


def _match(act, cats, kws, excl):
    if cats is not None and act.category not in cats:
        return False
    if any(e in act.id for e in excl):
        return False
    return any(k in act.id for k in kws)


class Roles:
    def __init__(self, pack, overrides=None):
        self.pack = pack
        acts = pack.actions
        r = {}
        for role, cats, kws, excl in RULES:
            lst = r.setdefault(role, [])
            lst += [a.id for a in acts.values() if _match(a, cats, kws, excl) and a.id not in lst]
        if len(r["sleep"]) > 1 and pack.idle_id in r["sleep"]:
            r["sleep"].remove(pack.idle_id)
        r["idle"] = [pack.idle_id]
        r["walk"] = [pack.walk_id] if pack.walk_id else [a.id for a in acts.values() if a.moving][:1]
        r["drag"] = [pack.drag_id] if pack.drag_id else r["surprised"][:1]
        skip = {pack.idle_id, pack.walk_id, pack.drag_id} | set(r["sleep"]) | set(r["click"])
        r["idle_extra"] = [a.id for a in acts.values()
                           if a.category in IDLE_CATS and a.id not in skip and not a.moving]
        r["perform"] = [a.id for a in acts.values()
                        if a.category in PERFORM_CATS and a.id not in skip and not a.moving]
        r["land_hard"] = r["surprised"] or r["angry"]
        if not r["click"]:
            r["click"] = r["click_head"] + r["click_body"] or r["happy"] + r["surprised"]
        if not r["greet"]:
            r["greet"] = r["happy"]
        for k, v in (overrides or {}).items():
            vv = [x for x in (v if isinstance(v, list) else [v]) if x in acts]
            if vv:
                r[k] = vv
        self.map = r
        self.ws = {}
        self.ws_until = 0.0

    def has(self, role):
        return bool(self.map.get(role))

    def pick(self, *roles, avoid=None):
        """依序找第一個有動作的角色，隨機挑一個；都沒有就回 None。"""
        now = time.time()
        if now > self.ws_until:
            self.ws_until = now + WS_MINUTES * 60
            self.ws = {k: random.sample(v, min(WS_SIZE, len(v))) for k, v in self.map.items() if k in WS_ROLES}
        for role in roles:
            opts = self.map.get(role) or []
            if role in self.ws and random.random() < .8:
                opts = self.ws[role]
            if len(opts) > 1 and avoid in opts:
                opts = [o for o in opts if o != avoid]
            if opts:
                return random.choice(opts)
        return None
