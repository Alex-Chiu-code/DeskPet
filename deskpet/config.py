"""設定與路徑。"""
import json
import os
import sys
from pathlib import Path

# 打包後（Nuitka 編譯的 exe，或 PyInstaller）：以 exe 所在資料夾為準
FROZEN = bool(getattr(sys, "frozen", False) or "__compiled__" in globals())
if FROZEN:
    BASE = Path(sys.argv[0]).resolve().parent
else:
    BASE = Path(__file__).resolve().parent.parent

DATA_DIR = BASE / "data"
FONT_DIR = BASE / "fonts"
APPDATA = Path(os.environ.get("APPDATA", str(BASE))) / "DeskPet"
LOCALDATA = Path(os.environ.get("LOCALAPPDATA", str(BASE))) / "DeskPet"
SETTINGS_FILE = APPDATA / "settings.json"
CACHE_DIR = LOCALDATA / "cache"
LOG_FILE = LOCALDATA / "error.log"

SIZES = {"特小": 170, "小": 210, "中": 260, "大": 330, "特大": 420}      # 角色在螢幕上的高度（像素）
WALK_SPEED = {"慢": .7, "中": 1.0, "快": 1.5}

DEFAULTS = {
    "pets_dir": "",                 # 空白 = config.default.json 裡的路徑
    "pets": [],                     # [{"pack": "claude", "monitor": 0}]
    "size": "特小",
    "lang": "zh-TW",                # 介面語言：zh-TW 繁體、zh-CN 簡體
    "speed": "中",
    "sfx": True,                    # 動作音效
    "volume": 0.6,
    "quiet": False,                 # 安靜模式：不說話、不出聲
    "hide_fullscreen": True,        # 有全螢幕程式（遊戲、影片）時躲起來
    "hide_only_that_monitor": False,  # 只躲在遊戲那個螢幕上的
    "cache_mb": 128,                # 動畫幀快取上限（記憶體）；遊戲模式時會自動釋放
    "disk_cache_mb": 300,           # 處理好的動畫存在磁碟的上限
    "chat": True,                   # 角色之間聊天
    "motion_fps": 60,               # 拖曳、丟擲、掉落時的畫面更新率（30 / 60 / 90）
    "max_balconies": 3,             # 小陽台最多幾個
    "max_items": 10,                # 畫面上的食物最多幾個
}


def _default_pets_dir():
    """素材位置：config.default.json 指定的（一鍵安裝會下載到 assets/aboutme-pets/pets）；
    找不到時再試開發環境常用的 ../reference/aboutme-pets-main/pets。"""
    cfg = BASE / "config.default.json"
    cands = []
    try:
        cands.append(json.loads(cfg.read_text(encoding="utf-8")).get("pets_dir"))
    except (OSError, ValueError):
        pass
    cands += ["assets/aboutme-pets/pets", "../reference/aboutme-pets-main/pets"]
    paths = [(p if p.is_absolute() else (BASE / p)).resolve() for p in map(Path, filter(None, cands))]
    return next((p for p in paths if p.is_dir()), paths[0])


class Settings(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        try:
            self.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass

    @property
    def pets_dir(self):
        return Path(self["pets_dir"]) if self.get("pets_dir") else _default_pets_dir()

    @property
    def sprite_h(self):
        return SIZES.get(self["size"], 260)

    def save(self):
        try:
            APPDATA.mkdir(parents=True, exist_ok=True)
            tmp = SETTINGS_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(self, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(SETTINGS_FILE)
        except OSError:
            pass
