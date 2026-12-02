# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-02.
- **Scope:** The complete uncommitted MF-DFA pre-specified band implementation and its review follow-up, assessed against `feature.md` R1–R15 and the acceptance criteria.
- **Working-tree state:** `main`, HEAD `513c3045dac7c3b32aa19663a7799f042f4efaad`; no staged changes. Modified files: `README.md`, `feature.md`, `pages/mf_dfa.py`, `utils/pages_logic.py`, `validation/default_fit_band.py`. Untracked files: `validation/band_rule.py`, `docs/results/2026-12-02-band-rule.md`, `docs/reviews/2026-12-02-band-rule.md`.
- **Files inspected:** All changed implementation and harness files, the dated results record, relevant parts of `mfdfa_engine.py`, `feature.md`, `architecture.md`, `plan.md`, and the prior review report.
- **Review focus:** R1–R15 helper correctness, short-input preflight, exploratory versus confirmatory behavior, surrogate-band consistency, compatibility checks, documentation accuracy, and verification status.
- **Method:** Code and diff inspection, focused Streamlit AppTest probes, traced calls to `compute_hq`/`plot_fluctuation_mf`, the complete standing harness, basedpyright, and the Phase 0 rerun performed earlier in this session at the same working-tree state.
- **Change control:** No source code, existing documentation, configuration, dependency, or protocol file was modified by this review. This report is a separate follow-up; the earlier report is unchanged.

## 2. Executive Summary

**The implementation is not yet ready for acceptance.** Most of the review follow-up works as intended: the previous `N < 16` widget crash is fixed, `N = 0` is handled explicitly, failed bands expose an exploratory fluctuation view instead of disappearing, the compatibility script now uses the app’s real primary band, and the manual-mode help matches factor 2. The 45-check `band_rule.py` passes, `default_fit_band.py` passes, and typecheck remains at the 19-error baseline. No diff exists for the frozen engine, frozen protocol, architecture, or dependencies.

One substantive in-scope defect remains:

1. **A failed primary band is still fitted.** On `N = 200`, where `span_ok` is false, the page calls `compute_hq(fit_start=7, fit_end=45)` and passes the same band to `plot_fluctuation_mf`. The engine consequently computes and displays fitted h(q) values, fitted lines, and R² for the invalid primary band. That contradicts the minimum-band constraint that such a primary band is flagged, not fitted. The page correctly withholds the spectrum width and surrogate test, but not the fit itself.

Two acceptance/provenance blockers also remain and are not caused by this implementation:

2. `validation/iaaft_test.py` still fails its two byte-exact width-statistic pins in the current environment.
3. `validation/iaaft_phase0.py` still cannot complete because its external NoLiTSA oracle fixture `fGn_d0.npy` is absent.

The dated results record honestly documents both verification failures and records no owner-approved waiver. Therefore R14 and the all-existing-scripts acceptance criterion are still open independently of the new fitting-path defect.

## 3. Findings

### Failed primary bands are still fitted and display fit statistics

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `pages/mf_dfa.py:55-63` (cascade) and `pages/mf_dfa.py:145-153` (upload); `utils/pages_logic.py:126-148`; fitted-line behavior in `mfdfa_engine.py:439-460`.
- **Evidence:** An AppTest run with `N = 200` wrapped `compute_hq` and `plot_fluctuation_mf` and recorded:

  ```text
  calls: [('hq', 7, 45), ('plot', 7, 45)]
  warnings: ['Az előírt sáv nem érvényes; ... exploratory ...',
             'A jel túl rövid ... az eredmény nem értelmezhető.']
  spectrum statistics present: False
  ```

  The primary guard is false for this case, yet `compute_hq` fits `[7:45]` and `plot_fluctuation_mf` receives the same indices. The engine adds fitted lines, h(q) values in curve labels, and a minimum fit R² readout.
