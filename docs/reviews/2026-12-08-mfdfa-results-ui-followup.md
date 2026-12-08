# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-08.
- **Scope:** Follow-up review of all Sub-feature 2 changes against `feature.md:165-209` and the three findings in `docs/reviews/2026-12-08-mfdfa-results-ui.md`.
- **Git state:** Branch `main`, HEAD `1facc6c473dc61e601a0d1fdfa643823e765dde9`, two commits ahead of `origin/main`. No staged changes.
- **Current changed/new implementation files inspected in full:**
  - `pages/mf_dfa.py` — shared assembler integration and legacy numeric boundaries in both branches.
  - `utils/results.py` — existing shared model plus cascade-reference enrichment.
  - `utils/results_ui.py` — metadata, legacy adapters, plotting-array reconstruction, and all result rendering.
  - `validation/results_ui.py` — metadata/theory checks and expanded focused AppTest coverage.
- **Related material inspected:** The initial Sub-feature 2 review, Sub-feature 1 reports, `feature.md`, `utils/pages_logic.py`, `mfdfa_engine.py`, and the relevant validation fixtures.
- **Frozen files:** `mfdfa_engine.py`, `validation/iaaft_protocol.json`, `requirements.txt`, and `utils/pages_logic.py` have no working-tree diff.
- **Change control:** This review changed no implementation, existing documentation, configuration, dependency, protocol, or data file. Only this follow-up report was added; the initial report remains unchanged.

## 2. Executive Summary

**Sub-feature 2 is ready for acceptance.** All three previously confirmed defects are corrected with small, targeted changes and dedicated regression checks. No new in-scope correctness defect was found in the complete current diff.

The implementation now has a sound shared-data flow:

- both cascade and upload branches assemble results through `assemble_mfdfa_result`;
- displayed metrics and plotting arrays come from that shared representation;
- unavailable estimates remain `None` in the shared object but are converted to `np.nan` only at legacy numeric interfaces;
- manual-mode messaging distinguishes primary-equal geometry from a different active band;
- sensitivity text distinguishes manual exploration from a valid primary with unavailable sensitivity;
- cascade theory uses the empirical finite q-grid and existing engine calculations; and
- metadata validation, failed-band behavior, detailed q-rows, QC, and configuration rendering remain intact.

Verification is green for the scoped requirements: `validation/results_ui.py` passes all 25 checks, `validation/results_model.py` passes all 37 checks, all selected existing numerical scripts pass, and typecheck remains at the documented 19-error baseline. Unstubbed synthetic upload/cascade smoke tests and an additional cascade empty-robust-mask AppTest complete without exceptions.

## 3. Findings

### Previous empty-robust-mask `TypeError` is resolved

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `utils/results_ui.py:99-119`; `pages/mf_dfa.py:84-100` and `pages/mf_dfa.py:182-204`; regressions at `validation/results_ui.py:257-275`.
- **Evidence:** `nan_if_missing` converts only `None` to `np.nan`. `legacy_spectrum_args` applies it to every raw/robust width, range, peak, and asymmetry argument. The cascade branch also applies it to legacy theoretical widths, and the upload surrogate receives `nan_if_missing(result["delta_alpha_robust"])`.
- **Current behavior:** The controlled valid fit with `robust_q_count == 0` and `delta_alpha_robust is None` renders without an exception. The shared robust metric remains `—`; it is not replaced with a fabricated zero or NaN in the result object. Triggering the surrogate produces the existing Hungarian non-finite-width warning without an uncaught exception.
- **Additional cascade verification:** A separate generated-cascade AppTest using the same empty-robust-mask fixture completed with no exceptions, retained the results panel, and displayed the cascade theoretical-reference section.
- **Impact:** The acceptance-blocking page crash and surrogate warning bypass are closed without changing the engine, surrogate mathematics, or shared result representation.

### Previous contradictory manual-primary-equal message is resolved

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `utils/results_ui.py:233-270`; regressions at `validation/results_ui.py:215-228`.
- **Evidence:** The manual branch now checks `active_band_matches_primary`. Primary-equal manual geometry produces:
  ```text
  Kézi (exploratory) mód — az aktív sáv geometriája megegyezik
  az előírt elsődleges sávval.
  ```
  A different manual band retains the warning that the result was not computed on the prescribed primary band.
