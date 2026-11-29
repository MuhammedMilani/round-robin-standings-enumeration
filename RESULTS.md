# Verified round-robin enumeration benchmark results (n = 2–9)

These files are derived from the author's uploaded experiment archive, preserving the original numeric fields, counters, timestamps and verification checks for each selected successful run. The original archive remains unchanged.

## Contents

- `VERIFIED_RUNS.csv`: **72 successful main comparisons**, comprising 8 team sizes (2–9), 3 methods (Full, FullLookup, Ordering), and 3 repetitions each.
- `SUMMARY_N2_N9.csv`: means and sample standard deviations of the *application total elapsed time*, computed from the 72 records.
- `results/nN/MODE/repRR/run.json`: verified runner record. Host-specific absolute `command` arguments have been removed and replaced by a portable illustrative `command_template`.
- `results/nN/MODE/repRR/haskell_result.json`: exact application-produced result object, numerically unchanged. The `implementation` field in this original object uses generic wording mentioning lookup even for Full/Ordering; **interpret this field using the separate `mode` field**. The original executable's output has intentionally not been rewritten.

## Verification and timing

All 72 records have `status=ok`, `exit_code=0`, all reported checks equal to true, expected canonical-standing counts, and consistent exact-test counters. `haskell_result.json` objects were checked for exact equality to each corresponding runner record's `results` object.

**Application total elapsed time** (`results.total_wall_seconds`) includes lookup precomputation where relevant. `results.wall_seconds` excludes lookup precomputation; `outer_wall_seconds` additionally includes process launch and teardown and should not be substituted in the main Table 6 comparisons. Very short measurements (especially n=2–4) are below meaningful timer resolution.

**Method semantics:** `Full` uses the exact recursive realizability predicate, `FullLookup` uses precomputed smaller-tournament membership, and `Ordering` uses the same Full DFS plus a streaming uniqueness/monotonicity check. Ordering is *not* an ablation of ordering constraints.

Reported executable SHA-256 in original environment files: f10a709469944c2183b4deb38878a89618164d11dcb4fa7e6ef21ba6ba2583e2. SHA-256 identifies a particular compiled binary, and may differ when users rebuild the unchanged source with another compiler/environment. Historical timings are not guaranteed on a new machine.

## Exclusions and privacy

Two optional n=8 GC-profiling runs and unsuccessful launch attempts have been excluded from the 72-run main comparison, rather than mixed with it. Raw environment metadata, hardware user-local paths, and logs were not redistributed. The absolute program path and output directory in runner `command` fields have been replaced with a portable example; all measurements remain the original observations. The n=8 GC runs remain in the author's original archive if required for a separate supplementary release.

The results alone do not establish that a newly compiled executable is bit-for-bit the binary used originally. Reproduction requires the source repository's Haskell/Cabal sources and the documented build environment.
