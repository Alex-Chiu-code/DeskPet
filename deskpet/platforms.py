"""視窗頂端當平台：角色可以站在上面、跟著視窗移動；視窗關掉、縮小、被蓋住就掉下來。

只在有需要時才列舉視窗（每 0.5 秒一次），遊戲模式時完全不跑。
"""
import time

from . import win32


class Platforms:
    def __init__(self, world):
        self.world = world
        self.wins = []                 # [(hwnd, rect)]，由上到下
        self.rects = {}
        self.next = 0

    def refresh(self, force=False):
        now = time.perf_counter()
        if not force and now < self.next:
            return
        self.next = now + 0.5
        if not self.world.settings.get("climb", True):
            self.wins, self.rects = [], {}
            return
        wins = win32.top_windows(self.world.own_hwnds())
        self.wins = wins
        self.rects = dict(wins)

    def moved(self, hwnd, rect):
        """角色腳下的視窗動了：馬上更新，不用等下一次列舉。"""
        self.wins = [(h, rect if h == hwnd else r) for h, r in self.wins]
        self.rects[hwnd] = rect

    def _visible_top(self, idx, x):
        """第 idx 個視窗的頂端在 x 這一點，有沒有被上面的視窗蓋住。"""
        hwnd, (l, t, r, b) = self.wins[idx]
        for _, (l2, t2, r2, b2) in self.wins[:idx]:
            if l2 <= x <= r2 and t2 <= t <= b2:
                return False
        return True

    def surfaces(self, x):
        """x 這個位置可以站的視窗頂端：[(top, hwnd)]。"""
        out = []
        for i, (hwnd, (l, t, r, b)) in enumerate(self.wins):
            if l + 25 <= x <= r - 25 and self._visible_top(i, x):
                work = self.world.monitor_work(self.world.monitor_index(x, t))
                if t > work[1] + self.world.sprite_h * .9 and t < work[3] - 40:   # 上面要有空間站
                    out.append((t, hwnd))
        return out

    def floor(self, x, y, ground):
        """y（腳底）下面最近的地面：視窗頂端或工作列。回傳 (高度, hwnd 或 None)。"""
        best, who = ground, None
        for t, hwnd in self.surfaces(x):
            if y - 2 <= t < best:
                best, who = t, hwnd
        return best, who

    def reachable(self, x, y, max_up):
        """從 (x, y) 跳得上去的視窗：[(目標 x, 頂端, hwnd)]。"""
        out = []
        for i, (hwnd, (l, t, r, b)) in enumerate(self.wins):
            if not (y - max_up <= t < y - 60):
                continue
            tx = min(max(x, l + 80), r - 80)
            if abs(tx - x) > 700 or r - l < 220:
                continue
            if any(hh == hwnd for _, hh in self.surfaces(tx)):
                out.append((tx, t, hwnd))
        return out
