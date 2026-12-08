# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-08.
- **Scope:** Follow-up review of the complete Sub-feature 4 implementation against `feature.md:264-306` and the single blocking finding in `docs/reviews/2026-12-08-session-result-snapshots.md`.
- **Git state:** Branch `main`, HEAD `fd7887304de8dc476f7bbe74c7b4e59027679959`, four commits ahead of `origin/main`. No staged changes.
- **Implementation files re-inspected:** `utils/snapshots.py`, `utils/results_ui.py`, `pages/mf_dfa.py`, `pages/upload.py`, `utils/pages_logic.py`, and `utils/results.py`.
- **Validation/documentation inspected:** `validation/snapshots.py`, `validation/results_ui.py`, `feature.md`, and `plan.md`.
- **Prior context:** The initial report verified immutability, idempotency, failed-record sanitization, original-byte hashing, cascade/upload provenance, and stale-surrogate rejection, but rejected acceptance because `not_run` snapshots discarded surrogate count and seed.
- **Change control:** This review changed no implementation, existing documentation, configuration, dependency, protocol, or data file. Only this follow-up report was added; the initial report remains unchanged.

## 2. Executive Summary

**Sub-feature 4 is acceptable and is recommended for acceptance.** The previous `not_run` provenance defect is corrected without changing Sub-feature 3’s empty-field semantics. No new in-scope defect was found in the complete current diff.

Upload snapshots now include a separate top-level `surrogate_binding` for every execution status. It preserves method, numeric signal hash, config hash, active band, robust settings, requested count, seed, and band-rule version. Cascades correctly use `None`.

The implementation now satisfies the remaining requirement:

- ordinary pre-run snapshots retain selected count and seed;
- non-default pre-run parameters are preserved;
- failed-band snapshots retain selected parameters while estimates and numerical shuffle fields remain empty;
- successful snapshots have matching `surrogate_binding` and analysis-level `shuffle_binding`;
- stale-seed invalidation updates the saved provenance to the current configuration while keeping `not_run` result fields empty; and
- identical content remains idempotent because the binding participates in the existing canonical snapshot hash.

Verification is green: 22 snapshot checks, 52 UI checks, 37 result-model checks, 17 shuffle checks, and all 16 feasible runnable validation scripts pass. Typecheck remains at the documented 19-error baseline. An additional unstubbed AppTest confirms the exact previous failure scenario with `n_surrogates=37` and `seed=9`.

## 3. Findings

### Previous `not_run` surrogate-provenance finding is resolved

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `utils/snapshots.py:224-243` and `utils/snapshots.py:275-305`; coverage in `validation/snapshots.py:164-209` and `validation/results_ui.py:470-632`.
- **Evidence:** `build_snapshot` now requires `current_shuffle_binding` for every upload, deep-copies it into `surrogate_binding`, and includes it in the final snapshot. Cascades still use `None`. This is separate from `analysis_result["shuffle_binding"]`, whose emptiness for `not_run` remains unchanged.
- **Pure verification:** The new checks cover:
  - pre-run `37/9` parameter retention and empty `shuffle_` result fields;
  - idempotent pre-run re-saving;
  - required binding on upload snapshots;
  - failed-band `23/4` retention with empty estimates and `not_run` fields; and
  - successful snapshot equality between `surrogate_binding` and `shuffle_binding`.
- **AppTest verification:** The expanded UI suite covers default `100/0`, non-default `37/9`, successful `20/0`, failed-band `31/7`, cascade `None`, and stale-seed invalidation to current `20/1` with `not_run` result fields empty.
- **Additional unstubbed verification:** A real MFDFA-package upload AppTest saved a pre-run result with `37/9`. The saved binding contained the full current signal/config/band/robust settings, while `shuffle_status`, `shuffle_n_requested`, `shuffle_seed`, and `shuffle_binding` remained `not_run`/`None` as required.
- **Impact:** Selected surrogate configuration is now reproducible for pre-run, failed, successful, and invalid records without fabricating a surrogate result.

### No remaining implementation defects identified

- **Severity:** Informational
- **Confidence:** Confirmed within the reviewed scope
- **Location:** All Sub-feature 4 changed/new files.
- **Assessment:** The new field is deep-copied, participates in canonical content hashing, and does not alter analysis or surrogate calculations. Existing immutability, idempotency, file/config lifecycle, original-byte hashing, failed-record sanitization, and mixed-config behavior remain correct.

## 4. Diagnostic Investigation

The initial failure had two parts: `empty_shuffle_summary()` intentionally cleared numerical fields, and `build_snapshot` never retained the separately supplied binding for `not_run`. The correction addresses the second part without changing the first.

Current behavior by status:

| Status | Surrogate configuration | Numerical test fields |
|---|---|---|
| `not_run` | Retained in top-level `surrogate_binding` | Empty in `analysis_result`, as required |
| `failed` | Retained in `surrogate_binding`; requested count/seed also in failed summary | Null statistics, valid count, `k`, and p remain empty |
| `success` | `surrogate_binding == analysis_result["shuffle_binding"]` | Complete and unchanged |
| Failed band / invalid fit | Retained in `surrogate_binding` | Estimates, q-rows, sensitivity, and shuffle result are cleared |
| Cascade | `surrogate_binding is None` | Upload-only shuffle panel/result not applicable |

Because `surrogate_binding` is included in the snapshot dictionary before `snapshot_key` is computed, changing count/seed correctly changes snapshot identity, while rebuilding identical content produces the same key and a new UUID that duplicate detection rejects.

No unresolved root cause remains for the initial finding.

## 5. Architectural Observations

