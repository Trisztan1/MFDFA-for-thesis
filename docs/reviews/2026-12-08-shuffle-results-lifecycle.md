# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-08.
- **Scope:** Every current Sub-feature 3 change, reviewed against `feature.md:217-259`, including the explicitly permitted additive shuffle interface extension, persistent configuration-bound lifecycle, detailed UI, validation, and documentation updates.
- **Git state:** Branch `main`, HEAD `070ccfd499ebd7f235ced18312ff1472def97770`, three commits ahead of `origin/main`. No staged changes.
- **Changed/new files inspected:**
  - `mfdfa_engine.py` — shared surrogate-loop details, additive detailed shuffle wrapper, legacy wrapper compatibility.
  - `utils/results.py` — signal hashing, binding, success/failure/not-run summaries, flat shuffle fields.
  - `utils/results_ui.py` — session-state helpers and detailed shuffle rendering.
  - `pages/mf_dfa.py` — state initialization, stale invalidation, execution/failure lifecycle, panel integration.
  - `validation/shuffle_results.py` — new real-engine numerical and pure-model checks.
  - `validation/results_ui.py` — expanded AppTest lifecycle and rendering probes.
  - `feature.md` and `plan.md` — sub-feature status and claimed verification.
- **Related files inspected:** `utils/pages_logic.py`, `pages/upload.py`, `validation/_common.py`, `validation/default_fit_band.py`, `validation/iaaft_phase0.py`, the Sub-feature 1–2 reports, and Streamlit session-state/performance references.
- **Change control:** This review changed no implementation, existing documentation, configuration, dependency, protocol, or data file. Only this report was added.

## 2. Executive Summary

**Sub-feature 3 is ready for acceptance.** No in-scope correctness defect was found.

The implementation satisfies the critical numerical and lifecycle constraints:

- the existing positional shuffle and IAAFT wrappers retain their public return shapes and seeded numerical results;
- min/max/mean/median/population SD/percentiles are computed from the already generated null widths without changing candidate order or RNG consumption;
- `k` and `p = (1 + k)/(n + 1)` remain consistent with the generated widths;
- stored summaries are bound to the numeric signal, configuration hash, active band, robust settings, requested count, and seed;
- changed signal/configuration/band/count/seed invalidates stale output instead of relabelling it;
- success, failure, and not-run states persist correctly, with empty numerical test fields for failure/not-run;
- the UI exposes the requested detailed fields and correctly labels the percentile range as a surrogate reference interval, not a confidence interval; and
- the previous hardcoded 100-run and overclaiming legacy text is no longer used.

All 15 feasible runnable validation scripts pass, including the real-engine shuffle/IAAFT numerical pins. `validation/iaaft_phase0.py` was not run under the established owner-approved external-oracle waiver. Typecheck remains at the documented 19-error baseline with no new errors.

## 3. Findings

### Additive engine/result interface is numerically compatible

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `mfdfa_engine.py:189-310` and `mfdfa_engine.py:392-420`; numerical checks in `validation/shuffle_results.py:61-148`.
- **Evidence:** `_surrogate_widths` now returns its prior values plus `accepted_aux` and a reporting-only details dictionary. `shuffled_surrogate_test` still returns `result[:6]`. The IAAFT wrapper explicitly unpacks the added details while retaining its previous seven-value public result. Moving the shuffle generator to `_shuffle_generate` does not alter `rng.permutation` or call order.
- **Verification:** The detailed and legacy wrappers run independently with the same seed produce identical captured null-width arrays. Details match NumPy mean, median, `std` (`ddof=0`), min, max, and 2.5/97.5 percentiles. `k` and p match the rank formula. The full standing shuffle and IAAFT suites pass.
- **Assessment:** The extension is additive in behavior and does not alter the frozen protocol, candidate/retry order, accepted diagnostics, or positional public wrapper contracts.

### Configuration-bound persistence and stale-result invalidation are correct

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `utils/results.py:31-230`; `utils/results_ui.py:106-130`; `pages/mf_dfa.py:21`, `pages/mf_dfa.py:163-174`, and `pages/mf_dfa.py:196-245`.
- **Evidence:** `analysis_signal_sha256` hashes a contiguous little-endian float64 representation of the numeric analysis signal. `shuffle_binding` also records method, config hash, exclusive active-band indices, robust settings, count, seed, and band-rule version. `shuffle_summary_matches` requires every binding key to match.
- **Verification:** Pure checks reject changed signal, active band, robust setting, count, and seed. AppTests confirm success persists across an ordinary rerun, changed seed invalidates to `not_run`, and an invalid-band trigger cannot acquire or retain a surrogate success.
- **Additional reviewer probes:** Changing requested count from 20 to 21 invalidates the prior result and displays the stale notice. Switching to a different manual active band also invalidates to `not_run` and displays the notice. A failed summary remains failed after another ordinary rerun with `n_valid`, mean, and p-value empty.
- **Assessment:** The lifecycle binds results to the actual analysis configuration rather than to a filename or a one-shot widget value. State initialization does not clear existing output on ordinary reruns, file load, or analysis reset.

