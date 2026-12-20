# 一键自检：全量测试 + 9 个 bench runner + 4 个示例
# 用法（在仓库根目录）：
#   pwsh -File .\check_all.ps1
# 退出码 0 = 全绿；非 0 = 有失败项（失败项会逐条列在最后）。
#
# N24 修过这里的一个坑：原来直接 `python -m pytest`，如果 PATH 上的 python 没有
# pytest，pytest 根本没跑，脚本却读到**上一轮遗留的** outputs\p2_junit.xml，照样报"全绿"。
# 现在：① 先选一个确实能 import pytest 的解释器；② 跑之前删掉旧报告；
#       ③ 用 pytest 退出码 + 报告生成时间双重确认，缺一项就算失败。

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$env:PYTHONPATH = "src;."

$fail = @()
$junit = "outputs\p2_junit.xml"

Write-Host "== 1/3 全量测试 ==" -ForegroundColor Cyan

# ── 选解释器：优先 $env:DOUBAO_PYTHON，其次 python / py -3，再退到常见 conda 位置，
#    必须能 import pytest；都没有就报错退出，绝不拿旧报告充数。
$cands = @()
if ($env:DOUBAO_PYTHON) { $cands += , @($env:DOUBAO_PYTHON) }
$cands += , @("python")
$cands += , @("py", "-3")
$cands += , @("D:\dev\miniforge3\envs\sim\python.exe")
$cands += , @("D:\dev\miniforge3\python.exe")
# 本机豆包沙箱自带的 python（带 pytest），路径含随版本变化的目录名，故用通配发现
Get-ChildItem "$env:LOCALAPPDATA\Doubao\User Data\sandbox_runtime\bases" -Directory -ErrorAction SilentlyContinue |
    ForEach-Object {
        $p = Join-Path $_.FullName "python\python.exe"
        if (Test-Path $p) { $cands += , @($p) }
    }

$pyExe = $null
$pyPre = @()
foreach ($c in $cands) {
    $exe = $c[0]
    $pre = @()
    if ($c.Count -gt 1) { $pre = @($c[1..($c.Count - 1)]) }
    try {
        $null = & $exe @($pre + @("-c", "import pytest")) 2>&1
        if ($LASTEXITCODE -eq 0) { $pyExe = $exe; $pyPre = $pre; break }
    } catch { }
}
if (-not $pyExe) {
    Write-Host "找不到带 pytest 的 python：请先 pip install pytest，或设置 `$env:DOUBAO_PYTHON" -ForegroundColor Red
    exit 1
}
Write-Host ("解释器：" + $pyExe + " " + ($pyPre -join " "))

# ── 删旧报告，杜绝"拿上一轮的数字报绿"
if (Test-Path $junit) { Remove-Item $junit -Force }
$t0 = Get-Date

$null = & $pyExe @($pyPre + @("-u", "-m", "pytest", "tests", "-q", "--junitxml=$junit", "-p", "no:cacheprovider")) 2>&1 | Select-Object -Last 3
$pyCode = $LASTEXITCODE
if ($pyCode -ne 0) { $fail += "pytest exit=$pyCode（$pyExe）" }

if (-not (Test-Path $junit)) {
    $fail += "pytest 未生成 junit 报告（$pyExe）"
} else {
    if ((Get-Item $junit).LastWriteTime -lt $t0) { $fail += "junit 报告不是本轮生成的" }
    [xml]$x = Get-Content $junit -Encoding UTF8
    $s = $x.testsuites.testsuite
    $line = "TOTAL=$($s.tests) FAIL=$($s.failures) ERR=$($s.errors) TIME=$([math]::Round([double]$s.time,2))s"
    Write-Host $line
    if ([int]$s.failures -gt 0 -or [int]$s.errors -gt 0) { $fail += "pytest: $line" }
}

Write-Host "`n== 2/3 bench runner ==" -ForegroundColor Cyan
$runners = @("gate_runner", "compile_runner", "numeric_runner", "explain_runner",
             "check_runner", "g2_runner", "property_runner", "semantics_runner", "ingest_runner")
foreach ($r in $runners) {
    $out = & $pyExe @($pyPre + @("-u", "bench\$r.py")) 2>&1
    $code = $LASTEXITCODE
    $tail = ($out | Select-Object -Last 1)
    $mark = if ($code -eq 0) { "OK " } else { "ERR" }
    Write-Host ("[{0}] {1,-18} {2}" -f $mark, $r, $tail)
    if ($code -ne 0) { $fail += "runner $r exit=$code" }
}

Write-Host "`n== 3/3 示例脚本 ==" -ForegroundColor Cyan
$examples = @("01_compile_rail", "02_reason_rail", "03_end_to_end", "04_temporal_projection", "05_closed_world", "06_speed_qa", "07_speed_by_time", "08_time_in_question", "09_capacity_at", "10_wording", "11_gap_slack", "12_capacity_slack", "13_llm_contract", "14_verifiable_bench", "15_dialog", "16_caliber", "17_provenance", "18_serve", "19_pilot", "20_supply_guard", "21_window_regime", "22_window_fix", "23_question_windows", "24_single_window", "25_train_count", "26_segments", "27_touch", "28_same_train", "29_gap_pairs", "30_entry_counts", "31_vague_threshold", "32_bench_84", "33_shared_threshold", "34_contact_graph", "35_direction_scope", "36_direction_missing", "37_direction_supply", "38_direction_negation", "39_session_overlay", "40_direction_filter", "41_negative_filter", "42_exclusion_words", "43_direction_coverage", "44_singleton_wording", "45_empty_filter_wording", "46_answer_phrases", "47_occupancy_supply", "48_window_batch", "49_paraphrase", "50_ask_modes", "51_compute_capability")
foreach ($e in $examples) {
    $null = & $pyExe @($pyPre + @("-u", "examples\$e.py")) 2>&1
    $code = $LASTEXITCODE
    $mark = if ($code -eq 0) { "OK " } else { "ERR" }
    Write-Host ("[{0}] {1}" -f $mark, $e)
    if ($code -ne 0) { $fail += "example $e exit=$code" }
}

Write-Host ""
if ($fail.Count -eq 0) {
    Write-Host "全部通过。" -ForegroundColor Green
    exit 0
}
Write-Host "失败项：" -ForegroundColor Red
$fail | ForEach-Object { Write-Host " - $_" -ForegroundColor Red }
exit 1



