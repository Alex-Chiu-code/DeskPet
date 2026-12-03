"""把 5120x5400 的精靈圖切成一段可以直接貼到分層視窗的動畫（Clip）。

- 同一個角色包的所有動作共用一個比例尺（以待機動作的角色身高為準），換動作時角色不會忽大忽小。
- 每個動作依「自己 120 幀的聯集範圍」裁掉透明邊；記錄裁切框相對於腳底中心點的位移。
- 處理好的結果存成小張精靈圖放在磁碟快取，下次載入快很多。
"""
import json
import math
import os
import re
import threading
from dataclasses import dataclass

from PIL import Image

from ..config import CACHE_DIR

Image.MAX_IMAGE_PIXELS = None
CACHE_VER = 2
_calib_lock = threading.Lock()
_calib = {}


@dataclass
class Calib:
    cx: float           # 待機時角色的水平中心（原始幀座標）
    ground: float       # 腳底
    char_h: float       # 待機時角色身高


@dataclass
class Clip:
    key: tuple
    w: int
    h: int
    ox: int             # 裁切框左上角相對於腳底中心 (0, 0) 的位移（已縮放）
    oy: int
    frames: list        # 每幀 w*h*4 的預乘 BGRA bytes
    tops: list          # 每幀不透明部分的最上緣（相對裁切框），泡泡放這上面
    fps: float
    moving: tuple
    facing: str
    region: dict        # head/body 相對腳底中心的矩形 (x0, y0, x1, y1)
    lead: int = 0       # 開頭有幾幀幾乎不動（反應動作可以直接跳過）

    @property
    def nbytes(self):
        return self.w * self.h * 4 * len(self.frames)

    def flipped(self):
        frames = [Image.frombytes("RGBA", (self.w, self.h), f).transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes()
                  for f in self.frames]
        reg = {k: (-x1, y0, -x0, y1) for k, (x0, y0, x1, y1) in self.region.items()}
        return Clip(self.key + ("flip",), self.w, self.h, -(self.ox + self.w), self.oy, frames, self.tops,
                    self.fps, self.moving, "right" if self.facing == "left" else "left", reg, self.lead)


def prune_disk(limit_mb):
    """磁碟快取超過上限：刪掉最久沒用的動作。"""
    files = []
    for f in CACHE_DIR.glob("*/*/*.webp"):
        try:
            st = f.stat()
            files.append((st.st_mtime, st.st_size, f))
        except OSError:
            pass
    total = sum(sz for _, sz, _ in files)
    limit = limit_mb * 1024 * 1024
    for _, sz, f in sorted(files):
        if total <= limit:
            break
        for g in (f, f.with_suffix(".json")):
            try:
                g.unlink()
            except OSError:
                pass
        total -= sz
    return total


def _lead(frames):
    """開頭靜止了幾幀：比較每一幀和上一幀的輪廓，開始動之前的都算。"""
    from PIL import ImageChops, ImageStat
    prev = None
    for i, fr in enumerate(frames[: len(frames) // 2]):
        small = fr.getchannel("A").resize((96, 54))
        if prev is not None and ImageStat.Stat(ImageChops.difference(small, prev)).mean[0] > 0.3:
            return max(0, i - 2)
        prev = small
    return 0


def _safe(name):
    return re.sub(r'[\\/:*?"<>|\s]', "_", name)


def _open_sheet(path):
    im = Image.open(path)
    im.load()
    return im if im.mode == "RGBA" else im.convert("RGBA")


def _boxes(alpha, act):
    out = []
    n = act.count
    for i in range(n):
        c, r = i % act.columns, i // act.columns
        x0, y0 = c * act.frame_w, r * act.frame_h
        if y0 >= alpha.size[1]:
            break
        bb = alpha.crop((x0, y0, x0 + act.frame_w, y0 + act.frame_h)).getbbox()
        out.append(((x0, y0), bb))
    return out


def calibrate(pack):
    """待機動作的聯集範圍 → (水平中心, 腳底, 身高)。算一次存到磁碟。"""
    with _calib_lock:
        if pack.id in _calib:
            return _calib[pack.id]
        f = CACHE_DIR / _safe(pack.id) / "calib.json"
        idle = pack.actions[pack.idle_id]
        stamp = [idle.sheet.stat().st_size, CACHE_VER]
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            if d.get("stamp") == stamp:
                c = _calib[pack.id] = Calib(d["cx"], d["ground"], d["char_h"])
                return c
        except (OSError, ValueError, KeyError):
            pass
        im = _open_sheet(idle.sheet)
        bbs = [bb for _, bb in _boxes(im.getchannel("A"), idle) if bb]
        del im
        if bbs:
            x0, y0 = min(b[0] for b in bbs), min(b[1] for b in bbs)
            x1, y1 = max(b[2] for b in bbs), max(b[3] for b in bbs)
            c = Calib((x0 + x1) / 2, y1, max(40, y1 - y0))
        else:
            c = Calib(idle.frame_w / 2, idle.frame_h, idle.frame_h)
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"cx": c.cx, "ground": c.ground, "char_h": c.char_h, "stamp": stamp}),
                         encoding="utf-8")
        except OSError:
            pass
        _calib[pack.id] = c
        return c


