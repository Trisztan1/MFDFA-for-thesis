# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-07.
- **Scope:** Sub-feature 1, “Shared MF-DFA result model and sensitivity analysis,” as specified in `feature.md:99-161`. Later UI, surrogate-lifecycle, snapshot, and CSV sub-features were not reviewed.
- **Git state:** Branch `main`, HEAD `2c57d249f5c5eeed03d73e356c3cb21b4746d258` (`docs: plan MF-DFA results UI and CSV export`), one commit ahead of `origin/main`. There are no tracked working-tree modifications. The implementation consists of two untracked files: `utils/results.py` and `validation/results_model.py`.
- **Files inspected:** Both new files; `feature.md`; `architecture.md`; `plan.md`; `mfdfa_engine.py`; `pages/mf_dfa.py`; `utils/pages_logic.py`; `validation/_common.py`; `validation/default_fit_band.py`; `docs/references/data-processing.md`; and the accepted band-rule closure report.
- **Relevant requirements:** Result status/eligibility, raw and robust metrics, h(2), fit quality, QC and band provenance, non-blocking sensitivity analysis, detailed q-rows, failed-band no-fit behavior, purity, and automated numerical checks.
- **Change control:** This review changed no implementation, existing documentation, configuration, dependency, protocol, or data file. Only this report was added.

## 2. Executive Summary

**Sub-feature 1 is not ready for acceptance: two confirmed correctness defects remain.** The main numerical assembly is otherwise well aligned with the specification. The implementation reuses the existing engine functions, uses the interactive app-grid fixture, records effective q/lag counts and exclusive band endpoints, preserves primary eligibility when sensitivity is unavailable or invalid, emits aligned active/sensitivity q-rows, and prevents `compute_hq` on failed bands.

The two defects are:

1. `longest_nonzero_const_run` measures consecutive nonzero observations rather than consecutive equal nonzero observations. This violates the documented QC definition and can even make the nonzero-run value exceed `longest_const_run`.
2. A valid non-primary active band passed with prescribed mode is labelled `primary_prescribed`, despite `active_band_matches_primary=False` and `primary_analysis_eligible=False`. The current sidebar does not normally create this state, but the shared assembler accepts it and produces a contradictory canonical status.

The new `validation/results_model.py` passes all 31 checks, but its QC fixture accidentally gives the same value for the correct and incorrect definitions, and it lacks the prescribed-mode/non-primary-band case. Four relevant existing numerical scripts pass. Typecheck remains at the documented 19-error baseline with no new errors.

## 3. Findings

### `longest_nonzero_const_run` counts nonzero positions, not constant nonzero runs

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `utils/results.py:64-74` and `utils/results.py:77-93`, especially line 91; insufficient regression fixture at `validation/results_model.py:292-302`.
- **Evidence:** `_longest_run_where(arr, nonzero=True)` increments its counter for every value satisfying `value != 0.0`; it never compares adjacent values. `signal_qc` uses that helper for `longest_nonzero_const_run`. The project’s authoritative definition in `docs/references/data-processing.md:108-115` requires the longest run of exactly equal values whose value is nonzero and states `longest_const_run == max(longest_zero_run, longest_nonzero_const_run)`.
- **Reproduction:** Executing `signal_qc(np.array([1., 2., 3., 0., 4., 4., 0., 5., 6., 7., 8.]))` returned:
  ```text
  {'n_observations': 11, 'zero_pct': 18.181818181818183,
   'longest_zero_run': 1, 'longest_nonzero_const_run': 4,
   'longest_const_run': 2}
  ```
  The correct nonzero constant-run length is `2` (the two consecutive `4` values). The final nonzero sequence `5,6,7,8` is not constant. The returned `4 > longest_const_run == 2` also violates the documented identity.
- **Problem:** The assembled QC record misreports a required field.
- **Root cause:** A generic run helper was implemented as a predicate run (`!= 0`) and reused for a different concept (an equality run restricted to nonzero values). The validation fixture `[0,0,1,1,1,0,2,2,0,0,0]` has its longest nonzero sequence and longest nonzero constant sequence both equal to three, so it cannot distinguish the definitions.
- **Impact:** Result records and later CSV exports can contain materially incorrect input QC. This field does not currently drive the band rule, which uses the separately correct `pl.longest_const_run`, so primary width calculations are not directly altered by this defect.
- **Recommended correction:** Calculate lengths of equality runs (`x[i] == x[i-1]`) and consider only runs whose shared value is nonzero. Keep `longest_zero_run` and `longest_const_run` consistent with that same run decomposition. Do not infer the nonzero value by subtracting the zero-run length from the overall run length.
- **Regression test:** Add the reproduction above and assert `longest_nonzero_const_run == 2`, `longest_zero_run == 1`, and `longest_const_run == 2`. Also assert the documented identity `longest_const_run == max(longest_zero_run, longest_nonzero_const_run)` on mixed inputs where a changing nonzero sequence is longer than any constant run. Retain cases for empty, all-zero, all-nonzero-constant, and isolated nonzero values.

