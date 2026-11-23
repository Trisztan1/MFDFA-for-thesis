# Phase 0 — IAAFT instrument verification, results record

Date: 2026-11-23. Feature: `feature.md` (Phase 0), archived at `/complete`.

## Provenance stamps

| Item | Value |
|---|---|
| Protocol | `validation/iaaft_protocol.json` |
| Protocol sha256 | `cef635c4d30f64432103f996617b211f27af92487325626c7868b5584da6dabc` |
| Engine commit | `da57222695c76388a11ce78df1d6304f5b2d13d1` (tag `v0.2-engine-frozen`; the frozen code commit is its parent `4a95b94`) |
| Versions | python 3.12.13, numpy 2.4.6, MFDFA 0.4.3, streamlit 1.58.0 |
| R0 baseline | 11/11 harness scripts PASS; typecheck 19 errors (8 engine / 4 dfa / 7 mf_dfa) — unchanged through the feature |
| Seeds | reproduction `np.random.seed(1000+i)`; clouds `2000+j`; observed draws `2100+d`; protocol slice `3000+i`; Gaussian sanity `4000+i`; chain `default_rng(500+10c+g)` = 501–593; every surrogate test `default_rng(5)`; oracle `np.random.seed(6000+100d+k)` (d=0..3, k=0..38) |

## The verdict

**Limitation confirmed.** On lognormal-of-fGn — a process for which the
IAAFT null hypothesis is exactly true — the surrogate null sits far below
the true-null cloud in our engine and, independently, in the published
third-party NoLiTSA implementation; the second reimplementation is by the
same author as the engine and turned out trajectory-identical, so it is
evidence that the engine implements the published algorithm as read from
the paper — not independent evidence of the limitation. On the Gaussian
control the same machinery shows no bias and an essentially nominal
false-alarm rate. Scoped thesis wording (see the caveats): *the
surrogate-null shift was reproduced by the published third-party NoLiTSA
implementation, and our engine's faithfulness to the published algorithm
was confirmed by a second reimplementation, on lognormal-of-fGn
(σ=1.5, H=0.8, N=4096)* — not "verified".

## Experiment 1 — reproduce the reviewer's probe (assertion PASSED)

| Setup | Rejections | Rate | 95 % CI | Reviewer |
|---|---|---|---|---|
| lognormal, reviewer setup (n=19, 40 draws) | 28/40 | **0.700** | [0.546, 0.819] | 0.825 |
| fGn control, reviewer setup (n=19) | 1/40 | 0.025 | [0.004, 0.129] | 0.125 |
| lognormal, protocol slice (n=39) | 28/40 | 0.700 | [0.546, 0.819] | — |
| fGn, protocol slice (n=39) | 1/40 | 0.025 | [0.004, 0.129] | — |

