# Plan

## Decisions

- **2026-12-06 — IAAFT calibration deferred; not used inferentially.**
  The thesis primary analysis is the robust MF-DFA width comparison. IAAFT
  calibration will not be implemented now; Phase 0's limitation remains the
  documented evidence. IAAFT p-values are excluded from the thesis inferential
  claims and from the completed results UI/CSV feature. The shuffle test is a
  secondary check for temporal organisation beyond the value distribution, not
  proof of nonlinearity. Calibration remains an optional future option if a
  nonlinearity claim is later required; no calibration or IAAFT UI work is
  active.

## Completed

- **2026-12-09 — MF-DFA results UI and reproducible CSV export.**
  Archived: `docs/completed-features/2026-12-09-mf-dfa-results-ui-and-reproducible-csv-export.md`.
  Reviews: `docs/reviews/2026-12-07-mfdfa-result-model.md`,
  `docs/reviews/2026-12-07-mfdfa-result-model-followup.md`,
  `docs/reviews/2026-12-08-mfdfa-results-ui.md`,
  `docs/reviews/2026-12-08-mfdfa-results-ui-followup.md`,
  `docs/reviews/2026-12-08-shuffle-results-lifecycle.md`,
  `docs/reviews/2026-12-08-session-result-snapshots.md`,
  `docs/reviews/2026-12-08-session-result-snapshots-followup.md`, and
  `docs/reviews/2026-12-09-mfdfa-csv-export.md`.
  Delivers the shared MF-DFA result model and sensitivity analysis, the
  results/identity UI, the detailed shuffle-results lifecycle, immutable
  session snapshots with provenance, and the client-side summary/q-level CSV
  export. Sub-features 1–4 were accepted 2026-12-08; Sub-feature 5 was accepted
  2026-12-09.
  Verification: 37 result-model and 25 UI checks (Sub-features 1–2); 17
  shuffle and 36 UI checks (Sub-feature 3); 22 snapshot and 52 UI checks
  (Sub-feature 4); 53 export and 61 UI checks (Sub-feature 5); all 17 feasible
  validation scripts passed; the new export/UI/test modules had 0 typecheck
  errors and the documented full command remained at the 19-error baseline.
  `validation/iaaft_phase0.py` was not run because its external oracle fixtures
  are absent (owner-approved waiver). Numerical algorithms and
  `validation/iaaft_protocol.json` are unchanged; the only engine change is
  the explicitly scoped additive shuffle-details interface
  (`shuffled_surrogate_test_details`, details return, and the
  `_shuffle_generate` helper extraction), with seeded shuffle/IAAFT pins
  unchanged. No dependency changes; IAAFT remains deferred and out of scope.
- **2026-12-02 — Pre-specified MF-DFA fit band.**
  Archived: `docs/completed-features/2026-12-02-pre-specified-mf-dfa-fit-band.md`.
  Results: `docs/results/2026-12-02-band-rule.md`.
  Reviews: `docs/reviews/2026-12-02-band-rule.md`,
  `docs/reviews/2026-12-02-band-rule-followup.md`, and
  `docs/reviews/2026-12-02-band-rule-closure.md`.
  Adds the reproducible constant-run/`N/4` band rule, prescribed/manual band
  mode, short-input guard, sensitivity band, and F(s)-only exploratory path
  for failed bands. `validation/band_rule.py` covers the helper/sweep and
  boundary behavior; `validation/default_fit_band.py` checks the real app
  band. Final verification: 49 band-rule checks, 11/11 standing scripts,
  typecheck at the 19-error baseline, and no engine/protocol changes.
  Approved verification notes: the IAAFT statistic comparison uses the
  documented `1e-11` environment tolerance, and Phase 0 experiments 3–6 are
  waived because the external NoLiTSA oracle fixtures are unavailable; the
  completed 2026-11-23 record remains the reference evidence.
