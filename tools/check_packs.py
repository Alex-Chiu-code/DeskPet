"""檢查每個角色包：manifest 讀得到、必要的動作都對應得到，並列出角色對應表。

用法：python tools/check_packs.py [--build]   （--build 會實際解碼每包的待機動作並預熱快取）
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from deskpet.assets import clip  # noqa: E402
from deskpet.assets.pack import discover  # noqa: E402
from deskpet.config import Settings  # noqa: E402
from deskpet.lines import CharData  # noqa: E402
from deskpet.roles import Roles  # noqa: E402

KEY = ["idle", "walk", "drag", "click_head", "click_body", "click", "sleep", "surprised", "angry",
       "happy", "greet", "land_hard", "idle_extra", "perform", "eat"]

s = Settings()
packs = discover(s.pets_dir)
ok = True
for pid, pk in packs.items():
    cd = CharData(pk)
    r = Roles(pk, cd.roles)
    audio = sum(1 for a in pk.actions.values() if a.audio)
    print(f"== {pid}  {cd.name}  動作 {len(pk.actions)}  音軌 {audio}  區域 {list(pk.regions)}")
    for k in KEY:
        v = r.map.get(k) or []
        flag = "  " if v else "!!"
        if not v and k in ("idle", "walk", "drag", "click", "greet"):
            ok = False
        print(f"  {flag} {k:11s} {len(v):3d}  {', '.join(v[:4])}")
    if "--build" in sys.argv:
        t = time.time()
        c = clip.build(pk, pk.actions[pk.idle_id], s.sprite_h)
        print(f"  idle clip {c.w}x{c.h} 位移 ({c.ox},{c.oy}) {len(c.frames)} 幀 {c.nbytes / 1e6:.1f}MB  {time.time() - t:.2f}s")
print("OK" if ok else "有角色包缺少必要動作（見 !!）")
