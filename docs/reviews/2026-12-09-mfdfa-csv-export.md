# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-09.
- **Scope:** Every current Sub-feature 5 change, reviewed against `feature.md:312-357`, including pure summary/q-level CSV serialization, client-side downloads, filenames, schema/join/precision guarantees, status/empty-value handling, validation, and documentation.
- **Git state:** Branch `main`, HEAD `c5a74e96804487e5a61affd75bdbe42f8180823d`, five commits ahead of `origin/main`. No staged changes.
- **Changed/new files inspected in full:**
  - `utils/csv_export.py` — pure schema definition and CSV serializer.
  - `utils/results_ui.py` — client-side summary/q-value download rendering.
  - `pages/mf_dfa.py` — download integration after saved results.
  - `validation/export.py` — pure schema, join, precision, encoding, state, immutability, and no-recomputation checks.
  - `validation/results_ui.py` — focused download AppTests and malformed-session probe.
  - `feature.md` and `plan.md` — implementation status and claimed verification.
- **Related material inspected:** `utils/snapshots.py`, `utils/results.py`, prior Sub-feature 1–4 implementations/reviews, and the frozen validation harness.
- **Change control:** This review changed no implementation, existing documentation, configuration, dependency, protocol, or data file. Only this report was added.

## 2. Executive Summary

**Sub-feature 5 is ready for acceptance.** No in-scope correctness defect was found in the complete current diff.

The implementation meets the export contract:

- one summary row per saved snapshot and one q-row per `result_id × band × q`;
- stable, explicitly documented summary and q-level column orders;
- correct summary/detail joins through `result_id`;
- exact float64 round trips through Python `repr`, with empty fields for unavailable values;
- no index column, nested list/dict cell, q-specific wide column, or raw signal data;
- distinct primary/manual/invalid, success/not-run/failed, sensitivity-unavailable, and cascade behavior;
- complete active/sensitivity/band/QC/config/shuffle/provenance fields;
- filesystem-safe UTC filenames shared by each summary/q pair;
- in-memory client-side bytes only, with no automatic disk writes or external calls; and
- no MF-DFA, theoretical-spectrum, or surrogate recomputation and no snapshot mutation.

All 53 export checks and 61 UI checks pass. All 17 feasible runnable validation scripts pass. The new export/UI/test modules independently have zero typecheck errors; the full project remains at the documented 19-error baseline. `validation/iaaft_phase0.py` remains unrun under the established external-oracle waiver.

## 3. Findings

### CSV schemas, joins, and precision are correct

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `utils/csv_export.py:42-244`, `utils/csv_export.py:289-457`, and `utils/csv_export.py:460-519`.
- **Evidence:** `SUMMARY_COLUMNS` contains 178 unique columns in a stable order covering snapshot identity/provenance, selected surrogate binding, analysis flags, active metrics, sensitivity, three bands, QC, MF-DFA config, cascade theory, and detailed shuffle fields. `Q_VALUE_COLUMNS` contains exactly the 11 required columns.
- **Verification:** Tests confirm one summary row per snapshot, preserved saved order and unique IDs, one q-row per stored q-row, and every q `result_id` present in the summary. Invalid-band records have no q rows. Active and sensitivity q-bands are both present when available.
- **Precision:** `_cell` emits `repr` for finite floats, and tests verify exact round trips for summary robust width and q-level q/alpha values. Booleans and integers have stable scalar forms; `None` and non-finite floats become empty fields.
- **Assessment:** The summary/detail schema satisfies the specified joins, precision, and stable-column requirements.

### Provenance, statuses, and empty-value behavior are correct

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `utils/csv_export.py:303-424` and `utils/csv_export.py:434-457`.
- **Evidence:** Summary rows flatten snapshot fields rather than recomputing them. They include original-file and analysis-signal hashes, participant/puzzle/group, display sampling rate, app revision, software versions, config/version, generation parameters, and the separate surrogate binding introduced in Sub-feature 4.
- **State behavior:** Successful shuffle rows include complete null summaries and both bindings. `not_run` preserves selected count/seed only in `surrogate_binding_*` while numerical `shuffle_` fields remain empty. Failed runs keep status/reason/config with null statistics empty. Manual results remain exploratory and sensitivity-free. Invalid bands keep status/QC and selected surrogate provenance but have empty estimates and no q rows. Unavailable sensitivity leaves a valid primary with empty sensitivity metrics. Cascade rows contain finite-q/asymptotic theoretical widths and errors; upload rows leave those fields empty.
- **Assessment:** Statuses remain distinguishable and unavailable values are not fabricated or converted to string `None`/`nan`/`inf`.

