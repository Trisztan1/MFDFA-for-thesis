# Feature: Phase 0 — IAAFT instrument verification

## Purpose

Before the calibration size study (Feature B) can certify or condemn the
IAAFT test, the instrument itself must be checked. The 2026-11-21 review
measured an 82.5 % false-alarm rate on lognormal-of-fGn — a process for
which the IAAFT null is exactly true — but verified only our
implementation's internal consistency; no second implementation has ever
been compared against it. Phase 0 runs six pre-registered experiments on
three signals and produces a verdict per linear-null signal:

- **no bias found** — the surrogate null matches its true-null cloud
  (expected on the fGn control; the contrast with the lognormal verdict is
  itself a finding);
- **bug** — a defect in our implementation explains the over-rejection;
  the fix becomes its own feature and the engine is re-frozen as `v0.3`;
- **limitation confirmed** — a second, structurally independent
  implementation fails the same way; the thesis wording is scoped:
  "reproduced by a second implementation transcribed from the published
  description, on lognormal-of-fGn (σ=1.5, H=0.8, N=4096)" — not
  "verified";
- **inconclusive (partial bias or variant)** — the implementations
  diverge; the separating difference is reported before the study.

This feature changes no engine code: it is diagnostics on a frozen
instrument.

## Scope

**In scope** — one runnable script (`validation/iaaft_phase0.py`), one
reference module (`validation/_iaaft_ref.py`, transcribed from the 1996
paper's published description), one stamped results file
(`docs/results/<YYYY-MM-DD>-iaaft-phase0.md`), plus a one-off
published-oracle check (NoLiTSA's `iaaft`, run unmodified in a throwaway
environment outside the repo — R1b).

Signals, all through the frozen protocol pipeline
(`validation/iaaft_protocol.json`, `v0.2-engine-frozen`):

- fGn H=0.7, N=4096 — linear Gaussian control;
- lognormal(σ=1.5) of standardized fGn H=0.8, N=4096 (`y = exp(1.5·z)`,
  `z = (g − mean)/std`) — the failing case (IAAFT null exactly true);
- cascade p=0.3, 14 levels, seed 7 — discrete, ties.

**Out of scope:**

- The size study (`validation/iaaft_size.py`), real-series fidelity, the
  decision rule — Feature B. Phase 0's Gaussian run is a
  gross-miscalibration gate only; the calibrated assertion (R ≥ 200 across
  H=0.5/0.7/0.9 with binomial intervals) stays in Feature B.
- Any engine, page, protocol-file or protocol-JSON change; the reference
  implementation lives in `validation/` only.
- UI integration, the parametric-bootstrap null, the unreliability flag.
- Fixing anything Phase 0 uncovers: a "bug" verdict stops the feature and
  is reported; the fix is a separate feature plus a re-freeze.
- `docs/sample_data/` (Phase 0 uses synthetic signals only).

## Requirements

**R0 — pre-flight baseline.** Run the 11 harness scripts and the typecheck
(`.venv/bin/basedpyright mfdfa_engine.py pages/ validation/`) on the clean
tree before any edit; record the outputs (expected: 11/11 PASS, 19 errors).
The results file carries this baseline.

**R1 — reference implementation** (`validation/_iaaft_ref.py`).

1. Implements IAAFT from the published description (Schreiber & Schmitz
   1996, arXiv `chao-dyn/9909041`; findings doc §3 — implement from the
   description, never copy third-party code), with a deliberately different
   code structure from `mfdfa_engine._iaaft_generate`.
2. Must not import or call any engine IAAFT function (`_iaaft_generate`,
   `iaaft_surrogate`, `iaaft_surrogate_test`) and must not copy their code.
3. Deterministic under a passed seed; exact value multiset preserved;
   returns `(surrogate, iterations, rel_spectral_error, stop_reason)` with
   the engine's relative-error definition,
   `mean((A − A_s)²) / mean(A²)`, and names its structural differences in
   the module docstring (evidence of independence).

**R1b — published oracle: NoLiTSA's IAAFT (alongside the reference).**

1. Oracle: NoLiTSA's `iaaft`
   (github.com/manu-mannattil/nolitsa, BSD-3-Clause license — verified
   2026-11-23 by reading the published LICENSE file), run UNMODIFIED. The
   results file quotes the license type, the git commit hash of the clone
   used, and the numpy/scipy/numba versions of the throwaway environment.
2. Throwaway environment (uv; outside the repo; follow exactly):
   - Work in a temporary folder outside the repo
     (e.g. `~/tmp/iaaft_oracle/`) and run every command from there, never
     from inside the repo; no virtual environment may be active in the
     shell (`print $VIRTUAL_ENV` — it must be empty).
   - Create the venv with an already-installed interpreter:
     `uv venv ~/tmp/iaaft_oracle/.venv --python 3.12` (uv must not
     download an interpreter without asking the owner).
   - Install only with an explicit target:
     `uv pip install --python ~/tmp/iaaft_oracle/.venv/bin/python numpy scipy numba`.
     Never run `uv pip install` without `--python`; never `--system`,
     never `sudo`, never `--break-system-packages`; never touch the
     project's `.venv`, `requirements.txt`, or any project file.
   - Before installing, print the `uv venv` output and the target
     interpreter path, and WAIT FOR THE OWNER'S OK.
   - Clone NoLiTSA into the same temporary folder; run the oracle from
     the clone with the throwaway venv's python, by full path.
   - When the results are accepted: delete the throwaway folder, run
     `uv cache prune` (not `uv cache clean`), and report what was deleted
     and how much space was freed.
3. Procedure: the oracle uses the global `np.random`, so seed it before
   every call, pinned `np.random.seed(6000 + 100·d + k)` for draw d
   (d=0..2 are the seed-2100+d draws; d=3 is the cascade, signal seed 7)
   and surrogate k (k=0..38): n=39 surrogates per draw for the fGn control
   and the lognormal signal, plus the cascade. A NaN or error on the
   cascade is recorded as a skip — never patched. Save the surrogate
   arrays as `.npy` inside the throwaway folder; load them into the frozen
   protocol pipeline from the project's normal environment to measure
   widths. Nothing from the oracle is imported or copied into the repo;
   the oracle script (~30 lines) and the pinned seeds are embedded in the
   results file so the procedure is reproducible from the repo alone.
4. Verdict role: the three-way rule is unchanged; `mean_oracle` is a
   third column evaluated with the same criteria as `mean_ref` (per
   draw), reporting-only for the signal verdict. The thesis may say
   "reproduced by a published third-party implementation as well" only if
   `mean_oracle ≤ mean_true − 1.0·sd_true` on all three lognormal draws.
   If the oracle disagrees with the reference, report both with criterion
   values — do not stop for review — noting that its stopping rule
   (spectral-error plateau, `maxiter=1000`, a different error metric)
   differs, so the comparison is distributional, not
   iteration-by-iteration.
5. Expected cost: ~0.09 s per surrogate (indicative — a one-off check
   outside this repo, not a measurement in it); ~273 oracle surrogates in
   total, minutes of compute plus a one-time throwaway install.

**R2 — experiment 1: reproduce the reviewer's probe.**

1. Reviewer's exact setup: N=4096, `np.random.seed(1000+i)`, 40
   realizations, n=19 surrogates (p ≤ 0.05 ⇔ k=0) on the lognormal signal;
   the fGn H=0.7 control at the same setup.
2. Protocol-settings slice: the same signals at n=39 through the frozen
   protocol pipeline, 40 realizations (`np.random.seed(3000+i)`).
3. Pre-registered assertion: the lognormal rejection rate at the reviewer's
   setup is ≥ 50 % (they measured 82.5 %; the binomial interval is
   reported). A lower rate is a finding — the script fails and the feature
   stops for review. The fGn rate is reported, not asserted (calibration is
   Feature B).

**R3 — experiment 2: Gaussian sanity size run.**

1. fGn H=0.7, N=4096, R=200 realizations (`np.random.seed(4000+i)`),
   each through the standard pipeline with an IAAFT test at n=39,
   `default_rng(5)`; rejection at p ≤ 0.05.
2. Pre-registered assertion (gross-miscalibration gate): rejection rate
   < 25 %, with the binomial 95 % interval reported. A Gaussian true null
   behaving like the lognormal's 82.5 % would indicate a defect in the
   shared machinery, not heavy-tail physics. The calibrated judgment
   (is the rate near 5–10 %?) is reported for Feature B, not asserted
   here.

**R4 — experiment 3: three-way comparison (the discriminator).**

1. For each linear-null signal, the true-null width cloud: 100 fresh
   realizations of the same process (`np.random.seed(2000+j)`, j=0..99)
   through the protocol pipeline → mean, sd, 5–95 % interval.
2. Three pinned observed draws per linear signal
   (`np.random.seed(2100+d)`, d=0..2); each draw gets ours (n=39,
   `default_rng(5)`) and the reference's (n=39, same seed policy;
   comparisons are distributional, not bitwise) surrogate sets, plus
   per-surrogate relative errors (mean and max) and stop counts for both.
   The oracle's surrogates (R1b) join as a reporting-only third column.
