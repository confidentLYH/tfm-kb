# 基于TSRL的交通领域大模型 —— 统一入口
#
#   .\run.ps1                       进入交互问答（一行一个问题）
#   .\run.ps1 ask "BC 区段容量 2，是否超容量？" --facts "Occupancy(T1, Section_BC, 0, 8)"
#   .\run.ps1 demo                  跑两个示例（47 补单窗 / 48 补一批窗）
#   .\run.ps1 test                  全量测试（2742 项）
#   .\run.ps1 all                   全套自检（测试 + 全部示例 + 文档一致性）
#   .\run.ps1 serve --in req.jsonl   JSONL 批处理
#
# 只做三件事：定位到项目根、把 src 放进 PYTHONPATH、保证中文不乱码。业务全在 tfm 包里。

param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest)

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$env:PYTHONPATH = "src;."
$env:PYTHONIOENCODING = "utf-8"
# 控制台代码页也切到 UTF-8：只改 $OutputEncoding 只够输出，中文参数仍会在 936 页上被打散
try { chcp 65001 > $null } catch { }
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$cmd = if ($Rest.Count -gt 0) { $Rest[0] } else { "ask" }
$tail = if ($Rest.Count -gt 1) { $Rest[1..($Rest.Count - 1)] } else { @() }

switch ($cmd) {
    "ask"   { & python "tools\ask.py" @tail }
    "demo"  { & python "examples\47_occupancy_supply.py"; & python "examples\48_window_batch.py" }
    "test"  { & python -m pytest tests -q -p no:cacheprovider }
    # `all` 要跑 check_all.ps1；本机没装 pwsh 时退回 Windows PowerShell，别直接失败
    "all"   {
        if (Get-Command pwsh -ErrorAction SilentlyContinue) { & pwsh -File ".\check_all.ps1" }
        else { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\check_all.ps1" }
    }
    "serve" { & python -m tfm.serve @tail }
    default { & python "tools\ask.py" @Rest }
}

exit $LASTEXITCODE
