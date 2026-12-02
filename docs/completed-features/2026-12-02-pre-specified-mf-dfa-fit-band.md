# Feature: Pre-specified MF-DFA fit band

## Purpose

The MF-DFA fit band is currently chosen by eye with the sidebar sliders after
the log-log plot is visible. That makes the width — and therefore the shuffle
test p-value — a post-selection statistic: the observed width is selected, the
surrogates are not. This feature replaces eye-picking with a pre-specified,
data-adaptive rule that is reproducible and defensible, while keeping the
sliders for exploration. It also handles constant runs, the `N/4` upper bound,
and scale-dependent bends via a primary and a sensitivity band. A
minimum-band guard flags series that are too short for a one-decade fit
instead of silently producing a width.

The shuffle test carries the thesis claim; the IAAFT test remains exploratory.
This feature makes the band rule reproducible — it does not make app results
thesis-grade. Thesis numbers come from the versioned protocol pipeline (a
separate calibration feature).

## Scope

**In scope:**

- Pure helpers in `utils/pages_logic.py`: longest constant run, start index,
  `N/4` grid default, primary/sensitivity end indices.
- MF-DFA page integration (`pages/mf_dfa.py`, both branches): pre-specified
  band preset, automatic defaults, captions, exploratory-band label.
- `validation/band_rule.py`: helper edge cases plus a constant-run sweep that
  decides whether the minimal `L + 1` rule needs a margin.
- `README.md` usage-rule update; dated results record for the sweep.

**Out of scope:**

- `mfdfa_engine.py`; the engine freeze (`v0.2-engine-frozen`) stays valid.
- `validation/iaaft_protocol.json` and the calibration study (separate
  feature; it will adopt this rule and version the protocol).
- IAAFT UI wiring, IAAFT calibration, the reliability panel.
- The DFA (monofractal) page band rule; it keeps its current `s >= 10` and fOU
  rules.
- Re-analysis of Phase 0 numbers under the new band.

## Requirements

**R1 — `longest_const_run(series) -> int`.**

- Longest run of consecutive exactly equal values, including zeros; a lone row
  counts as a run of 1; empty input returns 0.
- Non-finite input raises a Hungarian `ValueError` (the upload path already
  rejects non-finite series).
- Must match the data-processing QC definition
  (`docs/references/data-processing.md`).

**R2 — `band_start_index(...) -> int` and `band_rule_satisfied(...) -> bool`.**

- Signature: `band_start_index(lag_mf, longest_run, max_index=None,
  min_scale=10, margin_factor=BAND_MARGIN_FACTOR) -> int`.
- Threshold: `max(min_scale, margin_factor * longest_run + 1)`.
- Return the first index with `lag_mf >= threshold`, clamped to `max_index`
  (default `len(lag_mf) - 1`).
- `band_rule_satisfied(...)` returns `False` when the lag grid never reaches
  the threshold; the page then shows a warning and requires manual review.
- `BAND_MARGIN_FACTOR` is 1 unless the constant-run sweep (R6) selects 2 or 3;
  the chosen value is a module-level constant so the app and the validation
  script use the same rule.

**R3 — `lag_stop_default(N) -> float`.**

- Returns `log10(N // 4)`.
- The page clamps the widget to its valid range and warns when `N // 4 < 10`.
- The default lag grid must not exceed `N // 4`; the user may extend the
  *display* grid, but the fit band must not include scales above `N // 4`.

**R4 — `band_end_indices(...)` and `band_span_ok(...)`.**

- Signature: `band_end_indices(lag_mf, fit_start, fit_end_max_index) ->
  tuple[int, int]`; both values are exclusive slice ends, as elsewhere in the
  app. `fit_end_max_index` is the exclusive end one past the largest lag
  <= `N//4`.
- `n_fit = fit_end_max_index` (fit-eligible lag points, scales <= `N//4`).
- Trim: primary `int(n_fit / 1.5)`; sensitivity `int(n_fit / 2)`.
- Short-series floor: let `k` be the first index with
  `lag_mf[k] >= lag_mf[fit_start] * 10**MIN_DECADES`; then
  `fit_end_floor = min(fit_end_max_index, k + 1)`. The primary becomes
  `max(trim, fit_end_floor)`.
