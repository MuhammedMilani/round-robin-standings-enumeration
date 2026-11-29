param(
 [ValidateSet('Full','FullLookup','Ordering')][string]$Mode='FullLookup',
 [ValidateSet(2,3)][int]$Repeat=2,
 [int]$HeapGiB=24,
 [double]$MaxWorkingSetGiB=32,
 [switch]$ReportOnly
)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$build='dist-reviewer3-ghc9103-O2'
if(-not(Test-Path $build)){throw "Compiled folder missing: $build"}
$exe=Get-ChildItem -LiteralPath $build -Recurse -File -Filter 'rrenumlookup.exe' |
 Where-Object { $_.FullName -match '\\opt\\build\\' } | Select-Object -First 1
if(-not $exe){throw 'Optimized EXE missing'}
if(-not (Test-Path '.\run_experiments.py')){throw 'Original run_experiments.py missing'}
$parms=@('-3.12','.\run_n9_repeat_safe.py','--exe',$exe.FullName,'--heap-gib',"$HeapGiB",'--max-ws-gib',"$MaxWorkingSetGiB")
if($ReportOnly){$parms+='--report-only'}
else {$parms+=@('--mode',$Mode,'--repeat',"$Repeat")}
Write-Host "n=9 selected: $Mode repeat $Repeat. Other methods will NOT auto-start."
& py @parms
if($LASTEXITCODE -ne 0){throw "Experiment not completed; exit $LASTEXITCODE. Previous verified runs preserved."}
