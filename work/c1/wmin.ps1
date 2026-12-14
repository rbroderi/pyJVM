# SPDX-License-Identifier: GPL-3.0-or-later
# C1 W-min (plan 2.2), Windows, 3.15 lane. Twin of kmin.sh.
#   powershell -NoProfile -File work\c1\wmin.ps1 [-Tree E:\pyjvm-work\wt-c1-A] [-NewCases 'a,b'] [-Out <log dir>]
# Steps: javac --release 25 (parser + runtime, into a temp dir), methodsize --runtime (0 over 8000 bytes),
# pytest tests/test_import_runtime.py (overall 1800 s), then on 3.15 the 14 Windows cases of N3 2.2's W-min plus -NewCases
# (overall 3600 s; a portable new case must pass, a POSIX-only one prints nt and stops).
# Every JVM run takes a run-lock slot (run_cases_n0.ps1 and this script do it). Never start two W-min runs at once.
# Result: <Out>\passlist.txt ("step lane case STATUS") and <Out>\summary.txt.
param([string]$Tree = 'E:\pyjvm-work\wt-c1-A', [string]$NewCases = '', [string]$Out = '',
      [int]$CasesTimeoutSec = 3600, [int]$PytestTimeoutSec = 1800)
$ErrorActionPreference = 'Continue'
$work = 'E:\pyjvm-work'
$main = 'E:\pyjvm'
$env:PYJVM_WORK = $work
$env:PYJVM_MAIN = $main
# runtime builds keep the compiled stdlib entries in the tree's git-ignored cache, never in ~/.cache/pyjvm-native
$env:PYJVM_STDLIB_CACHE = Join-Path $Tree '.pyjvm-cache\stdlib'
Remove-Item Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
$env:Path = "$HOME\.local\bin;" + $env:Path
. "$main\work\n0\RunLock.ps1"
$tag = Split-Path -Leaf $Tree
Set-Location $Tree
$head = (git log --oneline -1)
$commit = (git rev-parse --short HEAD)
if (-not $Out) { $Out = "$work\c1\wmin-$tag-$commit" }
New-Item -ItemType Directory -Force $Out | Out-Null
$pass = Join-Path $Out 'passlist.txt'
$sum = Join-Path $Out 'summary.txt'
$utf8 = New-Object System.Text.UTF8Encoding($false)   # UTF-8 without BOM
[IO.File]::WriteAllText($pass, '', $utf8)
[IO.File]::WriteAllText($sum, '', $utf8)
function Say([string]$s) { Write-Host $s; [IO.File]::AppendAllText($sum, $s + "`n", $utf8) }
function Pass([string]$line) { [IO.File]::AppendAllText($pass, $line + "`n", $utf8) }
function Show-HeldLocks([string]$why) {   # after a timeout or kill: which run-lock slot files are still there
    $held = @(Get-ChildItem "$work\run.lock*" -ErrorAction SilentlyContinue | ForEach-Object { "$($_.Name): $(Get-Content $_.FullName -ErrorAction SilentlyContinue)" })
    Say "run-lock slot files after $why : $(if ($held.Count) { $held -join ' | ' } else { 'none' })"
}
function Invoke-Timed([string]$Exe, [string[]]$ArgList, [string]$OutFile, [int]$Sec, [string]$What) {
    # runs a process with stdout+stderr to files; on timeout kills the process tree and says so. Returns the exit code, or -1 on timeout.
    $p = Start-Process -FilePath $Exe -ArgumentList $ArgList -WorkingDirectory $Tree -NoNewWindow -PassThru -RedirectStandardOutput $OutFile -RedirectStandardError "$OutFile.err"
    $null = $p.Handle
    if (-not $p.WaitForExit($Sec * 1000)) {
        & taskkill /T /F /PID $p.Id | Out-Null
        Say "$What : TIMED OUT after $Sec s; process tree killed"
        Show-HeldLocks "$What timeout"
        return -1
    }
    return $p.ExitCode
}
$py313 = "$main\.venv313\Scripts\python.exe"
$py = "$main\.venv315\Scripts\python.exe"
$env:PYTHONPATH = $Tree
Say "W-min at $head in $Tree, started $(Get-Date -Format T)"

