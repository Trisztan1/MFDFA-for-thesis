# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-11.
- **Scope:** Sub-feature 3, “Thesis execution safety and controls,” reviewed against `feature.md` R23–R28 and acceptance criteria 5–9, 15–16, and 19 where applicable. The review covers duplicate uploads, execution signatures, exact-duplicate short-circuiting, changed-content/cross-participant/re-label guards, confirmation binding, legacy-schema blocking, thesis clear behavior, and protocol fingerprints. Sub-feature 4 was not reviewed.
- **Git state:** Branch `batch-thesis-collection`, HEAD `b4b3c55` (`fix(batch): report progress completion for failed files`). Only `feature.md` was modified in the working tree at review time. `git diff --check` passed.
- **Files inspected:** `utils/batch.py` (execution signatures and guards), `utils/snapshots.py` (fingerprint payload and primary filtering), `pages/upload.py` (duplicate upload, confirmation, clear actions), `utils/results_ui.py` (thesis warnings/downloads), and `validation/batch.py`.
- **Change control:** No source code, existing documentation, configuration, dependency, protocol, or data file was changed. Only this review report was added.

## 2. Executive Summary

**Sub-feature 3 is correct and recommended for acceptance. No in-scope correctness defect was found.**

The implementation establishes a coherent thesis-safety model:

- identical duplicate uploads are silent, while changed bytes under an existing basename warn and are ignored;
- canonical signatures cover identity, content, source, display rate, schema, protocol, shuffle selection, seed/count, and app/software identity;
- valid exact duplicates avoid MF-DFA and surrogate execution, while invalid duplicates use the permitted analyze-then-deduplicate path;
- changed content and cross-participant reuse block before numerical computation;
- saved-row and same-batch relabeling require deterministic confirmation;
- confirmations are invalidated by changed inputs, recomputed at click time, and reset after runs;
- any non-schema-2 thesis snapshot blocks execution until confirmed clear;
- thesis clear is confirmation-gated, Streamlit-safe, and narrowly scoped; and
- protocol fingerprints ignore derived per-length values while changing for every requested protocol field.

Existing AppTests and pure guard tests pass, as do additional reviewer probes for every fingerprint field, different signal lengths, immutability, and guard-signature stability/change.

## 3. Findings

### No correctness defects identified in the reviewed safety implementation

- **Severity:** Informational
- **Confidence:** Confirmed within the reviewed scope
- **Location:** `utils/batch.py:125-279`, `utils/batch.py:453-682`, `utils/snapshots.py:143-230`, `pages/upload.py:116-146`, `pages/upload.py:168-420`, and `pages/upload.py:464-505`.
- **Evidence:** The complete `validation/batch.py` suite passes, including exact duplicates, all signature-only changes, changed bytes, cross-participant reuse, same-batch relabeling, legacy schemas, invalid-toggle canonicalization, click-time confirmation, clear isolation, and reset behavior. Additional reviewer probes confirmed:
  - equal fingerprints across different signal lengths;
  - a different fingerprint for every tested requested config field;
  - unchanged snapshot and `config_hash` after fingerprinting;
  - stable guard signatures for identical inputs and changed signatures for file/seed changes.
- **Assessment:** R23–R28 are implemented consistently with the specification. No correction is required.

## 4. Diagnostic Investigation

### R23: duplicate-upload behavior

`add_to_session_state` hashes incoming duplicate-basename bytes and compares them with the separately stored original hash. Identical content leaves the existing frame/metadata untouched without a warning. Different content produces a warning naming the file and does not replace the original frame. Existing new-file hash/parse behavior is unchanged.

The committed AppTest verifies both silence for identical bytes and warning/preservation for changed bytes.

### R24: execution signatures and guard behavior

The signature payload includes all specified fields. Saved signatures derive surrogate count/seed from `surrogate_binding`, app/software provenance from the snapshot, and protocol fingerprints from the requested config.

`canonical_shuffle_state` maps invalid-band/invalid-fit to `not_applicable`, valid `not_run` to `off`, and success/failed to `on`. Because an invalid stored signature uses `not_applicable` while an incoming toggle is `on`/`off`, invalid exact duplicates correctly proceed to one analysis and final-key deduplication. Valid exact matches are returned in `guard.duplicates` and consumed by `run_batch` without analysis or surrogate calls. Confirmation comparison removes shuffle state only for invalid stored snapshots, preventing meaningless toggle warnings while retaining all other signature checks.