### Client-side download integration is correct

- **Severity:** Informational
- **Confidence:** Confirmed
- **Location:** `utils/results_ui.py:244-296` and `pages/mf_dfa.py:325-326`.
- **Evidence:** Downloads are rendered only when saved results exist. Both files use bytes from one `ExportBundle` and one `export_id`. The caption exposes the shared pair and row counts. `on_click="ignore"` avoids unnecessary reruns, and `text/csv` is used for both.
- **AppTest evidence:** The UI exposes exactly two downloads, both with CSV URLs and matching timestamped filenames. Captured `data` and `file_name` values are byte-for-byte and name-for-name identical to a freshly built bundle using the same saved snapshots/export ID. Two saved results double summary/q counts appropriately. Invalid-band saves retain both buttons with zero q rows and an explanatory info message. Cascade saves remain exportable. Malformed saved data displays a Hungarian error without an uncaught exception or downloads.
- **Assessment:** Download integration preserves the pure serializer and the same-snapshot source of displayed/exported values.

### No remaining implementation defects identified

- **Severity:** Informational
- **Confidence:** Confirmed within the reviewed scope
- **Location:** All Sub-feature 5 changed/new files.
- **Assessment:** The implementation is narrowly scoped, testable, and consistent with the accepted snapshot model. No correction is required before acceptance.

## 4. Diagnostic Investigation

### Source-of-values and recomputation check

The exporter imports no engine functions and calls no Streamlit/upload-store APIs. `summary_row` and `q_value_rows` only read snapshot dictionaries and flatten their known fields. The no-recomputation test replaces `run_mfdfa`, `compute_hq`, `spectrum`, `spectrum_width_robust`, `cascade_theoretical_spectrum`, and `shuffled_surrogate_test_details` with a failing stub; `build_export_bundle` completes without calling any of them.

Repeated exports with the same export ID are byte-identical, and a deep copy comparison confirms saved snapshots are not mutated. This establishes that displayed and exported values share the saved snapshot rather than a second analysis pipeline.

### Edge and error paths

- Empty input collections produce valid header-only summary and q CSVs.
- Missing `result_id`, missing `analysis_result`, invalid export ID, non-list `q_rows`, and nested dict-valued metric cells are rejected with `ValueError`/`TypeError` rather than malformed output.
- A comma- and accent-containing source filename round-trips through CSV quoting and UTF-8 without BOM.
- Non-scalar cells are rejected, while unavailable scalar values become empty fields.
- The UI catches serialization errors and presents a Hungarian message instead of raising an uncaught exception.

No unresolved root cause or competing hypothesis remains.

## 5. Architectural Observations

- `utils/csv_export.py` is pure and narrowly responsible for serialization, consistent with the requirement for testable helpers and thin pages.
- The schema intentionally avoids duplicate representations where the accepted model defines equality: `sensitivity_band` is exported once as `prescribed_sensitivity_band`; `split_p` covers the cascade parameter; theoretical alpha extrema are not required by the specified schema.
- `surrogate_binding_*` and `shuffle_binding_*` correctly remain distinct. This preserves pre-run configuration provenance without populating `not_run` result fields.
- `ExportBundle` is immutable and contains both filenames, both byte payloads, export ID, and row counts, so UI labels and actual downloads cannot diverge through separate serialization.
- `on_click="ignore"` is appropriate for the download interaction and works with installed Streamlit 1.58 in the AppTests.
- New code does not add `use_container_width`; observed warnings come from unchanged pre-existing plotting calls.
- No dependency, network call, protocol change, new analysis algorithm, saved-result mutation, or automatic server-side write was introduced.
- `feature.md` and `plan.md` accurately record 53 export checks, 61 UI checks, all 17 feasible scripts, the zero-error new modules, and the overall feature as awaiting review rather than prematurely complete.
- No further abstraction or rewrite is needed for acceptance.