# 1. javac
$jout = Join-Path $env:TEMP "wmin-javac-$tag"
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $jout
New-Item -ItemType Directory $jout | Out-Null
$srcs = @(Get-ChildItem "$Tree\runtime\pyjvm315\parser" -Filter *.java | ForEach-Object FullName) + @(Get-ChildItem "$Tree\runtime\pyjvm315\runtime" -Filter *.java | ForEach-Object FullName)
# vendored Java libraries (plan q2g2 D5), which runtime classes import
if (Test-Path "$Tree\runtime\pyjvm315\vendor") { $srcs += @(Get-ChildItem "$Tree\runtime\pyjvm315\vendor" -Recurse -Filter *.java | ForEach-Object FullName) }
$argfile = Join-Path $Out 'javac.args'
[IO.File]::WriteAllText($argfile, ((@('--release', '25', '-nowarn', '-d', "`"$($jout -replace '\\', '/')`"") + ($srcs | ForEach-Object { "`"$($_ -replace '\\', '/')`"" })) -join "`n"), $utf8)
$javacExe = (Get-Command javac).Source
$rc = Invoke-Timed $javacExe @("@$argfile") "$Out\javac.log" 900 'javac'
if ($rc -eq 0) { Say "javac: clean"; Pass 'javac - - PASS' } else { Say "javac: FAILED or timed out, exit $rc (see $Out\javac.log and .err)"; Pass 'javac - - FAIL' }
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $jout

# 2. methodsize
$rc = Invoke-Timed $py313 @('-m', 'pyjvm315.methodsize', '--runtime') "$Out\methodsize.log" 900 'methodsize'
$ms = if ($rc -eq -1) { 'timed out' } else { (Get-Content "$Out\methodsize.log" | Select-Object -Last 1) }
Say "methodsize: $ms"
if ($ms -match ' 0 over 8000') { Pass 'methodsize - - PASS' } else { Pass 'methodsize - - FAIL' }

# 3. pytest tests/test_import_runtime.py
$to = @()
& $py313 -c 'import pytest_timeout' *>$null
if ($LASTEXITCODE -eq 0) { $to = @('--timeout', '600') } else { Say "pytest: pytest-timeout is not installed in .venv313; only the overall $PytestTimeoutSec s limit applies" }
$global:LASTEXITCODE = 0   # the probe's exit code must not become the script's
$held = Enter-RunLock "wmin $tag pytest"
try {
    $p = Start-Process -FilePath $py313 -ArgumentList (@('-m', 'pytest', 'tests/test_import_runtime.py', '-q', '-p', 'no:cacheprovider', '-rfE') + $to) `
        -WorkingDirectory $Tree -NoNewWindow -PassThru -RedirectStandardOutput "$Out\pytest.out" -RedirectStandardError "$Out\pytest.err"
    $null = $p.Handle   # keeps the process handle so that ExitCode is available after WaitForExit
    if (-not $p.WaitForExit($PytestTimeoutSec * 1000)) {
        & taskkill /T /F /PID $p.Id | Out-Null
        Say "pytest: TIMED OUT after $PytestTimeoutSec s; process tree killed"
        Show-HeldLocks 'pytest timeout'
        Pass 'pytest - - FAIL'
    } else {
        $last = (Get-Content "$Out\pytest.out" | Select-Object -Last 1)
        Say "pytest test_import_runtime.py: exit $($p.ExitCode): $last"
        if ($p.ExitCode -eq 0) { Pass 'pytest - - PASS' } else { Pass 'pytest - - FAIL' }
    }
} finally { Exit-RunLock $held }

# 4. conformance cases on 3.15
$cases = @('os_pipe', 'os_platform', 'io_files', 'select_files', 'signal_basic', 'subprocess_windows', 'os_putenv_child',
           'native_stdlib_modules', 'socket_loopback_basic', 'overlapped_socket_io', 'asyncio_run_timers',
           'asyncio_subprocess_pipes', 'asyncio_named_pipe_server', 'asyncio_windows_utils_pipe')
if ($NewCases) { $cases += ($NewCases -split ',') }
$clog = "$Out\cases.log"
# directory cases (tests/conformance/<c>/) are not run by run_cases_n0.ps1 (it appends .py): run them here, appended to cases.log
$dirCases = @($cases | Where-Object { Test-Path -PathType Container "$Tree\tests\conformance\$_" })
$cases = @($cases | Where-Object { $dirCases -notcontains $_ })
$allCases = $cases + $dirCases
$job = Start-Process -FilePath 'powershell.exe' -NoNewWindow -PassThru `
    -ArgumentList '-NoProfile', '-File', "$main\work\n0\run_cases_n0.ps1", '-CaseList', ($cases -join ','), '-Lanes', '315', '-Tree', $Tree, '-Log', $clog `
    -RedirectStandardOutput "$Out\cases.stdout" -RedirectStandardError "$Out\cases.stderr"
if (-not $job.WaitForExit($CasesTimeoutSec * 1000)) {
    & taskkill /T /F /PID $job.Id | Out-Null
    Say "cases: TIMED OUT after $CasesTimeoutSec s; process tree killed (the killed run_cases_n0.ps1 cannot release its slot: remove its stale file if its pid is dead)"
    Show-HeldLocks 'cases timeout'
}
$env:PYJVM_BUILD_CACHE = "$work\n0\bc-$tag-315"
$env:PYJVM_CACHE = "$work\n0\c-$tag-315"
foreach ($c in $dirCases) {
    $held = Enter-RunLock "wmin $tag 315 $c"
    try {
        [IO.File]::AppendAllText($clog, "=== 315 $c $(Get-Date -Format T)`n", $utf8)
        $dp = Start-Process -FilePath $py -ArgumentList @('-m', 'pyjvm315.conformance', "tests/conformance/$c", '--python', $py, '--selfhosted') `
            -WorkingDirectory $Tree -NoNewWindow -PassThru -RedirectStandardOutput "$Out\dir-$c.out" -RedirectStandardError "$Out\dir-$c.err"
        $null = $dp.Handle
        if (-not $dp.WaitForExit(1800 * 1000)) {
            & taskkill /T /F /PID $dp.Id | Out-Null
            [IO.File]::AppendAllText($clog, "TIMED OUT after 1800 s`n", $utf8)
            Say "dir case $c : TIMED OUT after 1800 s; process tree killed"
            Show-HeldLocks "dir case $c timeout"
        }
        [IO.File]::AppendAllText($clog, ((Get-Content "$Out\dir-$c.out" -ErrorAction SilentlyContinue) -join "`n") + "`n", $utf8)
    } finally { Exit-RunLock $held }
}
$cases = $allCases
$text = if (Test-Path $clog) { Get-Content -Raw $clog } else { '' }
$np = 0; $nf = 0; $ns = 0; $nm = 0
foreach ($c in $cases) {
    $m = [regex]::Match($text, "(?s)=== 315 $([regex]::Escape($c)) [^\r\n]*\r?\n(.*?)(?==== |\z)")
    $st = 'MISSING'
    if ($m.Success) {
        $b = $m.Groups[1].Value
        if ($b -match '(?m)^(FAIL|ERROR)') { $st = 'FAIL' } elseif ($b -match '(?m)^PASS') { $st = 'PASS' } elseif ($b -match '(?m)^SKIP') { $st = 'SKIP' }
    }
    switch ($st) { 'PASS' { $np++ } 'FAIL' { $nf++ } 'SKIP' { $ns++ } default { $nm++ } }
    Pass "cases 315 $c $st"
}
Say "cases (3.15): $np PASS, $nf FAIL, $ns SKIP, $nm MISSING (of $($cases.Count))"
Say "W-min done $(Get-Date -Format T); pass list: $pass"
# exit 0 only when no step FAILed and no case is MISSING (SKIP is version-gated and allowed)
$bad = @(Get-Content $pass | Where-Object { $_ -match ' (FAIL|MISSING)$' }).Count
exit $(if ($bad -eq 0) { 0 } else { 1 })
