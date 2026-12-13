@echo off
chcp 65001 >nul
set "PYTHONUTF8=1"

where python >nul 2>&1
if %errorlevel%==0 (
    python "%~dp0bt_a2dp_diagnostics.py" %*
    goto :DONE
)

where py >nul 2>&1
if %errorlevel%==0 (
    py -3 "%~dp0bt_a2dp_diagnostics.py" %*
    goto :DONE
)

echo [ERROR] Python 3 was not found in PATH.
echo Please run diagnostics\setup_env.cmd to install Python 3 / Wireshark,
echo or use the zero-dependency xiaoai-connect.cmd in the repository root.

:DONE
echo.
pause