## 6. Testing and Verification

### Focused export and UI checks

| Command / probe | Result |
|---|---|
| `.venv/bin/python validation/export.py` | **PASS**, all 53 checks: filenames, schemas, joins, precision, UTF-8, scalar/empty cells, status variants, invalid IDs/data, no recomputation, immutability, and deterministic bytes. |
| `.venv/bin/python validation/results_ui.py` | **PASS**, all 61 checks: pre-save absence, paired downloads, exact bytes/filenames, row counts, invalid/cascade states, and graceful malformed-snapshot handling. |
| `.venv/bin/python validation/results_model.py` | **PASS**, all 37 checks. |
| `.venv/bin/python validation/shuffle_results.py` | **PASS**, all 17 checks. |
| `.venv/bin/python validation/snapshots.py` | **PASS**, all 22 checks. |
| `.venv/bin/basedpyright utils/csv_export.py utils/results_ui.py validation/export.py --level error` | **0 errors, 0 warnings, 0 notes**. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | **19 errors**, all at existing engine/DFA/MF-DFA baseline locations; no new errors. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/` | Exit 1 with **19 errors, 2740 warnings**. The error baseline is unchanged; the acceptance criterion prohibits new errors, not pre-existing warnings. |
| `git diff --check` | **PASS**, no whitespace errors in tracked changes. |

### Full feasible validation harness

All 17 feasible runnable scripts were executed and passed:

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
17. `validation/export.py` — **PASS**.

`validation/iaaft_phase0.py` was **not run** under the established owner-approved waiver for unavailable external NoLiTSA oracle fixtures. No Phase 0 rerun is claimed.

### Requirements verified

- `mfdfa_summary_<export_id>.csv` and `mfdfa_q_values_<export_id>.csv` share one filesystem-safe UTC export ID.
- Summary has one row per saved result and all required active, sensitivity, band, QC, config, shuffle, and provenance fields.
- Q CSV has exactly the required long-format columns and joins to summary through `result_id`.
- UTF-8, stable documented order, no index column, full precision, scalar cells, and empty unavailable values are verified.
- Invalid records have empty estimates and no detailed q rows; `not_run`, failed, unavailable sensitivity, and cascade theory remain distinguishable.
- Download bytes are client-side and no result is automatically written to disk.
- Export uses only saved snapshots and performs no MF-DFA or surrogate recomputation.

### Tests not run / limitations

- No visual browser inspection was performed; AppTest verified widgets, URLs, bytes, filenames, state, and exceptions rather than browser aesthetics.
- No participant-series snapshots were generated because the optional real files were absent. Controlled upload bytes and synthetic app-grid results were used.
- The external-oracle Phase 0 script remains waived rather than rerun.

## 7. Recommended Action Order

1. **Accept Sub-feature 5** based on the implementation and verification recorded here.
2. Record its accepted status and actual verification through the normal project workflow.
3. Because all five sub-features have now been reviewed favorably, proceed to the user-approved `/complete` stage when desired: archive the specification and update `architecture.md`/roadmap only at that stage.
4. Keep the two schemas and their documented column constants stable for any downstream thesis analysis. Preserve full precision and the distinction between configuration provenance and execution-result fields.
5. Do not add server-side writes, external uploads, new analysis recomputation, or IAAFT behavior during completion.

## 8. Remaining Uncertainties

- Real participant-file exports were not produced because the optional real files were absent; controlled upload bytes and synthetic results cover the serialization paths instead.
- Browser download behavior was verified through AppTest elements and captured download arguments, not a physical browser download. The bytes and filenames passed to Streamlit are nevertheless verified exactly.
- HEAD-only app revision does not encode uncommitted working-tree changes. This was already documented as a limitation rather than a defect under the current specification.
- The implementation remains uncommitted in the reviewed working tree, which is repository state rather than a correctness issue.