- **Problem:** The feature’s minimum-band constraint says a primary band shorter than one decade or with fewer than six points is flagged, not fitted. The new exploratory path suppresses the width/spectrum and surrogate test, but still fits h(q) and presents fit statistics for that exact failed primary band.
- **Root cause:** `mf_band_display_state.can_show_fluctuation` depends only on numerical validity of the fit slice. Both branches then call `compute_hq` whenever that flag is true, without distinguishing “F(s) curves may be displayed” from “the band may be fitted.” `plot_fluctuation_mf` also requires `hq`/`r2` and draws fit overlays whenever fit indices are supplied.
- **Impact:** Users can read fitted h(q) values, fitted lines, and R² from an invalid band despite the explicit exploratory warning. This partially defeats the purpose of the minimum-band guard and makes the results record’s “fluctuation only” description incomplete. It does **not** produce a valid spectrum width or surrogate p-value, so the impact is presentation and analysis-integrity rather than an incorrect p-value.
- **Recommended correction:** Separate exploratory F(s) curve rendering from fit computation. When `rule_available` is false, render only the fluctuation curves and the exploratory warning; do not call `compute_hq`, draw fitted lines, display fitted h(q) values, or print fit R². Preserve full exploratory results for a different, numerically valid manual band when the pre-specified rule is available, and preserve the confirmatory path unchanged. The correction must not modify the frozen engine or reintroduce invalid fitted output under a different label.
- **Regression test:** For `N = 200`, `N = 16`, and `N = 39`, instrument the page to assert that a failed primary band does **not** call `compute_hq`, has no fitted line/R² readout, and has no spectrum statistics or surrogate call. Keep the existing `N = 714` full-output and manual-band `(8, 57)` consistency checks.

### Existing IAAFT byte-exact pins still fail, leaving R14 unresolved

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `validation/iaaft_test.py:55-62` and `152-177`.
- **Evidence:** The current review run of `.venv/bin/python validation/iaaft_test.py` exited 1 with two failed checks:

  ```text
  fGn expected mean:     0.05039092604199815
  fGn obtained mean:     0.05039092604312023
  cascade expected mean: 0.9794787437834299
  cascade obtained mean: 0.9794787437834327
  ```

  The p-values and behavioral/diagnostic checks still pass.
- **Problem:** R9/R14 require all existing runnable scripts to pass or an explicit owner-approved waiver. This script fails in the current environment.
- **Root cause:** Not established. The differences are approximately `1e-12`, and the frozen engine is unchanged. An environment-only last-bit difference is plausible, but the original reference environment was not available for independent confirmation.
- **Impact:** The feature cannot be recorded as satisfying the all-scripts acceptance criterion. This is a pre-existing environment/provenance blocker, not evidence that the band-rule changes altered IAAFT behavior.
- **Recommended correction:** Reproduce the pinned values in the reference environment, or obtain an explicit owner-approved pin/tolerance change or waiver in a separate, documented decision. Do not silently update the pins in the band-rule feature and do not modify the frozen engine.
- **Regression test:** Rerun `validation/iaaft_test.py` in the documented reference environment or after a separately approved pin decision, recording full-precision values, versions, and behavioral assertions.

### Phase 0 still cannot complete without its external oracle fixture

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `validation/iaaft_phase0.py:38`, `84-88`, and the failing call at line 287.
- **Evidence:** The same-session rerun of `.venv/bin/python validation/iaaft_phase0.py` completed experiments 1–2 and then exited 1 in experiment 3:

  ```text
  FileNotFoundError: [Errno 2] No such file or directory:
  '/home/zavros/tmp/iaaft_oracle/surrogates/fGn_d0.npy'
  ```

  Experiment 1 reproduced lognormal over-rejection at `0.725`; experiment 2 passed the Gaussian gross gate at `0.055`.