- **2026-11-23 — Phase 0: IAAFT instrument verification.**
  Archived: `docs/completed-features/2026-11-23-phase-0-iaaft-instrument-verification.md`.
  Results: `docs/results/2026-11-23-iaaft-phase0.md` — verdict: **limitation
  confirmed, not an engine bug.** The surrogate-null shift on
  lognormal-of-fGn reproduces in an independently structured reimplementation
  (trajectory-identical to the engine) and in the published NoLiTSA
  implementation (run unmodified outside the repo, BSD-3-Clause, archived
  per-draw in the results record); the Gaussian machinery is clean (5.5 %
  [3.1–9.6 %] at R=200, n=39); the stopping rule is exonerated. Review
  status: no separate repo review report — the owner accepted after an
  outside review whose findings (identical-counts coincidence check,
  clustering-statistic replacement, scoped wording, oracle archive +
  cleanup) were applied to the results record on 2026-11-23.
- **2026-11-22 — Engine freeze for IAAFT calibration.**
  Archived: `docs/completed-features/2026-11-22-engine-freeze-for-iaaft-calibration.md`.
  Review: `docs/reviews/2026-11-22-engine-freeze-review.md` — approved with
  one blocking provenance item: commit → rerun
  `validation/protocol_check.py` → update the `engine_commit` line in
  `docs/results/2026-11-22-engine-freeze.md` → tag `v0.2-engine-frozen`.
  The review's finding 2 (unrequested fit-end display change) was checked
  and refuted — that fix landed 2026-11-21 (`97d79ea`).
- **2026-11-22 — IAAFT surrogate test — engine + validation.**
  Archived: `docs/completed-features/2026-11-22-feature-iaaft-surrogate-test-engine-validation.md`.
  Review: `docs/reviews/2026-11-21-iaaft-review.md` — algorithm and the
  byte-identical refactor confirmed; calibration gap documented (see the
  deferred optional calibration below).
- **2026-11-21 — Surrogate NaN guard (F3) + honest fit-end display (F1).**
  Archived: `docs/completed-features/2026-11-21-feature-surrogate-nan-guard-f3-honest-fit-end-display-f1.md`.
  Source: review findings F3/F1 in `docs/reviews/2026-11-21-engine-review.md`.
- **2026-11-21 — Fix `compute_hq` R² append bug + add regression test.**
  Archived: `docs/completed-features/2026-11-21-feature-fix-compute-hq-r-append-bug-add-regression-test.md`.
- **2026-11-20 — Validation harness + `@stats-reviewer` agent.** Archived:
  `docs/completed-features/2026-11-20-validation-harness-and-stats-reviewer.md`.
- **2026-11-21 — Full MF-DFA math pipeline review (Sonnet 5.5).**
  Report: `docs/reviews/2026-11-21-engine-review.md`. Findings F1–F9.

## In progress

No active feature. `feature.md` is empty and ready for the next feature.

## Deferred options (no implementation planned)

