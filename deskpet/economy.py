"""資產（token）與掛機顯卡。

- token 只有程式開著時才會累積；每次最多算 5 秒（電腦睡眠、改系統時間都不會多拿）。
- 存在 %APPDATA%\\DeskPet\\wallet.dat：內容先加 HMAC 簽章，再用 Windows DPAPI 加密（綁定這個 Windows 帳號）。
  改過或搬到別台電腦會解不開 → 改用上一份備份 wallet.bak；兩份都壞才重新開始。
- 顯卡曲線（純掛機手遊式）：每換一張產出 ×3、價格 ×3.9，所以每一張要等的時間約是上一張的 1.3 倍；
  每張可超頻 10 級（每級 +15%）。從第一張到最後一張，照產出估約 300 小時的開機時間。
"""
import ctypes
import hashlib
import hmac
import json
import math
import time
from ctypes import wintypes

from .config import APPDATA, LOG_FILE

START_TOKENS = 1000
FEED_COST = 60
OC_MAX = 10
OC_STEP = .15
PROD_BASE = 1.0               # Gefork 256：每秒 1 token
PROD_GROWTH = 3.0
PRICE_FIRST = 1500
PRICE_GROWTH = 3.9
BB_SECONDS = 10               # 賭局基本注＝目前顯卡 10 秒的產出
MAX_BB = 100                  # 桌上限：一局最多押 100 BB
RAKE = .05                    # 抽水：贏的那一方付 5%（同百家樂押莊的抽佣）；
                              # 實際莊家優勢：猜拳約 1.7%、比大小約 2.1%、猜糖果 2.5%（歐式輪盤是 2.7%）
MAX_TICK = 5.0

# (名稱, 年份, 類型)：類型決定畫出來的樣子
GPUS = [
    ("Gefork 256", 1999, "retro"), ("Gefork2 GTS", 2000, "retro"), ("Gefork3 Ti 500", 2001, "retro"),
    ("Gefork4 Ti 4600", 2002, "retro"), ("Gefork FX 5950 Ultra", 2003, "retro"),
    ("Gefork 6800 Ultra", 2004, "retro"), ("Gefork 7800 GX", 2005, "retro"),
    ("Gefork 8800 GX", 2006, "blower"), ("Gefork 9800 GX", 2008, "blower"), ("Gefork GX 280", 2008, "blower"),
    ("Gefork GX 480", 2010, "blower"), ("Gefork GX 580", 2010, "blower"), ("Gefork GX 680", 2012, "blower"),
    ("Gefork GX 780 Ti", 2013, "blower"), ("Gefork GX 980 Ti", 2015, "blower"),
    ("Gefork GX 1080 Ti", 2017, "blower"), ("TYTAN V", 2017, "titan"),
    ("Gefork RX 2080 Ti", 2018, "dual"), ("Gefork RX 3090", 2020, "triple"), ("Gefork RX 4090", 2022, "triple"),
    ("Gefork RX 5090", 2025, "dual"),
    ("Hoppa 100", 2022, "dc"), ("Hoppa 200", 2024, "dc"), ("Blakwel 200", 2024, "dc"), ("Blakwel 300", 2025, "dc"),
]

# 互動賺的：幾秒鐘的產出（冷卻秒數避免連點刷）
REWARDS = {"pat": (2, 3), "hug": (5, 10), "game": (3, 0), "study": (300, 0), "todo": (60, 0), "chat": (3, 20)}

_SECRET = b"DeskPet/wallet/v1:\x8e\x13\xa7\x5c\x02\xd1"     # 打包成 exe 後不容易看到


# ---------------------------------------------------------------- DPAPI
class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(b):
    buf = ctypes.create_string_buffer(b, len(b))
    return _BLOB(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _dpapi(data, protect):
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    src, _k1 = _blob(data)
    ent, _k2 = _blob(hashlib.sha256(_SECRET).digest())
    out = _BLOB()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(src), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(out))   # UI_FORBIDDEN
    if not ok:
        raise ValueError("dpapi")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def _sign(body):
    return hmac.new(_SECRET, body, hashlib.sha256).hexdigest()


# ---------------------------------------------------------------- 數字顯示
UNITS = [(1e20, "垓"), (1e16, "京"), (1e12, "兆"), (1e8, "億"), (1e4, "萬")]


def fmt(n):
    n = float(n)
    for v, u in UNITS:
        if abs(n) >= v:
            x = n / v
            return f"{x:.2f}{u}" if x < 10 else f"{x:.1f}{u}" if x < 100 else f"{x:.0f}{u}"
    return f"{n:,.0f}" if abs(n) >= 100 else f"{n:.1f}".rstrip("0").rstrip(".")


def dur(secs):
    secs = max(0, int(secs))
    if secs < 60:
        return f"{secs} 秒"
    m = secs // 60
    if m < 60:
        return f"{m} 分鐘"
    h, m = divmod(m, 60)
    if h < 48:
        return f"{h} 小時 {m} 分"
    return f"{h // 24} 天 {h % 24} 小時"


# ---------------------------------------------------------------- 曲線
def prod_of(tier, oc=0):
    return PROD_BASE * PROD_GROWTH ** tier * (1 + OC_STEP * oc)


