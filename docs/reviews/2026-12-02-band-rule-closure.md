# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-02.
- **Scope:** The complete uncommitted MF-DFA pre-specified fit-band feature and its post-review closure, assessed against `feature.md` R1–R18.
- **Working-tree state:** `main`, HEAD `513c3045dac7c3b32aa19663a7799f042f4efaad`; no staged changes. Modified: `README.md`, `feature.md`, `pages/mf_dfa.py`, `utils/pages_logic.py`, `validation/default_fit_band.py`, `validation/iaaft_test.py`. Untracked: `validation/band_rule.py`, `docs/results/2026-12-02-band-rule.md`, and the two earlier band-rule review reports.
- **Files inspected:** All changed implementation and harness files, `feature.md`, `architecture.md`, `plan.md`, `docs/results/2026-12-02-band-rule.md`, and the prior review reports.
- **Method:** Diff/code inspection, Streamlit AppTest traces, helper and compatibility scripts, the full standing harness, typecheck, and the previously attempted Phase 0 rerun at the same working-tree state.
- **Change control:** No source, existing documentation, configuration, dependency, or protocol file was changed by this review. This is a separate closure report; earlier reports remain unchanged.

## 2. Executive Summary

**The implementation meets the approved feature specification and is ready for acceptance with the recorded owner-approved waiver.** No remaining in-scope defect was found.

The previously reported failed-band defect is fixed: `N = 16`, `N = 39`, and `N = 200` render only raw F(s) curves and make zero calls to `compute_hq` and the engine fitted-line plot. Valid primary and manual bands retain full fitted output, and the surrogate test continues to receive the same active band as the observed width. Short and empty inputs stop safely. `default_fit_band.py` now measures the actual `mf_band_rule` primary band.

Verification is green for the feasible harness: `band_rule.py` passes all 49 checks, `default_fit_band.py` passes, all 11 standing scripts pass, and typecheck remains at the 19-error baseline. `validation/iaaft_test.py` now passes with the owner-approved `abs_tol=1e-11` comparison; full-precision values and behavioral/diagnostic assertions remain in place.

The Phase 0 waiver is recorded explicitly in `docs/results/2026-12-02-band-rule.md`. Experiments 3–6 are not rerun because the external NoLiTSA oracle fixtures are unavailable; the completed 2026-11-23 record remains the evidence and is not reinterpreted. No engine, protocol, architecture, or dependency changes were made.

## 3. Findings

### No remaining implementation defects identified

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `pages/mf_dfa.py:55-70` and `pages/mf_dfa.py:149-164`; `utils/pages_logic.py:127-153`; `utils/pages_logic.py:709-728`.
- **Evidence:** The display-state helper now distinguishes `can_show_curves`, `can_fit`, and `can_show_full`. Both page branches use `can_fit` to gate `compute_hq`. The failed-band path instead calls `exploratory_fluctuation_plot`, which draws raw F(s) markers with q labels only.
- **Assessment:** This matches R16: failed bands are not fitted, valid primary/manual paths retain full output, and invalid slices show a warning without fit overlays. `can_show_fluctuation` remains as a backward-compatible alias and does not alter behavior.
- **Impact:** The earlier minimum-band guard violation is closed without modifying the frozen engine.

### Approved verification changes are recorded and do not introduce a defect

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `validation/iaaft_test.py:53-76`, `166-191`; `docs/results/2026-12-02-band-rule.md:140-157`.
- **Evidence:** The IAAFT assertions now compare the six statistics with `PIN_ABS_TOL = 1e-11`. Current runs pass with maximum observed differences of `4.004e-12` for fGn and `1.008e-13` for cascade. The results record also contains the owner-approved Phase 0 waiver.
- **Assessment:** The tolerance change is explicit, justified as an environment-sensitivity/test-robustness change, and leaves the engine and protocol unchanged. The old full-precision values and all behavioral/diagnostic assertions remain. This is a deliberate approved change, not a hidden test relaxation.
- **Impact:** The standing harness is green again. The results record does not claim that a complete Phase 0 rerun passed; experiments 3–6 remain waived.

## 4. Diagnostic Investigation

### Failed primary band

- **Execution path:** A failed rule sets `rule_available = False`. If the fit slice is nevertheless numerically valid, `can_show_curves = True`, `can_fit = False`, and `can_show_full = False`. The page calls `exploratory_fluctuation_plot` and never enters the `compute_hq` or spectrum path.
- **Observed trace:** For `N = 16`, `N = 39`, and `N = 200`, both `compute_hq` and the engine `plot_fluctuation_mf` call counters were empty; the F(s) subheader remained visible and no spectrum statistics appeared.
- **Normal-path contrast:** `N = 714` called `compute_hq` and the fitted-line plot with `(7, 57)` and displayed the full result. The manual surrogate probe passed `(8, 57)` to the stubbed `shuffled_surrogate_test`, and the failed `N = 200` trigger made no call and was cleared.
- **Conclusion:** R11/R16 now holds. The earlier `N = 200` fitted-line/R² defect is resolved.

### Short-input and compatibility paths

