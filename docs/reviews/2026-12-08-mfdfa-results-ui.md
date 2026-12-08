# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-08.
- **Scope:** All current Sub-feature 2 changes, reviewed against `feature.md:165-209` and the shared-result contract accepted in Sub-feature 1.
- **Git state:** Branch `main`, HEAD `1facc6c473dc61e601a0d1fdfa643823e765dde9`, two commits ahead of `origin/main`. No staged changes.
- **Changed files inspected in full:**
  - `pages/mf_dfa.py` — modified; both cascade and upload integration paths.
  - `utils/results.py` — modified; additive `with_cascade_reference` implementation.
  - `utils/results_ui.py` — new; identity validation/widgets, shared-array reconstruction, result/sensitivity/theory/config/q-table rendering.
  - `validation/results_ui.py` — new; pure metadata/theory checks and focused AppTest probes.
- **Related files inspected:** `feature.md`, `utils/results.py`’s existing assembler, `utils/pages_logic.py`, `mfdfa_engine.py`, `validation/results_model.py`, `validation/default_fit_band.py`, the Sub-feature 1 review reports, and the Streamlit skill’s layout, dashboard, data-display, and selection-widget references.
- **Frozen files:** `mfdfa_engine.py`, `validation/iaaft_protocol.json`, `requirements.txt`, and `utils/pages_logic.py` have no working-tree diff.
- **Change control:** This review changed no implementation, existing documentation, configuration, dependency, protocol, or data file. Only this report was added.

## 2. Executive Summary

**Sub-feature 2 is not ready for acceptance.** The architectural direction is good: both page branches consume the same assembled result, plotting arrays are reconstructed from shared q-rows, cascade theory uses the empirical finite q-grid and existing engine functions, metadata validators enforce the canonical values, and failed bands do not render fitted result cards.

Three confirmed defects remain:

1. **High:** Valid results with no robust-q points now pass `None` into legacy numeric rendering and surrogate interfaces. This raises an uncaught `TypeError`; the previous `NaN` interface rendered the summary and used the intended surrogate warning path.
2. **Medium:** Manual mode on primary-equal indices simultaneously claims that the result is not on the prescribed primary band and that it is eligible for primary analysis.
3. **Low:** A different manual band displays sensitivity text saying that the primary result remains valid even though that result is explicitly not primary-eligible.

The new `validation/results_ui.py` passes all 19 checks, and `validation/results_model.py` passes all 37 checks. Unstubbed synthetic cascade and upload AppTests also render successfully for ordinary finite spectra. Those fixtures do not cover the empty robust mask or the two contradictory manual-state messages. Relevant existing numerical scripts pass, and typecheck remains at the 19-error baseline with no new errors.

## 3. Findings

### Valid empty robust masks crash the legacy renderer and surrogate path through `None`

- **Severity:** High
- **Confidence:** Confirmed
- **Location:**
  - Non-finite estimates become `None`: `utils/results.py:54-61`, used throughout `_fit_metrics`.
  - Cascade legacy-renderer call: `pages/mf_dfa.py:89-99`.
  - Upload surrogate and legacy-renderer calls: `pages/mf_dfa.py:182-208`.
  - Legacy numeric operations: `mfdfa_engine.py:491-508`.
  - Surrogate observed-width guard: `mfdfa_engine.py:202-211`; the page catches only `ValueError` at `pages/mf_dfa.py:190-192`.
- **Evidence:** A controlled positive, finite F(q,s) fixture was assembled through the real `assemble_mfdfa_result`. Its q-grid was `[0.5, 0.6, 0.7, 0.8, 0.9, 1.0]`, with `F(q,s) = s ** (-5q)`. Every robust candidate has `f(α) < 0`, so the existing robust mask is empty. The assembled result was:
  ```text
  status: primary_prescribed
  fit_valid: True
  robust_q_count: 0
  robust_width: None
  raw_width: 4.000000000000004
  ```
  Calling `pl.spectrum_statistics_plot` with the same shared-result fields used by the page raised:
  ```text
  TypeError: ufunc 'isfinite' not supported for the input types ...
  ```
  The exception originates at `mfdfa_engine.py:491`, `np.isfinite(r_width)`. If that were bypassed, direct `:.4f` formatting at lines 500-508 is also incompatible with `None`.
