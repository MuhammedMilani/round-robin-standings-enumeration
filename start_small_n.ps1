param(
  [ValidateRange(2,6)][int]$N=2,
  [int]$HeapGiB=8,
  [double]$MaxWorkingSetGiB=8
)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$build='dist-reviewer3-ghc9103-O2'
if(-not(Test-Path $build)){throw "Compiled folder missing: $build"}
$exe=Get-ChildItem -LiteralPath $build -Recurse -File -Filter 'rrenumlookup.exe' |
 Where-Object { $_.FullName -match '\\opt\\build\\' } | Select-Object -First 1
if(-not $exe){throw 'Optimized executable not found'}
if(-not(Test-Path '.\run_experiments.py')){throw 'Original run_experiments.py missing'}
Write-Host "Starting n=$N, 3 modes x 3 runs. No other n will auto-start."
& py -3.12 .\run_small_repeats.py --exe $exe.FullName --n $N --heap-gib $HeapGiB --max-ws-gib $MaxWorkingSetGiB
if($LASTEXITCODE -ne 0){throw "Small-n experiment stopped, exit=$LASTEXITCODE. Previous verified runs preserved."}