The heavy-tail over-rejection reproduces decisively (70 % vs nominal 5 %;
the reviewer's 82.5 % is within seed noise of ours). Our fGn control is
cleaner than the reviewer's borderline 12.5 % (1/40 here).

Coincidence check (2026-11-23): the identical counts across the two setups
are a coincidence. The setups use different seeds (1000+i vs 3000+i) and
different n (19 vs 39); the generated series differ (sha1 checksums
verified, none identical), the per-realization k lists differ completely,
and the single fGn rejection lands on a different realization in each
setup (index 12 at n=19, index 28 at n=39).

## Experiment 2 — Gaussian sanity size run (assertion PASSED)

fGn H=0.7, R=200, n=39: **11/200 = 5.5 %**, 95 % CI [3.1 %, 9.6 %] against
the nominal 5 %. The gross-miscalibration gate (< 25 %) passes; passing is
**not a calibration claim** — the interval is reported for the size study
(Feature B), which carries the calibrated judgment.

## Experiment 3 — three-way comparison + oracle (consistency PASSED)

True-null width clouds (100 draws each): fGn mean 0.0778, sd 0.0417
(5–95 % [0.0198, 0.1477]); lognormal mean 1.2673, sd 0.2043
(5–95 % [0.9302, 1.6041]). Criterion line for "≥ 1 sd low" on lognormal:
mean ≤ 1.0630.

| Signal, draw | observed | ours (mean) | ref (mean) | oracle (mean) | verdict (ours vs ref) |
|---|---|---|---|---|---|
| fGn d0 (2100) | 0.0999 | 0.0709 | 0.0709 | 0.0628 | no bias found |
| fGn d1 (2101) | 0.0408 | 0.0674 | 0.0674 | 0.0612 | no bias found |
| fGn d2 (2102) | 0.0343 | 0.0799 | 0.0799 | 0.0756 | no bias found |
| lognormal d0 | 1.1216 | **0.8692** | **0.8692** | **0.8974** | limitation confirmed |
| lognormal d1 | 1.1951 | **0.7700** | **0.7700** | **0.8392** | limitation confirmed |
| lognormal d2 | 1.3883 | **0.9338** | **0.9338** | **1.0082** | limitation confirmed |

Signal verdicts: **fGn "no bias found"** (all three draws), **lognormal
"limitation confirmed"** (all three draws; ours and ref agree within
0.5·sd — in fact identically, see the reference note below). The oracle
column, evaluated with the same criteria, returns "no bias found" on all
fGn draws and **"limitation confirmed" on all three lognormal draws**, so
the thesis gate opens: mean_oracle ≤ mean_true − 1.0·sd_true on all three
(0.8974 / 0.8392 / 1.0082 ≤ 1.0630). Relative errors (mean/max) per
lognormal draw: ours 0.0167/0.0215, 0.0263/0.0313, 0.0588/0.0672; the
oracle's are within 0.002 of ours throughout — a published implementation
with a different stopping rule lands in the same place. The draw-2 oracle
margin is thin: 1.0082 against the 1.0630 criterion line, about 0.27
sd_true — the gate opens, but not by much. Shortfall of the surrogate-null
mean below the true-null mean, in sd_true units (mean_true 1.2673,
sd_true 0.2043): ours **1.95 / 2.44 / 1.63** across draws 0/1/2; oracle
**1.81 / 2.10 / 1.27**.

Cascade (reporting only): observed 1.4462; ours/ref mean 1.0549
(rel err 0.1233/0.1341, stops 0/39/0); oracle mean 0.9882
(rel err 0.1234/0.1376, skips 0/39). The known ~13 % spectral-mismatch
signature is reproduced by all three implementations.

**Reference note (honest):** the transcribed reference is
trajectory-identical to the engine on every probe case (fGn: 51
iterations, 8.212e-07; lognormal: 500, 0.0169, cap; cascade: 31, 0.1292) —
same RNG consumption, same math, roundoff too small to flip any discrete
decision. Its role therefore resolved to *confirming that the engine
implements the published algorithm faithfully* (a coding bug would diverge
the trajectories); the guard against a shared misreading is the oracle,
which agrees.

## Experiment 4 — mechanism statistics (assertion PASSED)

fGn draw 2100, ACF at lags 1/5/50: data [0.2754, 0.0730, 0.0422]; our
surrogates' mean [0.2753, 0.0723, 0.0470] — max |diff| 0.0048 (gate
±0.02, PASS). Data vs analytic deviations [−0.0441, −0.0340, +0.0154] —
reporting only (this particular pinned draw sits ~2 sd low at lag 1;
the ±0.02 gate on single draws fails ~69 % of the time by chance, which
is why the assertion covers surrogates-vs-data, not data-vs-formula).

lognormal draw 2100, ACF: data [0.2095, 0.0504, 0.0366] vs our surrogates
[0.1885, 0.0397, 0.0314] — the surrogates lose measurable short-range
correlation (−0.021 at lag 1).

Clustering of the top-1 % values — **statistic replaced 2026-11-23**: the
earlier mean-gap measure telescopes to the span, (last − first)/(count −
1), and since IAAFT preserves the value multiset (identical extreme
counts), it said nothing about clustering; the earlier "extremes are
less clustered" sentence was based on it and is withdrawn. Replacement
measures (median gap between consecutive top-1 % positions / fraction of
gaps ≤ 20 samples), lognormal draw 2100: data **66.5 / 0.350**; ours
41.7 / 0.390; ref 41.7 / 0.390; oracle 44.2 / 0.385 (fGn draw 2100: data
69.0 / 0.250; ours 58.6 / 0.283). These values **do not support** the
clustering-erosion hypothesis as stated — the surrogates' extremes are,
if anything, more locally clustered than the data's (shorter median gaps,
more short gaps, in all three implementations). The demonstrated surrogate
deviations remain the short-range correlation loss and the spectral
mismatch; the mechanism behind the width shortfall stays open.

Spectral error, lowest-5 % bins vs total: ours 0.0045/0.0167 — the
lognormal mismatch is **not** concentrated at low frequencies (the
review's cascade measurement was 0.108 low-frequency against 0.129 total —
likewise not concentrated). Cascade ACF: data 0.5742 → surrogates 0.3805
at lag 1 (the known signature).

