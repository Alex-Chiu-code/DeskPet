# 移除 DeskPet 的執行環境（runtime\）與捷徑。
#   -All          連同設定、好感度與 token 錢包（%APPDATA%\DeskPet）、快取一起刪掉
# 角色素材（assets\）是專案的一部分，不會刪除。
param([switch]$All)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot

Get-Process pythonw, python -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -like (Join-Path $Root "runtime\*") } | Stop-Process -Force
Start-Sleep -Milliseconds 500

foreach ($dir in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
    $lnk = Join-Path $dir "DeskPet 桌寵.lnk"
    if (Test-Path $lnk) { Remove-Item $lnk -Force; Write-Host "已刪除捷徑 $lnk" }
}
$run = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
if (Get-ItemProperty $run -Name DeskPet -ErrorAction SilentlyContinue) {
    Remove-ItemProperty $run -Name DeskPet; Write-Host "已取消開機自動啟動"
}
if (Test-Path (Join-Path $Root "runtime")) { Remove-Item (Join-Path $Root "runtime") -Recurse -Force; Write-Host "已刪除 runtime\" }
if ($All) {
    foreach ($d in @((Join-Path $env:APPDATA "DeskPet"), (Join-Path $env:LOCALAPPDATA "DeskPet"))) {
        if (Test-Path $d) { Remove-Item $d -Recurse -Force; Write-Host "已刪除 $d" }
    }
} else {
    Write-Host "設定、好感度與 token 錢包保留在 %APPDATA%\DeskPet（加上 -All 可一起刪除）"
}
Write-Host "完成。" -ForegroundColor Green