- `N = 0`: Hungarian error, no exception, and no parameter widgets or MF-DFA computation.
- `N = 12` and `N = 15`: short-input warning and safe stop before widgets/computation.
- `N = 16` and `N = 39`: legal widget defaults, warnings, and F(s)-only exploration.
- `N = 200`: F(s)-only exploration with no fit or surrogate.
- `N = 714`: normal primary band and full output.
- Cascade demo: normal `s = 10 → 466` primary band and full output.
- `default_fit_band.py`: legacy `fit_start = 0` control is blocked, the app primary band passes the gate, and the DFA checks remain intact.
- Two real-series compatibility rows were skipped because the referenced local files were absent; no real-data numerical claim is made.

### Results-record consistency

The results record now contains:

- the correct 49-check `band_rule.py` result;
- the actual app-grid band `(7, 60)` and `N/4` cap of 90;
- the no-fit AppTest trace and normal-path trace;
- the IAAFT `1e-11` tolerance decision and observed maximum differences;
- the exact owner-approved Phase 0 waiver and explicit statement that no full rerun is claimed;
- the 11/11 standing-harness result and the unchanged 19-error typecheck baseline.

No stale “all scripts pass” claim remains for Phase 0.

## 5. Architectural Observations

- The no-fit renderer is additive UI presentation in `utils/pages_logic.py`; the frozen engine was not edited, and its plotting and surrogate behavior remain unchanged.
- The display-state separation now correctly distinguishes raw curve rendering from fitting and from full result reporting.
- The compatibility harness consumes the actual `mf_band_rule`, avoiding the earlier duplicated, stale band policy.
- The IAAFT change is confined to validation assertions. The tolerance is explicit rather than silently weakening the frozen engine’s provenance.
- No architectural document or dependency update is required for this feature.

## 6. Testing and Verification

### Commands and results

| Command | Result |
|---|---|
| `.venv/bin/python validation/band_rule.py` | **PASS**, all 49 checks. |
| `.venv/bin/python validation/default_fit_band.py` | **PASS**; real-series rows skipped because files were absent. |
| `.venv/bin/python validation/q_grid.py` | **PASS**. |
| `.venv/bin/python validation/package_vs_ref.py` | **PASS**, maximum relative error `1.942e-16`. |
| `.venv/bin/python validation/fgn_width_baseline.py` | **PASS**. |
| `.venv/bin/python validation/cascade_pipeline.py` | **PASS**. |
| `.venv/bin/python validation/negative_q_damage.py` | **PASS**. |
| `.venv/bin/python validation/surrogate_test.py` | **PASS**. |
| `.venv/bin/python validation/protocol_check.py` | **PASS**; protocol hash unchanged. |
| `.venv/bin/python validation/fou_subtract_one.py` | **PASS**. |
| `.venv/bin/python validation/hq_fit_quality.py` | **PASS**. |
| `.venv/bin/python validation/iaaft_test.py` | **PASS**; tolerance `1e-11`, all behavioral/diagnostic checks retained. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | **19 errors**, exit 1, matching the baseline: 8 engine, 4 DFA page, 7 MF-DFA page. |
| `git diff --check` | **PASS**. |
| `git diff -- mfdfa_engine.py validation/iaaft_protocol.json architecture.md requirements.txt` | No output; frozen files and dependencies unchanged. |

### UI verification

Focused AppTest probes confirmed:

- failed `N = 16`, `N = 39`, and `N = 200` bands: no `compute_hq`, no fitted-line engine call, no R², F(s) remains visible, and no spectrum statistics or surrogate call;
- `N = 714`: fitted `compute_hq`/plot path remains active with `(7, 57)` and full output;
- manual `(8, 57)`: the active band reaches the surrogate stub exactly;
- failed `N = 200`: surrogate trigger is cleared and no engine call occurs;
- `N = 0`, `N = 12`, and `N = 15`: safe short/empty handling with no uncaught exceptions;
- cascade: primary `s = 10 → 466`, sensitivity `s = 10 → 157`, and full output.

The probes inspect rendered elements and selected calls, not a visual browser session. The numerical UI surrogate test was not run end-to-end in this review; its active-band consistency was verified by the instrumented stub and code path inspection.

## 7. Recommended Action Order

1. **No further implementation correction is required for R1–R18.** The previously reported no-fit defect is fixed, and the feasible verification is green.
2. **Accept the feature only with the recorded owner-approved Phase 0 waiver.** Do not describe Phase 0 as rerun or as all experiments passing.
3. **Keep the IAAFT tolerance decision documented.** Future reviewers should distinguish the approved tolerance-based comparison from the old byte-identical assertion.
4. **Use the separate next-feature workflow for UI results and CSV export.** Do not expand the current feature to include the deferred result panels and download schema.

## 8. Remaining Uncertainties

- No visual/browser inspection was performed, and the actual upload-page navigation flow was not exercised; AppTest injected the file and analysis state directly.
- The two expected local real-series compatibility files were absent, so the real-data compatibility branch was not numerically exercised.
- The original environment that produced the exact IAAFT byte pins was not available for comparison. The approved tolerance is an explicit owner decision rather than a proven independent explanation of the last-bit differences.
- Phase 0 experiments 3–6 remain unverified in the current environment because the external oracle fixture `fGn_d0.npy` is absent. The owner-approved waiver records this limitation; it is not a passing Phase 0 result.