- **IAAFT calibration for the thesis data** (optional future work; owner
  decision 2026-12-06; source:
  `docs/reviews/2026-11-21-iaaft-review.md`):
  - **Status:** not implemented now and not required for the primary
    robust-width group comparison. IAAFT p-values are not used as inferential
    thesis evidence. The Phase 0 limitation remains the reference evidence.
  - **Goal if revisited:** determine whether the IAAFT test can be calibrated
    to be reliable on the thesis data (gaze displacement series,
    `docs/sample_data/`: 2 participants x 9 puzzles, N = 714-17,224,
    7.6-19.8 % zeros, longest constant run <= 3; provenance:
    `docs/references/data-processing.md`). **If it cannot be calibrated for
    all series, that is an accepted outcome:** document it in the thesis
    limitations section (owner decision) and keep the shuffle test as the
    weaker, valid test. A scoped draft limitations paragraph, worded per
    Phase 0's verified findings, is in
    `docs/results/2026-11-23-iaaft-phase0.md`.
  - **Size study** (`validation/iaaft_size.py`): rejection rate at p <= 0.05
    under known-true nulls — fGn H=0.5/0.7/0.9 and lognormal-of-fGn at
    several tail strengths — R >= 200 realizations, n=39 surrogates,
    binomial intervals, fixed seeds; assert only on the Gaussian fGn case,
    print the heavy-tailed rates (review suggestion 1).
  - **Power study (required if this option is revisited):** rejection rate
    under pre-specified known-false nulls, such as binomial cascades and
    other nonlinear alternatives, with fixed seeds and binomial intervals.
    Phase 0 measured over-rejection only; a calibrated test also needs
    demonstrated power. A test that over-rejects under the null but cannot
    detect the target alternative is not usable.
  - **Phase 0 evidence (2026-11-23):** the instrument is verified — the
    anti-conservatism on heavy-tailed data is a property of the published
    algorithm, not a defect in our engine, so a future option would quantify
    rather than debug it. Own measured numbers to build on: lognormal
    rejection 70 % [54.6–81.9 %] (reviewer setup); Gaussian sanity 5.5 %
    [3.1–9.6 %] at R=200, n=39; surrogate-null shortfall 1.3–2.4 sd_true
    across all three implementations. The honest diagnostics landed in the
    engine-freeze feature; no unreliability flag is currently implemented.
  - **Fidelity on the real sample data:** per-series relative spectral error,
    stop reason, and whether the observed width sits inside the surrogate
    null cloud; characterize tail heaviness. This answers "is it usable on
    *my* data", which synthetic nulls alone cannot (review section 5).
  - **Decision rule (if the option is pursued):** usable only if the Gaussian
    fGn case is calibrated, the data-like heavy-tailed false-alarm rate stays
    bounded (about <= 10 %), and the power study demonstrates adequate
    detection of the pre-specified alternatives; otherwise use the
    limitations route.
  - **Interpretation rule (adopted 2026-11-23, pre-registered before any
    real-data IAAFT run).** Two parts, both fixed in the spec:
    - **A — class-level rule.** Gaze displacement series are heavy-tailed
      and zero-inflated, so their IAAFT p-values are treated as hints, not
      evidence of nonlinear structure; the shuffle test carries the
      temporal-structure claim. The characteristics panel (below) is
      reported for transparency and for the methods/appendix, not used to
      gate individual trials. The ceiling of the thesis claim is therefore
      "temporal organisation beyond the value distribution" (shuffle level)
      unless an optional future calibration finds a usable sub-condition.
    - **C — p-value rule.** Report `k` (number of surrogates at least as
      extreme as the observed width) alongside `p`. With n=19, "significant
      at 5 %" means exactly `k = 0` (the observed width beats all
      surrogates); `k >= 1` gives `p >= 0.10`. On a flagged series a
      rejection is the expected artifact (Phase 0: 70 % [54.6–81.9 %]
      under a true null) and a non-rejection is also weak evidence
      (bad-class miss ~30 %, plus the Räth power caveat) — both directions
      are compromised, so the p-value stops being the quantity of interest
      on flagged series.
    - An optional future calibration may strengthen this rule (turn anchors
      into calibrated thresholds); it cannot weaken it.
  - **Reliability panel — Tier 1–3 (adopted 2026-11-23; only if this optional
    calibration is pursued).** Source and numbers:
    `docs/references/2026-11-23-iaaft-limitations-and-reliability-thresholds.md`
    (§3 table; anchors in §2.1 and §3).
    - **Tier 1 — upload-time battery** (IAAFT-independent, cheap): N, zero
      %, longest zero run, distinct-value share; skewness, excess kurtosis,
      p99/sd, max/sd, fraction |z|>3; ACF(1). Displayed as a position
      between the Phase 0 anchor columns (clean class vs bad class), not as
      a binary verdict. Recomputed from the series in the app (do not
      require `qc.csv`). Doubles as MF-DFA sanity information (zero runs,
      N, negative-q fragility).
    - **Tier 2 — IAAFT run diagnostics** (the engine already returns most):
      relative spectral error mean/max, iteration count and stop-reason
      mix, max |ΔACF| between data and surrogates over a few lags
      (Kugiumtzis pre-test; not currently computed — add it), and `k` next
      to `p`.
    - **Tier 3 — caution context** (never used to gate): end-point mismatch
      |x1-xN|/sd, spectral peak prominence, windowed-sd modulation depth,
      dominant-period drift, increment skewness.
    - **Not to build:** automatic binary "IAAFT invalid" verdicts; the
      Timmer/Faes non-stationarity numbers as app thresholds (they come
      from other surrogate families and statistics); kurtosis cut-offs
      presented as calibrated.
  - **Optional remedy if miscalibration persists:** parametric-bootstrap null
    (fit a linear model, rescale to the data distribution, build the null
    from fresh realizations) as a second null — review suggestion 4; needs
    supervisor input before building.
