"""把 AIchanDesk 的角色台詞（繁體，CC BY-NC-SA 4.0）轉成 data/characters/<包>.json 與 data/dialogs.json。

用法：python tools/import_lines.py [AIchanDesk 根目錄]
grok、kimi 在 AIchanDesk 沒有，台詞是手寫的（data/characters/grok.json、kimi.json），這個腳本不會覆蓋它們。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "reference" / "AIchanDesk-main"
MAP = {"claude": "claude", "gpt": "gpt", "gemini": "gemini", "qwen": "qwen", "glm": "glm",
       "dsh": "deepseek", "dsh1": "deepseek"}
NAMES = {"dsh1": "大肥魚（新動作）"}
# AIchanDesk 姿態 → 本程式的角色
POSE_ROLE = {"annoyed": "angry", "puffed": "angry", "redhot": "angry", "pout": "angry", "sulk": "angry",
             "eat": "eat", "feast": "eat", "happy": "happy", "proud": "happy", "coaxed": "happy",
             "forgiven": "happy", "reading": "think", "thinking": "think", "writing": "work",
             "pat": "click", "surprised": "surprised", "oops": "surprised", "hum": "dance",
             "sleeping": "sleep", "yawn": "yawn", "stretch": "stretch", "bye": "greet"}

out_dir = ROOT / "data" / "characters"
out_dir.mkdir(parents=True, exist_ok=True)
for pack, cid in MAP.items():
    d = json.loads((SRC / "characters" / cid / "character.json").read_text(encoding="utf-8"))
    o = {"name": NAMES.get(pack, d.get("name", pack)), "accent": d.get("accent", "#8a7fd6"),
         "greeting": d.get("greeting", ""), "lines": d.get("lines", {}), "roles": {},
         "source": f"AIchanDesk characters/{cid}/character.json（CC BY-NC-SA 4.0，原作 CrossPet）"}
    (out_dir / f"{pack}.json").write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", pack)

dl = json.loads((SRC / "characters" / "dialogs.json").read_text(encoding="utf-8"))
ids = {v: k for k, v in MAP.items() if k != "dsh1"}
ids["*"] = "*"
res = []
for g in dl:
    if not all(w in ids or w == "*" for w in g["who"]):
        continue
    who = [ids.get(w, w) for w in g["who"]]
    lines = []
    for spk, pose, text in g["lines"]:
        lines.append([ids.get(spk, spk), POSE_ROLE.get(pose), text])
    item = dict(g, who=who, lines=lines)
    res.append(item)
(ROOT / "data" / "dialogs.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print("dialogs", len(res))
