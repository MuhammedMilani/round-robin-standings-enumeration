param(
 [ValidateSet('9.6.7','9.10.3')][string]$GhcVersion='9.10.3',
 [ValidateSet('3.14.2.0','3.16.1.0')][string]$CabalVersion='3.14.2.0'
)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$ghcPath = (& ghcup whereis ghc $GhcVersion).Trim()
if (-not (Test-Path $ghcPath)) { throw "GHC not installed: $GhcVersion" }
$buildDir = "dist-reviewer3-ghc$($GhcVersion.Replace('.',''))-O2"
Write-Host "Building with $ghcPath in $buildDir"
& ghcup run --ghc $GhcVersion --cabal $CabalVersion -- cabal build exe:rrenumlookup --with-compiler="$ghcPath" --builddir="$buildDir" --enable-optimization=2
if ($LASTEXITCODE -ne 0) { throw "Cabal build failed: $LASTEXITCODE" }
$exe = Get-ChildItem $buildDir -Recurse -Filter rrenumlookup.exe | Where-Object {$_.FullName -match '\\opt\\build\\'} | Select-Object -First 1
if (-not $exe) { throw 'Optimized executable not found' }
Write-Host "EXE: $($exe.FullName)"
Write-Host "SHA256: $((Get-FileHash $exe.FullName -Algorithm SHA256).Hash)"
Write-Host "Next, verify authorized execution: & '$($exe.FullName)' --help"
Write-Host 'Security software may prohibit newly-built executables. Do not disable or evade security controls.'
