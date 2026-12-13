@echo off
chcp 65001 >nul
setlocal
set "SETUP_SELF=%~f0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$raw=[System.IO.File]::ReadAllText($env:SETUP_SELF,[System.Text.Encoding]::UTF8); $idx=$raw.LastIndexOf('#__PS_START__'); & ([scriptblock]::Create($raw.Substring($idx)))"
echo.
pause
exit /b %errorlevel%
#__PS_START__
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "  diagnostics 环境检查与依赖自动补全助手 (xiaoai-play-mesh-a2dp)" -ForegroundColor Cyan
Write-Host "======================================================================" -ForegroundColor Cyan

$pyCmd = Get-Command python, py -ErrorAction SilentlyContinue | Select-Object -First 1
$tsharkPath = @('C:\Program Files\Wireshark\tshark.exe', 'C:\Program Files (x86)\Wireshark\tshark.exe') | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $tsharkPath) {
    $tc = Get-Command tshark.exe -ErrorAction SilentlyContinue
    if ($tc) { $tsharkPath = $tc.Source }
}
$btvsPath = $null
if (Test-Path 'C:\BTP') {
    $btvsPath = Get-ChildItem 'C:\BTP' -Filter 'btvs.exe' -Recurse -Depth 3 -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
}
$wingetCmd = Get-Command winget -ErrorAction SilentlyContinue

Write-Host ("  [1] Python 3            : {0}" -f $(if ($pyCmd) { "已安装 ($($pyCmd.Source))" } else { '未安装' })) -ForegroundColor $(if ($pyCmd) { 'Green' } else { 'Yellow' })
Write-Host ("  [2] Wireshark (tshark)  : {0}" -f $(if ($tsharkPath) { "已安装 ($tsharkPath)" } else { '未安装 (仅抓包需要)' })) -ForegroundColor $(if ($tsharkPath) { 'Green' } else { 'Yellow' })
Write-Host ("  [3] Microsoft BTP (btvs): {0}" -f $(if ($btvsPath) { "已安装 ($btvsPath)" } else { '未安装 (仅抓包需要)' })) -ForegroundColor $(if ($btvsPath) { 'Green' } else { 'Yellow' })
Write-Host ("  [*] winget 可用性       : {0}" -f $(if ($wingetCmd) { '可用' } else { '不可用' }))
Write-Host ""

if (-not $pyCmd -and $wingetCmd) {
    $ans = (Read-Host "检测到缺失 Python 3，是否通过 winget 一键安装 (Python.Python.3.12)？[Y/n]").Trim()
    if (-not $ans -or $ans -match '^[Yy]') {
        & winget install --id Python.Python.3.12 -e --source winget
    }
}

if (-not $tsharkPath -and $wingetCmd) {
    $ans = (Read-Host "检测到缺失 Wireshark (tshark)，是否通过 winget 一键安装 (WiresharkFoundation.Wireshark)？[Y/n]").Trim()
    if (-not $ans -or $ans -match '^[Yy]') {
        & winget install --id WiresharkFoundation.Wireshark -e --source winget
    }
}

if (-not $btvsPath) {
    Write-Host ""
    Write-Host "[Microsoft BTP (btvs.exe) 手动安装指引]" -ForegroundColor Yellow
    Write-Host "  Microsoft Bluetooth Test Platform (BTP) 未上架 winget，请从微软官方文档下载并解压安装："
    Write-Host "  官方页面: https://learn.microsoft.com/en-us/windows-hardware/drivers/bluetooth/testing-btp-setup-package"
    Write-Host "  默认安装路径示例: C:\BTP\v1.14.0\x86\btvs.exe"
    Write-Host "  (若暂不需要蓝牙射频抓包，可直接运行 run_diagnostics.cmd 并选 [4] 不抓包纯测试模式。)"
}

Write-Host ""
Write-Host "环境检查结束。" -ForegroundColor Green
