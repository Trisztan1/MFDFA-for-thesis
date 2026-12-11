# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-11.
- **Scope:** Sub-feature 4, “Manual collection and split exports,” reviewed against `feature.md` R29–R33 and acceptance criteria 10–14. The review covers manual-only save routing, upload/cascade snapshots, distinct hardness re-saves, manual table/downloads, export schema/prefixes, clear isolation/reset behavior, and preservation of analysis behavior.
- **Git state:** Branch `batch-thesis-collection`, HEAD `5787d83` (`docs(feature): mark thesis execution safety done`). The working tree was clean at review time. `git diff --check` passed.
- **Files inspected:** `pages/mf_dfa.py`, `utils/results_ui.py`, `utils/csv_export.py`, `utils/snapshots.py`, `validation/results_ui.py`, `validation/export.py`, and relevant export checks in `validation/batch.py`.
- **Change control:** No source code, existing documentation, configuration, dependency, protocol, or data file was changed. Only this review report was added.

## 2. Executive Summary

**Sub-feature 4 is correct and recommended for acceptance. No in-scope correctness defect was found.**

The MF-DFA page now has a genuinely separate manual workflow:

- upload and cascade saves append only to `mfdfa_manual_results`;
- upload saves still require valid identity/hash and an explicit hardness;
- cascade saves retain empty identity and hardness;
- changing only hardness produces a distinct manual snapshot and key;
- the manual table includes the existing fields, total count, hardness, and cascade dashes;
- manual downloads use the `mfdfa_manual_` prefix and the same 179/11-column schemas as thesis exports;
- protocol/execution guards and batch outcome are absent from the manual page;
- manual clear is confirmation-gated, disabled while empty, Streamlit-safe, and narrowly scoped; and
- existing analysis/band/status behavior remains intact.

Focused validation, export tests, and reviewer AppTests all passed. All five feature sub-features have now received favorable independent reviews, so the feature is ready for the owner’s completion decision.

## 3. Findings

### No correctness defects identified in the manual collection or split exports

- **Severity:** Informational
- **Confidence:** Confirmed within the reviewed scope
- **Location:** `pages/mf_dfa.py:113-134`, `pages/mf_dfa.py:282-362`, `utils/results_ui.py:178-400`, and `utils/csv_export.py:497-526`.
- **Evidence:** Existing suites pass for upload/cascade saves, idempotency, changed configurations/files, malformed snapshots, manual table/download behavior, schema/join/precision, and manual clear. Additional reviewer AppTests confirmed:
  - saving the same analysis first with `easy` and then `hard` creates two manual snapshots with different keys while a thesis sentinel remains unchanged;
  - a cascade save creates a manual row with `None` participant, puzzle, group, and hardness, displays `—` for all four, and leaves the thesis sentinel unchanged.
- **Assessment:** R29–R33 are implemented as specified. No correction is required.

## 4. Diagnostic Investigation

### R29: manual save routing and snapshot identity

Both calls to `render_save_action` explicitly pass `results_key=rui.MANUAL_RESULTS_KEY`. The upload path also passes the selected `puzzle_hardness` into `build_snapshot` and retains the previous identity/hash save gates. The cascade path passes no identity, source file, upload hash, sampling rate, or shuffle binding, and its hardness resolves to `None`.

Hardness is stored at snapshot top level and therefore participates in `snapshot_key`. The reviewer’s two-save UI probe produced manual hardness values `['easy', 'hard']`, two distinct keys, and an untouched thesis collection. Re-saving unchanged content remains idempotent through the existing duplicate check.

### R30: manual table and export split

The page bottom renders only the manual collection. The shared table includes all existing columns plus hardness and a total count. Cascade null fields use `—`, verified directly for participant, puzzle, group, and hardness.

`build_export_bundle` accepts only the default empty prefix and `manual_`. The filename templates produce:

- default: `mfdfa_summary_<id>.csv` and `mfdfa_q_values_<id>.csv`;
- manual: `mfdfa_manual_summary_<id>.csv` and `mfdfa_manual_q_values_<id>.csv`.

Both variants serialize the same snapshots with the same 179 summary and 11 q columns. Export checks confirm exact bytes, filenames, joins, full precision, empty-value behavior, and no recomputation.

### R31: manual clear

The clear action uses an `on_click` callback that empties only `mfdfa_manual_results` and resets its confirmation before the next rerun. The button requires both a nonempty collection and a checked confirmation; it is disabled while empty. The download renderer returns immediately for an empty collection, so the section disappears after clear.

Committed AppTests confirm that uploads and thesis rows remain intact, confirmation resets without a Streamlit exception, and downloads are hidden.

### R32–R33: isolation and analysis preservation

The manual table call sets `show_mixed_config_warning=False`; the page does not evaluate execution signatures, cross-participant guards, or batch outcomes. No thesis table or thesis downloads are rendered on this page.

Existing results-UI checks continue to pass for prescribed/manual bands, invalid fits/bands, sensitivity states, shuffle lifecycle, cascade theory, and the staged single-call pipeline. Manual results retain `analysis_status` and `is_prespecified_band` through the unchanged shared result/snapshot model.

## 5. Architectural Observations

- Explicit collection-key injection at save call sites preserves a single snapshot/table implementation while making thesis/manual ownership unambiguous.
- The manual page initializes only its own collection; the upload page owns thesis initialization and downloads.
- The export prefix changes filenames only, not schema or snapshot contents, which is the correct split-export boundary.
- Reusing `snapshot_key` gives the specified distinct-hardness behavior without introducing replacement or per-row mutation semantics.
- Callback-based clear confirmation follows Streamlit’s widget-state rules and mirrors the already reviewed thesis clear pattern safely.
- No new dependency, network call, disk persistence, raw-signal export, or engine/numerical change was introduced.

## 6. Testing and Verification

| Command / probe | Result |
|---|---|
| `.venv/bin/python validation/results_ui.py` | **PASS**, including manual upload/cascade saves, idempotency, table/download behavior, and manual clear. |
| `.venv/bin/python validation/export.py` | **PASS**, including manual/default filenames, identical schemas, joins, precision, empty values, and no recomputation. |
| Reviewer upload AppTest: save `easy`, then `hard` | **PASS**: two manual snapshots, distinct keys, no exception, thesis sentinel unchanged. |
| Reviewer cascade AppTest with thesis sentinel | **PASS**: manual cascade with empty identity/hardness, table dashes, no exception, thesis unchanged. |
| `.venv/bin/basedpyright utils/pipeline.py utils/batch.py utils/snapshots.py utils/csv_export.py utils/results_ui.py --level error` | **0 errors, 0 warnings, 0 notes**. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | Exit 1 with **13 expected errors**, no unexpected errors. |
| `git diff --check` | **PASS**, no output. |

The full 18-script feasible harness passed during the pipeline review, and affected batch/UI/export suites were rerun during subsequent reviews. `validation/iaaft_phase0.py` remains unrun under the external-oracle waiver. No real participant data or browser-based visual inspection was used.

## 7. Recommended Action Order

1. **Accept Sub-feature 4.** No corrective implementation is required.
2. With all five sub-features independently reviewed favorably, proceed to the owner-approved `/complete` stage: archive the specification, update `architecture.md` and `plan.md`, and record the actual verification results without changing the accepted implementation scope.

## 8. Remaining Uncertainties

- Browser layout and physical download clicks were not inspected; AppTests verified rendered elements, state, download arguments, and absence of exceptions.
- No production-scale batch performance benchmark or real participant data was used.
- This review recommends the feature for the completion decision; it does not itself mark the feature complete or update architecture/roadmap documents.