- **Current behavior:** The AppTest confirms `manual_exploratory`, `active_band_matches_primary == True`, and `primary_analysis_eligible == True`, while asserting that the false different-band claim is absent. Manual mode remains visibly exploratory as required.
- **Impact:** The UI’s mode, band geometry, and eligibility explanations now agree with the shared result.

### Previous manual sensitivity-message defect is resolved

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `utils/results_ui.py:183-207`; regression at `validation/results_ui.py:198-213`.
- **Evidence:** Manual explorations now display `Kézi módban nem készül érzékenységi elemzés.` The assertion that a valid primary result remains available is reserved for the non-manual unavailable-sensitivity branch. Invalid sensitivity retains its existing warning.
- **Current behavior:** The different-manual-band AppTest explicitly rejects the former primary-valid wording. The valid-primary sensitivity-unavailable AppTest still confirms the appropriate primary-preserving message and visible primary result.
- **Impact:** Sensitivity explanations no longer invent a valid primary result for an ineligible manual exploration.

### No remaining implementation defects identified

- **Severity:** Informational
- **Confidence:** Confirmed within the reviewed scope
- **Location:** All four changed/new implementation and validation files.
- **Assessment:** The ordinary finite-result behavior remains numerically unchanged, while the newly covered unavailable and manual edge states now render safely and consistently. Metadata, cascade theory, detailed q-rows, failed-band gating, and typecheck behavior remain correct.
- **Limit:** AppTest verifies rendered elements and exceptions, not browser aesthetics. Participant-series files were unavailable, so no real-data numerical UI claim is made.

## 4. Diagnostic Investigation

### Legacy numeric boundary closure

The original failure mechanism was `np.isfinite(None)` in the legacy spectrum renderer and surrogate guard. The follow-up introduces the required boundary conversion rather than changing either interface’s mathematics. Finite values pass through `nan_if_missing` unchanged; only unavailable `None` values become `np.nan`. Consequently:

- legacy NumPy checks and `:.4f` formatting receive numeric input;
- the surrogate’s established `ValueError` is raised and caught by the page;
- the shared result continues to represent unavailable values as `None`; and
- the new panel continues to display the em dash.

The prior controlled upload reproduction now passes, and an additional generated-cascade probe confirms the parallel branch.

### Manual-state message closure

The initial renderer used `analysis_status` alone for every manual result. It now uses `active_band_matches_primary` to distinguish geometry and `analysis_status` to distinguish manual sensitivity lifecycle. Focused tests cover both manual-primary-equal and different-manual-band cases, plus valid primary sensitivity unavailability. No contradictory message remains in those paths.

No unresolved diagnostic hypothesis remains for the three initial findings.

## 5. Architectural Observations

- The adapter is placed at the correct boundary: the canonical shared result remains unchanged, while legacy presentation/surrogate interfaces receive their historical numeric representation.
- Both page branches continue to consume the same assembler; there is no parallel result calculation or new analysis pipeline.
- `active_fit_arrays` derives legacy plotting arrays from active q-rows, preserving the single-source-of-values requirement.
- `with_cascade_reference` remains additive and uses existing engine functions with the shared robust settings. No theoretical formula was reimplemented.
- The expanded AppTest fixture exercises the actual page assembly/render path with controlled positive F(q,s) arrays. Separate unstubbed synthetic tests verify integration with the installed MFDFA package.
- New UI code adds no `use_container_width`; warnings observed during tests originate from unchanged pre-existing engine plotting calls.
- No saved-result collection, CSV download, IAAFT work, dependency, protocol change, or silent parameter change was introduced.
- No further refactor is needed for acceptance. Later sub-features should continue consuming the shared result rather than bypassing it.

## 6. Testing and Verification

### Commands and results