- The correction preserves the clean boundary between execution result (`analysis_result["shuffle_*"]`) and configuration provenance (`snapshot["surrogate_binding"]`). This is preferable to putting selected values into `not_run` result fields, which would have violated Sub-feature 3.
- Deep-copying the binding maintains snapshot immutability. Later widget or session-state changes cannot mutate it.
- The canonical snapshot hash continues to provide idempotent saves; no special-case replacement or deduplication logic was needed.
- Existing original-file hashing remains independent of the DataFrame structure and clears with the upload database, while saved snapshots persist across file/config changes.
- `plan.md` accurately reports 22 snapshot checks and 52 UI checks, all 16 feasible scripts, and the unchanged 19-error typecheck baseline. `feature.md` continues to mark the sub-feature as awaiting review rather than prematurely accepted.
- `architecture.md` remains unchanged, and no dependency, network call, protocol change, or numerical behavior change was introduced.
- HEAD-only `app_revision` still does not identify uncommitted working-tree changes. This was already documented as a limitation rather than an additional acceptance defect; the required app revision is present.

## 6. Testing and Verification

### Focused checks

| Command / probe | Result |
|---|---|
| `.venv/bin/python validation/snapshots.py` | **PASS**, all 22 checks, including pre-run/failed-band provenance, required binding, idempotency, stale rejection, immutability, and original-byte lifecycle. |
| `.venv/bin/python validation/results_ui.py` | **PASS**, all 52 checks, including save/rerun/change-file/change-config and all new surrogate-provenance statuses. |
| `.venv/bin/python validation/results_model.py` | **PASS**, all 37 checks. |
| `.venv/bin/python validation/shuffle_results.py` | **PASS**, all 17 checks. |
| Unstubbed upload save with pre-run `37/9` | **PASS**, no exception; full `surrogate_binding` retained, `not_run` numerical fields remain `None`. |
| `git diff --check` | **PASS**, no whitespace errors in tracked changes. |

### Full feasible validation harness

All 16 feasible runnable scripts were executed and passed:

1. `validation/band_rule.py` — **PASS**, all 49 checks.
2. `validation/cascade_pipeline.py` — **PASS**.
3. `validation/default_fit_band.py` — **PASS**; optional participant-series rows skipped because files were absent.
4. `validation/fgn_width_baseline.py` — **PASS**.
5. `validation/fou_subtract_one.py` — **PASS**.
6. `validation/hq_fit_quality.py` — **PASS**.
7. `validation/iaaft_test.py` — **PASS**, including numerical and diagnostic pins.
8. `validation/negative_q_damage.py` — **PASS**.
9. `validation/package_vs_ref.py` — **PASS**, maximum relative error `1.942e-16`.
10. `validation/protocol_check.py` — **PASS**, unchanged protocol SHA-256.
11. `validation/q_grid.py` — **PASS**.
12. `validation/results_model.py` — **PASS**.
13. `validation/results_ui.py` — **PASS**.
14. `validation/shuffle_results.py` — **PASS**.
15. `validation/snapshots.py` — **PASS**.
16. `validation/surrogate_test.py` — **PASS**, including seeded shuffle results and NaN-width guard.

`validation/iaaft_phase0.py` was **not run** under the established owner-approved waiver for unavailable external NoLiTSA oracle fixtures. No Phase 0 rerun is claimed.

### Typecheck

| Command | Result |
|---|---|
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | **19 errors**, all at pre-existing engine/DFA/MF-DFA baseline locations; no new errors. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/` | Exit 1 with **19 errors, 2574 warnings**. The error baseline is unchanged; the acceptance criterion prohibits new errors, not pre-existing warnings. |

### Requirements verified

- Saving requires explicit user action and does not occur automatically on reruns.
- Saved content is immutable and repeated identical saves are idempotent; changed configurations create new result IDs.
- Uploaded-result identity and original-file hash are required, with invalid metadata blocked in both UI and pure builder.
- Failed-band snapshots clear estimates and shuffle results while retaining metadata/QC/status and now complete selected surrogate provenance.
- UUID, UTC timestamp, source file, signal type, schema version, original-file hash, app revision, package versions, config hash/version, display sampling rate, and cascade generation parameters are retained where applicable.
- Original input bytes and DataFrames are not modified.
- Saved-results display and mixed-primary-config warning work without merging or harmonizing rows.
- Stale surrogate results cannot be attached to snapshots.

### Tests not run / limitations

- No visual browser inspection was performed; AppTest verified state, rendered elements, and exceptions.
- No participant-series files were available for real-data snapshots. Controlled upload bytes and synthetic app-grid results were used instead.
- The external-oracle Phase 0 script remains waived rather than rerun.

## 7. Recommended Action Order

1. **Accept Sub-feature 4** based on the corrected implementation and verification recorded here.
2. Record its accepted status and actual verification through the normal project workflow; do not mark the overall five-part feature complete.
3. Start Sub-feature 5 only with explicit approval. Serialize `surrogate_binding` as configuration provenance independently of `analysis_result["shuffle_*"]`, preserving empty `not_run` result fields.
4. Ensure summary/detail CSV exports use saved snapshots only and perform no MF-DFA or surrogate recomputation.
5. Preserve the current deep-copy/idempotency and stale-binding checks when implementing export.

## 8. Remaining Uncertainties

- No participant-series provenance was generated because the optional real files were absent; original-byte behavior was verified with controlled upload bytes and actual upload-page AppTests.
- HEAD-only app revision does not encode a dirty working tree. This remains a provenance limitation, not an acceptance defect under the current specification.
- Browser visual presentation was not assessed. This acceptance recommendation concerns schema correctness, lifecycle behavior, and AppTest output.
- The implementation remains uncommitted in the reviewed working tree, which is repository state rather than a correctness issue.