3. Pre-registered verdict rule per draw, evaluated in this order
   (sd_true = cloud sd):
   - **no bias found**: |mean_ours − mean_true| ≤ 0.5·sd_true AND
     |mean_ref − mean_true| ≤ 0.5·sd_true;
   - **bug indicated**: |mean_ref − mean_true| ≤ 0.5·sd_true AND
     mean_ours ≤ mean_true − 1.0·sd_true;
   - **limitation confirmed**: mean_ours ≤ mean_true − 1.0·sd_true AND
     mean_ref ≤ mean_true − 1.0·sd_true AND
     |mean_ours − mean_ref| ≤ 0.5·sd_true;
   - **inconclusive (partial bias or variant)**: otherwise — report the
     criterion values and which difference (widths, relative errors, stop
     counts) separates the implementations.
   The signal's verdict is the outcome shared by all three draws; mixed
   draws are inconclusive with all criterion values reported.
   **R2/R4 consistency:** if the lognormal over-rejection is reproduced
   (R2, ≥ 50 % at either setup) while all three lognormal draws return
   "no bias found", the combination is statistically incompatible — the
   script records both and the feature stops for review.
4. The cascade is reporting-only (no true null exists, no assertion): ours
   vs reference vs oracle widths, relative errors and stop counts — the
   informative outcome is whether the reference (and, where it runs, the
   oracle) reproduces the known signature (~0.13 relative error at a rank
   fixed point); oracle NaNs/errors are counted and reported as skips.
