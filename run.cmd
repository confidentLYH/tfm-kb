@echo off
chcp 65001 >nul
rem 基于TSRL的交通领域大模型 —— 双击即可进入交互问答。
rem 为什么不直接用 run.ps1：Windows PowerShell 5.1 默认执行策略是 Restricted，
rem 直接敲 .\run.ps1 会报「在此系统上禁止运行脚本」。这个 .cmd 只做一件事：
rem 用 -ExecutionPolicy Bypass 拉起 run.ps1（与桌面快捷方式同一条命令）。
powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" %*