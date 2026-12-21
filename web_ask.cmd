@echo off
setlocal
set "ROOT=%~dp0"
cd /d "%ROOT%"
powershell -NoLogo -NoProfile -Command "try { $r=Invoke-WebRequest 'http://127.0.0.1:8765/api/health' -UseBasicParsing -TimeoutSec 1; if($r.StatusCode -eq 200){exit 0} } catch {}; exit 1" >nul 2>nul
if not errorlevel 1 goto open
set "PYTHONPATH=%ROOT%src;%ROOT%."
set "PYTHONIOENCODING=utf-8"
start "TFM local API" /min cmd /c "cd /d "%ROOT%" && python -m tfm.serve.http --port 8765"
for /l %%i in (1,1,20) do (
  powershell -NoLogo -NoProfile -Command "try { $r=Invoke-WebRequest 'http://127.0.0.1:8765/api/health' -UseBasicParsing -TimeoutSec 1; if($r.StatusCode -eq 200){exit 0} } catch {}; exit 1" >nul 2>nul
  if not errorlevel 1 goto open
  ping -n 2 127.0.0.1 >nul
)
:open
start "" "http://127.0.0.1:8765/"
endlocal