5. A "bug indicated" result is recorded and the feature stops for review.

**R5 — experiment 4: mechanism statistics (mostly reporting-only).**

1. Autocorrelation at lags 1, 5, 50 for data (the `np.random.seed(2100)`
   draws for fGn and lognormal; cascade seed 7), our surrogates, reference
   surrogates (and the cloud on the linear signals).
2. fGn H=0.7: assert OUR surrogate ACF matches the data ACF within ±0.02 at
   those lags (measured margin: the review found differences ≤ 0.003). The
   data-vs-analytic comparison against
   `ρ(k) = ½[(k+1)^{2H} − 2k^{2H} + (k−1)^{2H}]` is reporting-only: a
   single 4096-point draw deviates with sd ≈ 0.02 per lag (measured
   2026-11-23, 400 package realizations: deviation sd 0.020/0.020/0.022 at
   lags 1/5/50, ~69 % of draws exceed ±0.02 somewhere — a ±0.02 gate on one
   draw fails by chance). Also report the data ACF against the cloud mean.
3. Extreme-value clustering: report the mean index distance between
   consecutive top-1 % positions (data vs surrogate sets).
4. Spectral error by band: report the relative error in the lowest 5 % of
   rfft bins vs the total, per surrogate set.
5. Everything except the our-surrogates-vs-data ACF assertion is
   reporting-only.

**R6 — experiment 5: surrogate-of-surrogate chain (reporting-only).**

1. M=10 chains, 3 generations deep, on the lognormal signal (observed draw
   `np.random.seed(2100)`; chain seeds `default_rng(500 + 10·c + g)` for
   chain c, generation g — seeds 501–593 for M=10, generations 1–3):
   each generation is one IAAFT surrogate of the
   previous, width measured through the protocol pipeline.
