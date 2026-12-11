# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-11.
- **Scope:** Sub-feature 1, “Staged pure pipeline and preflight,” reviewed against `feature.md` R6–R9 and acceptance criterion 18. The review covers `prepare_analysis`, `assemble_analysis`, `analyze_signal`, single-computation behavior, headless/pure operation, interactive behavior preservation, and `utils.batch.preflight`. Batch ordering, execution guards, and later collection behavior were not independently reviewed.
- **Git state:** Branch `batch-thesis-collection`, HEAD `9b908082cd28c871e7e3cf44eb0a57ec229deaad`, with uncommitted implementation changes and new pipeline/batch modules. `git diff --check` passed.
- **Files inspected:** `utils/pipeline.py`, `utils/batch.py:282-345`, `pages/mf_dfa.py`, `utils/results.py`, `utils/pages_logic.py`, `mfdfa_engine.py:74-90`, `validation/results_ui.py`, and the preflight/pipeline-related portions of `validation/batch.py`.
- **Specification:** `feature.md:90-123` (R6–R9), with preflight consumers at R14 and the batch runner at R16.
- **Change control:** No source code, existing documentation, configuration, dependency, protocol, or data file was changed. Only this review report was added.

## 2. Executive Summary

**Sub-feature 1 is correct in its numerical pipeline and is recommended for acceptance. No pipeline behavior regression was found.**

The staged design implements the intended boundary correctly:

- `prepare_analysis` retains the original signal and requested parameters and calls `run_mfdfa` once;
- `assemble_analysis` forwards all prepared values to the existing assembler and never recomputes MF-DFA;
- `analyze_signal` composes the stages in prescribed mode and returns the required four-value shape;
- both interactive branches use prepare → existing band widgets → assemble;
- the module makes no direct Streamlit or plotting calls; and
- preflight applies the required column, conversion, finiteness, length, and SHA-256 checks while returning the converted signal for eligible files.

A reviewer numerical probe compared the staged path against the pre-refactor direct sequence on a fixed fGn fixture. All three arrays, the complete result dictionary, and the configuration were identical. A second probe performed one preparation followed by two assemblies and observed exactly one engine call.

Two Low-severity issues remain: skipped files can report a false `n_observations=0` in the batch preview, and the committed suite lacks a focused interactive one-call/direct-equivalence regression even though both behaviors passed reviewer probes.

## 3. Findings

### Preflight returns zero observations for several nonempty rejected frames

- **Severity:** Low
- **Confidence:** Confirmed
- **Location:** `utils/batch.py:282-345`, consumed for display at `pages/upload.py:275-278`.
- **Evidence:** Direct reviewer probes returned:
  - a three-row, two-column frame → `PreflightResult(eligible=False, n_observations=0, ...)`;
  - a three-row nonnumeric frame → `n_observations=0`;
  - a three-row frame containing NaN → `n_observations=0`.
  Missing/malformed hashes also return zero before frame inspection.
- **Problem:** These are nonempty inputs, but the preflight result claims zero observations. R14’s confirmation table displays this value as `N`, so skipped-file diagnostics can show `N=0` when the file actually contains hundreds or thousands of rows.
- **Root cause:** Early returns for hash, column-count, conversion, and finiteness failures occur before `n_observations` is computed from `signal.size` at line 327.
- **Impact:** Misleading preview metadata and reduced diagnostic quality. Eligibility is still correct, skipped files produce no snapshot, and no numerical analysis result is affected.
- **Recommended correction:** Determine row count from `frame.shape[0]` as soon as the frame shape is available and preserve it in failure results. For successfully converted one-column frames, `signal.size` remains the canonical observation count. Use zero only when the count is genuinely zero or cannot be determined.
- **Regression test:** Assert actual row counts for multi-column, nonnumeric, non-finite, and missing-hash fixtures, in addition to their ineligible statuses and stable reasons. Keep empty-frame `N=0` and short-input boundary checks unchanged.

### The committed suite does not directly pin interactive single-call and old/new equivalence behavior

- **Severity:** Low
- **Confidence:** Confirmed
- **Location:** `validation/results_ui.py` and `validation/batch.py`; implementation at `utils/pipeline.py:41-107` and `pages/mf_dfa.py:46-59`, `171-184`.
- **Evidence:** Existing tests exercise the staged page extensively and count batch calls, but no committed assertion directly checks acceptance criterion 18’s exactly-one interactive `run_mfdfa` call per analysis rerun or compares a full fixed result against the pre-refactor direct sequence. Reviewer probes verified both successfully:
  - fixed fGn, N=2048: arrays equal, `actual_result == expected_result`, configs equal, status `primary_prescribed`;
  - one preparation plus prescribed and manual assemblies: `run_calls_after_prepare_and_two_assemblies == 1`.
- **Problem:** The implementation is correct, but the most important refactor-specific regression is protected only by indirect coverage.
- **Root cause:** Existing AppTests were adapted to the staged functions without adding a call-count assertion or a direct old/new oracle.
- **Impact:** A future change could introduce a second interactive computation or alter assembly arguments without a focused failure, despite broader UI suites possibly catching some resulting changes.
- **Recommended correction:** Add a small pure staged-pipeline check to the existing harness: compare arrays/result/config with the direct sequence and count engine calls across multiple assemblies. Add an interactive AppTest call-count assertion around a single analysis rerun. Also cover invalid parameter tuples and the expected Hungarian `ValueError` path from `_validated_parameters`.
- **Regression test:** Use a fixed seed and the app grid from `validation/default_fit_band.app_mf`, not the different frozen-harness grid. Assert no additional engine call during assembly and no change to any result field.

## 4. Diagnostic Investigation

### R6: staged API and data flow