- **Problem:** The script cannot reach all six experiments or its final PASS/FAIL collector. The results record correctly states that experiments 3–6 remain unverified and that no owner-approved waiver exists.
- **Root cause:** Experiment 3 unconditionally calls `np.load` for a required oracle array outside the repository. That fixture is unavailable at the configured path.
- **Impact:** R14’s complete-harness requirement remains unmet, independently of the byte-pin failure. No conclusion should be drawn about the unexecuted Phase 0 experiments.
- **Recommended correction:** Restore the original oracle fixtures with their provenance and rerun all six experiments. If that cannot be done, record an explicit owner-approved waiver with its scope and rationale. Do not regenerate, replace, or reinterpret the oracle data as part of this band feature.
- **Regression test:** With the documented prerequisites restored, run the script to its final verdict and verify all six sections execute. Record the actual result in `docs/results/2026-12-02-band-rule.md`.

## 4. Diagnostic Investigation

### Failed-band execution path

- **Observed behavior:** `N = 200` shows the short-series and exploratory warnings, displays a fluctuation plot, and does not display spectrum statistics. The same run calls `compute_hq` and `plot_fluctuation_mf` with indices `7:45`.
- **Expected behavior:** The primary band is flagged and no fit is computed for it; raw F(s) curves may remain available for explicitly exploratory inspection.
- **Execution path:** `mf_band_rule` sets `span_ok = False`; `fit_valid` is nevertheless true because the selected fluctuations are finite and positive; `mf_band_display_state` sets `can_show_fluctuation = True` and `can_show_full = False`; the page enters the fluctuation branch and computes h(q), but skips the spectrum branch.
- **Confirmed root cause:** The display-state helper separates full-result gating from curve rendering, but the curve-rendering branch itself still performs a fit.
- **Evidence needed for closure:** A traced rerun showing no `compute_hq` call and no fitted line/R² on the failed band while the exploratory F(s) plot remains present.

### Short-input and normal-path verification

Focused AppTest probes verified:

- `N = 0`: one Hungarian error, no uncaught exception, and no parameter widgets or MF-DFA computation.
- `N = 12` and `N = 15`: short-input warning, no parameter widgets or computation, and no uncaught exception.
- `N = 16` and `N = 39`: legal default widget values, no exception, short-series warnings, and exploratory fluctuation view only.
- `N = 200`: exploratory fluctuation view, with the failed-band fitting defect described above.
- `N = 714`: full output with primary `s = 10 → 100`.
- Cascade demo: full output with primary `s = 10 → 466`.
- Instrumented surrogate wiring: manual `(fit_start, fit_end) = (8, 57)` is passed unchanged to a stubbed `shuffled_surrogate_test`; a failed `N = 200` band does not call the stub and clears the trigger.

These checks confirm R10, the intended surrogate-band consistency, and most of R11. They also make the remaining fit-vs-render problem concrete rather than hypothetical.

### Compatibility and helper correctness

- `validation/band_rule.py` passed all 45 checks. The deterministic cascade app-grid rule is `(7, 60)` and stays within the `N/4` cap of 90.
- `validation/default_fit_band.py` passed. The cascade app primary band is `s = 10 → 466`; the legacy `fit_start = 0` control is blocked. fOU and fGn DFA checks still pass.
- Real-series rows were skipped because the two expected local sample files were absent, so no real-data numerical result is claimed.
- `longest_const_run`, start/end index rules, the `N/4` cap, the one-decade floor, and the selected factor 2 remain consistent with R1–R4 and the sweep record.

## 5. Architectural Observations

- The new pure helpers are additive and appropriately placed in `utils/pages_logic.py`; the frozen engine and protocol remain untouched.
- The compatibility harness now consumes `mf_band_rule` instead of duplicating the old app band, which addresses the earlier drift between harness and page.
- The remaining design weakness is one level below the new display-state helper: it separates confirmatory output from exploratory rendering but does not separate **plotting fluctuation data** from **computing a fit**. That distinction is necessary to satisfy both exploratory access and the “flagged, not fitted” constraint without changing the frozen engine.
- The dated results record is appropriately candid about IAAFT and Phase 0 failures, but it currently describes the failed-band view as fluctuation-only without noting that fit overlays and R² are still produced. It should be updated after the rendering correction.
- No architecture edit is needed for the current feature; the required correction is a localized page/helper change.