- **Surrogate evidence:** Calling `shuffled_surrogate_test(..., robust_width=None, ...)` raised the same `TypeError` at its `np.isfinite` guard. The upload page catches only the intended Hungarian `ValueError`, not this `TypeError`.
- **Problem:** The shared model intentionally serializes non-finite estimates as `None`, but the page passes those values directly to older interfaces that require numeric floats/NumPy NaN. A valid fit with an unavailable robust estimate can therefore crash the whole analysis page instead of displaying empty robust fields.
- **Root cause:** Sub-feature 1 established `None` as the result-record representation for unavailable estimates. Sub-feature 2 connected that representation to legacy plotting and surrogate functions without an adapter at their numeric boundary. Previously those interfaces received `np.nan`, which `np.isfinite` accepts and `:.4f` renders as `nan`.
- **Impact:** Ordinary finite primary results work, but a legitimate valid-fit edge case loses the entire results UI through an uncaught exception. If the user triggers the surrogate on that result, the intended non-finite-width warning is also bypassed. This is a regression in page reliability, not a requested numerical-protocol change.
- **Recommended correction:** Keep the shared result object unchanged. At the page/legacy-engine boundary, convert unavailable (`None`) numeric values to `np.nan` for **all** raw/robust spectrum arguments and any legacy theoretical-width arguments that can be unavailable. Use the same conversion for the observed width passed to `shuffled_surrogate_test`, so its existing `ValueError` guard and Hungarian warning run as before. Do not modify the frozen engine mathematics or change the result model’s `None` values. Skipping the legacy renderer for unavailable values would be another option, but an explicit guard would still be required before the surrogate call.
- **Regression test:** Add a controlled AppTest with a valid fit and `robust_q_count == 0`. Assert no uncaught exception, a visible shared results panel with `—` for robust Δα, and no fabricated robust estimate. Trigger the surrogate and assert no uncaught exception and the existing Hungarian non-finite-width warning rather than `TypeError`. Include both ordinary finite and empty-robust-mask cases so the adapter cannot alter normal numbers.

### Manual primary-equal results show mutually contradictory band messages

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `utils/results_ui.py:211-220` and `utils/results_ui.py:235-239`. The relevant shared fields are `analysis_status`, `active_band_matches_primary`, and `primary_analysis_eligible`.
- **Evidence:** An AppTest on the app-grid fixture selected `Kézi sáv` but left the sliders at their primary defaults. The active band was exactly `[7:57)`, and the UI emitted:
  ```text
  warning: Kézi (exploratory) sáv — az eredmény nem az előírt elsődleges sávon készült.
  caption: Elsődleges elemzésre alkalmas: igen; aktív sáv: s = 10 → 100;
           index [7:57); 50 pont; 1.000 évtized
  ```
  No exception occurred. The warning says the band is not the prescribed primary band; the eligibility caption and the actual band indices say that it is.
- **Problem:** The manual warning is derived only from `analysis_status == "manual_exploratory"` and ignores `active_band_matches_primary`. The shared result model intentionally allows manual mode on primary-equal indices to remain exploratory by mode while numerical primary eligibility follows the exact active band.
- **Root cause:** The renderer treats every manual result as a different-band result instead of distinguishing manual mode from manual geometry.
- **Impact:** The UI gives contradictory guidance about the central primary/exploratory distinction. Later save/export behavior based on the shared flags would be correct, but the user would see a false statement about the band used.
- **Recommended correction:** For `manual_exploratory`, inspect `active_band_matches_primary`. Keep the current different-band warning only when it is false. When it is true, state that manual mode is exploratory while the active band’s geometry matches the prescribed primary band. Do not change the shared eligibility flag or suppress the manual-mode distinction.
- **Regression test:** Add an AppTest that switches to manual mode without changing either slider. Assert primary-equal geometry and eligibility, a visible manual-mode explanation, and absence of the claim that the result was not computed on the primary band. Retain the existing different-manual-band warning test.

### Manual different-band sensitivity text claims a valid primary result that does not exist

- **Severity:** Low
- **Confidence:** Confirmed
- **Location:** `utils/results_ui.py:160-182`, particularly the generic `else` branch at lines 178-182.
- **Evidence:** The existing different-manual-band AppTest has `analysis_status == "manual_exploratory"`, `active_band_matches_primary == False`, `primary_analysis_eligible == False`, and `sensitivity_status == "not_available"`. It nevertheless displays:
  ```text
  Az érzékenységi sáv nem érhető el ebben az elemzésben;
  az elsődleges eredmény ettől függetlenül érvényes marad.
  ```