`PreparedAnalysis` at `utils/pipeline.py:18-28` contains `signal`, `mfdfa_parameters`, `lag_mf`, `dfa_mf`, `q_list`, `longest_run`, and `band_rule`, satisfying the corrected specification. `_validated_parameters` normalizes the requested iterable to a seven-item tuple and raises Hungarian `ValueError` for invalid shape.

`prepare_analysis` performs the original order: `run_mfdfa` → `longest_const_run` → `mf_band_rule`. `assemble_analysis` forwards the original signal, arrays, rule, mode, fit indices, robust settings, and parameter tuple to `rr.assemble_mfdfa_result`; it contains no engine call. `analyze_signal` uses `rr.PRESCRIBED_BAND_MODE` and returns `(lag_mf, dfa_mf, q_list, result)` as required.

### R7: purity and headless operation

`utils/pipeline.py` imports no Streamlit module and contains no plotting or `st.stop()` call. Its transitive `pages_logic` import is explicitly allowed. The module was successfully exercised in ordinary Python validation/reviewer processes without a Streamlit runtime.

### R9: interactive behavior preservation

Both branches in `pages/mf_dfa.py` prepare once, unpack the prepared arrays, call the unchanged `sidebar_fitting_rane_mf`, and assemble with the widget-selected mode and fit indices. The sidebar still computes/displays its band rule as before; this is inexpensive and does not duplicate MF-DFA.

The direct reviewer comparison used the original sequence independently:

`engine.run_mfdfa` → `pl.longest_const_run` → `pl.mf_band_rule` → `rr.assemble_mfdfa_result`.

The staged result was exactly equal, including configuration and `config_hash`. Existing results-UI checks for prescribed, manual, invalid-band, invalid-fit, cascade, shuffle, and rendering states also passed.

### R8: preflight checks

The implementation validates lowercase 64-character SHA-256, exactly one column, float conversion using the page’s semantics, finite values, and all `mfdfa_input_status` states. It catches the specified conversion exceptions and returns the converted one-dimensional signal only for eligible input. The only confirmed contract issue is the observation count on early failure paths, not eligibility or analysis input.

## 5. Architectural Observations

- The staged design is preferable to a one-shot interactive wrapper: it preserves the existing widget boundary while giving the batch a single composed entry point.
- Module-level access to `mfdfa_engine` and `utils.results` preserves the validation suite’s monkeypatch style and avoids duplicate analysis logic.
- Reusing the existing assembler ensures QC, configuration, sensitivity analysis, status flags, and q rows have one implementation.
- `PreparedAnalysis` is frozen as a container, which is appropriate; the functions do not mutate the original signal or parameter values.
- Preflight correctly performs conversion once for eligible files. Preserving actual observation counts on failure paths would improve its diagnostic value without changing the architecture.
- No engine, numerical algorithm, dependency, or protocol changes were needed for this refactor.

## 6. Testing and Verification

### Focused reviewer probes

| Probe | Result |
|---|---|
| Fixed fGn staged path vs pre-refactor direct sequence | **PASS**: all arrays equal; complete results equal; configs equal; `primary_prescribed`. |
| One preparation followed by two assemblies | **PASS**: exactly one `run_mfdfa` call. |
| Nonempty multi-column/nonnumeric/non-finite preflight frames | Eligibility correctly false; **Low defect confirmed**: each returned `n_observations=0` despite three rows. |
| `git diff --check` | **PASS**, no output. |

### Full feasible validation harness

All **18 feasible runnable validation scripts** were executed and passed:

1. `validation/band_rule.py`
2. `validation/cascade_pipeline.py`
3. `validation/default_fit_band.py` — optional real-series rows skipped because files are absent
4. `validation/export.py`
5. `validation/fgn_width_baseline.py`
6. `validation/fou_subtract_one.py`
7. `validation/hq_fit_quality.py`
8. `validation/iaaft_test.py`
9. `validation/negative_q_damage.py`
10. `validation/package_vs_ref.py`
11. `validation/protocol_check.py`
12. `validation/q_grid.py`
13. `validation/results_model.py`
14. `validation/results_ui.py`
15. `validation/shuffle_results.py`
16. `validation/snapshots.py`
17. `validation/surrogate_test.py`
18. `validation/batch.py`

`validation/iaaft_phase0.py` was not run under the established external-oracle waiver. No real participant data was used.

### Typecheck

| Command | Result |
|---|---|
| `.venv/bin/basedpyright utils/pipeline.py utils/batch.py utils/snapshots.py utils/csv_export.py utils/results_ui.py --level error` | **0 errors, 0 warnings, 0 notes**. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | Exit 1 with **13 errors**: 8 engine, 4 DFA page, and the remaining uppercase-`N` MF-DFA page error. The six expected direct-call errors disappeared; no unexpected errors appeared. |

Existing Streamlit deprecation/context warnings appeared during AppTests; they did not cause validation failures. No new numerical failure was observed.

## 7. Recommended Action Order

1. **Preserve actual observation counts in preflight failure results** and add focused assertions for nonempty rejected frames.
2. **Add the direct-equivalence and call-count regressions** to the committed harness, including an interactive one-call assertion.
3. **Accept Sub-feature 1** based on the verified numerical equality, staged API, interactive behavior, preflight eligibility, full harness, and typechecks. No pipeline redesign is needed.
4. Review the next sub-feature independently; this report does not accept the batch runner or safety guards.

## 8. Remaining Uncertainties

- Browser visuals were not inspected; AppTests and pure probes covered behavior and state.
- The review verified prescribed and manual assembly paths, while the exact invalid-input message coverage for every possible upstream MFDFA-package exception remains dependent on the existing engine/package. No new message regression was found.
- Later batch ordering, execution signatures, and thesis safety behavior remain outside this acceptance assessment.
