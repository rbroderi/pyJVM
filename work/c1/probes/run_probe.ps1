# SPDX-License-Identifier: GPL-3.0-or-later
param([string]$Probe = 'c1_probe.py', [string]$Lane = '315', [int]$TimeoutSec = 1500)
# C1 planning: one probe file through the conformance runner on the n3-t12 worktree (read-only use of the tree),
# with the shared run lock (one slot) and an overall timeout. Caches are the worktree's own, outside the repo.
$work = 'E:\pyjvm-work'
$main = 'E:\pyjvm'
$tree = 'E:\pyjvm-work\wt-n3-A'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $main 'work\n0\RunLock.ps1')
$env:PYTHONPATH = $tree
Remove-Item Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue
$env:Path = "$HOME\.local\bin;" + $env:Path
$env:PYJVM_BUILD_CACHE = "$work\n0\bc-wt-n3-A-$Lane"
$env:PYJVM_CACHE = "$work\n0\c-wt-n3-A-$Lane"
$py = "$main\.venv$Lane\Scripts\python.exe"
$out = Join-Path $here ("jvm-$Lane-" + [IO.Path]::GetFileNameWithoutExtension($Probe) + ".json")
$err = Join-Path $here ("jvm-$Lane-" + [IO.Path]::GetFileNameWithoutExtension($Probe) + ".err")
$held = Enter-RunLock "c1 planner probe $Lane"
try {
    Set-Location $tree
    $p = Start-Process -FilePath $py -ArgumentList @('-m', 'pyjvm315.conformance', (Join-Path $here $Probe), '--python', $py, '--selfhosted', '--json') `
        -RedirectStandardOutput $out -RedirectStandardError $err -NoNewWindow -PassThru
    if (-not $p.WaitForExit($TimeoutSec * 1000)) {
        & taskkill /PID $p.Id /T /F | Out-Null
        "TIMEOUT after $TimeoutSec s"
    } else { "exit $($p.ExitCode)" }
} finally { Exit-RunLock $held }