def price_of(tier):
    return 0 if tier == 0 else PRICE_FIRST * PRICE_GROWTH ** (tier - 1)


def oc_price(tier, oc):
    """超頻到下一級：約這張卡一分鐘的產出，每級 ×1.32。"""
    return prod_of(tier) * 60 * 1.32 ** oc


class Economy:
    FILE = APPDATA / "wallet.dat"
    BAK = APPDATA / "wallet.bak"

    def __init__(self, world=None):
        self.world = world
        self.d = self.load()
        self.dirty = False
        self.last_save = time.perf_counter()
        self.last = time.perf_counter()
        self.cool = {}

    # ---------- 存讀
    def fresh(self):
        return {"ver": 1, "tokens": float(START_TOKENS), "tier": 0, "oc": 0, "earned_idle": 0.0,
                "earned_play": 0.0, "spent_food": 0.0, "spent_gpu": 0.0, "bet_won": 0.0, "bet_lost": 0.0,
                "best_tier": 0, "created": time.time()}

    def _read(self, path):
        raw = path.read_bytes()
        if not raw.startswith(b"DPW1"):
            raise ValueError("magic")
        body = _dpapi(raw[4:], False)
        js, sig = body.rsplit(b"\n", 1)
        if not hmac.compare_digest(_sign(js).encode(), sig):
            raise ValueError("signature")
        d = json.loads(js.decode("utf-8"))
        base = self.fresh()
        base.update(d)
        return base

    def load(self):
        for path in (self.FILE, self.BAK):
            try:
                return self._read(path)
            except (OSError, ValueError, KeyError):
                continue
        if self.FILE.exists():                         # 兩份都壞了：記一筆，重新開始
            self._log("wallet unreadable, starting fresh")
        return self.fresh()

    def save(self, force=False):
        if not (self.dirty or force):
            return
        js = json.dumps(self.d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        data = b"DPW1" + _dpapi(js + b"\n" + _sign(js).encode(), True)
        try:
            APPDATA.mkdir(parents=True, exist_ok=True)
            if self.FILE.exists():
                self.FILE.replace(self.BAK)
            tmp = self.FILE.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(self.FILE)
            self.dirty = False
            self.last_save = time.perf_counter()
        except OSError as e:
            self._log(f"wallet save failed: {e}")

    def _log(self, msg):
        try:
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(msg + "\n")
        except OSError:
            pass

    # ---------- 數值
    @property
    def balance(self):
        return self.d["tokens"]

    @property
    def tier(self):
        return self.d["tier"]

    @property
    def oc(self):
        return self.d["oc"]

    @property
    def gpu(self):
        return GPUS[self.tier][0]

    def production(self):
        return prod_of(self.tier, self.oc)

    def bb(self):
        return max(1.0, math.floor(self.production() * BB_SECONDS))

    def _add(self, n, key):
        self.d["tokens"] = max(0.0, self.d["tokens"] + n)
        if key:
            self.d[key] = self.d.get(key, 0.0) + abs(n)
        self.dirty = True

    def can_pay(self, n):
        return self.balance >= n

    def pay(self, n, key=None):
        if n <= 0:
            return True
        if not self.can_pay(n):
            return False
        self._add(-n, key)
        return True

    def earn(self, n, key="earned_play"):
        if n > 0:
            self._add(n, key)

    def reward(self, kind):
        """互動賺 token：幾秒鐘的產出，有冷卻。回傳賺了多少。"""
        if kind not in REWARDS:
            return 0
        secs, cool = REWARDS[kind]
        now = time.perf_counter()
        if now < self.cool.get(kind, 0):
            return 0
        self.cool[kind] = now + cool
        n = max(1.0, self.production() * secs)
        self.earn(n)
        return n

    def accrue(self):
        """主程式每 2 秒呼叫：照經過的時間加產出（一次最多算 5 秒）。"""
        now = time.perf_counter()
        dt = min(MAX_TICK, max(0.0, now - self.last))
        self.last = now
        n = self.production() * dt
        if n > 0:
            self._add(n, "earned_idle")
        if time.perf_counter() - self.last_save > 30:
            self.save()

    # ---------- 顯卡
    def oc_cost(self):
        return None if self.oc >= OC_MAX else oc_price(self.tier, self.oc)

    def next_cost(self):
        return None if self.tier + 1 >= len(GPUS) else price_of(self.tier + 1)

    def do_oc(self):
        c = self.oc_cost()
        if c is None or not self.pay(c, "spent_gpu"):
            return False
        self.d["oc"] += 1
        self.save(force=True)
        return True

    def do_upgrade(self):
        c = self.next_cost()
        if c is None or not self.pay(c, "spent_gpu"):
            return False
        self.d["tier"] += 1
        self.d["oc"] = 0
        self.d["best_tier"] = max(self.d["best_tier"], self.d["tier"])
        self.save(force=True)
        return True

    def eta(self, cost):
        """照目前產出，還要多久才買得起。"""
        if cost is None:
            return None
        need = cost - self.balance
        return 0 if need <= 0 else need / self.production()
