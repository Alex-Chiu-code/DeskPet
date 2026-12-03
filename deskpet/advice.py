"""依大小和記憶體上限，建議同時開幾隻。

實測（特小 170px）：一段 120 幀的動作約 10~17MB，平均 12.5MB，大致和身高的平方成正比。
每隻要常駐 2 段（待機、被拎起來），再加上正在做的動作和走路，約 3.5 段才不會一直重新載入。
CPU 平常幾乎不吃（每隻約 0.05%），開越多隻主要是「第一次播新動作」的處理比較常發生，所以以記憶體為準。
"""
from .config import SIZES

CLIP_MB_AT_170 = 12.5
CLIPS_PER_PET = 3.5
BASE_MB = 70                    # 程式本身（Python、Tk、字型）
MAX_PETS = 6


def clip_mb(h):
    return CLIP_MB_AT_170 * (h / 170) ** 2


def recommend(budget_mb, h):
    """(建議隻數, 每隻常駐 MB, 開到 6 隻需要的上限 MB)"""
    per = clip_mb(h)
    n = int(budget_mb // (per * CLIPS_PER_PET))
    need6 = int(per * CLIPS_PER_PET * MAX_PETS / 64 + .999) * 64
    return max(1, min(MAX_PETS, n)), per * 2, need6


def text(budget_mb, size_name, current=None):
    h = SIZES.get(size_name, 170)
    n, pinned, need6 = recommend(budget_mb, h)
    s = f"以「{size_name}」和記憶體上限 {budget_mb}MB：建議同時開 {n} 隻以內（每隻常駐約 {pinned:.0f}MB）"
    if n < MAX_PETS:
        s += f"；想開滿 6 隻，上限調到約 {need6}MB"
    if current is not None and current > n:
        s += f"\n目前 {current} 隻，超過建議：動作會比較常重新載入（CPU 偶爾跳高），但不影響玩遊戲（遊戲時會全部釋放）"
    return s


def table(budget_mb):
    """每種大小在這個上限下的建議隻數，給設定頁參考。"""
    return "　".join(f"{name} {recommend(budget_mb, h)[0]} 隻" for name, h in SIZES.items())