| Command / probe | Result |
|---|---|
| `.venv/bin/python validation/results_ui.py` | **PASS**, all 25 checks, including empty robust rendering/surrogate warning, manual-primary-equal geometry, and manual-specific sensitivity text. |
| `.venv/bin/python validation/results_model.py` | **PASS**, all 37 checks; Sub-feature 1 behavior remains unchanged. |
| `.venv/bin/python validation/default_fit_band.py` | **PASS**; optional real-series sections skipped because the referenced files were absent. |
| `.venv/bin/python validation/q_grid.py` | **PASS**, including 99 effective default q-values and matrix/q alignment. |
| `.venv/bin/python validation/hq_fit_quality.py` | **PASS**, including controlled NaN R² behavior. |
| `.venv/bin/python validation/cascade_pipeline.py` | **PASS**. |
| `.venv/bin/python validation/surrogate_test.py` | **PASS**, including existing seeded p-values and NaN-width `ValueError` guard. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | **19 errors**, all at the pre-existing engine/DFA/MF-DFA baseline locations; no new errors. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/` | Exit 1 with **19 errors, 2192 warnings**. The error baseline is unchanged; the acceptance criterion prohibits new errors, not pre-existing warnings. |
| `git diff --check` | **PASS**, no whitespace errors in tracked changes. |
| `git diff HEAD -- mfdfa_engine.py validation/iaaft_protocol.json requirements.txt utils/pages_logic.py` | No output; frozen/shared numerical files remain unchanged. |
| Controlled upload empty-robust-mask AppTest | **PASS**, no exception; robust metric remains `—`; surrogate trigger uses the Hungarian warning. |
| Additional generated-cascade empty-robust-mask AppTest | **PASS**, no exception; results panel and cascade theoretical reference remain visible. |
| Unstubbed synthetic cascade AppTest | **PASS**, no exception; metrics remain robust Δα `1.7283`, h(2) `0.8124`, sensitivity Δα `1.6075`, N `16384`. |
| Unstubbed synthetic upload AppTest | **PASS**, no exception; results panel and valid default metadata inputs are visible. |

### Requirements verified

- Compact result presentation precedes the h(q), τ(q), spectrum, and legacy spectrum-statistics diagnostics; robust Δα is the primary metric and raw values remain secondary.
- Applicable raw/robust statistics, h(2), fit quality, robust-q counts/ranges, band details, input QC, configuration summary, analysis/eligibility status, sensitivity, and detailed q-rows are rendered.
- Manual results are visibly exploratory, with correct primary-equal and different-band explanations.
- Unavailable sensitivity does not suppress a valid primary; manual exploration correctly creates no sensitivity analysis.
- Uploaded/cascade `signal_type` assignments and canonical participant/puzzle/group validation are correct; invalid metadata is not marked valid.
- Cascade finite-q raw/robust widths, asymptotic width, and corresponding relative errors match direct engine calls and remain available.
- Invalid-fit and failed prescribed bands do not render fitted result cards or spectrum summaries.
- Ordinary finite values and seeded numerical/surrogate checks show no regression.

### Tests not run

- The complete standing validation harness was not rerun. The scoped result suites and relevant app-grid, q-grid, fit-quality, cascade, and shuffle checks were run; unchanged IAAFT behavior is outside this sub-feature.
- No visual browser inspection was performed. AppTest verifies exceptions, rendered elements, and state text rather than subjective layout quality or browser responsiveness.
- No participant-series numerical result was produced because the optional local files were absent.

## 7. Recommended Action Order

1. **Accept Sub-feature 2** based on the corrected implementation and verification recorded here.
2. Record its actual status and verification through the project workflow; do not mark the overall five-part feature complete.
3. Start Sub-feature 3 only with its own explicit implementation approval.
4. Preserve the new regression fixtures and the `None`→`np.nan` legacy boundary when adding persistent shuffle results in Sub-feature 3.
5. Keep the frozen engine, protocol, RNG behavior, current band rules, and numerical parameters unchanged.

## 8. Remaining Uncertainties

- The empty-robust-mask case is verified with controlled valid fixtures, not observed on participant recordings; its real-data frequency is unknown, but its rendering and surrogate behavior are now tested in both page branches.
- No participant-series numerical values were verified because the optional local real-series files were absent.
- Browser visual quality was not assessed; this acceptance recommendation concerns functional correctness, specification compliance, and rendered AppTest output.
- The full IAAFT/standing harness was not rerun, so this report makes no new claim about unchanged IAAFT scripts.
- `feature.md` still contains the original “Not started” status lines in the reviewed working tree. That workflow bookkeeping is not an implementation defect and should be handled through the normal acceptance process.
