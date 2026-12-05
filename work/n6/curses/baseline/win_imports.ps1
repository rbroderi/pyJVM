# baseline (a) on Windows: the scratch case under CPython and pyJVM on three lanes, with the run lock.
# usage: powershell -File win_imports.ps1 <log file>
param([string]$out)
$work = 'E:\pyjvm-work'; $main = 'E:\pyjvm'; $Tree = 'E:\pyjvm-work\wt-n5-A'
. "$main\work\n0\RunLock.ps1"
Set-Location $Tree
$env:PYTHONPATH = $Tree
Remove-Item Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue
$env:Path = "$HOME\.local\bin;" + $env:Path
Remove-Item -Force -ErrorAction SilentlyContinue $out
$case = "$Tree\work\n6\curses\baseline\baseline_imports.py"
foreach ($lane in '315', '314', '313') {
    $env:PYJVM_BUILD_CACHE = "$work\n0\bc-wt-n5-A-$lane"
    $env:PYJVM_CACHE = "$work\n0\c-wt-n5-A-$lane"
    $py = "$main\.venv$lane\Scripts\python.exe"
    $held = Enter-RunLock "n6curses t0 baseline imports $lane"
    try {
        "=== $lane" | Out-File -Append -Encoding utf8 $out
        & $py -m pyjvm315.conformance $case --python $py --selfhosted *>&1 | Out-File -Append -Encoding utf8 $out
    } finally { Exit-RunLock $held }
}
