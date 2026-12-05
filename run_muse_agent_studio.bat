@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ======================================================
echo   MUSE AGENT STUDIO — Multi-Account Video AI + MCP
echo   Web UI: http://127.0.0.1:18630
echo   MCP:    http://127.0.0.1:18630/mcp
echo ======================================================
if not exist ".venv\Scripts\python.exe" (
    echo [THONG BAO] Chua co .venv — dang tu dong chay install.bat...
    call install.bat
    if not exist ".venv\Scripts\python.exe" exit /b 1
)
start "" cmd /c "timeout /t 2 /nobreak >nul && start "" http://127.0.0.1:18630"
".venv\Scripts\python.exe" server.py
pause