### Shuffle summary fields and UI status handling are correct

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `utils/results.py:93-230`; `utils/results_ui.py:267-459`; `pages/mf_dfa.py:196-237`.
- **Evidence:** Successful summaries include method/status, observed robust Δα, requested/valid counts, seed, null mean/median/SD/min/max/percentiles, `k`, p, `k/n`, active band, and band-match status. Failure retains configuration/observed metadata and failure reason while leaving numerical test results empty. `empty_shuffle_summary` provides a distinct not-run state.
- **UI assessment:** Success displays all applicable values, `k/n`, the rank formula, the active band, and its match. The 2.5–97.5% range is explicitly a surrogate reference interval. Explanation uses the completed valid count (equal to the selected count on success), does not hardcode 100 runs, and disclaims proof of nonlinear cascade or group differences. Manual success is visibly exploratory. Cascade results do not render the upload-only shuffle panel.
- **Assessment:** Requirements 1, 2, 5, and 6 are met. No misleading surrogate success is shown for failed bands or invalid observed widths.

### Documentation accurately records the current state and verification

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `feature.md:99-219`; `plan.md:69-89`.
- **Evidence:** Sub-features 1–2 are marked accepted with their review paths; Sub-feature 3 is marked implemented and awaiting review; Sub-features 4–5 remain open. The plan claims 17 `shuffle_results.py` checks and 36 `results_ui.py` checks, matching the current source and actual output. It also records the feasible harness result and Phase 0 waiver without claiming overall feature completion.
- **Assessment:** The documentation is consistent with the implementation and executed checks. `architecture.md` was not prematurely changed.

### No remaining implementation defects identified

- **Severity:** Informational
- **Confidence:** Confirmed within the reviewed scope
- **Location:** All Sub-feature 3 changed/new files.
- **Assessment:** The numerical, state, UI, test, and documentation changes satisfy the sub-feature contract. No correction is required before acceptance.

## 4. Diagnostic Investigation

### RNG and wrapper compatibility

The shared surrogate loop’s statistical tail now stores `extreme_count` once and derives p from it, which is algebraically and numerically the same expression as before. Min/max and counts are computed only after the accepted-width array is complete, so they cannot influence random draws or candidate acceptance. `accepted_aux` continues to carry IAAFT diagnostics.

The independent detailed/legacy runs produce identical widths for the same seed. The established seeded checks remain:

- shuffle fGn: `p = 0.9032`, recovered `k = 27`, `n = 30`;
- shuffle cascade: `p = 0.0323`, recovered `k = 0`, `n = 30`;
- IAAFT fGn and cascade: six width statistics remain within the approved `1e-11` tolerance, with maximum differences `4.004e-12` and `1.008e-13`, respectively;
- IAAFT stop counts and relative-error diagnostics remain unchanged.

### Failure and stale-result lifecycle

A failed run is assembled by `failed_shuffle_summary`, stored in session state, and attached to the current result on later reruns only when its binding still matches. It keeps requested count/seed/observed metadata but no valid count, null statistics, extreme count, or p-value. Invalid observed width is distinguished from insufficient valid surrogates and generic `ValueError`.

A configuration mismatch clears the stored summary before execution/rendering. If the user simultaneously requests a new run, the new binding replaces the old summary and its notice. If the band cannot be fitted, no surrogate details are called and no success is attached. These paths are covered by focused and additional reviewer probes.

No unresolved root cause or competing hypothesis remains.

## 5. Architectural Observations

- The permitted engine change is narrowly scoped to reporting details. Public legacy wrapper shapes are preserved while the page uses the new detailed wrapper.
- Result assembly remains separate from Streamlit session-state management: pure binding/summary helpers live in `utils/results.py`; state access and rendering live in `utils/results_ui.py`.
- The page passes the same active `fit_start`/`fit_end` and shared observed robust width to the surrogate and observed result. `shuffle_active_band` is copied from that result’s active band.
- The signal hash covers the numeric analysis input, not the original uploaded bytes or DataFrame. This is appropriate for Sub-feature 3; original-file hashing remains a separate Sub-feature 4 provenance concern.
- Display-only sampling rate and identity metadata correctly do not affect surrogate binding. Numerical parameters and robust settings do.
- The legacy spectrum renderer no longer receives the old six-value surrogate tuple, removing its hardcoded explanation while preserving existing plots.
- New UI code adds no `use_container_width`; observed deprecation warnings come from unchanged pre-existing plotting calls.
- No result collection, CSV export, IAAFT UI, calibration work, new dependency, or protocol change was introduced.
- No architectural correction or broader refactor is needed for acceptance.

