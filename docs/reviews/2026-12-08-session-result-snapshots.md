# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-08.
- **Scope:** Every current Sub-feature 4 change, reviewed against `feature.md:264-306`, including immutable session snapshots, save/idempotency behavior, provenance, original-file hashing, upload/session lifecycle, saved-results display, and stale-surrogate rejection.
- **Git state:** Branch `main`, HEAD `fd7887304de8dc476f7bbe74c7b4e59027679959`, four commits ahead of `origin/main`. No staged changes.
- **Changed/new files inspected in full:**
  - `utils/snapshots.py` — new pure snapshot/provenance builder and canonical hashing.
  - `validation/snapshots.py` — new pure snapshot and upload AppTest checks.
  - `utils/results_ui.py` — saved-result state, explicit save action, table, mixed-config warning.
  - `pages/mf_dfa.py` — upload/cascade snapshot actions and metadata wiring.
  - `pages/upload.py` — original-byte hashing and upload-metadata lifecycle.
  - `utils/pages_logic.py` — separate original-file hash store and `empty_metrics` exposure in `utils/results.py`.
  - `validation/results_ui.py` — expanded save/rerun/change-file/change-config AppTests.
  - `feature.md` and `plan.md` — implementation status and claimed verification.
- **Related material inspected:** Sub-feature 1–3 implementations and reviews, `feature.md`, upload/file state helpers, validation fixtures, and Streamlit session-state guidance.
- **Change control:** This review changed no implementation, existing documentation, configuration, dependency, protocol, or data file. Only this report was added.

## 2. Executive Summary

**Sub-feature 4 is not ready for acceptance because one confirmed provenance requirement is incomplete.**

The main implementation is otherwise well designed:

- saving occurs only through explicit buttons;
- snapshots deep-copy the complete analysis result and are appended as independent objects;
- unchanged re-saving is idempotent through a canonical content hash, while changed configurations create new result IDs;
- failed-band snapshots retain status/QC/provenance while clearing estimates and surrogate output;
- stale surrogate summaries are rejected through binding and active-band checks;
- original uploaded bytes are hashed and parsed from the same byte buffer without changing the DataFrame contract;
- upload/cascade generation metadata, software versions, configuration hashes, and display sampling rate are retained; and
- mixed primary-eligible configurations produce a visible warning.

**Blocking finding:** snapshots saved before a surrogate run—and failed-band snapshots, which also use `not_run`—drop the selected surrogate count and seed. `current_shuffle_binding` is passed into the builder but used only for success/failure validation, never retained. This violates the requirement to record all analysis/surrogate parameters and seeds and leaves pre-run saved records without complete configuration provenance.

All 19 snapshot checks and 49 UI checks pass, but no assertion covers this `not_run` provenance case. All 16 feasible validation scripts pass, and typecheck remains at the 19-error baseline with no new errors.

## 3. Findings

### `not_run` snapshots discard the selected surrogate count and seed

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:**
  - Binding construction: `pages/mf_dfa.py:193-196`.
  - Binding passed but not retained: `pages/mf_dfa.py:283-293`.
  - Success/failure-only use of binding: `utils/snapshots.py:191-212`.
  - Snapshot dictionary lacking surrogate configuration: `utils/snapshots.py:268-297`.
  - Empty `not_run` summary fields: `utils/results.py:93-117`.
- **Evidence:** A real AppTest saved an ordinary upload result before any surrogate execution. The UI defaults were `n_surrogates = 100` and `surrogate_seed = 0`. The saved analysis payload contained:
  ```text
  {'shuffle_status': 'not_run',
   'shuffle_n_requested': None,
   'shuffle_seed': None,
   'shuffle_binding': None}
  ```
  The top-level snapshot had no surrogate/binding provenance keys. `current_shuffle_binding`, which contains the selected count and seed, was supplied to `build_snapshot` but is only consulted when status is `success` or `failed`.