### Prescribed mode can label a non-primary active band as `primary_prescribed`

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `utils/results.py:372-390`; sensitivity gating at `utils/results.py:447-448`. Existing status tests at `validation/results_model.py:212-234` cover manual bands but not this combination.
- **Evidence:** The status branch selects `primary_prescribed` whenever the fit is valid and `band_mode == PRESCRIBED_BAND_MODE`; it does not require `display["active_is_primary"]` or `display["confirmatory"]`. A focused controlled-array call with prescribed mode, primary indices `[1,6)`, and active override `[1,5)` returned:
  ```text
  {'analysis_status': 'primary_prescribed',
   'is_prespecified_band': 1,
   'active_band_matches_primary': False,
   'primary_analysis_eligible': False,
   'sensitivity_status': 'not_available'}
  ```
- **Problem:** The canonical status says the active result is the prescribed primary analysis when the active band is not the primary band. This conflicts with the active-band meaning of the status values and with the specification’s separation of primary and exploratory results.
- **Root cause:** `analysis_status` is derived from the widget-mode string alone after validity checks, while primary eligibility is correctly derived from the active band through `mf_band_display_state`. The two derivations can therefore disagree.
- **Impact:** Downstream UI/export code that consumes `analysis_status` can mislabel an exploratory band as primary. `primary_analysis_eligible=False` prevents primary inclusion if consumers use that flag correctly, and the current sidebar keeps prescribed mode on the primary indices, so the present UI path is not shown to trigger the defect. Nevertheless, the pure shared assembler exposes the invalid representation to all later sub-features.
- **Recommended correction:** After the invalid-band and invalid-fit branches, assign `primary_prescribed` only when prescribed mode is selected **and** the display state is confirmatory (rule available, active indices exactly primary, valid fit). Assign `manual_exploratory` to other valid active-band states. Preserve the specified independent fields: `is_prespecified_band` continues to describe the selected mode, and `primary_analysis_eligible` continues to follow rule availability + exact active primary band + valid fit. This also preserves the existing intended behavior that manual mode on primary-equal indices remains `manual_exploratory` and creates no sensitivity analysis.
- **Regression test:** Assemble a valid result in prescribed mode with `fit_start`/`fit_end` differing from the primary indices. Assert `analysis_status == "manual_exploratory"`, `is_prespecified_band == 1`, `active_band_matches_primary == False`, `primary_analysis_eligible == False`, and `sensitivity_status == "not_available"`. Retain tests for an exact prescribed primary, a different manual band, and manual mode on primary-equal indices.

## 4. Diagnostic Investigation

### QC discrepancy

- **Observed behavior:** A changing sequence of nonzero values increases `longest_nonzero_const_run` even when no adjacent values are equal.
- **Expected behavior:** Only consecutive rows with exactly equal, nonzero values contribute to this field; the overall longest constant run must be the maximum of the zero and nonzero constant-run lengths.
- **Execution path:** `assemble_mfdfa_result` → `signal_qc` → `_longest_run_where(arr, nonzero=True)` at `utils/results.py:91`.
- **Confirmed root cause:** The helper tests only whether each individual value is nonzero. It has no adjacency/equality test. The validation fixture coincidentally satisfies both the wrong and correct definitions with a result of three.
- **Needed evidence:** None; direct execution and the authoritative QC definition establish the defect.

### Contradictory primary status

- **Observed behavior:** Prescribed mode plus a valid non-primary active band yields `primary_prescribed` while both primary-related boolean indicators deny a primary match/eligibility.
- **Expected behavior:** Only an exact, valid prescribed primary active band receives `primary_prescribed`; a valid non-primary active band is exploratory.
- **Execution path:** `assemble_mfdfa_result` computes `display = pl.mf_band_display_state(...)` at `utils/results.py:376`, but the final valid-status branch at lines 388-390 checks only `band_mode`.
- **Confirmed root cause:** Mode and active-band state are not combined when assigning the status. The existing sensitivity branch correctly requires confirmatory state, which is why the reproduced record also has no sensitivity result.
- **Current-path limitation:** `utils/pages_logic.py:635-674` fixes indices to the primary band outside manual mode, so ordinary current sidebar use does not create this state. The defect is in the shared model’s accepted input domain and must be corrected before later consumers rely on its status.

## 5. Architectural Observations