## Experiment 5 — chain, M=10 (reporting only)

gen0 (the data) 1.1216 → gen1 0.8490 (SE 0.062) → gen2 0.9303 (SE 0.074)
→ gen3 0.8557 (SE 0.046). The one-time drop from generation 0 to 1
replicates the design pilot; beyond generation 1 the means wander within
their standard errors (no resolvable further trend at M=10).

## Experiment 6 — stopping-rule stress (assertion PASSED)

| Signal | default mean | stress mean (tol=0, max_iter=5000) | shift | gate | default stops | stress stops |
|---|---|---|---|---|---|---|
| lognormal | 0.8692 | 0.8673 | **0.0019** | 0.0692 | (0, 13, 26) | (39, 0, 0) |
| cascade | 1.0549 | 1.0549 | 0.0000 | 0.2050 | (0, 39, 0) | (5, 34, 0) |

Widths do not move. The stopping rule is exonerated: with `tol=0` and a
10× budget every lognormal surrogate reaches a rank fixed point, and the
fixed-point widths equal the default-run widths — the compromise is
intrinsic to the algorithm, not an early stop.

## Oracle record (R1b)

- Package: NoLiTSA, github.com/manu-mannattil/nolitsa, clone commit
  `447cd5e44332e0b2071398c2d5ac7fd80175c544`, run UNMODIFIED.
- License (read in full): **BSD-3-Clause** (© 2015–2016 Manu Mannattil).
- Throwaway environment: `~/tmp/iaaft_oracle/.venv` (CPython 3.12.13,
  already installed — no download), numpy 2.5.5, scipy 1.18.1,
  numba 0.68.1, llvmlite 0.50.0; nothing installed into the project
  `.venv`, nothing imported or copied into the repo.
- Surrogates: 273/273 saved, **0 skips** (including the cascade — the
  unguarded `t/|t|` division never hit an exact zero bin); runtime 22.4 s
  ≈ 0.08 s per surrogate (the spec's ~0.09 s figure was indicative and
  accurate).
- Seeds: `np.random.seed(6000 + 100·d + k)`, d=0..2 the seed-2100+d draws
  (fGn and lognormal), d=3 the cascade (signal seed 7); k=0..38.
- Signals were generated in the project environment (frozen pipeline's own
  generators) and shipped in as `.npy`; surrogates were saved as `.npy`
  and measured through the frozen protocol pipeline in the project
  environment.
- Reproducibility from the repo alone — the oracle script (run with
  `~/tmp/iaaft_oracle/.venv/bin/python` from `~/tmp/iaaft_oracle`):

```python
"""NoLiTSA IAAFT oracle for Phase 0 (spec R1b). Runs UNMODIFIED nolitsa.

Usage: .venv/bin/python run_oracle.py   (from ~/tmp/iaaft_oracle)
Signals are the frozen spec's pinned draws, shipped in as .npy from the
project environment; surrogates are saved as .npy for measurement through
the frozen protocol pipeline there. Seeds: np.random.seed(6000 + 100*d + k)
for draw d (d=0..2 = the seed-2100+d draws; d=3 = the cascade) and
surrogate k (k=0..38). NaNs/errors are recorded as skips, never patched.
"""
import sys

import numpy as np

sys.path.insert(0, "nolitsa")
from nolitsa.surrogates import iaaft

DRAWS = {
    "fgn_d0": 0, "fgn_d1": 1, "fgn_d2": 2,
    "lognormal_d0": 0, "lognormal_d1": 1, "lognormal_d2": 2,
    "cascade_d3": 3,
}
N = 39

for name, d in DRAWS.items():
    x = np.load(f"signals/{name}.npy")
    out = np.full((N, x.size), np.nan)
    meta = []
    for k in range(N):
        np.random.seed(6000 + 100 * d + k)
        try:
            y, i, e = iaaft(x)
            if np.isfinite(y).all():
                out[k] = y
                meta.append(f"k={k} iters={i} err={e:.6e}")
            else:
                meta.append(f"k={k} SKIP non-finite (iters={i} err={e})")
        except Exception as exc:
            meta.append(f"k={k} SKIP {type(exc).__name__}: {exc}")
    np.save(f"surrogates/{name}.npy", out)
    with open(f"surrogates/{name}_meta.txt", "w") as f:
        f.write("\n".join(meta) + "\n")
    skips = sum(1 for line in meta if "SKIP" in line)
    print(f"{name}: {N - skips}/{N} saved, {skips} skips")
```

