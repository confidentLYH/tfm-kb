# N120：一键登录 GitHub CLI（设备授权），让 git 能推送 main / gh-pages
#
# 用法（在你自己的终端里跑）：
#   .\tools\github_login.ps1
# 它会：自动沿用系统代理 → 打开 https://github.com/login/device → 显示一次性代码 →
# 你在浏览器里输入代码并授权 → gh 保存凭据并配置 git 使用它。
# 完成后再跑：.\tools\publish_pages.ps1

param([string]$Proxy = "")

$ErrorActionPreference = "Stop"
if (-not $Proxy) {
    if ($env:HTTPS_PROXY) { $Proxy = $env:HTTPS_PROXY }
    elseif ($env:HTTP_PROXY) { $Proxy = $env:HTTP_PROXY }
    else {
        try {
            $inet = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction Stop
            if ($inet.ProxyEnable -eq 1 -and $inet.ProxyServer) { $Proxy = [string]$inet.ProxyServer }
        } catch { }
    }
}
if ($Proxy -and $Proxy -notmatch '^https?://') { $Proxy = "http://$Proxy" }
if ($Proxy) {
    $env:HTTPS_PROXY = $Proxy
    $env:HTTP_PROXY = $Proxy
    Write-Host "[info] 使用代理：$Proxy"
}

$gh = Get-Command gh -ErrorAction SilentlyContinue
if (-not $gh) { throw "没找到 gh（GitHub CLI）。请先安装：winget install GitHub.cli" }

& gh auth login --hostname github.com --git-protocol https --web --skip-ssh-key
if ($LASTEXITCODE -ne 0) { throw "GitHub 登录未完成（可重跑本脚本）" }
& gh auth setup-git
& gh auth status
Write-Host "[OK] GitHub 已登录。下一步：.\tools\publish_pages.ps1（发布 gh-pages）；推送 main：git push origin main" -ForegroundColor Green