Guard evaluation covers only eligible files. It blocks changed content under an existing participant/puzzle and same-hash use under another participant. It warns for saved same-participant/different-puzzle relabeling and for other signature differences. A separate pairwise loop over eligible current files catches identical bytes assigned to different puzzle orders within one batch. Final `snapshot_key` checking remains in the runner.

### R25: confirmation lifecycle

The guard hash incorporates participant/group/rate/shuffle/count/seed, eligible file identities/orders/hashes, block and confirmation messages, duplicate mapping, and saved-row IDs/keys/schemas. This is sufficient to change consent when relevant current inputs or conflicting rows change.

The checkbox callback records the currently rendered guard hash. The run handler recomputes guards and requires the recorded hash to match the click-time hash before proceeding. A pending reset is consumed before widget instantiation after each run. Reviewer probes confirmed deterministic stability for unchanged inputs and changed signatures for file and seed changes; AppTests confirm invalidation and post-run reset.

### R26–R27: legacy block and thesis clear

Any schema value other than the current `"2"` causes an early guard return with a block and no duplicate/confirmation work. The thesis table independently displays the legacy warning, and the batch panel shows the block/disabled reason. Clearing the thesis collection removes that state.

The clear callback empties only `mfdfa_saved_results` and `mfdfa_batch_outcome` and resets its confirmation before the next rerun. Empty collections disable the clear action and suppress downloads. Uploads and the manual collection are untouched. Existing AppTests confirm no Streamlit exception and the expected isolation.

### R28: protocol fingerprint

`protocol_payload` includes exactly the requested config fields and excludes effective counts, band indices, and `config_hash`. It emits `N//4` only when the stored lag stop matches `log10(qc.n_observations // 4)` within `1e-12`; otherwise it preserves the literal stop. Incoming fixed batch configs use the same serializer without MF-DFA.

`primary_protocol_fingerprints` retains the existing primary-eligible-only warning scope. Different-length snapshots share the `N//4` token and therefore one fingerprint.

The reviewer changed each of these fields independently and confirmed a different fingerprint every time:

- requested lag count/start and q start/stop/count;
- DFA order;
- all three robust-width settings;
- band margin, minimum decades, minimum points, and band-rule version.

The existing committed non-default-lag-stop check also passes. Fingerprint computation did not mutate the snapshot or its exported `config_hash`.

## 5. Architectural Observations

- Guard evaluation is pure and separate from Streamlit. The upload page owns widgets, confirmation state, collection commits, and clear callbacks.
- Pre-run signatures and final `snapshot_key` serve different purposes appropriately: efficient exact-match avoidance and authoritative content deduplication.
- The invalid-shuffle `not_applicable` token preserves the fixed schema while accurately representing that the toggle has no execution effect.
- Early legacy-schema return avoids numerical computation and avoids interpreting old snapshots through the new signature contract.
- Fingerprinting reuses snapshot QC/config data without recomputation or export-schema changes.
- `app_revision` remains HEAD-only, so uncommitted working-tree changes are not uniquely represented. This is an existing documented provenance limitation, not a new Sub-feature 3 defect; app/software identity changes that are represented participate in signatures as required.

## 6. Testing and Verification

| Command / probe | Result |
|---|---|
| `.venv/bin/python validation/batch.py` | **PASS**, including all execution-guard, confirmation, duplicate, legacy, clear, and upload-byte checks. |
| Reviewer fingerprint probe | **PASS**: different lengths equal; all tested requested-field changes differ; snapshot/config hash unchanged. |
| Reviewer guard-signature probe | **PASS**: stable for identical inputs; changes for uploaded-file and seed changes. |
| `.venv/bin/basedpyright utils/pipeline.py utils/batch.py utils/snapshots.py utils/csv_export.py utils/results_ui.py --level error` | **0 errors, 0 warnings, 0 notes**. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | Exit 1 with **13 expected errors** and no unexpected errors. |
| `git diff --check` | **PASS**, no output. |

The full 18-script feasible harness passed during the preceding pipeline review; the directly affected batch suite was rerun for this review. `validation/iaaft_phase0.py` remains unrun under the external-oracle waiver. No real participant data or browser-based visual inspection was used.

## 7. Recommended Action Order

1. **Accept Sub-feature 3.** No corrective implementation is required by this review.
2. Proceed to independent review of Sub-feature 4’s manual collection, split exports, and manual clear behavior.

## 8. Remaining Uncertainties

- Browser rendering and physical download interaction were not inspected; AppTests covered widget state, warnings, rendered tables/downloads, and exceptions.
- No production-scale timing benchmark was performed for repeated nine-file × 100-surrogate runs. The zero-call duplicate behavior was verified directly instead.
- Later manual collection/export changes remain outside this acceptance assessment.