- Both values are clamped to `[fit_start + 3, fit_end_max_index]`; the page
  warns when the clamp prevents a valid band.
- `MIN_DECADES = 1.0` and `MIN_BAND_POINTS = 6` are module-level constants in
  `utils/pages_logic.py`, alongside `BAND_MARGIN_FACTOR`.
- `band_span_ok(lag_mf, fit_start, fit_end_primary, fit_end_max_index) -> bool`
  returns `False` when the maximum available span is below one decade
  (`lag_mf[fit_end_max_index - 1] < lag_mf[fit_start] * 10**MIN_DECADES`), when
  the primary span is below one decade, or when the primary band has fewer
  than `MIN_BAND_POINTS` fitted points
  (`fit_end_primary - fit_start < MIN_BAND_POINTS`).
- For long grids where the floor does not bind: 40 fit-eligible lags ->
  `(26, 20)`; 100 -> `(66, 50)`.
- For `N = 714` with `s_min = 10` (the shortest current series), the floor
  extends the primary band to a one-decade span within `N//4`; for `N <= 200`
  the maximum span is below one decade and `band_span_ok` is `False`.

**R5 — MF-DFA page (`pages/mf_dfa.py`, both branches).**

- On analysis, compute `L` from the active signal, `s_min` via R2, and the
  primary/sensitivity end indices via R4.
- Sidebar defaults: `fit_start` = rule start; `fit_end` = primary end;
  `fit_end` maximum = `fit_end_max_index` (the exclusive end one past the
  largest lag <= `N//4`).
- Provide an `Előírt sáv` preset/button that sets the fit sliders to the
  primary band.
- Show a caption with `L`, `s_min`, the primary and sensitivity band ranges,
  and `N // 4`.
- If the active sliders differ from the primary band, show an explicit
  `exploratory band` warning. The observed width and the surrogate test use the
  active band; the test must never use a band different from the width's.
- If `band_rule_satisfied` is `False`, show the warning and treat the run as
  exploratory; do not silently substitute a different start.