## 6. Testing and Verification

### Commands and results

| Command | Result |
|---|---|
| `.venv/bin/python validation/band_rule.py` | **PASS**, all 45 checks; chosen factor 2 and sweep values unchanged. |
| `.venv/bin/python validation/default_fit_band.py` | **PASS**; real-series rows skipped because files were absent. |
| `.venv/bin/python validation/q_grid.py` | **PASS**. |
| `.venv/bin/python validation/package_vs_ref.py` | **PASS**, max relative error `1.942e-16`. |
| `.venv/bin/python validation/fgn_width_baseline.py` | **PASS**. |
| `.venv/bin/python validation/cascade_pipeline.py` | **PASS**. |
| `.venv/bin/python validation/negative_q_damage.py` | **PASS**. |
| `.venv/bin/python validation/surrogate_test.py` | **PASS**. |
| `.venv/bin/python validation/protocol_check.py` | **PASS**; protocol hash unchanged. |
| `.venv/bin/python validation/fou_subtract_one.py` | **PASS**. |
| `.venv/bin/python validation/hq_fit_quality.py` | **PASS**. |
| `.venv/bin/python validation/iaaft_test.py` | **FAIL**, exit 1; two byte-exact pins failed, other checks passed. |
| `.venv/bin/python validation/iaaft_phase0.py` | **FAIL**, exit 1; experiments 1–2 passed, experiment 3 failed on missing external `fGn_d0.npy`. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | **19 errors**, exit 1; matches the documented baseline (8 engine, 4 DFA page, 7 MF-DFA page), no new errors. |
| `git diff --check` | **PASS**. |
| `git diff -- mfdfa_engine.py validation/iaaft_protocol.json architecture.md requirements.txt` | No output; frozen files and dependencies unchanged. |

### Test coverage limitations

- AppTest checks exercise the rendered element tree and selected calls, not a visual browser session.
- The numerical UI surrogate test was not run end-to-end in this review; active-band consistency was checked with an instrumented stub and direct code inspection.
- The two local real-series compatibility rows were not exercised because their files were absent.
- Phase 0 experiments 3–6 remain unverified because the external oracle fixture is unavailable.
- No new regression test currently prevents failed primary bands from being fitted; this is why the existing 45-check suite can pass despite the remaining defect.

## 7. Recommended Action Order

1. **Correct the failed-band rendering path** so raw exploratory F(s) curves do not require or display a fit. Add traced regression checks for `N = 200` and the `16–39` boundary cases before accepting R11.
2. **Update the results record** with the corrected rendering behavior and the new no-fit regression evidence.
3. **Resolve R14 explicitly:** reproduce/resolve the IAAFT pin mismatch in the reference environment and restore the Phase 0 oracle prerequisites, or record owner-approved waivers with exact scope. Do not hide either blocker in a general test-count update.
4. **Rerun the full harness, typecheck, and focused AppTests** after those changes, including the active-band `(8, 57)` surrogate consistency check.
5. **Return for another review** only after the new fit-path defect is closed and the R14 decision is documented.

Items 1–2 are independent of the pre-existing IAAFT/Phase 0 blockers in item 3. All must be addressed or explicitly waived before the feature can be called complete.

## 8. Remaining Uncertainties

- The exact cause of the IAAFT byte-level differences remains unverified because the original reference environment was unavailable.
- The original Phase 0 oracle arrays are unavailable at the configured path, so a complete Phase 0 rerun cannot currently be reproduced from the repository.
- No visual/browser inspection was performed, and the actual upload-page navigation flow was not exercised; AppTest injected file and analysis state directly.
- The two local sample-series files were absent, so the compatibility script’s real-data branch remains unverified.
- The appropriate presentation implementation for raw exploratory F(s) curves still needs to be chosen without modifying the frozen engine. Simply removing the width/spectrum is insufficient if fitted h(q), fitted lines, or R² remain visible.
