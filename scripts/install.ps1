# DeskPet 一鍵安裝：在專案資料夾裡準備好私有的 Python 執行環境、套件、角色素材，並建立捷徑。
# 不會修改系統上原本的 Python，也不需要系統管理員權限。全部裝在 runtime\ 與 assets\ 底下，刪掉資料夾就乾淨了。
#
#   -AssetsZip <路徑>   用已經下載好的 aboutme-pets 壓縮檔（不再下載 2 GB）
#   -NoShortcut         不建立桌面與開始功能表捷徑
#   -NoLaunch           裝完不要自動啟動
param(
    [string]$AssetsZip = "",
    [switch]$NoShortcut,
    [switch]$NoLaunch
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root    = Split-Path -Parent $PSScriptRoot
$Runtime = Join-Path $Root "runtime"
$UvDir   = Join-Path $Runtime "uv"
$Uv      = Join-Path $UvDir "uv.exe"
$Venv    = Join-Path $Runtime "venv"
$Py      = Join-Path $Venv "Scripts\python.exe"
$PyW     = Join-Path $Venv "Scripts\pythonw.exe"
$UvVer   = "0.5.11"
$UvUrl   = "https://github.com/astral-sh/uv/releases/download/$UvVer/uv-x86_64-pc-windows-msvc.zip"

# uv 下載的 Python、快取都放在專案裡，不碰使用者的全域設定
$env:UV_PYTHON_INSTALL_DIR = Join-Path $Runtime "python"
$env:UV_CACHE_DIR = Join-Path $Runtime "cache"
$env:UV_NO_CONFIG = "1"

function Step($n, $text) { Write-Host ""; Write-Host "[$n/5] $text" -ForegroundColor Cyan }
function Fail($text) { Write-Host ""; Write-Host "安裝失敗：$text" -ForegroundColor Red; exit 1 }

Write-Host "DeskPet 一鍵安裝" -ForegroundColor Green
Write-Host "安裝位置：$Root"
if (-not [Environment]::Is64BitOperatingSystem) { Fail "需要 64 位元的 Windows 10 / 11。" }

# ---------------------------------------------------------------- 1. uv（Python 管理工具，單一執行檔）
Step 1 "準備 uv $UvVer"
if (-not (Test-Path $Uv)) {
    New-Item -ItemType Directory -Force $UvDir | Out-Null
    $zip = Join-Path $Runtime "uv.zip"
    try { Invoke-WebRequest -Uri $UvUrl -OutFile $zip -UseBasicParsing }
    catch { Fail "無法下載 uv（$($_.Exception.Message)）。請確認網路連線。" }
    Expand-Archive -Path $zip -DestinationPath $UvDir -Force
    Remove-Item $zip -Force
}
& $Uv --version
if ($LASTEXITCODE -ne 0) { Fail "uv 無法執行。" }

# ---------------------------------------------------------------- 2. Python 3.12（私有，含 tkinter）
Step 2 "準備 Python 3.12 執行環境（只裝在 runtime\ 裡）"
if (-not (Test-Path $Py)) {
    & $Uv python install 3.12
    if ($LASTEXITCODE -ne 0) { Fail "無法下載 Python。" }
    & $Uv venv $Venv --python 3.12 --python-preference only-managed
    if ($LASTEXITCODE -ne 0) { Fail "無法建立執行環境。" }
}
& $Py -c "import sys, tkinter; print('Python', sys.version.split()[0], '/ Tk', tkinter.TkVersion)"
if ($LASTEXITCODE -ne 0) { Fail "Python 執行環境有問題，請刪掉 runtime 資料夾後重新安裝。" }

# ---------------------------------------------------------------- 3. 套件
Step 3 "安裝套件（Pillow、OpenCC）"
& $Uv pip install --python $Py -r (Join-Path $Root "requirements.txt")
if ($LASTEXITCODE -ne 0) { Fail "套件安裝失敗。" }

# ---------------------------------------------------------------- 4. 角色素材
Step 4 "檢查角色素材（已內含在專案的 assets\；缺少時才會從原作者 GitHub 下載）"
$fetch = @((Join-Path $Root "scripts\fetch_assets.py"))
if ($AssetsZip) { $fetch += @("--zip", $AssetsZip) }
& $Py @fetch
if ($LASTEXITCODE -ne 0) { Fail "素材下載失敗。可以手動下載 https://github.com/hunmer/aboutme-pets 的 ZIP，再執行：一鍵安裝.bat -AssetsZip <ZIP 路徑>" }

# ---------------------------------------------------------------- 5. 捷徑
Step 5 "建立捷徑"
if ($NoShortcut) {
    Write-Host "  略過（-NoShortcut）"
} else {
    $ico = Join-Path $Root "assets\deskpet.ico"
    $shell = New-Object -ComObject WScript.Shell
    $targets = @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))
    foreach ($dir in $targets) {
        $lnk = $shell.CreateShortcut((Join-Path $dir "DeskPet 桌寵.lnk"))
        $lnk.TargetPath = $PyW
        $lnk.Arguments = "`"$(Join-Path $Root 'main.py')`""
        $lnk.WorkingDirectory = $Root
        if (Test-Path $ico) { $lnk.IconLocation = $ico }
        $lnk.Description = "DeskPet 桌寵"
        $lnk.Save()
        Write-Host "  $dir\DeskPet 桌寵.lnk"
    }
}

Write-Host ""
Write-Host "安裝完成！之後可以用桌面捷徑或「啟動 DeskPet.bat」開啟。" -ForegroundColor Green
if (-not $NoLaunch) {
    Start-Process -FilePath $PyW -ArgumentList "`"$(Join-Path $Root 'main.py')`"" -WorkingDirectory $Root
}
exit 0
