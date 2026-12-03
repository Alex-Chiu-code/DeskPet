"""畫掛機用的虛擬顯卡（不用任何官方圖片或商標圖形，只用名字）。依年代換外型：
retro＝綠色電路板小風扇、blower＝渦輪扇黑殼、titan＝金色殼、dual/triple＝雙扇／三扇、dc＝資料中心 SXM 模組。"""
import math

from PIL import Image, ImageDraw

from ..render import TEXT

W, H = 380, 170


def _fan(d, cx, cy, r, shroud):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(22, 22, 24), outline=shroud, width=3)
    for i in range(9):
        a = math.tau * i / 9
        d.line((cx + math.cos(a) * r * .22, cy + math.sin(a) * r * .22,
                cx + math.cos(a + .55) * r * .9, cy + math.sin(a + .55) * r * .9), fill=(70, 72, 76), width=5)
    d.ellipse((cx - r * .24, cy - r * .24, cx + r * .24, cy + r * .24), fill=(40, 40, 44), outline=(90, 92, 96))


def gpu_card(name, year, kind, oc=0, locked=False):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    body = (40, 22, W - 14, H - 34)
    accent = (118, 185, 0)
    if kind == "dc":                                   # SXM 模組：綠板＋金色散熱塊
        d.rounded_rectangle(body, radius=8, fill=(26, 70, 40), outline=(14, 40, 24), width=2)
        d.rounded_rectangle((70, 34, W - 44, H - 46), radius=6, fill=(196, 160, 70), outline=(140, 110, 40), width=2)
        for x in range(82, W - 54, 9):
            d.line((x, 40, x, H - 52), fill=(160, 128, 50), width=3)
        for x in (52, W - 30):
            d.rectangle((x - 6, 40, x + 6, H - 52), fill=(60, 60, 64))
        fg = (40, 30, 10)
    else:
        shroud = {"retro": (32, 112, 62), "blower": (32, 32, 36), "titan": (176, 150, 92),
                  "dual": (44, 46, 50), "triple": (176, 180, 186)}[kind]
        d.rounded_rectangle(body, radius=12, fill=shroud, outline=(16, 16, 18), width=2)
        if kind == "retro":                            # 晶片、記憶體、小散熱片
            for i in range(4):
                d.rectangle((60 + i * 26, 92, 80 + i * 26, 108), fill=(20, 20, 22))
            d.rectangle((200, 44, 300, 108), fill=(150, 154, 160), outline=(90, 90, 96))
            _fan(d, 250, 76, 28, (150, 154, 160))
        elif kind == "blower":
            d.polygon([(40, 60), (W - 120, 60), (W - 140, 76), (40, 76)], fill=accent)
            _fan(d, W - 70, 70, 40, shroud)
        elif kind == "titan":
            _fan(d, W - 76, 70, 42, shroud)
            d.rectangle((60, 54, 220, 90), fill=(60, 60, 64))
        else:
            n = 2 if kind == "dual" else 3
            r = 40 if n == 2 else 36
            span = (W - 14 - 60) - 40
            for i in range(n):
                _fan(d, 60 + r + 6 + i * (span - 2 * r - 12) / (n - 1), 72, r, shroud)
        fg = (255, 255, 255) if kind in ("blower", "dual", "retro") else (30, 30, 32)
        # PCIe 金手指
        d.rectangle((120, H - 34, 300, H - 22), fill=(212, 175, 55))
        for x in range(124, 300, 7):
            d.line((x, H - 32, x, H - 24), fill=(170, 135, 30))
    # 擋板
    d.rectangle((14, 14, 40, H - 26), fill=(196, 200, 206), outline=(120, 122, 128))
    for y in range(30, H - 40, 14):
        d.rounded_rectangle((20, y, 34, y + 7), radius=3, fill=(60, 62, 66))
    # 名字、年份、超頻
    TEXT.draw(d, (54, 36), name, 15, fg + (255,))
    TEXT.draw(d, (54, H - 52), str(year), 11, fg + (200,))
    if oc:
        bx = W - 92
        d.rounded_rectangle((bx, H - 60, bx + 66, H - 42), radius=8, fill=accent)
        TEXT.draw(d, (bx + 8, H - 51), f"OC +{oc}", 11, (20, 30, 10, 255))
    if locked:                                         # 還沒買到：灰階加鎖
        g = img.convert("LA").convert("RGBA")
        g.putalpha(img.getchannel("A").point(lambda v: v * .55))
        img = g
        d = ImageDraw.Draw(img)
        TEXT.draw(d, (W / 2 - 14, H / 2), "🔒", 28, (255, 255, 255, 255))
    return img