## 6. Testing and Verification

### Focused result and UI checks

| Command | Result |
|---|---|
| `.venv/bin/python validation/shuffle_results.py` | **PASS**, all 17 checks. Real generated null widths support every detail statistic and the legacy comparison. |
| `.venv/bin/python validation/results_ui.py` | **PASS**, all 36 checks, including success, not-run, failure, persistence, stale seed invalidation, manual success, invalid band, and cascade exclusion. |
| `.venv/bin/python validation/results_model.py` | **PASS**, all 37 checks; Sub-feature 1 behavior remains intact. |
| Reviewer failed-result rerun probe | **PASS**: failed status persists; valid count, mean, and p remain empty; failure remains visible. |
| Reviewer changed-count probe | **PASS**: changing 20→21 invalidates to `not_run` and displays the stale notice. |
| Reviewer changed-active-band probe | **PASS**: different manual band invalidates to `not_run` and displays the stale notice. |
| Fully unstubbed upload-surrogate AppTest | **PASS**, no exception after an ordinary rerun: 20/20 valid, complete finite ordered null summaries, active band `[7:57)`, `k = 20`, `p = 1.0`, and reference-interval text. The observed robust width was approximately `4.97e-14` on the synthetic linear fixture. |

### Full feasible validation harness

All 15 feasible runnable scripts were executed individually and passed:

| Script | Result |
|---|---|
| `validation/band_rule.py` | **PASS**, all 49 checks. |
| `validation/cascade_pipeline.py` | **PASS**. |
| `validation/default_fit_band.py` | **PASS**; optional participant-series rows skipped because files were absent. |
| `validation/fgn_width_baseline.py` | **PASS**. |
| `validation/fou_subtract_one.py` | **PASS**. |
| `validation/hq_fit_quality.py` | **PASS**. |
| `validation/iaaft_test.py` | **PASS**, including numerical and diagnostic pins. |
| `validation/negative_q_damage.py` | **PASS**. |
| `validation/package_vs_ref.py` | **PASS**, maximum relative error `1.942e-16`. |
| `validation/protocol_check.py` | **PASS**; protocol SHA-256 `cef635c4d30f64432103f996617b211f27af92487325626c7868b5584da6dabc`. |
| `validation/q_grid.py` | **PASS**. |
| `validation/results_model.py` | **PASS**. |
| `validation/results_ui.py` | **PASS**. |
| `validation/shuffle_results.py` | **PASS**. |
| `validation/surrogate_test.py` | **PASS**, including seeded p-values and NaN-width guard. |

`validation/iaaft_phase0.py` was **not run**. Its experiments 3–6 depend on external NoLiTSA oracle files under `~/tmp/iaaft_oracle/surrogates`, which have an established owner-approved waiver. This report does not claim a Phase 0 rerun or a new Phase 0 result.

### Typecheck and diff checks

| Command | Result |
|---|---|
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | **19 errors**, all at the pre-existing engine/DFA/MF-DFA locations; no new errors. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/` | Exit 1 with **19 errors, 2413 warnings**. The documented error baseline is unchanged; the acceptance criterion is no new errors. |
| `git diff --check` | **PASS**, no whitespace errors in tracked changes. |

### Tests not run / limitations

- No visual browser session was used. AppTest verified rendered elements, state, and exceptions rather than browser aesthetics or responsiveness.
- No participant-series result was generated; the optional local files referenced by `default_fit_band.py` were absent.
- The external-oracle Phase 0 script was not run, as documented above. All other runnable validation scripts were run.

## 7. Recommended Action Order

1. **Accept Sub-feature 3** based on the implementation and verification recorded here.
2. Update its status and actual verification through the normal project workflow; keep Sub-features 4–5 open and do not mark the overall feature complete.
3. Start Sub-feature 4 only with explicit approval. Saved snapshots must revalidate the surrogate binding before attaching it, as required by that sub-feature.
4. Preserve the legacy wrapper shapes, seeded fixtures, `_shuffle_generate` call order, and current binding keys when implementing persistence.
5. Keep the frozen protocol and IAAFT behavior unchanged.

## 8. Remaining Uncertainties

- Real participant-series surrogate results were not produced because the optional local files were absent. Numerical and UI verification used seeded synthetic and controlled app-grid fixtures instead.
- Browser visual presentation was not inspected; this recommendation concerns functional correctness, numerical compatibility, lifecycle behavior, and rendered AppTest output.
- The external-oracle Phase 0 experiments remain waived rather than rerun; no new claim is made about their prior results.
- The implementation is still uncommitted in the reviewed working tree. This is repository state, not a correctness defect.
