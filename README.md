# Constraint-Based Enumeration of Round-Robin Tournament Standings

Research code and benchmark records accompanying *Constraint-Based Exhaustive Enumeration of Final Standings in Round-Robin Tournaments Using Lazy Functional Programming*. The enumeration uses the tournament-size-dependent **(n, 1, 0)** scoring rule.

## Repository contents

The following files are located **in the repository root** (there is no `scripts/` directory):

| File | Purpose |
|---|---|
| `RREnumLookup.hs` | Haskell enumeration and realizability implementation |
| `rrenumlookup.cabal` | Cabal package specification |
| `build_windows.ps1` | Windows build helper |
| `run_experiments.py` | Standard Python benchmark runner |
| `run_small_repeats.py` | Original n=2–6 repeat/resume manager |
| `run_n9_repeat_safe.py` | Original n=9 repeat/resume manager |
| `start_windows_fixed.ps1`, `start_small_n.ps1`, `start_n9_one_repeat.ps1` | PowerShell launch helpers |
| [`RESULTS.md`](RESULTS.md) | Benchmark-data description and interpretation |
| [`SUMMARY_N2_N9.csv`](SUMMARY_N2_N9.csv) | Per-size/per-mode summary statistics |
| [`VERIFIED_RUNS.csv`](VERIFIED_RUNS.csv) | Individual verified run summary |
| [`RoundRobin_Enumeration_Benchmark_Results.zip`](RoundRobin_Enumeration_Benchmark_Results.zip) | Archive of the 72 verified n=2–9 runs |
| `LICENSE` | MIT software license |

## Implemented modes

- **Full:** Canonically ordered depth-first candidate search with an exact recursive win–draw–loss (WDL) realizability predicate.
- **FullLookup:** The same candidate search, with the leaf realizability test replaced by membership in a precomputed set of canonical standings for `n-1` teams. Reported application-total time includes lookup-set precomputation.
- **Ordering:** The **same candidate DFS as Full** plus a streaming duplicate/monotonicity check. This is **not** a domain-ablation configuration; the meaning of this control should not be confused with earlier manuscript versions.
- **Basic:** Diagnostic enumeration without canonical-order/domain restrictions. Its labelled-row counts are not counts of distinct canonical standings.

## Build requirements

The recorded experiments used **Windows 11**, **GHC 9.10.3**, optimized compilation (`-O2`), and an Intel Core i9-12900 system. For the included Windows benchmark scripts, use Python **3.12** and Windows PowerShell. Install GHC and Cabal via GHCup, as well as dependencies specified in `rrenumlookup.cabal`.

From the **repository root**, run:

```powershell
.\build_windows.ps1 -GhcVersion 9.10.3
```

The build helper also selects Cabal version `3.14.2.0` by default; ensure that version is installed, or specify another supported value using `-CabalVersion`.

Find the optimized executable and run a small validation:

```powershell
$exe = Get-ChildItem .\dist-reviewer3-ghc9103-O2 -Recurse -Filter rrenumlookup.exe |
  Where-Object { $_.FullName -match '\\opt\\build\\' } |
  Select-Object -First 1
if (-not $exe) { throw 'Optimized executable not found' }
& $exe.FullName --self-test
& $exe.FullName --n 7 --mode Full --out .\example_n7
```

Run the standard repeated benchmarks from the same root directory:

```powershell
py -3.12 .\run_experiments.py --exe $exe.FullName --profile compare7 --repeats 3
py -3.12 .\run_experiments.py --exe $exe.FullName --profile compare8 --repeats 3
```

Additional profiles include `smoke`, `n9` and `gc8`; check `run_experiments.py` for their exact case sets, defaults and memory limits. **n=9 Full and Ordering runs can be computationally expensive.** The runner writes run outputs to `reviewer3_results/`.

## Reproducibility and validation

The `--self-test` option compares complete canonical-standing sets with brute-force enumeration for `n=2..5`, and checks corresponding lookup and Ordering counts/counters. For larger `n`, the provided benchmark harness checks expected cardinalities and specified counters; matching counts alone does **not** establish complete setwise equality at those sizes.

The original experiment-management scripts `run_small_repeats.py` and `run_n9_repeat_safe.py` intentionally require the SHA-256 of the **original measured executable** (`f10a709469944c2183b4deb38878a89618164d11dcb4fa7e6ef21ba6ba2583e2`) and reference particular original run folders. They are included to document the original execution procedure, **not** as turnkey entry points for a fresh clone. A freshly compiled executable can have a different hash. Use `run_experiments.py` for new independent runs rather than bypassing the provenance checks.

All 72 verified primary benchmark runs (3 methods × 8 values of `n`, from 2 to 9 × 3 repetitions) are supplied through the CSV summaries and the linked ZIP archive above. The archive contains sanitized machine-readable run records under `results/`. Separate diagnostic GC runs and unsuccessful attempts are not part of these 72 primary measurements. See [`RESULTS.md`](RESULTS.md) for details. Near-zero timings for small instances may be below practical timing resolution; avoid interpreting speedup ratios for such cases.

**Timing definitions:** application-total wall time is candidate search plus `FullLookup` precomputation where applicable; outer wall time also includes process startup, serialization and termination. Comparisons should use the same time definition, experimental protocol and machine.

### Original metadata caveat

The original Haskell executable writes an `implementation` JSON description mentioning `S_(n-1)` membership for every mode. That description is accurate **only for FullLookup**; use the `mode` field and the code path to distinguish other modes. Source and recorded results are preserved for provenance; a future correction to this metadata should be versioned separately, not represented as the binary used to obtain the archived timings.

## License

The software is distributed under the [MIT License](LICENSE), copyright © 2026 MUHAMMED MILANI. The accompanying benchmark records are provided for inspection and reproduction; the software license should not be interpreted as an explicit license grant for unrelated third-party materials or the article text.