def _leg_segment(alpha, act):
    """沒有 moving 資料的走路動作：看腳那一帶每幀的變化，找出「腳在跑」最長的一段。"""
    from PIL import ImageChops, ImageStat
    fr = []
    for i in range(act.count):
        c, r = i % act.columns, i // act.columns
        y0 = r * act.frame_h + int(act.frame_h * .64)
        if r * act.frame_h >= alpha.size[1]:
            break
        fr.append(alpha.crop((c * act.frame_w, y0, (c + 1) * act.frame_w, y0 + int(act.frame_h * .28))).resize((160, 25)))
    if len(fr) < 10:
        return None
    e = [0.0] + [ImageStat.Stat(ImageChops.difference(fr[i], fr[i - 1])).mean[0] for i in range(1, len(fr))]
    k = 3
    sm = [sum(e[max(0, i - k):i + k + 1]) / len(e[max(0, i - k):i + k + 1]) for i in range(len(e))]
    th = sorted(sm)[int(len(sm) * .9)] * .45
    best, cur = (0, 0), None
    for i, v in enumerate(sm + [0.0]):
        if v >= th and cur is None:
            cur = i
        elif v < th and cur is not None:
            if i - cur > best[1] - best[0]:
                best = (cur, i)
            cur = None
    return (best[0], best[1], 1.5) if best[1] - best[0] >= 12 else None


def moving_range(pack, act):
    """走路動作的「移動」幀段：有資料用資料，沒有就自動偵測（存磁碟）。"""
    if act.moving:
        return act.moving
    f = CACHE_DIR / _safe(pack.id) / "moving.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    stamp = act.sheet.stat().st_size
    if act.id in d and d[act.id]["stamp"] == stamp:
        mv = d[act.id]["moving"]
        return tuple(mv) if mv else None
    im = _open_sheet(act.sheet)
    mv = _leg_segment(im.getchannel("A"), act)
    del im
    d[act.id] = {"stamp": stamp, "moving": list(mv) if mv else None}
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return mv


def _regions(pack, cal, s):
    out = {}
    for k, (x, y, w, h) in pack.regions.items():
        out[k] = ((x * 640 - cal.cx) * s, (y * 360 - cal.ground) * s,
                  ((x + w) * 640 - cal.cx) * s, ((y + h) * 360 - cal.ground) * s)
    if "head" not in out:                       # 沒有就用身高估：上面 35% 是頭
        out["head"] = (-cal.char_h * s * .25, -cal.char_h * s, cal.char_h * s * .25, -cal.char_h * s * .62)
    return out


def build(pack, act, h):
    """在背景執行緒呼叫：回傳 Clip。"""
    cal = calibrate(pack)
    s = h / cal.char_h
    cdir = CACHE_DIR / _safe(pack.id) / str(h)
    img_f, meta_f = cdir / (_safe(act.id) + ".webp"), cdir / (_safe(act.id) + ".json")
    stamp = [act.sheet.stat().st_size, CACHE_VER]
    frames = meta = None
    try:
        meta = json.loads(meta_f.read_text(encoding="utf-8"))
        if meta.get("stamp") == stamp:
            sheet = _open_sheet(img_f)
            try:
                os.utime(img_f)                      # 記錄最近用過（磁碟快取依這個淘汰）
            except OSError:
                pass
            w, hh, cols = meta["w"], meta["h"], meta["cols"]
            frames = [sheet.crop(((i % cols) * w, (i // cols) * hh, (i % cols + 1) * w, (i // cols + 1) * hh))
                      for i in range(meta["n"])]
            del sheet
    except (OSError, ValueError, KeyError):
        frames = None
    if frames is None:
        im = _open_sheet(act.sheet)
        boxes = _boxes(im.getchannel("A"), act)
        bbs = [bb for _, bb in boxes if bb]
        if bbs:
            ux0, uy0 = min(b[0] for b in bbs), min(b[1] for b in bbs)
            ux1, uy1 = max(b[2] for b in bbs), max(b[3] for b in bbs)
        else:
            ux0, uy0, ux1, uy1 = 0, 0, 8, 8
        w, hh = max(1, math.ceil((ux1 - ux0) * s)), max(1, math.ceil((uy1 - uy0) * s))
        frames = []
        for (fx, fy), _ in boxes:
            fr = im.crop((fx + ux0, fy + uy0, fx + ux1, fy + uy1))
            frames.append(fr.resize((w, hh), Image.Resampling.LANCZOS, reducing_gap=2.0))
        del im
        meta = {"w": w, "h": hh, "cols": 8, "n": len(frames), "stamp": stamp,
                "ox": round((ux0 - cal.cx) * s), "oy": round((uy0 - cal.ground) * s)}
        try:
            cdir.mkdir(parents=True, exist_ok=True)
            rows = math.ceil(len(frames) / 8)
            sheet = Image.new("RGBA", (w * 8, hh * rows), (0, 0, 0, 0))
            for i, fr in enumerate(frames):
                sheet.paste(fr, ((i % 8) * w, (i // 8) * hh))
            sheet.save(img_f, "WEBP", quality=80, alpha_quality=90, method=2)
            del sheet
            meta_f.write_text(json.dumps(meta), encoding="utf-8")
        except OSError:
            pass
    lead = _lead(frames)
    tops = []
    data = []
    for fr in frames:
        bb = fr.getchannel("A").getbbox()
        tops.append(bb[1] if bb else meta["h"])
        data.append(fr.tobytes("raw", "BGRa"))
    del frames
    moving = moving_range(pack, act) if act.id == pack.walk_id else act.moving
    return Clip((pack.id, act.id, h), meta["w"], meta["h"], meta["ox"], meta["oy"], data, tops,
                act.fps, moving, act.facing, _regions(pack, cal, s), lead)
