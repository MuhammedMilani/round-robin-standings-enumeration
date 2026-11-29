param(
 [ValidateSet('smoke','compare7','compare8','gc8','n9')][string]$Profile='smoke',
 [ValidateSet('9.6.7','9.10.3')][string]$GhcVersion='9.10.3',
 [int]$Repeats=0,
 [int]$HeapGiB=24,
 [double]$MaxWorkingSetGiB=32
)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$dir = "dist-reviewer3-ghc$($GhcVersion.Replace('.',''))-O2"
if (-not (Test-Path $dir)) { throw "Build directory missing: $dir. Run build_windows.ps1 first." }
$exe = Get-ChildItem $dir -Recurse -Filter 'rrenumlookup.exe' |
 Where-Object { $_.FullName -match '\\opt\\build\\' } | Select-Object -First 1
if (-not $exe) { throw 'Optimized executable not found' }
Write-Host "Using compiler $GhcVersion executable $($exe.FullName)"
$parms=@('.\run_experiments.py','--exe',$exe.FullName,'--profile',$Profile,'--heap-gib',$HeapGiB,'--max-ws-gib',$MaxWorkingSetGiB)
if ($Repeats -gt 0) { $parms+=@('--repeats',$Repeats) }
& py -3 @parms
if ($LASTEXITCODE -ne 0) { throw "Benchmark not completed (exit $LASTEXITCODE). Inspect LAST_ERROR.txt or PREFLIGHT_ERROR.txt; do not report failed run as a timing." }
