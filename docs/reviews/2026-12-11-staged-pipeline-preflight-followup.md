# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-11.
- **Scope:** Follow-up verification of the changes applied in response to `docs/reviews/2026-12-11-staged-pipeline-preflight.md`: preflight observation counts and committed pipeline call-count/equivalence regressions.
- **Git state:** Branch `batch-thesis-collection`, HEAD `9b908082cd28c871e7e3cf44eb0a57ec229deaad`, with the feature implementation uncommitted. `git diff --check` passed.
- **Files inspected:** `utils/batch.py:282-354`, `validation/batch.py:178-296`, and `validation/results_ui.py:91-105`, `294-299`, `471-476`.
- **Change control:** No source or existing documentation was modified; only this follow-up report was added.

## 2. Executive Summary

**Both Sub-feature 1 review findings are resolved appropriately. The changes are minimal, consistent with the existing architecture, and recommended for acceptance.**

The implementation now preserves actual row counts for rejected nonempty frames without changing preflight eligibility. The validation harness now directly checks old/new staged-pipeline equivalence, one engine call across multiple assemblies, invalid parameter handling, and one interactive engine call in both upload and cascade branches. Focused validation and typechecks pass. No new defect was introduced by these corrections.

## 3. Findings

### Preflight observation-count issue is resolved

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `utils/batch.py:282-354` and `validation/batch.py:213-222`.
- **Evidence:** `_frame_rows` safely obtains `frame.shape[0]`, `preflight` computes it before hash validation, and all early failure results preserve it. Eligible one-column input still uses `signal.size` as the canonical observation count. The new committed check requires three rows for multi-column/nonnumeric/non-finite fixtures, 400 for a missing-hash fixture, zero for an empty fixture, and 39 for a short fixture.
- **Assessment:** This is exactly the recommended correction. It improves preview diagnostics without changing which files are eligible or how analysis signals are converted.
- **Regression coverage:** `validation/batch.py` reports `[PASS] preflight: rejected nonempty frames preserve their row count`.

### Pipeline regression-coverage gap is resolved

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `validation/batch.py:224-296` and `validation/results_ui.py:91-105`, `294-299`, `471-476`.
- **Evidence:** The harness now:
  - compares staged arrays and the complete result/configuration against the direct pre-refactor sequence on fixed fGn input;
  - verifies one engine call across one preparation and two assemblies;
  - checks invalid parameter tuples raise Hungarian `ValueError`; and
  - counts and asserts one interactive engine call in each of the upload and cascade branches.
- **Assessment:** These tests pin the specific behavior that could regressed during the staged extraction, using the app grid rather than the different frozen-harness grid. The instrumentation is restored after use and introduces no production behavior change.
- **Regression coverage:** All new checks pass in `validation/batch.py` and `validation/results_ui.py`.

## 4. Diagnostic Investigation

The initial observation-count defect resulted from returning before `signal.size` was available. Computing row count from the frame at function entry addresses all early-return paths, including malformed hashes, rather than fixing only conversion failures. Falling back to zero only for unavailable/malformed shapes preserves sensible behavior for invalid inputs.

The new tests use independent direct computation as the numerical oracle and then separately instrument `engine.run_mfdfa`. This distinguishes two properties that could otherwise be confused: identical results and the absence of duplicate computation. Interactive assertions cover both consumers of the staged API.

## 5. Architectural Observations

- The correction keeps preflight pure and does not alter its result schema or the batch/page boundary.
- Existing conversion and length-gate behavior remains intact.
- Tests continue to use fixed seeds and controlled app-grid fixtures; no real participant data or new dependency was introduced.
- No unnecessary production abstraction or refactor was added in response to the review.

## 6. Testing and Verification

| Command | Result |
|---|---|
| `.venv/bin/python validation/batch.py` | **PASS**, including rejected-frame row counts, staged/direct equivalence, one-call assembly, invalid parameters, and all prior batch checks. |
| `.venv/bin/python validation/results_ui.py` | **PASS**, including one interactive MF-DFA call in both upload and cascade branches. |
| `.venv/bin/basedpyright utils/pipeline.py utils/batch.py utils/snapshots.py utils/csv_export.py utils/results_ui.py --level error` | **0 errors, 0 warnings, 0 notes**. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | Exit 1 with the expected **13 errors**; no unexpected errors. |
| `git diff --check` | **PASS**, no output. |

The full 18-script harness was previously run and passed during the initial Sub-feature 1 review. Only the two affected suites were rerun for this follow-up. `validation/iaaft_phase0.py` remains unrun under the external-oracle waiver.

## 7. Recommended Action Order

1. **Accept the applied corrections and Sub-feature 1.** No further change is required for the two review findings.
2. Proceed to independent review of the next sub-feature; batch execution safety remains a separate assessment.

## 8. Remaining Uncertainties

- Browser visuals were not inspected; validation used pure checks and AppTests.
- Later batch execution and guard behavior remains outside this follow-up’s scope.