- If `band_span_ok` is `False`, show a Hungarian warning ("a jel túl rövid a
  legalább 1 évtizedes MF-DFA sávhoz; az eredmény nem értelmezhető"), do not
  display a valid width/spectrum, and do not run the surrogate test on that
  band. Manual exploration remains available and is labeled exploratory.

**R6 — `validation/band_rule.py` (new, exit 0/1).**

- Edge cases for R1–R4: empty, single, all-equal, alternating, zeros including
  a zero run, `L = 20` on a synthetic lag grid, no-lag-satisfies, 40/100-lag
  end indices, and `N = 714/4096/17224` for `lag_stop_default`.
- Short-series guard: `N = 714` passes `band_span_ok` with the floor
  (one-decade primary span within `N//4`); `N = 200` and `N = 100` fail because
  the maximum available span is below one decade; a tiny grid with
  `n_fit = 4` fails the `MIN_BAND_POINTS` check.
- Constant-run sweep: gamma baseline (same construction as
  `validation/negative_q_damage.py`), 20 runs of 15 samples; sweep
  `s_min = L+1`, `2L+1`, `3L+1`; print h(-4), h(-2), width, gate, and the clean
  baseline; choose the smallest factor within `H_M4_TOL = 0.05` of the clean
  baseline; print and record the chosen factor; exit 1 if none of 1/2/3 passes.
- Fixed seed(s); print python/numpy/MFDFA versions and the command; use the
  real helpers, not a reimplementation.
- The sweep uses a fixed primary end so the start is isolated.

**R7 — Results record.**

- `docs/results/YYYY-MM-DD-band-rule.md` with seeds, parameters, versions,
  sweep numbers, the chosen `BAND_MARGIN_FACTOR`, `MIN_DECADES`,
  `MIN_BAND_POINTS`, the short-series test results, and the command.
- If factor 1 passes, state that the minimal rule was sufficient.

**R8 — Documentation.**

- Update `README.md` §1/§2/§5 with the rule, the `N/4` clamp, the primary/
  sensitivity bands, and the display-vs-fit distinction.
- Do not edit `architecture.md`; note the additive helpers/preset in the
  completion summary.
- Do not change `validation/iaaft_protocol.json`; the calibration feature will
  version it.

**R9 — Backward compatibility and verification.**

- Keep `default_fit_start` working for `validation/default_fit_band.py`.
- If the app's `lag_stop` default becomes `N`-dependent, update the app-default
  constants in `validation/default_fit_band.py` so its check still reflects the
  app.
- All existing runnable validation scripts pass; `validation/band_rule.py`
  passes.
- Typecheck: no new errors relative to the 19-error baseline.
- No new dependencies.

## Constraints

- **Engine frozen.** `mfdfa_engine.py` is not modified; the IAAFT
  implementation, surrogate band handling, and p-value are untouched. The
  engine uses one `fit_start`/`fit_end` per test, so the rule is applied once,
  before the surrogate test, and identically to the observed series and all
  surrogates.
- **Protocol frozen.** `validation/iaaft_protocol.json` is not edited in
  place. The calibration feature will create a versioned protocol under the
  new rule and re-stamp its provenance. Existing Phase 0 numbers stay under
  the old protocol and are not re-interpreted.
- **No outcome-driven band.** The band may depend only on `N`, the lag grid,
  the longest constant run, and known generator crossovers (fOU
  `1/(theta * delta_t)`). It must not depend on the observed width, the
  p-value, or the fit R².
- **Minimum-band guard.** A primary band shorter than one decade or with fewer
  than `MIN_BAND_POINTS` points is flagged, not fitted. The guard depends only
  on `N`, the lag grid, and the start scale — not on the width, p-value, or
  R².
- **Display vs fit.** The lag grid may extend beyond `N/4` for display; the
  fit band must not. The `fit_end` slider maximum is the exclusive end one
  past the largest lag <= `N/4`.
- **Failure stops the feature.** If the sweep cannot satisfy `H_M4_TOL` with
  factor <= 3, stop and report; do not silently choose a factor.
- **UI.** Hungarian labels; identifiers and comments English; no new
  dependencies.
- **Architectural note.** Additive pure helpers in `utils/pages_logic.py` plus
  a page-level preset/label; no engine, protocol, or page-routing change.
  `architecture.md` is not edited in this feature.

## Acceptance criteria

- `validation/band_rule.py` exits 0 and covers the R1–R4 edge cases, the
  `N/4` clamp, the 40/100-lag end indices, the short-series guard (`N = 714`
  passes; `N = 200/100` and a tiny grid are flagged), and the constant-run
  sweep; the chosen factor is printed and recorded.
- The MF-DFA page: `Előírt sáv` sets the primary band; captions show `L`,
  `s_min`, both bands, and `N//4`; manual changes show the exploratory label;
  the surrogate test uses the active band; a too-short series shows the
  short-series warning and does not report a valid width. A short manual
  checklist is recorded in the results file.
- `README.md` updated; `architecture.md` unchanged.
- `docs/results/YYYY-MM-DD-band-rule.md` exists with the required provenance.
- All existing validation scripts pass; typecheck has no new errors relative to
  the 19-error baseline.
- No changes to `mfdfa_engine.py` or `validation/iaaft_protocol.json`.

## Review follow-up — 2026-12-02

This follow-up addresses the findings in
`docs/reviews/2026-12-02-band-rule.md`. It does not change the band formula
selected by the constant-run sweep (`BAND_MARGIN_FACTOR = 2`); it makes the
page, its compatibility check, and the verification record consistent with
that rule. The engine and protocol freezes remain in force.

### Purpose

The original implementation left three in-scope gaps:

- very short inputs can fail before the page's short-series guard runs;
- a failed band guard suppresses the manual MF-DFA exploration promised by
  R5;
- `validation/default_fit_band.py` still measures the old fit end while
  claiming to check the app default.

It also left two verification blockers outside the band-rule implementation
and one user-facing help-text error. Those are recorded here so the feature
cannot be declared complete while the report's evidence is still red.

### Scope

**In scope:**

- `utils/pages_logic.py`: safe short-input handling for the MF-DFA sidebar
  defaults and any small pure helper needed to make that behavior testable.
- `pages/mf_dfa.py`: separate exploratory rendering from confirmatory result
  gating in both branches.
- `validation/band_rule.py`: regression checks for the new input and page-rule
  edge cases that can be tested without a Streamlit runtime.
- `validation/default_fit_band.py`: use the real `mf_band_rule` values for the
  app-default MF-DFA band.
- The Hungarian manual-mode help text.
- `docs/results/2026-12-02-band-rule.md`: replace the pre-follow-up results
  and checklist with the post-fix commands and outcomes.
- Verification follow-up for the existing IAAFT pin failures and the Phase 0
  external-oracle failure.

**Out of scope:**

- `mfdfa_engine.py`, including the IAAFT implementation, surrogate loop,
  p-value, and frozen engine behaviour.
- `validation/iaaft_protocol.json` and any calibration or protocol-version
  change.
- IAAFT UI wiring, IAAFT calibration, and the reliability panel.
- The DFA page band rule.
- Reinterpreting Phase 0 results or regenerating the NoLiTSA oracle data.
- `architecture.md`.

### Requirements

**R10 — Safe short and empty MF-DFA input.**

- The MF-DFA page must never pass a default `lag end` outside the widget's
  `[min_value, max_value]` range.
- For positive `N < 16`, where the current `lag_start + 0.1` minimum leaves no
  valid `lag_stop <= log10(N // 4)`, show a Hungarian warning and skip the
  MF-DFA computation, band calculation, width display, and surrogate test.
  Do not raise an uncaught Streamlit exception.
- For `16 <= N < 40`, clamp the widget default to the legal minimum while
  retaining the `N/4` fit cap, show the short-series warning, and let the
  existing band guards handle the absence of a valid fit.
- For an empty signal (`N == 0`) show a Hungarian error/warning and stop before
  `sidebar_mfdfa_parameters` or `run_mfdfa` is called.
- Keep `lag_stop_default(N)` itself as the pure `log10(N // 4)` helper for
  valid domains; any widget-value clamp is a separate page/helper concern.
- Both the generated cascade branch and the uploaded-data branch use the same
  safe preflight behavior.

**R11 — Separate exploratory rendering from confirmatory gating.**

- Introduce separate concepts for:
  - whether the pre-specified rule is available (`start_ok and span_ok`);
  - whether the active band is the primary prescribed band;
  - whether an active band is numerically renderable for exploratory use.
- A failed pre-specified guard must not prevent the raw, integrated, or
  permitted exploratory fluctuation view from being rendered if its numerical
  inputs are valid. It must prevent a valid width/spectrum claim and must not
  run the surrogate test on that failed band.
- In manual mode, the fluctuation plot remains available with the active
  manual band and an explicit `Kézi (exploratory) sáv` warning.
- If the active fit slice contains non-finite or non-positive fluctuations,
  show the existing Hungarian invalid-band warning and do not draw a fit line
  as if the band were valid.
- Do not silently change the active band to the prescribed band when the rule
  fails. The user's active band remains the band used for any exploratory
  display.
- The observed width and surrogate test must continue to share exactly the
  same active `fit_start`/`fit_end` whenever the surrogate test is allowed.
- The rule-failure path must clear `surrogate_test_run` and explain that the
  surrogate test was not run; it must not leave the trigger pending across
  reruns.
- Apply the same control flow to both MF-DFA branches.

**R12 — Compatibility check must use the app's real MF-DFA band.**

- Update the MF-DFA rows in `validation/default_fit_band.py` to use
  `utils.pages_logic.mf_band_rule` with the active signal's
  `longest_const_run` and `N`.
- The “new” row must use `rule["fit_start"]` and
  `rule["fit_end_primary"]` (and report the sensitivity band where useful).
- The old `fit_start = 0` row remains only as an explicitly labeled negative
  control; it must not be described as the current app default.
- Keep `default_fit_start` working for the DFA checks and any existing
  callers; do not remove it.
- Update the script docstring and printed labels so its before/after table
  identifies the actual app default and the legacy control.
- Add an assertion that the script's “new” band equals the helper's primary
  band on the cascade demo and, when sample data are present, on the real
  series.

**R13 — Manual-mode help matches the implemented rule.**

- The help text for `fit start` must state the actual rule
  `max(10, BAND_MARGIN_FACTOR * L + 1)`, including the selected factor 2, or
  derive the displayed value from `BAND_MARGIN_FACTOR`.
- It must not describe the rule as merely `L + 1`.
- The sidebar caption must continue to show the computed `L`, `s_min`,
  primary/sensitivity ranges, and `N//4`.

**R14 — Verification blockers must be resolved or explicitly recorded.**

- Reproduce `validation/iaaft_test.py` in the original/reference environment
  and distinguish an environment-only last-bit difference from a behavioural
  regression. If the owner accepts a pin or tolerance update, make it as a
  separate explicit change; do not hide it inside the band follow-up.
- Restore or document the provenance of the external NoLiTSA oracle arrays
  required by `validation/iaaft_phase0.py`; run all six experiments to their
  final verdict. Do not regenerate or reinterpret the oracle data as part of
  this feature.
- If an external verification prerequisite cannot be restored, record an
  explicit owner-approved waiver in the results file. The feature is not
  “all scripts pass” while an unwaived existing script fails.
- Re-run the entire runnable validation harness after the in-scope fixes and
  record the actual pass/fail result, including the existing IAAFT checks.

**R15 — Regression coverage and record.**

- Extend `validation/band_rule.py` with checks for:
  - short-input preflight boundaries (`N = 0`, `1`, `12`, `15`, `16`, `39`,
    `714`);
  - `lag_stop_default` remaining exact for valid domains;
  - the compatibility rule selection (`mf_band_rule` primary band matches the
    app path);
  - no valid span at the short-series boundaries.
- The validation script must continue to print versions, seeds, commands, and
  the chosen factor, and exit 0 on pass / 1 on fail.
- Update the results record with the new commands, test counts, UI checklist,
  actual harness outcomes, and any unresolved verification waiver.

### Constraints

- **Do not change the band formula.** `BAND_MARGIN_FACTOR = 2`,
  `MIN_DECADES = 1.0`, and `MIN_BAND_POINTS = 6` remain as selected.
- **No engine or protocol edits.** The engine freeze and protocol freeze stay
  valid; all changes are page/helper/harness/documentation work.
- **No new dependencies.**
- **Hungarian UI, English identifiers/comments.**
- **No outcome-driven behavior.** The exploratory/confirmatory distinction
  must not use observed width, p-value, or R² to choose a band.
- **Minimum-band guard stays authoritative.** A primary band shorter than one
  decade or with fewer than `MIN_BAND_POINTS` points must not produce a
  confirmatory width/spectrum claim or run the surrogate test.
- **Do not edit `architecture.md`.** Note any additive helper or page-label
  change in the completion summary.
- **Do not alter Phase 0 results or `validation/iaaft_protocol.json`.**

### Implementation plan

1. **Document the current failure boundaries and decide the short-input
   behavior.**
   - Reproduce `N = 0`, `N = 12`, `N = 15`, `N = 16`, and `N = 39` through
     the page preflight/helper path.
   - Confirm that `N < 16` has no legal value under the current `lag_start`
     minimum and that `N = 16` is the first value with a legal minimum.
   - Define the single warning/stop point used by both branches; do not
     duplicate the logic in each branch.

2. **Implement safe MF-DFA sidebar defaults.**
   - Add a small pure helper for the legal widget default or the preflight
     decision, keeping `lag_stop_default` mathematically unchanged.
   - Clamp or bypass before `st.number_input`; never let the default exceed
     `N // 4` or fall below the widget minimum.
   - For `N == 0`, stop before parameter construction with a Hungarian
     warning.
   - Preserve the `N/4` fit cap in `lag_stop_default`, `fit_end_max_index`, and
     the page captions.

3. **Split confirmatory gating from exploratory rendering.**
   - In both `pages/mf_dfa.py` branches, compute the rule summary once and
     derive explicit `rule_available`, `confirmatory`, and
     `exploratory_renderable` flags.
   - Keep raw/integrated plots and the permitted fluctuation view outside the
     confirmatory guard when their inputs are numerically valid.
   - Keep spectrum statistics, `h(q)`, `τ(q)`, and the surrogate test behind
     the appropriate valid/confirmatory guard.
   - Preserve the active `fit_start`/`fit_end` pair for any allowed
     exploratory plot and for the surrogate call when it is allowed.
   - Make the guard-failure branch reset `surrogate_test_run` and show the
     appropriate Hungarian explanation.

4. **Correct the compatibility harness.**
   - Refactor `mf_rows` and the cascade check in
     `validation/default_fit_band.py` to call `mf_band_rule`.
   - Pass `longest_const_run(signal)` and `len(signal)`; use the primary end
     for the “new” row and retain the old start as the labeled negative
     control.
   - Add assertions that the printed band indices equal the app rule, then
     rerun the script with and without local sample data.

5. **Fix the manual-mode help text.**
   - Replace the stale `L + 1` wording with the actual rule and keep the
     factor sourced from `BAND_MARGIN_FACTOR`.
   - Verify the caption and help agree for a synthetic `L = 15` case
     (`s_min = 31`).

6. **Update the results record and verification status.**
   - Replace the pre-follow-up test summary with the post-fix commands and
     outcomes.
   - Add the short-input and exploratory-band checks to the manual checklist.
   - Record the actual `iaaft_test.py` outcome and the Phase 0 oracle status
     without claiming a full pass if either remains unresolved.
   - If a pin or oracle issue is left for the owner, state the exact waiver
     and the evidence supporting it.

7. **Run verification in this order.**
   - Typecheck:
     `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/`.
   - New/updated helper checks:
     `.venv/bin/python validation/band_rule.py`.
   - Compatibility:
     `.venv/bin/python validation/default_fit_band.py`.
   - Every existing runnable validation script, including
     `validation/iaaft_test.py` and a complete `validation/iaaft_phase0.py`
     when its oracle prerequisites are available.
   - Focused Streamlit AppTests for `N = 0`, `N = 12`, `N = 15`, `N = 16`,
     `N = 39`, `N = 200`, and `N = 714`; verify that invalid bands never
     produce a confirmatory width/spectrum or surrogate p-value.
   - Confirm `git diff` contains no `mfdfa_engine.py`,
     `validation/iaaft_protocol.json`, `architecture.md`, or dependency
     changes.

8. **Review the completed follow-up.**
   - Re-read the changed page flow against R10–R15 and the original R1–R9.
   - Ensure the results record matches the actual commands and outcomes.
   - Hand the updated implementation to review before declaring the feature
     complete.

### Acceptance criteria

- Short and empty uploads never raise an uncaught Streamlit exception; they
  show a Hungarian warning and do not report a valid width/spectrum or run the
  surrogate test.
- Failed primary bands still expose a labeled exploratory fluctuation view
  when the active data support it; spectrum statistics and surrogate results
  remain gated.
- Manual exploration and active-band/surrogate-band consistency are verified
  in both MF-DFA branches.
- `validation/default_fit_band.py` checks the real app primary band, keeps the
  old band only as a labeled control, and still exercises
  `default_fit_start` for the DFA path.
- Manual-mode help matches the selected `BAND_MARGIN_FACTOR`; the caption
  remains accurate for `L = 15` and the short-series cases.
- `validation/band_rule.py` passes with the added boundary checks.
- Every existing runnable validation script has an actual documented outcome.
  Any unresolved IAAFT pin or Phase 0 oracle failure is either corrected or
  covered by an explicit owner-approved waiver; it is not silently omitted.
- The results record is updated with commands, versions, pass/fail outcomes,
  and the UI checklist.
- Typecheck has no new errors relative to the 19-error baseline.
- No changes to `mfdfa_engine.py`, `validation/iaaft_protocol.json`, or
  `architecture.md`; no new dependencies.

## Post-review implementation plan — 2026-12-02

This section records the owner-approved decisions following
`docs/reviews/2026-12-02-band-rule-followup.md`. It is an additive closure of
the current feature; R1–R15 remain in force.

### Approved decisions

- **Failed-band presentation:** use an F(s)-only exploratory view. It must not
  compute or display a fitted h(q), fitted lines, or fit R².
- **Phase 0:** the owner-approved waiver applies to rerunning experiments 3–6.
  The previous completed Phase 0 record remains the reference evidence; the
  NoLiTSA oracle path and its fixtures will not be reimplemented or
  reinterpreted. The current runnable checks are experiments 1–2.
- **IAAFT pins:** perform a separate, explicitly recorded test-only tolerance
  update for the approximately `1e-12` environment-sensitive differences. This
  is not an engine or protocol change.
- **UI/result/CSV work:** this is a separate feature, to be specified after the
  current band-rule feature is accepted. It is not part of this closure.

### Scope

**In scope:**

- `utils/pages_logic.py`: the missing `can_fit`/exploratory-state distinction
  and a small no-fit F(s) presentation helper if the frozen engine cannot
  suppress all fit output.
- `pages/mf_dfa.py`: F(s)-only rendering for failed bands in both branches,
  while preserving the existing valid manual and confirmatory paths.
- `validation/band_rule.py`: regression checks for the no-fit state.
- `validation/iaaft_test.py`: the approved test-only tolerance change.
- `docs/results/2026-12-02-band-rule.md`: the Phase 0 waiver, tolerance update,
  corrected UI behavior, and actual verification outcomes.

**Out of scope:**

- `mfdfa_engine.py` and `validation/iaaft_protocol.json`.
- Reimplementing Phase 0 experiments 3–6 or recreating the NoLiTSA oracle
  data.
- `architecture.md`.
- UI result panels, calculation display work, and CSV export; these require a
  separate feature specification.
- New dependencies.

### Requirements

**R16 — F(s)-only failed-band exploration.**

- Distinguish:
  - `can_show_curves`: the fluctuation curves can be rendered for exploration;
  - `can_fit`: a fit may be computed;
  - `can_show_full`: spectrum/statistics and other fitted outputs may be shown.
- When the pre-specified rule is unavailable (`start_ok` and `span_ok` are not
  both true), render only the raw per-q F(s) curves with an explicit
  exploratory warning.
- In that failed-band path:
  - do not call `compute_hq`;
  - do not draw fitted lines;
  - do not display fitted h(q) values or fit R²;
  - do not display spectrum statistics or a valid width;
  - do not run the surrogate test.
- Preserve the full exploratory path for a different, numerically valid manual
  band when the pre-specified rule itself is available.
- Preserve the confirmatory path for the valid primary prescribed band.
- If the active fit slice is invalid (non-finite, non-positive, or too
  short/empty), show the existing Hungarian warning and render no fit or fit
  overlay.
- Keep the active `fit_start`/`fit_end` pair identical for the observed width
  and any allowed surrogate test.
- Apply the same behavior to both MF-DFA branches.

**R17 — Regression coverage.**

- Extend `validation/band_rule.py` with checks for `can_show_curves`,
  `can_fit`, and `can_show_full` in the valid-primary, manual-valid, failed,
  and invalid-slice cases.
- Add focused AppTest checks for `N = 16`, `N = 39`, and `N = 200` confirming:
  - no `compute_hq` call for a failed primary band;
  - no fitted line, fitted h(q) label, or R² readout;
  - F(s) curves are still visible;
  - no spectrum statistics and no surrogate call.
- Retain the checks for `N = 0`, `N = 12`, `N = 15`, `N = 714`, the cascade
  branch, and the active manual band `(fit_start, fit_end) = (8, 57)`.
- The validation script continues to print versions, seeds, commands, and the
  chosen factor, and exits 0 on pass / 1 on fail.

**R18 — Verification record.**

- Record the exact owner-approved Phase 0 waiver in
  `docs/results/2026-12-02-band-rule.md`:
  - experiments 3–6 will not be rerun in this feature;
  - the external NoLiTSA oracle fixtures are unavailable;
  - the completed 2026-11-23 Phase 0 record remains the reference evidence and
    is not reinterpreted.
- Record the IAAFT tolerance update as a test-environment robustness change,
  including the tolerance value, the observed differences, and the fact that
  the frozen engine was not modified.
- Report actual pass/fail results; do not claim a full Phase 0 rerun.
- Update the UI checklist with the F(s)-only behavior and the no-fit regression
  evidence.

### Implementation plan

1. **Add the no-fit state to the band display helper.**
   - Add explicit `can_show_curves` and `can_fit` fields (or equivalent) to
     `mf_band_display_state`.
   - Keep existing calls and meanings stable where possible.
   - Unit-test all four combinations: valid primary, valid manual, failed rule,
     invalid slice.

2. **Implement the F(s)-only presentation path.**
   - In both page branches, use `can_fit` to gate `compute_hq` and fitted-line
     plotting.
   - When `rule_available` is false but the active data are renderable, plot
     only the raw F(s) curves for the selected q values.
   - Use a small UI-only helper in `utils/pages_logic.py` if needed; do not
     modify `mfdfa_engine.py`.
   - Ensure the helper does not display h(q) fit values or R², and keep the
     Hungarian exploratory warning.
   - Preserve the existing full output for valid manual bands when the rule is
     available and for the valid primary band.

3. **Update the regression harness.**
   - Add the pure state checks to `validation/band_rule.py`.
   - Add temporary or documented AppTest probes for the three failed-band
     sizes and the normal-path checks.
   - Update test counts and expected output in the results record.

4. **Apply the approved IAAFT test-tolerance change separately.**
   - Keep the full-precision values in the printed output.
   - Compare the two six-value statistic sets with a documented absolute
     tolerance of `1e-11` (or an equivalent explicitly justified tolerance).
   - Rename the test labels/docstring from “byte-identical” to the actual
     tolerance-based assertion.
   - Preserve all behavioral and diagnostic assertions.
   - Record this as a test-only change; do not alter the engine or protocol.

5. **Record the Phase 0 waiver and rerun the feasible harness.**
   - Add the exact approved waiver text to the results record.
   - Run the full standing harness, including the updated `iaaft_test.py`.
   - Run `iaaft_phase0.py` only if its external prerequisites are available;
     otherwise record the known missing-fixture result and the waiver.
   - Do not regenerate or reinterpret Phase 0 data.

6. **Update the results record.**
   - Replace the pre-closure verification summary with the post-fix commands
     and outcomes.
   - Add the no-fit AppTest evidence, the tolerance decision, and the Phase 0
     waiver.
   - Keep the existing test/environment limitations explicit.

7. **Run final verification.**
   - `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/`.
   - `.venv/bin/python validation/band_rule.py`.
   - `.venv/bin/python validation/default_fit_band.py`.
   - Every runnable validation script, with the documented Phase 0 limitation.
   - Focused AppTests for `N = 0`, `12`, `15`, `16`, `39`, `200`, `714`, the
     cascade, and manual `(8, 57)`.
   - Confirm no diffs in `mfdfa_engine.py`, `validation/iaaft_protocol.json`,
     `architecture.md`, or dependency files.

8. **Re-review and close.**
   - Check the no-fit path against R16–R18 and the original R11.
   - Confirm the results record contains the exact waiver and actual outcomes.
   - Hand the implementation to review before declaring the feature complete.

### Acceptance criteria for this closure

- Failed primary bands show F(s) curves only; no `compute_hq` call, fit line,
  fitted h(q), or R² is produced for them.
- Valid manual and confirmatory bands retain their existing full-output
  behavior; the surrogate test uses the same active band as the observed width.
- `validation/band_rule.py` passes with the new state checks.
- `validation/iaaft_test.py` passes with the separate documented tolerance
  change while retaining all behavioral/diagnostic checks.
- The results record contains the exact Phase 0 waiver and does not claim a
  completed Phase 0 rerun.
- The full feasible harness and typecheck are reported accurately; typecheck
  remains at the 19-error baseline.
- No changes to `mfdfa_engine.py`, `validation/iaaft_protocol.json`,
  `architecture.md`, or dependencies.

### Next feature outline — not part of this closure

After this feature is accepted, specify separately:

- the exact result values shown in the UI;
- the output CSV schema, including parameters, seeds, band indices, h(q), and
  spectrum/surrogate results where applicable;
- download behavior and file naming;
- tests for exported values and reproducibility.

Do not implement UI/result/export changes as part of the current band-rule
closure.
