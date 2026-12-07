# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-07.
- **Scope:** Follow-up review of Sub-feature 1, “Shared MF-DFA result model and sensitivity analysis,” against `feature.md:99-161` and the two findings in `docs/reviews/2026-12-07-mfdfa-result-model.md`.
- **Git state:** Branch `main`, HEAD `2c57d249f5c5eeed03d73e356c3cb21b4746d258`, one commit ahead of `origin/main`. No tracked working-tree modifications. Untracked files are `utils/results.py`, `validation/results_model.py`, and the earlier review report.
- **Files inspected:** Current complete versions of `utils/results.py` and `validation/results_model.py`; the earlier review; `feature.md`; `docs/references/data-processing.md`; and the existing engine, page, band-state, and validation helpers used by the implementation.
- **Changes since the earlier review:** The QC run decomposition was replaced, status assignment now requires confirmatory state for `primary_prescribed`, and focused regression checks were added for both findings.
- **Change control:** This review changed no implementation, existing documentation, configuration, dependency, protocol, or data file. Only this follow-up report was added; the earlier report remains unchanged.

## 2. Executive Summary

**Sub-feature 1 now meets the reviewed requirements and is recommended for acceptance.** Both previously confirmed defects are corrected with minimal, targeted changes, and no new in-scope correctness defect was found.

The implementation is a sound foundation for the later UI and export sub-features:

- it reuses the existing MF-DFA engine calculations instead of duplicating their mathematics;
- it keeps primary, manual, invalid-band, and invalid-fit states distinct;
- it calculates sensitivity independently without blocking a valid primary result;
- it records the effective grids, exact exclusive band geometry, QC, robust settings, and deterministic configuration hash;
- it emits active and sensitivity q-rows from the same fitted arrays;
- it preserves the failed-band no-fit contract; and
- it remains appropriately limited to pure result assembly, with no premature UI, persistence, surrogate, or CSV work.

Verification is green for the scoped checks: `validation/results_model.py` passes all 37 executed checks, an independent seeded QC comparison passes 207 cases, four relevant existing numerical scripts pass, and typecheck remains at the documented 19-error baseline with no new errors.

## 3. Findings

### Previous QC finding is resolved

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `utils/results.py:64-107`; regression coverage at `validation/results_model.py:306-352`.
- **Evidence:** `_const_run_lengths` now tracks a shared `run_value` and increments `run_length` only while the next value is exactly equal. At each run boundary it updates the zero or nonzero maximum according to that shared value. `signal_qc` uses these values for `longest_zero_run` and `longest_nonzero_const_run`, while retaining `pl.longest_const_run` for the overall value.
- **Previous failure reproduced in the earlier review:** `[1,2,3,0,4,4,0,5,6,7,8]` incorrectly returned nonzero constant run `4` and overall constant run `2`.
- **Current result:** The committed regression check requires and obtains zero run `1`, nonzero constant run `2`, and overall constant run `2`. Additional checks cover all-zero, all-equal-nonzero, changing-nonzero, isolated-value, and empty inputs, including `longest_const_run == max(longest_zero_run, longest_nonzero_const_run)`.
- **Independent verification:** A separate reviewer-written reference loop was compared against `signal_qc` on 207 deterministic cases (seed `20261207`), including empty, monotonically changing, and seeded random arrays. Every zero/nonzero run pair and overall maximum matched.
- **Impact:** The earlier incorrect QC export risk is closed. No further correction is recommended for this finding.

### Previous primary-status finding is resolved

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `utils/results.py:393-404`; regression coverage at `validation/results_model.py:212-224`.
- **Evidence:** `primary_prescribed` is now assigned only when both `band_mode == PRESCRIBED_BAND_MODE` and `display["confirmatory"]` are true. Other valid active bands receive `manual_exploratory`; invalid rule and invalid fit retain their earlier precedence.
- **Current behavior:** The new prescribed-mode/non-primary-band check obtains `analysis_status == "manual_exploratory"`, `is_prespecified_band == 1`, `active_band_matches_primary == False`, `primary_analysis_eligible == False`, a fittable active result, and no sensitivity analysis.
- **Compatibility:** Exact prescribed primary input remains `primary_prescribed`. A different manual band remains exploratory and ineligible. Manual mode on primary-equal indices remains `manual_exploratory`, with numerical eligibility following the active band and no sensitivity analysis, as required by the existing specification and tests.
- **Impact:** The shared result representation no longer assigns a contradictory primary status. No further correction is recommended for this finding.

### No remaining implementation defects identified

- **Severity:** Informational
- **Confidence:** Confirmed within the reviewed scope
- **Location:** `utils/results.py`; `validation/results_model.py`.
- **Assessment:** The acceptance checks for engine equivalence, derived metrics, band geometry, non-blocking sensitivity, invalid states, and detailed q-rows remain satisfied after the fixes. The two new regressions address the specific gaps that allowed the earlier defects to pass.
- **Limit:** This is not a claim that arbitrary malformed arrays outside the app pipeline are supported; the review concerns the specified app-grid/result-assembly contract.

## 4. Diagnostic Investigation

### QC closure

The earlier root cause was a predicate run over `value != 0`, which measured consecutive nonzero positions rather than equality runs. The replacement implementation explicitly tracks equality-run boundaries. The old counterexample, focused edge cases, and an independent randomized reference comparison now agree with `docs/references/data-processing.md:108-115`.