- Cleanup (executed 2026-11-23, owner-approved): `~/tmp/iaaft_oracle/`
  (267 MB) deleted; `uv cache prune` removed 49,448 files (2.0 GiB), the
  uv cache going from 3.2 GB to 1.1 GB; leak checks clean — numba,
  llvmlite and nolitsa are absent from the project `.venv` (numpy remains
  the pinned 2.4.6, not the oracle env's 2.5.5), and `git status` shows
  only the two new validation files, the results file, and `feature.md`.

## Oracle surrogate archive (recorded before deletion, 2026-11-23)

The oracle arrays were deleted after this table was computed; it holds
every per-draw number derived from them (frozen-pipeline robust widths,
engine-metric relative errors, NoLiTSA's own mean iteration counts).

| Draw | n | width mean | sd | min | max | rel err mean | max | NoLiTSA mean iters |
|---|---|---|---|---|---|---|---|---|
| fGn d0 | 39 | 0.0628 | 0.0377 | 0.0116 | 0.1969 | 0.0000 | 0.0000 | 34 |
| fGn d1 | 39 | 0.0612 | 0.0293 | 0.0127 | 0.1347 | 0.0000 | 0.0000 | 34 |
| fGn d2 | 39 | 0.0756 | 0.0436 | 0.0115 | 0.1961 | 0.0000 | 0.0000 | 35 |
| lognormal d0 | 39 | 0.8974 | 0.1585 | 0.4724 | 1.2527 | 0.0175 | 0.0210 | 625 |
| lognormal d1 | 39 | 0.8392 | 0.1929 | 0.4439 | 1.2445 | 0.0275 | 0.0374 | 600 |
| lognormal d2 | 39 | 1.0082 | 0.2059 | 0.5267 | 1.4837 | 0.0591 | 0.0673 | 473 |
| cascade d3 | 39 | 0.9882 | 0.2123 | 0.4261 | 1.4192 | 0.1234 | 0.1376 | 27 |

Widths and relative errors match the experiment-3 table exactly; min, max
and the iteration counts are the additions. All 39 surrogates per draw
were finite (0 skips throughout).

## Design pilots (motivation only — not findings)

- ACF-spread pilot (2026-11-23): 400 package-fgn realizations, deviation
  sd 0.020/0.020/0.022 at lags 1/5/50; ~69 % of single draws exceed ±0.02
  somewhere → the data-vs-analytic comparison is reporting-only.
- Chain pilot (M=6): gen0 1.203 → gen1 0.845 → gen2 0.787 → gen3 0.996 —
  motivated the reporting-only chain; the M=10 run above is the evidence.

## Proposed thesis limitation paragraph (draft; owner's wording to finalize)

On Gaussian fractional noise (H = 0.7, N = 4096) the IAAFT surrogate test
rejects a true null hypothesis in 5.5 % of 200 realizations (95 % interval
3.1–9.6 %), close to the nominal 5 %. On lognormal-transformed fractional
noise (σ = 1.5, H = 0.8, N = 4096) — a heavy-tailed process that
satisfies the test's null hypothesis exactly — the same pipeline rejects
70 % of 40 realizations (95 % interval 54.6–81.9 %), because the surrogate
width distribution sits about 1.3–2.4 standard deviations below the
true-null width distribution; the same shift appears in an independent
published implementation of the algorithm, and removing our stopping rule
does not change it. We therefore treat IAAFT p-values near the
significance threshold on heavy-tailed series as hints rather than
evidence, and rely on the shuffle test for the weaker claim that any
temporal structure exists.

## Caveats

- Shared-blind-spot residual: the transcribed reference is by the same
  author as the engine and turned out trajectory-identical; the
  independent-authorship guard is the NoLiTSA oracle, which agrees on
  every verdict — but all three implement the same published algorithm,
  so a misreading shared by the *literature itself* is not excluded by
  construction. The scoped wording reflects this.
- The verdict is scoped to lognormal-of-fGn (σ=1.5, H=0.8, N=4096) and
  fGn H=0.7 (N=4096) under the frozen protocol pipeline. Whether the real
  gaze series trigger the failure is Feature B's fidelity question; exact
  calibration rates are Feature B's size study.
- The Gaussian gate is gross-only; the R2/R4 consistency rule and the
  fGn "no bias" verdict (not the gate) carry the Gaussian evidence.
- Reviewer discrepancies recorded: our lognormal rate 70 % vs their
  82.5 % (seed noise; both decisive); our fGn control 2.5 % vs their
  borderline 12.5 % (their observation, not reproduced at our seeds).
