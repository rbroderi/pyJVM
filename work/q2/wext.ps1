# SPDX-License-Identifier: GPL-3.0-or-later
# Q2 W-ext (plan 3.1), Windows. Twin of kext.sh.
#   powershell -NoProfile -File work\q2\wext.ps1 [-Tree E:\pyjvm-work\wt-n5-A] [-Out <log dir>] [-OverallSec 3600] [-TestSec 900]
# Runs every tests\test_ext_*.py of the tree under .venv315, .venv314 and .venv313 in turn, with PYJVM_REQUIRE_RUST=1 (a missing
# cargo is a failure, not a skip). Per lane: the run lock (one slot), pytest with --timeout <TestSec> per test, and an overall
# limit of OverallSec for the lane (process tree killed on expiry). The lane venvs have no pytest-timeout today: when
# `import pytest_timeout` fails in a lane the per-test limit is not applied and the summary says so; the overall limit still is.
# With no tests\test_ext_*.py it reports "no tests yet" and exits 0 (until ticket E2 adds the first one).
# Result: <Out>\summary.txt and <Out>\pytest-<lane>.out / .err; exit 0 only when every lane's pytest exited 0.
param([string]$Tree = 'E:\pyjvm-work\wt-n5-A', [string]$Out = '', [int]$OverallSec = 3600, [int]$TestSec = 900)
$ErrorActionPreference = 'Continue'
$work = 'E:\pyjvm-work'
$main = 'E:\pyjvm'
$env:PYJVM_WORK = $work
$env:PYJVM_MAIN = $main
Remove-Item Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
$env:Path = "$HOME\.local\bin;" + $env:Path
. "$main\work\n0\RunLock.ps1"
$tag = Split-Path -Leaf $Tree
Set-Location $Tree
$commit = (git rev-parse --short HEAD)
if (-not $Out) { $Out = "$work\q2\wext-$tag-$commit" }
New-Item -ItemType Directory -Force $Out | Out-Null
$sum = Join-Path $Out 'summary.txt'
$utf8 = New-Object System.Text.UTF8Encoding($false)
[IO.File]::WriteAllText($sum, '', $utf8)
function Say([string]$s) { Write-Host $s; [IO.File]::AppendAllText($sum, $s + "`n", $utf8) }
$files = @(Get-ChildItem "$Tree\tests" -Filter 'test_ext_*.py' -File -ErrorAction SilentlyContinue | Sort-Object Name | ForEach-Object { "tests/$($_.Name)" })
Say "W-ext at $(git log --oneline -1) in $Tree, started $(Get-Date -Format T)"
if ($files.Count -eq 0) {
    Say "W-ext: no tests yet (no tests\test_ext_*.py)"
    exit 0
}
Say "files: $($files -join ' ')"
$env:PYTHONPATH = $Tree
$env:PYJVM_REQUIRE_RUST = '1'
$bad = 0
foreach ($lane in '315', '314', '313') {
    $py = "$main\.venv$lane\Scripts\python.exe"
    if (-not (Test-Path $py)) { Say "lane $lane : $py is missing"; $bad++; continue }
    $to = @()
    & $py -c 'import pytest_timeout' *>$null
    if ($LASTEXITCODE -eq 0) { $to = @('--timeout', "$TestSec") } else { Say "lane $lane : pytest-timeout is not installed; no per-test limit, only the overall $OverallSec s" }
    $global:LASTEXITCODE = 0
    $h = Enter-RunLock "wext $tag $lane"
    try {
        $o = "$Out\pytest-$lane.out"
        $p = Start-Process -FilePath $py -ArgumentList (@('-m', 'pytest') + $files + @('-q', '-p', 'no:cacheprovider', '-rfEs') + $to) `
            -WorkingDirectory $Tree -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError "$Out\pytest-$lane.err"
        $null = $p.Handle
        if (-not $p.WaitForExit($OverallSec * 1000)) {
            & taskkill /T /F /PID $p.Id | Out-Null
            Say "lane $lane : TIMED OUT after $OverallSec s; process tree killed"
            $bad++
        } else {
            Say "lane $lane : exit $($p.ExitCode): $(Get-Content $o | Select-Object -Last 1)"
            if ($p.ExitCode -ne 0) { $bad++ }
        }
    } finally { Exit-RunLock $h }
}
Say "W-ext done $(Get-Date -Format T): $(if ($bad -eq 0) { 'all lanes passed' } else { "$bad lane(s) failed" })"
exit $(if ($bad -eq 0) { 0 } else { 1 })
