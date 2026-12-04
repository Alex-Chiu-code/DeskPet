"""介面語言。程式和台詞一律用繁體寫；選簡體時，在「顯示的那一刻」用 OpenCC 轉（台灣用語 → 大陸用語，
例：滑鼠→鼠标、資料夾→文件夹）。

轉換掛在所有文字的出口：Tk 元件（選單、面板、對話框）、說話泡泡、遊戲選項、系統匣通知。
所以新增文字時不用另外處理，寫繁體就好。
"""
import tkinter as tk
from tkinter import ttk

LANGS = {"zh-TW": "繁體中文", "zh-CN": "简体中文"}
DEFAULT = "zh-TW"
_TEXT_KEYS = {"text", "label", "message", "title", "detail"}     # Tk 選項裡要轉的（不轉 values：那是設定值）

try:
    from opencc import OpenCC
    _convert = OpenCC("tw2sp").convert
except Exception:                                   # 沒有 opencc：只能用繁體
    _convert = None

_FIX = {"纪录": "记录"}                            # OpenCC 轉得通、但大陸不常這樣寫的
_lang = DEFAULT
_cache = {}


def lang():
    return _lang


def set_lang(code):
    global _lang
    _lang = code if code in LANGS and (code == DEFAULT or _convert) else DEFAULT


def simplified():
    return _lang == "zh-CN"


def ui_font():
    """控制面板用的字型：繁體用微軟正黑、簡體用微軟雅黑（字比較齊全，也比較順眼）。"""
    return "Microsoft YaHei UI" if simplified() else "Microsoft JhengHei UI"


def tr(s):
    """把要顯示的文字轉成目前的語言（繁體時原樣回傳）。"""
    if _lang == DEFAULT or not isinstance(s, str) or not s:
        return s
    out = _cache.get(s)
    if out is None:
        if len(_cache) > 4000:
            _cache.clear()
        out = _convert(s)
        for a, b in _FIX.items():
            out = out.replace(a, b)
        _cache[s] = out
    return out


def _tr_opts(d):
    if not isinstance(d, dict) or _lang == DEFAULT:
        return d
    return {k: (tr(v) if k.lstrip("-") in _TEXT_KEYS and isinstance(v, str) else v) for k, v in d.items()}


_installed = False


def install_tk():
    """讓 Tk 建立／修改元件時，顯示用的文字自動轉語言（tkinter 與 ttk 的選項都經過這兩個函式）。"""
    global _installed
    if _installed:
        return
    _installed = True
    orig_options = tk.Misc._options

    def _options(self, cnf, kw=None):
        return orig_options(self, _tr_opts(cnf), _tr_opts(kw))
    tk.Misc._options = _options

    orig_fmt = ttk._format_optdict

    def _format_optdict(optdict, script=False, ignore=None):
        d = _tr_opts(optdict)
        if _lang != DEFAULT and isinstance(d, dict) and isinstance(d.get("values"), (list, tuple)):
            d = dict(d, values=[tr(v) if isinstance(v, str) else v for v in d["values"]])   # 表格的欄位內容
        return orig_fmt(d, script, ignore)
    ttk._format_optdict = _format_optdict

    orig_title = tk.Wm.wm_title

    def wm_title(self, string=None):
        return orig_title(self, tr(string) if string is not None else None)
    tk.Wm.wm_title = tk.Wm.title = wm_title
