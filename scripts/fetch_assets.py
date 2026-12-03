"""檢查／下載角色素材（hunmer/aboutme-pets，CC BY-NC-SA 4.0）到 assets/aboutme-pets/。

素材已經內含在本倉庫；只有在缺少時（例如下載不完整）才會從原作者的 GitHub 下載固定版本，只解出程式需要的檔案。

用法：
    python scripts/fetch_assets.py                    從 GitHub 下載
    python scripts/fetch_assets.py --zip 檔案.zip      用已經下載好的壓縮檔（例如手動下載的 aboutme-pets-main.zip）
    python scripts/fetch_assets.py --icon-only         只產生捷徑用的圖示
"""
import argparse
import shutil
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "assets" / "aboutme-pets"
COMMIT = "df864c0c7db75857854740b301f6677e50d0b29c"          # 2026-11-19，跟 DeskPet 一起測過的版本
URL = f"https://github.com/hunmer/aboutme-pets/archive/{COMMIT}.zip"
PACKS = ["claude", "dsh", "dsh1", "gemini", "glm", "gpt", "grok", "kimi", "qwen"]


def wanted(rel):
    """壓縮檔裡的路徑（去掉最上層資料夾）要不要解出來。"""
    parts = rel.split("/")
    if rel == "README.md":
        return True
    if len(parts) < 3 or parts[0] != "pets" or parts[1] not in PACKS:
        return False
    name = parts[-1]
    if len(parts) == 3:
        return name in ("manifest.json", "actions.json", "avatar.webp") or name.endswith(".txt")
    if parts[2] == "spritesheet":
        return name.endswith(".webp")
    return parts[2] == "audio" and name.endswith(".m4a")


def done():
    return all((DEST / "pets" / p / "manifest.json").exists() for p in PACKS)


def download(path):
    for attempt in range(1, 4):
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "DeskPet-installer"})
            with urllib.request.urlopen(req, timeout=60) as r, open(path, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                got, t0, last = 0, time.time(), 0
                while True:
                    buf = r.read(1 << 20)
                    if not buf:
                        break
                    f.write(buf)
                    got += len(buf)
                    if time.time() - last > .5:
                        last = time.time()
                        speed = got / max(.1, last - t0) / 1e6
                        pct = f"{got / total:5.1%}" if total else "約 2 GB"
                        print(f"\r  下載中 {got / 1e9:5.2f} GB（{pct}）{speed:5.1f} MB/s   ", end="", flush=True)
            print(f"\r  下載完成 {got / 1e9:.2f} GB" + " " * 30)
            return
        except OSError as e:
            print(f"\n  下載失敗（第 {attempt} 次）：{e}")
            if attempt == 3:
                raise
            time.sleep(3 * attempt)


def extract(zpath):
    tmp = DEST.with_name("aboutme-pets.partial")
    if tmp.exists():
        shutil.rmtree(tmp)
    n = 0
    with zipfile.ZipFile(zpath) as z:
        names = [i for i in z.infolist() if not i.is_dir()]
        top = names[0].filename.split("/")[0] + "/"
        todo = [i for i in names if i.filename.startswith(top) and wanted(i.filename[len(top):])]
        for k, info in enumerate(todo, 1):
            out = tmp / info.filename[len(top):]
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            n += 1
            if k % 50 == 0 or k == len(todo):
                print(f"\r  解壓縮 {k}/{len(todo)}", end="", flush=True)
    print()
    if DEST.exists():
        shutil.rmtree(DEST)
    tmp.rename(DEST)
    return n


def make_icon():
    """捷徑圖示：用小克的頭像做。"""
    from PIL import Image
    src = DEST / "pets" / "claude" / "avatar.webp"
    ico = ROOT / "assets" / "deskpet.ico"
    if not src.exists():
        return None
    im = Image.open(src).convert("RGBA")
    bb = im.getbbox()
    if bb:
        im = im.crop(bb)
    side = max(im.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    sq.save(ico, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", help="使用已經下載好的 aboutme-pets 壓縮檔")
    ap.add_argument("--force", action="store_true", help="已經有素材也重新下載")
    ap.add_argument("--icon-only", action="store_true")
    a = ap.parse_args()
    if a.icon_only:
        print(make_icon())
        return 0
    if done() and not a.force:
        print("  素材已經在了，略過下載。")
        make_icon()
        return 0
    DEST.parent.mkdir(parents=True, exist_ok=True)
    if a.zip:
        zpath, temp = Path(a.zip), False
    else:
        free = shutil.disk_usage(DEST.parent).free
        if free < 4.5e9:
            print(f"  磁碟空間不足：需要約 4.5 GB（下載 2 GB＋解壓 2 GB），目前剩 {free / 1e9:.1f} GB")
            return 1
        print(f"  從 {URL}")
        zpath, temp = DEST.parent / "_aboutme-pets.zip", True
        download(zpath)
    n = extract(zpath)
    if temp:
        zpath.unlink(missing_ok=True)
    if not done():
        print("  素材不完整，請重新執行安裝。")
        return 1
    make_icon()
    print(f"  素材就緒：{n} 個檔案 → {DEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