### Status closure

The earlier root cause was use of the mode string without checking whether the active indices were confirmatory. The corrected branch combines prescribed mode with `display["confirmatory"]`. The prior counterexample is now represented as exploratory, while the independent mode and eligibility fields retain their specified meanings. Sensitivity remains gated on `analysis_status == "primary_prescribed"` and confirmatory state at `utils/results.py:461-495`, so exploratory overrides still cannot acquire sensitivity output.

No unresolved root cause or additional diagnostic hypothesis remains for the two reported defects.

## 5. Architectural Observations

- The fixes preserve the intended architecture: `utils/results.py` is the shared assembler, existing pure band helpers remain authoritative, and `mfdfa_engine.py` supplies all numerical estimates.
- `_fit_metrics` continues to provide one common path for active and sensitivity calculations. This avoids divergent primary/sensitivity formulas and supports the later requirement that UI and CSV consume the same representation.
- Recreating the robust inclusion mask at `utils/results.py:150-161` remains consistent with `mfdfa_engine.py:148-155`; it is needed for q-row inclusion flags because the frozen engine does not return the mask.
- The implementation does not modify `pages/mf_dfa.py`, `utils/pages_logic.py`, the engine, protocol, dependencies, or analysis parameters.
- No further abstraction or refactor is warranted for acceptance. Later sub-features should consume this assembler rather than adding parallel calculations.

## 6. Testing and Verification

### Commands and results

| Command / probe | Result |
|---|---|
| `.venv/bin/python validation/results_model.py` | **PASS**, all 37 executed checks. The four QC cases run through one loop, so the source contains 34 `c.ok` call sites but executes 37 checks. |
| Independent seeded QC reference comparison | **PASS**, 207 cases, seed `20261207`; zero/nonzero runs and the overall maximum matched an independently written run-boundary loop. |
| `.venv/bin/python validation/default_fit_band.py` | **PASS**. App primary band and DFA/fGn checks passed. Optional real-series sections were skipped because the referenced files were absent. |
| `.venv/bin/python validation/q_grid.py` | **PASS**, including 99 effective default q-values and matrix/q alignment. |
| `.venv/bin/python validation/hq_fit_quality.py` | **PASS**, including controlled NaN R² behavior. |
| `.venv/bin/python validation/cascade_pipeline.py` | **PASS**. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | **19 errors**, all in the pre-existing engine/DFA/MF-DFA locations; no new errors in the new implementation or validation files. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/` | Exit 1 with **19 errors, 2055 warnings**. The error count remains at the documented baseline; warning count is not an acceptance failure under `feature.md`, which requires no new errors. |
| `git diff HEAD -- mfdfa_engine.py validation/iaaft_protocol.json requirements.txt pages/mf_dfa.py utils/pages_logic.py` | No output; engine, protocol, dependencies, page, and shared UI helpers remain unchanged. |

### Requirements verified

- Raw and robust values equal direct engine calls on the seeded app-grid cascade.
- Left/right widths, asymmetry, nearest-q h(2), minimum finite R², all-NaN R² handling, and robust-q ranges follow their definitions.
- Active/prescribed bands use exclusive ends, `lag_mf[fit_end - 1]`, correct point counts, and log10-decade spans.
- Sensitivity success, unavailable, and invalid-fit states leave primary eligibility and active results intact.
- Prescribed, prescribed-override, manual, manual-primary-equal, invalid-band, and invalid-fit states have consistent status/eligibility behavior.
- Failed rules do not call `compute_hq` and retain empty estimates and q-rows.
- Detailed active and sensitivity q-rows are generated from the fitted arrays.
- Identical inputs produce identical configuration hashes; tested band changes alter the hash.

### Tests not run

- The complete standing validation harness was not rerun. Surrogate/IAAFT checks are not necessary to verify this pure additive result-model correction because neither the engine nor protocol changed. The same four relevant existing numerical scripts as in the initial review were rerun successfully.
- No AppTest or browser/UI probe was run; Sub-feature 1 excludes UI work and no UI file changed.
- No participant-series numerical result was produced because the optional real-series files referenced by `default_fit_band.py` were absent.

## 7. Recommended Action Order

1. **Accept Sub-feature 1** based on the corrected implementation and the verification recorded here.
2. Record the sub-feature’s actual status/verification through the project’s normal workflow; do not mark the overall five-part feature complete.
3. Start Sub-feature 2 only with its own explicit implementation approval. Its UI should consume `assemble_mfdfa_result` rather than recalculate metrics.
4. Keep the current regression checks with the implementation and preserve the unchanged engine, protocol, band rule, and numerical parameters.

## 8. Remaining Uncertainties

- Real participant-series behavior was not numerically exercised because the optional local files were absent; seeded app-grid and controlled fixtures passed.
- The complete surrogate/IAAFT harness was not rerun, so this follow-up makes no new claim about those scripts. Their code and protocol are unchanged in the reviewed state.
- UI rendering and export serialization remain unverified because they belong to later sub-features and are not implemented here.
- The implementation and validation files are still untracked, and `feature.md` still contains the original “Not started” status. These are workflow/repository-state observations, not code defects.
