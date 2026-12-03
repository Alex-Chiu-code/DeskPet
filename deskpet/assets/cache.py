"""動畫快取：有上限的 LRU + 單一背景執行緒（最低優先順序）載入。

主執行緒只會呼叫 get / request / poll，絕不等待解碼。
"""
import gc
import itertools
import queue
import threading
import traceback
from collections import OrderedDict

from .. import win32
from ..config import LOG_FILE
from . import clip as cliplib


class ClipCache:
    def __init__(self, packs, budget_mb=128, disk_mb=300):
        self.packs = packs
        self.disk_mb = disk_mb
        self.budget = budget_mb * 1024 * 1024
        self.clips = OrderedDict()
        self.pending = set()
        self.failed = set()
        self.pinned = set()
        self.lock = threading.Lock()
        self.jobs = queue.PriorityQueue()
        self.done = queue.SimpleQueue()
        self.seq = itertools.count()
        threading.Thread(target=self._worker, name="clip-loader", daemon=True).start()

    # ---------- 主執行緒
    def get(self, key):
        c = self.clips.get(key)
        if c is not None:
            self.clips.move_to_end(key)
        return c

    def request(self, pack_id, action_id, h, flip=False, urgent=True):
        key = (pack_id, action_id, h) + (("flip",) if flip else ())
        c = self.get(key)
        if c is not None or key in self.pending or key in self.failed:
            return c
        self.pending.add(key)
        prio = urgent if isinstance(urgent, int) and not isinstance(urgent, bool) else (0 if urgent else 1)
        self.jobs.put((prio, next(self.seq), key))
        return None

    def poll(self):
        """把背景載好的收進來；回傳這次載好的 key。"""
        got = []
        while True:
            try:
                key, clip = self.done.get_nowait()
            except queue.Empty:
                break
            self.pending.discard(key)
            if clip is None:
                self.failed.add(key)
                continue
            with self.lock:
                self.clips[key] = clip
            got.append(key)
        if got:
            self.evict()
        return got

    def used(self):
        return sum(c.nbytes for c in self.clips.values())

    def evict(self, budget=None, keep=()):
        budget = self.budget if budget is None else budget
        total = self.used()
        if total <= budget:
            return
        with self.lock:
            for key in list(self.clips):
                if total <= budget:
                    break
                if key in self.pinned or key in keep:
                    continue
                total -= self.clips.pop(key).nbytes
        gc.collect()

    def trim(self, keep):
        """遊戲模式：只留 keep 裡的（通常是待機動作）。"""
        self.evict(0, keep)

    def clear_size(self, h):
        with self.lock:
            for key in [k for k in self.clips if k[2] != h]:
                self.clips.pop(key)
        self.failed.clear()
        gc.collect()

    # ---------- 背景執行緒
    def _worker(self):
        win32.lower_this_thread()
        builds = 0
        try:
            cliplib.prune_disk(self.disk_mb)
        except Exception:
            pass
        while True:
            _, _, key = self.jobs.get()
            builds += 1
            if builds % 25 == 0:
                try:
                    cliplib.prune_disk(self.disk_mb)
                except Exception:
                    pass
            try:
                clip = self._build(key)
            except Exception:
                clip = None
                try:
                    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
                    with open(LOG_FILE, "a", encoding="utf-8") as f:
                        f.write(f"load {key}\n{traceback.format_exc()}\n")
                except OSError:
                    pass
            self.done.put((key, clip))

    def _build(self, key):
        pack_id, action_id, h = key[:3]
        pack = self.packs[pack_id]
        if len(key) > 3:                                       # 翻面的版本：先拿正面的
            with self.lock:
                base = self.clips.get(key[:3])
            if base is None:
                base = cliplib.build(pack, pack.actions[action_id], h)
                self.done.put((key[:3], base))
            return base.flipped()
        return cliplib.build(pack, pack.actions[action_id], h)