2. Report generation 0 (the data's width) through generation 3, with mean,
   sd, and standard error per generation. No assertion: a design pilot
   (2026-11-23, M=6) measured gen0=1.203 → gen1=0.845 → gen2=0.787 →
   gen3=0.996 — a one-time drop from generation 0 to 1 and no resolvable
   further trend at that sample size (M=6 cannot distinguish flat from
   small decay or rebound); the M=10 run in this feature is the evidence.
   R4 pins the surrogate-vs-cloud comparison; the chain adds the
   observed-width view (generation 0) and the deeper generations —
   reporting only.

**R7 — experiment 6: stopping-rule stress.**

1. On the lognormal draw (`np.random.seed(2100)`) and the cascade
   (p=0.3, seed 7), rerun the IAAFT test with `tol=0` and `max_iter=5000`,
   surrogates `default_rng(5)`; report surrogate width mean/sd, mean/max
   relative error, and stop counts against the default run (same draw,
   same surrogate seed, protocol defaults `tol=1e-6`, `max_iter=500`).
2. Pre-registered assertion: the surrogate width mean shifts by at most
   0.5·sd of the default-run surrogate distribution; a larger shift is a
   finding and stops the feature for review. The relative errors and stop
   counts are reporting-only context — the width gate is the only stopping
   condition.

**R8 — results record** (`docs/results/<YYYY-MM-DD>-iaaft-phase0.md`).
Stamped with the `protocol_hashes()` output, versions, and seeds; contains
the R0 baseline, every experiment's outputs, the verdict table with the
criterion values (including the reporting-only oracle column), the verdict
in the scoped wording (R4.3, not "verified"), the design pilots
(2026-11-23) that motivated the reporting-only choices (the ACF-spread and
chain pilots cited in R5/R6 — no pilot is presented as a finding; the
pre-registered runs in this feature are the evidence), the oracle record
(license type quoted; clone commit hash; numpy/scipy/numba versions; the
~30-line oracle script text and pinned seeds embedded so the procedure is
reproducible from the repo alone; skip counts), and the caveats
(shared-blind-spot residual of the transcription route; reporting-only
items; the real-data question is Feature B's). The Gaussian gate is
gross-only — passing it is not a calibration claim; the rate and its
95 % interval are reported against the nominal 5 %. If the fGn control's
R4 verdict shows bias while the gate passes, it is reported as-is (the
gate is deliberately loose); the fGn R4 verdict, not the gate, carries
the Gaussian evidence — a null shifted a full 1 sd low would still pass
a 25 % gate.

**R9 — verification.** All 12 runnable harness scripts pass; the typecheck
stays at or below the 19-error baseline (no new errors from the two new
files); `grep` confirms the reference module imports no engine IAAFT
function; `git status` shows only the two new validation files, the results
file, and `feature.md`.

## Constraints

- No engine/page/protocol changes; the freeze (`v0.2-engine-frozen`) stays
  valid. A bug verdict triggers a separate fix feature plus re-freeze —
  never a silent edit here.
- No new dependencies: numpy, the MFDFA package's `fgn`, and the stdlib.
- Oracle exception (R1b): the "no new dependencies" and "never copy
  third-party code" lines are not violated — the oracle runs unmodified,
  in a throwaway environment outside the repo, with nothing copied or
  imported into the repo.
- License-safety: the reference is implemented from the published
  description; no third-party code is copied (findings doc §3 note).
- Harness conventions: fixed seeds, versions/sizes printed, exit 0 on pass
  and 1 on fail, scripts print and never call plotting functions; the
  results file is written by hand from the outputs, with stamps.
- Seed blocks, all pinned and recorded: reproduction
  `np.random.seed(1000+i)`; true-null clouds `2000+j`; observed draws
  `2100+d`; protocol slice `3000+i`; Gaussian sanity `4000+i`; chain
  `default_rng(500 + 10·c + g)` (seeds 501–593); every surrogate test
  `default_rng(5)`; oracle `np.random.seed(6000 + 100·d + k)`
  (d=0..3, k=0..38).
- Pre-registered assertions only: a failed expectation stops the feature
  for review instead of being written into the record as a caveat;
  reporting-only outputs cannot fail the build.
- The reproduction experiment deliberately uses the reviewer's n=19 setup;
  the protocol slice uses n=39 — recorded distinctly, never mixed.
- Expected compute: ~15–20 minutes total, measured at 0.04–0.14 s per
  surrogate through the pipeline — ~6 min for the Gaussian sanity run
  (200 × 39), and the stopping-rule stress dominates the remainder
  (lognormal surrogates often hit the cap at `max_iter=5000`; measured
  2026-11-23). The oracle adds ~0.09 s × 273 ≈ 25 s of surrogate compute
  (indicative, from a one-off check outside this repo) plus a one-time
  throwaway install. Runtime is not an acceptance criterion.
- Architectural change (documented at `/complete`): `validation/` grows to
  16 files — 12 runnable scripts plus `_common.py`, `_protocol.py`,
  `_iaaft_ref.py`, and `iaaft_protocol.json`; `architecture.md`/`plan.md`
  are updated only at `/complete`.
- One commit for the feature; commits only on the owner's request.

## Acceptance criteria

1. `validation/iaaft_phase0.py` exits 0 with all pre-registered assertions
   green; all 12 runnable scripts pass; typecheck ≤ 19 errors.
2. The reference module is demonstrably independent (no engine IAAFT
   imports/calls) and deterministic under a passed seed; the oracle ran
   unmodified outside the repo (license type, clone commit hash and
   library versions recorded in the results file; throwaway folder
   deleted, `uv cache prune` run and reported).
3. Experiment 1 reproduces the heavy-tail over-rejection (≥ 50 % at n=19;
   binomial interval reported) and prints the protocol-settings slice;
   experiment 2's Gaussian sanity rate stays below the 25 %
   gross-miscalibration gate with its interval reported.
4. Experiment 3 prints the three-way comparison with per-draw verdicts, the
   criterion values, and the verdict per linear-null signal
   (no-bias / bug / limitation / inconclusive); the reporting-only oracle
   column with its criterion values is printed; the cascade
   reporting-only comparison (including the oracle and its skips) is
   printed.
5. Experiments 4–6 print their diagnostics; the chain reports generations
   0–3 with standard errors (no assertion); the stopping stress stays
   within the pre-registered tolerance (or the feature stops for review).
6. The results file exists, is stamped (protocol sha256 + engine commit),
   and contains the baseline, all outputs, the scoped verdict, the oracle
   record, the gross-gate disclaimer, and the caveats.
7. No engine, page, or protocol changes; `git status` shows only the two
   new validation files, the results file, and `feature.md` — the oracle
   script and arrays stay outside the repo, with the script text and
   pinned seeds embedded in the results file.