- **Problem:** Pre-run snapshots cannot reconstruct the surrogate configuration selected at save time. Invalid-band snapshots have the same gap because their summaries are sanitized to `not_run`. Successful and failed surrogate runs retain count/seed through their summaries, so the defect is specific to `not_run` records.
- **Root cause:** Surrogate configuration is treated only as validation input for an existing surrogate result, not as provenance that must be saved independently of execution status. The `not_run` schema intentionally empties numerical fields, and no separate provenance field compensates for it.
- **Impact:** Saved upload/invalid records do not contain all required analysis/surrogate parameters and seeds. This weakens reproducibility and violates Sub-feature 4 requirement 6 and the acceptance requirement for saved upload/invalid provenance. It also leaves Sub-feature 5 without a complete source for the selected configuration on pre-run rows.
- **Recommended correction:** Preserve the supplied binding as a separate provenance field on upload snapshots, for example a deep-copied `surrogate_binding` or explicit surrogate parameter fields, regardless of `not_run`/`success`/`failed` status. Use `None` for cascades, where no surrogate configuration applies. Do **not** repopulate `shuffle_n_requested`, `shuffle_seed`, null statistics, or other `shuffle_` result fields on `not_run`; those must remain empty under Sub-feature 3. The new provenance should automatically participate in the existing snapshot content hash without altering numerical behavior.
- **Regression test:** Save an upload result with a non-default surrogate count/seed but without running the test. Assert `shuffle_status == "not_run"`, existing numerical `shuffle_` fields remain empty, and the new provenance field preserves the selected count and seed. Add the same assertion for a failed-band snapshot. Verify unchanged re-saving remains idempotent and successful/failed-run snapshots retain their current behavior.

## 4. Diagnostic Investigation

### Confirmed mechanism

1. The page constructs `binding = rr.shuffle_binding(result, signal, n_surrogates, seed_surrogate)` on every upload analysis rerun.
2. If no test is run, `result.update(rr.empty_shuffle_summary())` attaches `not_run` with empty count, seed, binding, and numerical fields.
3. `build_upload_snapshot` passes `current_shuffle_binding=binding` into `build_snapshot`.
4. `build_snapshot` checks that binding only when `shuffle_status` is `success` or `failed`; `not_run` skips the check.
5. The final snapshot dictionary records app/config/input provenance but has no field for `current_shuffle_binding`.

The behavior is therefore not a test-fixture artifact or a hashing error. It is a direct omission in snapshot assembly.

### Areas investigated with no defect found

- **Immutability:** `build_snapshot` deep-copies the result, and `append_saved_result` deep-copies again. Later mutation of the current result/config cannot alter saved content.
- **Idempotency:** `snapshot_key` excludes `result_id`, timestamp, and itself, so rebuilding identical content produces the same key but a different UUID; only the first is appended. Changed analysis content produces a new key and result ID.
- **Stale-surrogate rejection:** success/failure requires a matching current binding and exact active-band equality. Page-level stale invalidation resets mismatched summaries to `not_run` before saving.
- **Original bytes:** `uploaded_file.getvalue()` supplies one byte string for both SHA-256 and `pd.read_csv(io.BytesIO(...))`; DataFrames remain separate in `st.session_state.database`.
- **Failed records:** invalid status or `can_fit == False` clears active estimates, q-rows, sensitivity estimates, cascade reference, and shuffle output while retaining status/QC/configuration and identity.

## 5. Architectural Observations

### Correct design choices

- Pure snapshot construction is separated from Streamlit state and explicit save actions, matching the project’s thin-page/testable-helper direction.
- The canonical content hash provides idempotent re-saving without weakening immutability or reusing UUIDs for changed content.
- The original-file hash store is separate from DataFrames and is cleared with the database; saved results are not cleared on file load or analysis reset.
- `analysis_signal_sha256` supplements the original-file hash with the actual numeric signal used in computation, which is useful for detecting content changes.
- `display_sampling_rate_hz` is stored separately from the MF-DFA config. Band scales remain sample-based, and no unavailable `removed_pct` is reconstructed.
- Upload and failed/cascade snapshots have distinct, appropriate required provenance. Cascade rows include `n_levels`, split `p`, and generation seed with empty participant/group/puzzle fields.
- The saved-results table uses top-level status/eligibility/config metadata and warns only when primary-eligible rows have more than one distinct config hash. Rows are not silently merged or harmonized.
- `feature.md` marks the sub-feature as awaiting review, and `plan.md`’s claimed counts match the actual 19 snapshot and 49 UI checks and the 16 feasible scripts.
- `architecture.md` was not changed prematurely. No new dependencies, network calls, protocol edits, or surrogate numerical changes were introduced.

### Provenance limitation beyond the blocking finding

- `app_revision()` returns current `git HEAD` only. Snapshots created while the working tree has uncommitted changes—including this reviewed development state—do not record a dirty marker or working-tree diff hash. The specification asks for an app revision and HEAD technically supplies one, so this is not classified as a separate acceptance defect. For stronger deployment provenance, consider recording a dirty flag or content revision later; do not conflate HEAD alone with an exact dirty working-state snapshot.

