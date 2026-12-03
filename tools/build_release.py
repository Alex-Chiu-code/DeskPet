"""建置發佈版：Nuitka 編譯 → 整理發佈資料夾 → Inno Setup 安裝程式。

用法：
    python tools/build_release.py            全部做
    python tools/build_release.py compile    只編譯
    python tools/build_release.py stage      只整理發佈資料夾
    python tools/build_release.py installer  只做安裝程式

需要：pip install nuitka zstandard ordered-set；Inno Setup 6（ISCC.exe）。
程式碼會編譯成機器碼（不含 .py 原始碼、去掉 docstring）。
素材（aboutme-pets）依 CC BY-NC-SA 4.0 原樣附上、不加密（授權第 2(a)(5)(B) 條不允許加技術保護措施），並附署名與授權說明。
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from deskpet import __version__  # noqa: E402

from deskpet.config import Settings  # noqa: E402

BUILD = ROOT / "build"
NUITKA_OUT = BUILD / "nuitka"
STAGE = BUILD / "stage" / "DeskPet"
DIST = ROOT / "dist"
PETS_SRC = Settings().pets_dir.resolve()            # 跟程式一樣：config.default.json 指到哪就用哪
ABOUTME_README = PETS_SRC.parent / "README.md"
# 授權、免責文件：開源倉庫放在根目錄；開發環境放在旁邊的 release-repo
DOCS = ROOT if (ROOT / "DISCLAIMER.md").exists() else ROOT.parent / "release-repo"
ISCC = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe"
VER4 = __version__ + ".0"


def make_icon():
    from PIL import Image
    src = PETS_SRC / "claude" / "avatar.webp"
    im = Image.open(src).convert("RGBA")
    bb = im.getbbox()
    if bb:
        im = im.crop(bb)
    side = max(im.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    BUILD.mkdir(parents=True, exist_ok=True)
    ico = BUILD / "deskpet.ico"
    sq.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico


def compile_exe():
    ico = make_icon()
    cmd = [sys.executable, "-m", "nuitka", "--standalone", "--mingw64", "--assume-yes-for-downloads",
           "--enable-plugin=tk-inter", "--include-package-data=opencc", "--nofollow-import-to=pystray",
           "--windows-console-mode=disable", f"--windows-icon-from-ico={ico}",
           "--python-flag=no_docstrings", "--python-flag=no_asserts",
           f"--output-dir={NUITKA_OUT}", "--output-filename=DeskPet.exe",
           "--company-name=DeskPet", "--product-name=DeskPet", f"--file-version={VER4}",
           f"--product-version={VER4}", "--file-description=DeskPet 桌寵",
           "--copyright=© 2026 DeskPet contributors。程式 MIT；角色素材與台詞 CC BY-NC-SA 4.0（禁止商用），見 licenses 資料夾",
           str(ROOT / "main.py")]
    print(" ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)


def stage():
    dist = NUITKA_OUT / "main.dist"
    if not (dist / "DeskPet.exe").exists():
        raise SystemExit("找不到編譯結果，先跑 compile")
    if STAGE.exists():
        shutil.rmtree(STAGE)
    shutil.copytree(dist, STAGE)
    shutil.copytree(ROOT / "data", STAGE / "data")
    shutil.copytree(ROOT / "fonts", STAGE / "fonts")
    (STAGE / "config.default.json").write_text(json.dumps({"pets_dir": "pets"}, indent=2), encoding="utf-8")
    lic = STAGE / "licenses"
    lic.mkdir()
    docs = DOCS
    for name in ("LICENSE", "LICENSE.md", "DISCLAIMER.md", "ATTRIBUTION.md", "THIRD_PARTY_NOTICES.md"):
        if (docs / name).exists():
            shutil.copy(docs / name, lic / name)
    # 安裝程式的授權頁：授權條款＋免責聲明
    page = "\n\n".join((docs / n).read_text(encoding="utf-8") for n in ("LICENSE", "LICENSE.md", "DISCLAIMER.md")
                       if (docs / n).exists())
    (BUILD / "NOTICE.txt").write_text(page, encoding="utf-8-sig")
    if ABOUTME_README.exists():
        shutil.copy(ABOUTME_README, lic / "aboutme-pets-README.md")
    for f in (ROOT / "licenses").glob("*"):                            # 上游的授權檔
        shutil.copy(f, lic / f.name)
    (lic / "CC-BY-NC-SA-4.0.txt").write_text(
        "角色素材與台詞依 Creative Commons 姓名標示-非商業性-相同方式分享 4.0 國際 授權。\n"
        "授權全文：https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode.zh-hant\n"
        "署名與來源見 ATTRIBUTION.md。禁止商用；公開分享改作須採相同授權。\n", encoding="utf-8")
    guide = docs / ("README.md" if docs != ROOT else "使用說明.md")
    shutil.copy(guide if guide.exists() else ROOT / "README.md", STAGE / "使用說明.md")
    leftovers = [p for p in STAGE.rglob("*.py")]
    print("stage ready:", STAGE, "（.py 檔：", len(leftovers), "）")


ISS = r'''
#define AppVer "{ver}"
[Setup]
AppId={{{{8F2B6C1E-5D4A-4E2B-9C61-DESKPET00001}}
AppName=DeskPet 桌寵
AppVersion={{#AppVer}}
AppPublisher=DeskPet
DefaultDirName={{autopf}}\DeskPet
DefaultGroupName=DeskPet
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir={dist}
OutputBaseFilename=DeskPet-Setup-{{#AppVer}}
SetupIconFile={ico}
UninstallDisplayIcon={{app}}\DeskPet.exe
LicenseFile={notice}
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
CloseApplications=yes

[Languages]
Name: "cht"; MessagesFile: "{isl}"

[Tasks]
Name: "desktopicon"; Description: "建立桌面捷徑"; GroupDescription: "其他："
Name: "autostart"; Description: "開機時自動啟動 DeskPet"; GroupDescription: "其他："; Flags: unchecked

[Files]
Source: "{stage}\*"; DestDir: "{{app}}"; Flags: recursesubdirs ignoreversion
Source: "{pets}\*"; DestDir: "{{app}}\pets"; Flags: recursesubdirs ignoreversion; Excludes: "prompts\*,spritesheet\*.json,*.md"

[Icons]
Name: "{{group}}\DeskPet 桌寵"; Filename: "{{app}}\DeskPet.exe"
Name: "{{group}}\使用說明"; Filename: "{{app}}\使用說明.md"
Name: "{{group}}\解除安裝 DeskPet"; Filename: "{{uninstallexe}}"
Name: "{{autodesktop}}\DeskPet 桌寵"; Filename: "{{app}}\DeskPet.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "DeskPet"; ValueData: """{{app}}\DeskPet.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{{app}}\DeskPet.exe"; Description: "啟動 DeskPet"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{{cmd}}"; Parameters: "/C taskkill /IM DeskPet.exe /F"; Flags: runhidden; RunOnceId: "KillDeskPet"

[UninstallDelete]
Type: filesandordirs; Name: "{{localappdata}}\DeskPet\cache"
'''


def installer():
    if not ISCC.exists():
        raise SystemExit(f"找不到 Inno Setup：{ISCC}")
    DIST.mkdir(exist_ok=True)
    iss = BUILD / "deskpet.iss"
    iss.write_text(ISS.format(ver=__version__, dist=DIST, ico=BUILD / "deskpet.ico", notice=BUILD / "NOTICE.txt",
                              stage=STAGE, pets=PETS_SRC, isl=ROOT / "tools" / "ChineseTraditional.isl"),
                   encoding="utf-8-sig")
    subprocess.run([str(ISCC), "/Qp", str(iss)], check=True)
    for f in DIST.glob("DeskPet-Setup-*.exe"):
        print(f, f"{f.stat().st_size / 1e9:.2f} GB")


if __name__ == "__main__":
    steps = sys.argv[1:] or ["compile", "stage", "installer"]
    for s in steps:
        {"compile": compile_exe, "stage": stage, "installer": installer}[s]()
