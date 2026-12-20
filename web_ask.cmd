@echo off
setlocal
set "ROOT=%~dp0"
set "PYTHONPATH=%ROOT%src;%ROOT%."
set "PYTHONIOENCODING=utf-8"
start "TFM local API" /min cmd /c "cd /d "%ROOT%" && python -m tfm.serve.http --port 8765"
timeout /t 2 /nobreak >nul
start "" "http://127.0.0.1:8765/"
endlocal