- **Problem:** The message says a valid primary result exists independently of the unavailable sensitivity analysis, but this manual result is not primary-eligible and no separate primary result was calculated.
- **Root cause:** One generic `not_available` message is used for two different states: unavailable sensitivity geometry during a valid primary analysis, and sensitivity intentionally not run during manual exploration.
- **Impact:** Numerical results and eligibility flags remain correct, but the explanatory text misrepresents manual output and weakens the UI’s primary/exploratory distinction.
- **Recommended correction:** For manual explorations, state explicitly that sensitivity analysis is not created in manual mode. Reserve the current “primary remains valid” wording for a valid prescribed primary whose sensitivity band is unavailable. Invalid sensitivity can retain its existing warning.
- **Regression test:** In the existing different-manual-band AppTest, assert a manual-specific sensitivity explanation and absence of the claim that a primary result remains valid. Retain the current message check for a valid primary with unavailable sensitivity geometry.

## 4. Diagnostic Investigation

### Empty robust-mask failure

- **Observed behavior:** A valid primary result with an empty robust mask crashes the legacy spectrum summary with `TypeError`; a direct surrogate call with the same observed value also raises `TypeError`.
- **Expected behavior:** The shared panel should show unavailable robust estimates as empty, existing diagnostics should remain safe, and a surrogate request should show the established Hungarian non-finite-width warning.
- **Reproduction path:** Controlled positive F(q,s) → valid active fit → `spectrum_width_robust` returns NaNs because no q satisfies the mask → `_finite_float` converts them to `None` → page passes `None` to legacy functions → NumPy object-domain `isfinite` failure.
- **Confirmed root cause:** `None` versus `np.nan` interface mismatch. No uncertainty remains about the exception mechanism.
- **Scope of evidence:** The fixture is controlled and valid under the existing geometry/F(s) gate. No claim is made that participant data currently produce an empty mask; the page must nevertheless handle this valid shared-result state without crashing.

### Manual-state message failures

- **Primary-equal manual probe:** Selecting manual mode without moving the sliders produced a false different-band warning beside an affirmative primary-eligibility caption.
- **Different-manual-band probe:** Moving the fit end one index below primary produced the correct exploratory warning and ineligible state, but the sensitivity info incorrectly asserted a valid primary result.
- **Confirmed root cause:** Rendering branches use status alone and do not use the available geometry/eligibility fields to select state-specific explanations.

## 5. Architectural Observations

### Correct design choices

- Both `pages/mf_dfa.py` branches call `rr.assemble_mfdfa_result`; no third analysis pipeline was introduced.
- `active_fit_arrays` at `utils/results_ui.py:99-109` reconstructs h(q), R², τ(q), α, and f(α) from active q-rows. The AppTest verifies that the renderer receives the exact assembled object, and the robust metric is formatted from that object rather than recomputed.
- `with_cascade_reference` uses `cascade_theoretical_spectrum`, `spectrum_width_robust`, `spectrum_stats`, and `cascade_theoretical_width` on the returned finite q-grid with the shared robust settings. Its direct numerical checks pass.
- The identity validators are pure and strict: participant IDs require `v.sz._<positive integer>`, puzzle order rejects booleans/non-integers/non-positive values, and group labels are exactly `amateur`, `advanced`, or `master`. No filename inference was added.
- Failed-band and invalid-fit AppTests confirm that the new fitted result panel and old spectrum summary are absent.
- New UI code does not add `use_container_width`; deprecation warnings during AppTest come from pre-existing engine plotting calls, which were correctly left unchanged.

### Maintainability observations, not additional defects

- The new result panel and legacy `spectrum_statistics_plot` intentionally duplicate some values during migration. A rewrite of the legacy renderer is not required for this sub-feature; the minimal `None`→`np.nan` boundary adapter is safer and respects the engine freeze.
- The generic result record does not add `cascade_reference` on uploads, while cascades receive it through a shallow-copy enrichment. Later export code should continue using optional-field handling rather than assuming the key exists.
- The pages remain somewhat large, but the change removes duplicated engine calculations and keeps most new rendering/validation logic in `utils/results_ui.py`, which is consistent with the requested direction.

## 6. Testing and Verification

### Commands and results

