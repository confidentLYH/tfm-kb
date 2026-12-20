@echo off
setlocal
rem TFM (TSRL transport model) launcher: double-click or run .\run.cmd
rem ASCII + CRLF only: cmd.exe misparses UTF-8 Chinese comments with LF endings.
powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" %*
endlocal
