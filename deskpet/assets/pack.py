"""讀 aboutme-pets 的角色包：manifest.json + actions.json + spritesheet/ + audio/。"""
import json
from dataclasses import dataclass, field
from pathlib import Path

try:
    from opencc import OpenCC
    _cc = OpenCC("s2twp")
    to_trad = _cc.convert
except Exception:                     # 沒裝 opencc 就照原文
    def to_trad(s):
        return s


@dataclass
class Action:
    id: str
    name: str
    category: str
    sheet: Path
    frame_w: int = 640
    frame_h: int = 360
    columns: int = 8
    count: int = 120
    fps: float = 12.0
    facing: str = "left"
    moving: tuple = None              # (開始幀, 結束幀, 速度倍率)：走路時只循環這一段
    audio: Path = None

    @property
    def label(self):
        from ..i18n import simplified
        return self.name if simplified() else to_trad(self.name)      # 素材原文就是簡體

    @property
    def category_label(self):
        from ..i18n import simplified
        return (self.category or "未分類") if simplified() else to_trad(self.category or "未分類")


@dataclass
class PetPack:
    id: str
    dir: Path
    name: str
    actions: dict = field(default_factory=dict)
    idle_id: str = None
    walk_id: str = None
    drag_id: str = None
    walk_speed: float = 40.0
    regions: dict = field(default_factory=dict)     # head/body：相對 640x360 幀的比例 (x, y, w, h)
    avatar: Path = None

    @classmethod
    def load(cls, d: Path):
        d = Path(d)
        man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        anims = list(man.get("animations", []))
        af = d / "actions.json"
        if af.exists():
            anims += json.loads(af.read_text(encoding="utf-8")).get("animations", [])
        audio_dir = d / "audio"
        audio = {p.stem: p for p in audio_dir.glob("*.m4a")} if audio_dir.is_dir() else {}
        acts = {}
        for a in anims:
            src = (a.get("sources") or {}).get("webp")
            if not src or a["id"] in acts:
                continue
            sheet = d / src
            if not sheet.exists():
                continue
            ss = a.get("spritesheet", {})
            mv = a.get("moving")
            acts[a["id"]] = Action(
                id=a["id"], name=a.get("name", a["id"]), category=a.get("category", ""), sheet=sheet,
                frame_w=ss.get("frameWidth", 640), frame_h=ss.get("frameHeight", 360),
                columns=ss.get("columns", 8), count=ss.get("frameCount", 120), fps=ss.get("fps", 12) or 12,
                facing=a.get("facing", "left"), moving=tuple(mv[0]) if mv else None,
                audio=audio.get(a["id"]))
        mv = man.get("movement") or {}
        regions = {r["id"]: (r["x"], r["y"], r["width"], r["height"])
                   for r in man.get("regions", []) if r.get("enabled", True)}
        pk = cls(id=d.name, dir=d, name=man.get("name", d.name), actions=acts, regions=regions,
                 avatar=(d / "avatar.webp") if (d / "avatar.webp").exists() else None)
        pk.idle_id = man.get("idleAnimationId") if man.get("idleAnimationId") in acts else None
        pk.walk_id = mv.get("leftAnimationId") if mv.get("leftAnimationId") in acts else None
        pk.drag_id = mv.get("dragAnimationId") if mv.get("dragAnimationId") in acts else None
        pk.walk_speed = float(mv.get("speed") or 40)
        if pk.idle_id is None and acts:
            pk.idle_id = next((k for k, a in acts.items() if a.category == "待机"), next(iter(acts)))
        return pk


def discover(pets_dir: Path):
    out = {}
    if not pets_dir.is_dir():
        return out
    for d in sorted(pets_dir.iterdir()):
        if (d / "manifest.json").exists():
            try:
                pk = PetPack.load(d)
            except (OSError, ValueError, KeyError):
                continue
            if pk.actions:
                out[pk.id] = pk
    return out
