# N5 t0: run a scratch conformance target on Windows lanes under the run lock. usage: wprobe.ps1 -Target <file> -Out <file> [-Lanes 315,314,313]
param([string]$Target, [string]$Out, [string]$Lanes = '315,314,313', [string]$Tree = 'E:\pyjvm-work\wt-n5-A', [int]$Sec = 900)
$work = 'E:\pyjvm-work'; $main = 'E:\pyjvm'
$env:PYJVM_WORK = $work; $env:PYJVM_MAIN = $main
. "$main\work\n0\RunLock.ps1"
Remove-Item Env:PYTHONDONTWRITEBYTECODE -ErrorAction SilentlyContinue
$env:Path = "$HOME\.local\bin;" + $env:Path
$env:PYTHONPATH = $Tree
Set-Location $Tree
$tag = Split-Path -Leaf $Tree
[IO.File]::WriteAllText($Out, '')
foreach ($lane in ($Lanes -split ',')) {
    $env:PYJVM_BUILD_CACHE = "$work\n0\bc-$tag-$lane"
    $env:PYJVM_CACHE = "$work\n0\c-$tag-$lane"
    $py = "$main\.venv$lane\Scripts\python.exe"
    $held = Enter-RunLock "n5 t0 probe $lane"
    try {
        Add-Content $Out "=== $lane $(Get-Date -Format T)"
        $o = "$Out.$lane.out"
        $p = Start-Process -FilePath $py -ArgumentList @('-m', 'pyjvm315.conformance', $Target, '--python', $py, '--selfhosted') -WorkingDirectory $Tree -NoNewWindow -PassThru -RedirectStandardOutput $o -RedirectStandardError "$o.err"
        $null = $p.Handle
        if (-not $p.WaitForExit($Sec * 1000)) { & taskkill /T /F /PID $p.Id | Out-Null; Add-Content $Out "TIMED OUT after $Sec s" }
        Get-Content $o | Add-Content $Out
    } finally { Exit-RunLock $held }
}
Add-Content $Out "=== DONE $(Get-Date -Format T)"