- **IAAFT surrogate test — UI integration** (optional, only after calibration
  passes; no implementation planned): radio selector
  `Keveres (shuffle) / IAAFT` (default shuffle), method-aware explanation text
  (fixes the hardcoded "100-szor"), unified results table + `(k, n)` +
  alpha=0.05 verdict line. Must state the null as "linear Gaussian process,
  rescaled" (not "no cascade"), show the surrogate null distribution
  (mean/sd/interval) next to the observed width, and surface the Tier 1–3
  reliability panel and the A+C interpretation rule from the calibration
  option (Tier 1 is IAAFT-independent; Tier 2 activates with the IAAFT run).
  Load the `developing-with-streamlit` skill (see AGENTS.md). CSV export is
  part of the completed results UI/export feature
  (`docs/completed-features/2026-12-09-mf-dfa-results-ui-and-reproducible-csv-export.md`),
  not this deferred option.

## Upstream (gaze_processor project — separate repository)

- **F2**: constant-value runs from linear interpolation pass the fit-band
  gate unguarded (h(−4) 0.643 → 0.948). Solved upstream: verify/add the
  longest constant-velocity run to the QC output, then set `fit_start` above
  it when analyzing in this app. The owner confirmed the data comes from the
  gaze processor, so upstream prevention + manual fit-range awareness is the
  chosen approach.

## Open questions (for the owner/supervisor, no code change)

- **Asymmetry sign convention** (review item 14): the code computes
  `asymmetry = right_width − left_width`. Check the cited paper's convention;
  if it differs, state it explicitly in the methods section.
- **F8 (resolved 2026-11-22):** the fOU H = slope − 1 check now also runs on
  the app-default band (`validation/default_fit_band.py`: H 0.682/0.704/0.676
  within ±0.15). The crossover still sits at 1/theta time units (~3,333
  samples at theta=0.3, delta_t=0.001) — keep the DFA fit band below it; the
  owner confirmed the visible bend past it is expected fOU physics.
- **Robust width vs q density** (review item 15): robust width varies mildly
  with q_num (cascade: 1.409/1.432/1.446 for 21/51/101 q values). Report the
  q-grid used with every thesis number.

## Deferred (no action planned)

- **F7** latent hazards (`subtract_one=True` default, no tolerance check on
  q=2, unseeded `generate_fou`): no current caller is affected; the
  validation harness pins the correct behavior.
- **F9** cosmetic items: `plot_hq` y-axis clipped to [0, 2]; 3-point fit
  minimum; package docstring vs code inconsistency (|q| ≤ 0.1 removed, not
  just q=0).
- **`s_min` guard** (earlier open finding, now covered by the upstream F2
  decision): do not add to the engine; rely on upstream gap handling and
  manual fit-range selection.