## 6. Testing and Verification

### Focused snapshot and UI checks

| Command / probe | Result |
|---|---|
| `.venv/bin/python validation/snapshots.py` | **PASS**, all 19 checks: deep-copy immutability, canonical key/idempotency, changed config, invalid sanitization, cascade provenance, stale binding rejection, identity/hash requirements, and upload-byte lifecycle. |
| `.venv/bin/python validation/results_ui.py` | **PASS**, all 49 checks, including explicit save, rerun persistence, duplicate save, changed config/file, invalid metadata, failed-band save, cascade save, mixed-config warning, and stale-shuffle exclusion. |
| `.venv/bin/python validation/results_model.py` | **PASS**, all 37 checks. |
| `.venv/bin/python validation/shuffle_results.py` | **PASS**, all 17 checks. |
| Reviewer `not_run` provenance AppTest inspection | **FAIL**, reproduced the finding: UI selection `100/0`, saved fields `None/None/None`, and no alternate surrogate-provenance key. |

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
10. `validation/protocol_check.py` — **PASS**, unchanged protocol hash.
11. `validation/q_grid.py` — **PASS**.
12. `validation/results_model.py` — **PASS**.
13. `validation/results_ui.py` — **PASS**.
14. `validation/shuffle_results.py` — **PASS**.
15. `validation/snapshots.py` — **PASS**.
16. `validation/surrogate_test.py` — **PASS**.

`validation/iaaft_phase0.py` was **not run** under the established owner-approved waiver for unavailable external NoLiTSA oracle fixtures. No Phase 0 rerun is claimed.

### Typecheck and diff checks

| Command | Result |
|---|---|
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | **19 errors**, all at existing engine/DFA/MF-DFA baseline locations; no new errors. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/` | Exit 1 with **19 errors, 2558 warnings**. The error baseline is unchanged; warnings are not new errors under the acceptance criterion. |
| `git diff --check` | **PASS**, no whitespace errors in tracked changes. |

### Requirements verified as correct

- No result is saved automatically on analysis reruns; saving requires a button click.
- Deep-copy immutability, idempotent duplicate detection, and new-result behavior on changed config are implemented and tested.
- Uploaded-result identity and original-file hash are required before saving; invalid metadata disables the button and pure builder rejects invalid inputs.
- Failed-band snapshots clear estimates and retain required metadata/QC/status.
- UUID, UTC timestamp, source filename, signal type, schema version, original-file hash, app revision, package versions, config hash/version, display sampling rate, and cascade generation parameters are attached where applicable.
- Saved rows survive file/config changes, old content remains unchanged, and mixed primary configurations warn visibly.
- Stale surrogate summaries cannot be attached to saved snapshots.
- Original uploaded bytes and DataFrame structures remain unmodified.

### Tests not run / limitations

- No visual browser inspection was performed; AppTest inspected state, rendered elements, and exceptions.
- No participant-series files were available for real-data snapshots. Synthetic and controlled app-grid fixtures were used.
- The external-oracle Phase 0 script remains waived rather than rerun.

## 7. Recommended Action Order

1. **Add independent surrogate-parameter provenance for every upload snapshot, including `not_run` and invalid records.** Keep Sub-feature 3’s empty numerical fields unchanged.
2. **Add focused pure and AppTest regressions for pre-run and failed-band snapshots** with non-default count/seed, and recheck idempotency.
3. **Rerun `validation/snapshots.py`, `validation/results_ui.py`, and the project typecheck.** The already-run 16-script harness provides a green regression baseline for unrelated numerical behavior.
4. **Review Sub-feature 4 again before acceptance or starting Sub-feature 5.** Ensure export consumes the new provenance without recomputing surrogate or MF-DFA results.

## 8. Remaining Uncertainties

- The missing `not_run` provenance is confirmed directly. Whether the intended schema names it `surrogate_binding`, separate fields, or another canonical provenance object is an implementation choice; the requirement is that selected parameters be retained independently of execution status.
- HEAD-only revision metadata does not identify uncommitted working-tree changes. This is recorded as a provenance limitation, not a second acceptance finding.
- No real participant-file hashes or snapshots were generated; original-byte behavior was verified with controlled uploaded bytes and an actual upload-page AppTest.
- Browser layout was not assessed. The acceptance blocker is schema/provenance correctness, not visual presentation.
