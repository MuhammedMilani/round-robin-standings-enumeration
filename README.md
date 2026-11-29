# Constraint-Based Enumeration of Round-Robin Tournament Standings

Research code for exact enumeration of feasible canonical standings under the size-dependent **(n,1,0)** scoring rule, and its sequential performance experiments. The repository accompanies *Constraint-Based Exhaustive Enumeration of Final Standings in Round-Robin Tournaments Using Lazy Functional Programming*.

## Scope

- `Full`: depth-first candidate generation with an exact recursive WDL-realizability test.
- `FullLookup`: the same candidate search, replacing the leaf realizability test with membership in a precomputed set of canonical standings for `n-1` teams. Timed totals include this precomputation.
- `Ordering`: the **same candidate DFS as Full**, with an additional streaming duplicate/monotonicity check. **It is not** the domain-ablation configuration called Ordering in earlier versions of the manuscript.
- `Basic`: diagnostic, noncanonical row enumeration; its counts are not the number of distinct canonical standings.

## Build requirements

Haskell GHC **9.10.3**, Cabal, dependencies in `rrenumlookup.cabal`, Python **3.12** for Windows benchmark scripts, and Windows PowerShell for optional launch scripts. The measurements supplied with the paper were made using GHC 9.10.3 with `-O2` on an Intel Core i9-12900 system running Windows 11.

From the repository root:

```powershell
.\build_windows.ps1 -GhcVersion 9.10.3
```

The build helper uses the version of Cabal selected by its parameter (check availability with `ghcup`). The generated executable is located beneath `dist-reviewer3-ghc9103-O2`.

Verify the executable before benchmarking:

```powershell
$exe = Get-ChildItem .\dist-reviewer3-ghc9103-O2 -Recurse -Filter rrenumlookup.exe |
  Where-Object { $_.FullName -match '\\opt\\build\\' } | Select-Object -First 1
& $exe.FullName --self-test
& $exe.FullName --n 7 --mode Full --out .\example_n7
```

## Reproduce benchmark runs

The reference harness is `scripts/run_experiments.py`; invoke it from the repository root:

```powershell
py -3.12 .\scripts\run_experiments.py --exe $exe.FullName --profile compare7 --repeats 3
py -3.12 .\scripts\run_experiments.py --exe $exe.FullName --profile compare8 --repeats 3
```

Profiles `smoke`, `gc8`, and `n9` are also supported. The run manager writes JSON, CSV, standard output/error and environment records to `reviewer3_results/`. The recorded application total is candidate-search time plus set precomputation in FullLookup; externally measured wall time additionally includes process startup, output and shutdown.

### Important script dependencies

`run_small_repeats.py` and `run_n9_repeat_safe.py` are **original experiment recovery/repeat scripts**, copied for provenance. They import `run_experiments.py` and intentionally enforce the exact SHA-256 of the original experiment executable (`f10a709469944c2183b4deb38878a89618164d11dcb4fa7e6ef21ba6ba2583e2`). Rebuilt executables with a different hash will be rejected by these scripts, even if functionally equivalent; do **not** change the hash in archived results. These scripts also refer to particular archived run directories. They are **not** turnkey scripts for a fresh clone.

`start_windows_fixed.ps1`, `start_small_n.ps1`, and `start_n9_one_repeat.ps1` expect the Python scripts to be at the repository root. In this staging package they are in `scripts/`, so either move all scripts into the root together or invoke Python directly; the standard command examples above are recommended. Original experiment files are retained as-is.

## Validation and interpretation

The `--self-test` routine checks complete standing-set equality against brute-force enumeration for `n=2..5`, and the lookup and Ordering control count/counter identities for those sizes. Runs for larger sizes use the stated expected cardinalities and search counters for verification. A verified aggregate count is **not** a proof of complete setwise equality at larger sizes.

Timing near zero for `n=2..4` may be below timer resolution; avoid interpreting small-instance speedup ratios. Never compare runs from different machines or different algorithm definitions as if they were identical protocols.

## Known metadata limitation

The original Haskell program writes an `implementation` description mentioning `S_(n-1)` membership in *every* mode's output JSON. This description is accurate only for `FullLookup`; the `mode` field, actual code path and counter checks distinguish the methods. The original source is intentionally included unchanged to preserve provenance of the timed executable; future metadata corrections should be separately versioned.

## Data and license

The raw run archive is reviewed separately before public upload to remove machine-specific private paths and unsuccessful security-related logs. It is not included in this source-only staging package. No license has been selected yet; obtain agreement on a license before setting the repository public.