| Command / probe | Result |
|---|---|
| `.venv/bin/python validation/results_ui.py` | **PASS**, all 19 checks. The suite misses the empty robust mask, manual-primary-equal message, and manual-specific sensitivity-message cases. |
| `.venv/bin/python validation/results_model.py` | **PASS**, all 37 checks; Sub-feature 1 behavior remains intact. |
| `.venv/bin/python validation/default_fit_band.py` | **PASS**; optional real-series sections skipped because files were absent. |
| `.venv/bin/python validation/q_grid.py` | **PASS**. |
| `.venv/bin/python validation/hq_fit_quality.py` | **PASS**. |
| `.venv/bin/python validation/cascade_pipeline.py` | **PASS**. |
| `.venv/bin/python validation/surrogate_test.py` | **PASS**, including existing seeded p-values and NaN-width `ValueError` guard. This does not cover the new `None` passed by the page. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | **19 errors**, all at the existing engine/DFA/MF-DFA baseline locations; no new errors. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/` | Exit 1 with **19 errors, 2180 warnings**. The error baseline is unchanged; warnings are not new errors under the acceptance criterion. |
| `git diff --check` | **PASS**, no whitespace errors in tracked changes. |
| `git diff HEAD -- mfdfa_engine.py validation/iaaft_protocol.json requirements.txt utils/pages_logic.py` | No output; frozen/shared numerical files are unchanged. |
| Unstubbed synthetic cascade AppTest | **PASS**, no exceptions. Results panel and cascade reference visible; metrics: robust Δα `1.7283`, h(2) `0.8124`, sensitivity Δα `1.6075`, N `16384`. |
| Unstubbed synthetic upload AppTest | **PASS**, no exceptions. Results panel and metadata visible; N `714`. The linear synthetic fixture produced robust Δα `0.0000`, not a participant-data result. |
| Controlled valid empty-robust-mask probe | **FAIL**, reproduced Finding 1: valid primary with robust width `None`; legacy renderer raises `TypeError`. |
| Direct surrogate with observed width `None` | **FAIL**, reproduced the same `TypeError` instead of the intended `ValueError` warning path. |
| Manual-primary-equal AppTest probe | **FAIL**, reproduced Finding 2’s contradictory warning and affirmative eligibility caption. |
| Different-manual-band AppTest output inspection | **FAIL**, reproduced Finding 3’s false valid-primary sensitivity message. |

### Requirements verified as correct

- Prescribed, different-manual-band, invalid-fit, failed-band, sensitivity-unavailable, upload, and cascade states have focused AppTest coverage.
- Displayed ordinary finite values come from the shared assembled object; formatting does not mutate its values.
- Raw/robust ranges and peaks, left/right widths, asymmetry, h(2), fit quality, robust-q counts/ranges, band details, QC, configuration summary, sensitivity, and detailed q-rows are rendered for applicable ordinary results.
- Cascade finite-q raw/robust theoretical widths, asymptotic width, and corresponding relative errors match direct engine calls and remain available in the UI.
- Uploaded and cascade `signal_type` values are correct; canonical metadata values and invalid-input rejection are correct.
- No saved-result collection, CSV download, IAAFT behavior, dependency, protocol, or new numerical algorithm was added.

### Tests not run

- The complete standing validation harness was not run. Scoped result, app-grid, q-grid, fit-quality, cascade, and shuffle checks were run instead; IAAFT was not exercised because it is outside Sub-feature 2 and unchanged.
- No visual browser inspection was performed. AppTest inspected rendered elements and exceptions, not visual aesthetics or browser responsiveness.
- No participant-series result was generated; the optional local real-series files were absent.

## 7. Recommended Action Order

1. **Fix the `None` legacy-interface regression first.** Add the numeric boundary conversion/guard and the empty-robust-mask AppTest, including the surrogate-trigger path. This is the acceptance-blocking reliability defect.
2. **Correct the manual-primary-equal warning** using `active_band_matches_primary`, and add the no-slider-change manual AppTest.
3. **Make sensitivity-unavailable text state-specific** for manual exploration versus valid prescribed primary analysis, extending the existing manual and sensitivity AppTests.
4. **Rerun both result suites and the relevant existing numerical checks**, including unstubbed synthetic upload/cascade AppTests and the exact project typecheck. Confirm no change to ordinary finite values or seeded shuffle results.
5. **Review Sub-feature 2 again before starting Sub-feature 3.** Keep the engine, protocol, surrogate mathematics, and current shared result values unchanged.

## 8. Remaining Uncertainties

- The empty-robust-mask defect was demonstrated with a controlled valid fixture, not observed on participant data. Its exception mechanism is confirmed; its frequency on real recordings is unknown.
- The optional participant-series files were absent, so no claim is made about real-data UI values or the frequency of the edge case.
- AppTest does not establish visual hierarchy or browser layout quality. The review verified element presence, state text, and numerical provenance rather than subjective aesthetics.
- The full IAAFT/standing harness was not rerun; no new claim is made about those unchanged scripts.
- `feature.md` still shows Sub-feature 1 and Sub-feature 2 as “Not started” in the current working tree. This is a workflow/status observation, not an implementation defect in the reviewed UI code.