- The new module follows the requested separation: result assembly is in `utils/results.py`, while `pages/mf_dfa.py`, the engine, and `utils/pages_logic.py` remain unchanged. No second MF-DFA pipeline was introduced.
- `_fit_metrics` consistently routes active and sensitivity calculations through `compute_hq`, `spectrum`, `spectrum_stats`, and `spectrum_width_robust`; it does not reimplement those numerical methods.
- Recreating the robust inclusion mask in `utils/results.py:136-147` matches the current engine implementation at `mfdfa_engine.py:148-155` and is necessary for `included_in_robust_width`, because the frozen engine does not return its mask.
- Failed-band behavior is correctly gated through the existing `mf_band_display_state`; the focused test proves `compute_hq` is not called for a failed rule.
- No architectural defect beyond the two findings was identified. UI integration, persistence, and serialization remain appropriately absent from this sub-feature.

## 6. Testing and Verification

### Commands and results

| Command / probe | Result |
|---|---|
| `.venv/bin/python validation/results_model.py` | **PASS**, all 31 checks. The suite does not detect either finding for the reasons documented above. |
| `.venv/bin/python validation/default_fit_band.py` | **PASS**. App primary band and DFA/fGn checks passed. Both optional real-series sections were skipped because the referenced files were absent. |
| `.venv/bin/python validation/q_grid.py` | **PASS**, including 99 effective default q-values and `dfa_mf` column alignment. |
| `.venv/bin/python validation/hq_fit_quality.py` | **PASS**, including controlled all-NaN R² behavior. |
| `.venv/bin/python validation/cascade_pipeline.py` | **PASS**. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/` | Exit 1 with **19 errors, 2051 warnings**. The error count matches the documented baseline. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | **19 errors**: 8 in `mfdfa_engine.py`, 4 in `pages/dfa.py`, and 7 in `pages/mf_dfa.py`; no new errors in the new files. |
| `git diff HEAD -- mfdfa_engine.py validation/iaaft_protocol.json requirements.txt pages/mf_dfa.py utils/pages_logic.py` | No output; the frozen engine/protocol, dependencies, page, and shared UI helpers are unchanged. |
| Direct mixed-nonzero QC probe | Reproduced Finding 1: nonzero constant run `4`, overall constant run `2`; correct nonzero value is `2`. |
| Controlled prescribed-mode/non-primary-band probe | Reproduced Finding 2: `primary_prescribed` with primary match and eligibility both false. |

### Areas verified as correct

- Direct engine equivalence for raw and robust widths on the app-grid cascade fixture.
- Left/right/asymmetry identities, nearest-q h(2), finite-minimum R² and all-NaN R² handling.
- Effective q count, exclusive fit-end scale, point count, and log10-decade span.
- Sensitivity success, unavailable, and invalid-fit states without loss of primary eligibility or active q-rows.
- Manual-band behavior, failed-band empty estimates/no-fit guard, and invalid-fit empty estimates.
- Deterministic configuration hashes for repeated identical inputs and changed hashes for tested band changes.

### Tests not run

- The complete standing validation harness was not run; surrogate/IAAFT scripts were unnecessary for this pure, additive result-model review because the engine and protocol have no diff. Relevant app-grid, q-grid, fit-quality, and cascade numerical checks were run instead.
- No AppTest or browser/UI probe was run. Sub-feature 1 explicitly excludes new Streamlit layout, and no UI file changed.
- No real participant-series numerical result was produced; the optional real-series files referenced by `default_fit_band.py` were absent.

## 7. Recommended Action Order

1. **Correct the nonzero constant-run calculation** and add discriminating QC fixtures, including the documented max-run identity.
2. **Make `analysis_status` depend on both mode and confirmatory active-band state**, then add the prescribed-mode/non-primary-band regression case.
3. **Rerun `validation/results_model.py`**, the four relevant existing scripts listed above, and the project typecheck. Confirm the two new regression cases fail on the pre-correction implementation and pass afterward.
4. **Review Sub-feature 1 again before starting Sub-feature 2.** Keep the engine, frozen protocol, current page gates, and numerical parameters unchanged.

## 8. Remaining Uncertainties

- The numerical review relied on the seeded cascade and controlled arrays; absent local participant files prevented real-series result checks.
- The prescribed/non-primary status defect is confirmed at the pure-helper API level, but it was not claimed to be reachable through the current prescribed-mode sidebar; that path fixes the active indices to the primary band.
- The full surrogate/IAAFT harness was not rerun, so this report makes no new claim about those scripts. Their implementation and protocol were unchanged in the reviewed diff.
- `feature.md:101` still says “Not started” and the two implementation files remain untracked. This records repository/workflow state, not an additional code-quality finding.
