# 重新发布 web/ 到 GitHub Pages（站点从 gh-pages 分支根目录发）
#
# 为什么用 gh-pages 分支而不是 main 的 /web：Pages 的 branch 源只允许 / 或 /docs，
# 用 gh-pages 把 web/ 的内容顶到根，站点地址才干净：https://<user>.github.io/tfm-kb/
#
# 用法（在你自己的终端里跑，第一次会让你登录 GitHub）：
#   .\tools\publish_pages.ps1
#   .\tools\publish_pages.ps1 -Remote https://github.com/<user>/<repo>.git -SkipExport

param(
    [string]$Remote = "https://github.com/confidentLYH/tfm-kb.git",
    [string]$Proxy = "",
    [switch]$SkipExport
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# N120：没显式给 -Proxy 时自动沿用系统代理（国内直连 github.com 常失败）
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

if (-not $SkipExport) {
    $env:PYTHONPATH = "src;."
    $env:PYTHONIOENCODING = "utf-8"
    python tools\export_web.py
    if ($LASTEXITCODE -ne 0) { throw "导出失败，未发布" }
}

$tmp = Join-Path $env:TEMP ("tfmpages_" + [guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    Copy-Item "web\*" -Destination $tmp -Recurse -Force
    Push-Location $tmp
    git init -q -b gh-pages
    git config core.autocrlf false
    # 临时仓库是新建的，全局身份可能没配（本机就没有）——沿用主仓库的提交身份，
    # 主仓库也没有才退回占位值，否则 commit 会直接失败在 auto-detect email 上。
    $whoName = (git -C $root config user.name)
    $whoMail = (git -C $root config user.email)
    if (-not $whoName) { $whoName = "tfm-kb publish" }
    if (-not $whoMail) { $whoMail = "tfm-kb@users.noreply.github.com" }
    git config user.name $whoName
    git config user.email $whoMail
    git add -A
    git commit -q -m "publish: web 静态站点"
    $gitArgs = @()
    if ($Proxy) { $gitArgs = @("-c", "http.proxy=$Proxy", "-c", "https.proxy=$Proxy") }
    git @gitArgs push --force $Remote gh-pages
    if ($LASTEXITCODE -ne 0) { throw "推送失败（多半是没登录）" }
    Write-Host "[OK] 已发布到 gh-pages，几十秒后 Pages 会自动重建" -ForegroundColor Green
} finally {
    Pop-Location
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
