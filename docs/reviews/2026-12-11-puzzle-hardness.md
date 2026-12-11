# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-11.
- **Scope:** Sub-feature 0, “Puzzle hardness metadata,” reviewed against `feature.md` R1–R5. The review covers the fixed mapping, snapshot schema/content, summary/q CSV schemas, thesis/batch-preview/batch-outcome hardness display, out-of-range orders, and the MF-DFA manual dropdown/reset/save behavior. Later pipeline, batch-safety, and collection-clear functionality was inspected only where it implements R4; it was not independently reviewed or accepted.
- **Git state:** Branch `batch-thesis-collection`, HEAD `9b908082cd28c871e7e3cf44eb0a57ec229deaad`. The working tree contains uncommitted implementation changes for multiple sub-features plus new pipeline/batch modules. `git diff --check` passed.
- **Files inspected:** `utils/snapshots.py`, `utils/csv_export.py`, `utils/results_ui.py`, `pages/mf_dfa.py`, the hardness-related portions of `pages/upload.py` and `utils/batch.py`, and the corresponding checks in `validation/snapshots.py`, `validation/export.py`, `validation/results_ui.py`, and `validation/batch.py`.
- **Specification:** `feature.md:61-88` (R1–R5), with related acceptance criteria 2, 10–12, and 14.
- **Change control:** No source code, existing documentation, configuration, dependency, protocol, or data file was changed. Only this review report was added.

## 2. Executive Summary

**Sub-feature 0 is functionally acceptable and recommended for acceptance. No correctness defect was found in the hardness mapping, snapshot/export representation, manual selection lifecycle, or required hardness display.**

The implementation correctly:

- defines the exact fixed 1–9 mapping and rejects booleans, non-integers, `None`, and out-of-range orders;
- stores top-level `puzzle_hardness`, uses an explicit valid value as-is, derives thesis hardness otherwise, and stores `None` for cascades/out-of-range orders;
- bumps snapshots to schema `"2"` and includes hardness in snapshot identity;
- exports exactly 179 summary columns with hardness immediately after puzzle order, while preserving the 11-column q schema and omitting `hardness_source`;
- displays hardness and `—` in the thesis, batch-preview, and batch-outcome tables;
- warns for order 10 without blocking it and saves its hardness as `None`; and
- starts the manual dropdown empty, requires an explicit choice for upload saves, leaves the caption non-binding, resets on a new file, and preserves cascade saves with empty hardness.

One Low-severity issue remains: the batch preview and outcome tables mix integer puzzle orders with the string `—`, causing repeated Arrow conversion warnings and fallback conversions. The displayed values are still correct, so this is display hygiene rather than an acceptance-blocking data defect.

## 3. Findings

### Mixed integer/string puzzle cells cause Arrow conversion warnings in batch tables

- **Severity:** Low
- **Confidence:** Confirmed
- **Location:** `pages/upload.py:275-280` (batch preview) and `pages/upload.py:439-444` (batch outcome).
- **Evidence:** Both tables insert `item.puzzle_order`/`row["puzzle_order"]` as an integer when present and `"—"` when absent. Running `.venv/bin/python validation/batch.py` produced repeated messages:
  `Serialization of dataframe to Arrow table was unsuccessful. Applying automatic fixes for column types to make the dataframe Arrow-compatible.`
  The underlying exception was:
  `pyarrow.lib.ArrowInvalid: ("Could not convert '—' with type str: tried to convert to int64", 'Conversion failed for column Feladvány with type object')`.
- **Problem:** The `Feladvány` column has inconsistent cell types. Streamlit recovers through automatic conversion, so this is not a wrong-result failure, but it generates noisy tracebacks and relies on fallback behavior.
- **Root cause:** Missing puzzle orders are rendered as strings without converting present integer orders to strings. The shared saved-results table already avoids this by using `str(puzzle)` at `utils/results_ui.py:285`.
- **Impact:** Repeated server-log noise and less predictable table typing whenever skipped/unresolved and resolved rows coexist. Current AppTests show the tables remain usable and no uncaught app exception results.
- **Recommended correction:** Render present puzzle orders with `str(...)` in both batch table builders, using the same string/`—` convention as the shared saved-results table. Do not change stored numeric puzzle orders or exported values.
- **Regression test:** Build preview and outcome tables containing both resolved and unresolved rows and assert every displayed `Feladvány` cell is a string. Keep the order-10 UI probe described below so the warning and hardness dash remain covered.

### Order-10 behavior is implemented but lacks a committed UI regression

- **Severity:** Low
- **Confidence:** Confirmed
- **Location:** `validation/batch.py`; implementation at `pages/upload.py:299-309`, `utils/batch.py:688-702`, and `utils/batch.py:760-770`.
- **Evidence:** `validation/batch.py` checks the mapping for orders 1–9 but contains no order-10 UI assertion. A focused reviewer AppTest using `puzzle_10.csv` confirmed:
  - no app exception;
  - the visible warning `A következő feladványsorszámok kívül esnek az 1–9-es nehézségtérképen... 10.`;
  - `saved[0]["puzzle_hardness"] is None`;
  - outcome status `saved`; and
  - `Nehézség == "—"` in preview, outcome, and thesis tables.
- **Problem:** The required behavior works, but the committed suite would not catch a future regression in the warning or table rendering.
- **Root cause:** Pure snapshot coverage for out-of-range hardness was added, while the corresponding batch-panel acceptance path was not committed as an AppTest.
- **Impact:** No current behavior defect; reduced regression protection for R4 and acceptance criterion 2.
- **Recommended correction:** Add the focused order-10 AppTest to `validation/batch.py`, including the visible warning, saved `None`, outcome status, and `—` in all three tables.
- **Regression test:** The reviewer probe above can be adapted directly using the existing `FakeEngine`, `frame`, and `digest` fixtures; no real MF-DFA or participant data is needed.

## 4. Diagnostic Investigation

### R1–R2: mapping and snapshot construction

`utils/snapshots.py:26` sets schema `"2"`; lines 35-46 contain the exact required mapping and ordered labels. `puzzle_hardness` rejects both Python and NumPy booleans before accepting Python/NumPy integers, so `True` cannot accidentally resolve to order 1. Strings such as `"3"` and floats do not resolve.

`build_snapshot` validates any non-`None` explicit value against `easy | medium | hard` at lines 285-291. Resolution at lines 401-406 gives cascades priority for `None`, then uses explicit manual hardness, then derives from validated upload puzzle order. The resulting field is top-level at line 420 and therefore participates in `snapshot_key`. Validation confirms that changing only explicit hardness changes the key.

### R3: export schema

`utils/csv_export.py:178-180` places `puzzle_hardness` immediately after `puzzle_order`, and `summary_row` reads the snapshot field without recomputing it. The q-column tuple remains unchanged. Executed export checks passed for 179 unique columns, exact position, no `hardness_source`, empty cascade hardness, and unchanged q schema.

### R4: tables and out-of-range behavior

The shared saved-results renderer displays `Nehézség` with `hardness or "—"` at `utils/results_ui.py:275-286`. Batch preview and outcome use the same display convention at `pages/upload.py:282` and `pages/upload.py:445`. The direct order-10 AppTest established that the warning, save behavior, and all required table values are correct.

The separate Arrow warning is caused by the puzzle-number column, not by the hardness column. Hardness cells are already consistently strings or `—`.

### R5: manual dropdown lifecycle

`utils/results_ui.py:108-123` compares the tracked hardness file with `selected_file` and resets the keyed selectbox value **before** instantiating the widget, avoiding the Streamlit post-instantiation state error. The widget uses `index=None` and a Hungarian placeholder. Lines 124-129 derive only a caption and never write the implied value into the dropdown.

`pages/mf_dfa.py:282-293` passes the explicit choice into snapshot construction. Lines 295-318 disable upload saving for missing hardness in addition to the existing identity/hash conditions. Cascade saving remains independent and stores `None`. AppTests verified initial empty state, enabled save after selection, non-binding caption, explicit saved value, and reset/disable on a new file.

## 5. Architectural Observations

- Keeping the mapping and snapshot resolution in `utils/snapshots.py` gives batch and interactive saves one canonical source of hardness; there is no duplicated numerical or metadata algorithm.
- The UI correctly treats manual hardness as explicit input while the batch passes the derived value into the same builder.
- Hardness is snapshot-level metadata, not part of `analysis_result.config`; this preserves `config_hash` semantics.
- Adding hardness to the canonical snapshot content is consistent with the specification’s distinct-manual-resave behavior and existing immutable snapshot model.
- The CSV exporter continues to flatten stored snapshots rather than deriving hardness during export, preserving reproducibility and the no-recomputation boundary.
- No new dependency, network call, raw-signal persistence, or engine change is involved in this sub-feature.

## 6. Testing and Verification

| Command / probe | Result |
|---|---|
| `git diff --check` | **PASS**, no output. |
| `.venv/bin/python validation/snapshots.py` | **PASS**, all checks, including full mapping, explicit/derived hardness, invalid labels, key changes, out-of-range orders, and cascades. |
| `.venv/bin/python validation/export.py` | **PASS**, all checks, including 179/11 schemas, column position, empty values, and split filenames. |
| `.venv/bin/python validation/results_ui.py` | **PASS**, all checks, including dropdown initial state, non-binding caption, save gating, explicit value, table display, and new-file reset. |
| `.venv/bin/python validation/batch.py` | **PASS**, all checks. Repeated Arrow fallback warnings for mixed `Feladvány` cell types were observed and form the Low finding above. |
| `.venv/bin/basedpyright utils/pipeline.py utils/batch.py utils/snapshots.py utils/csv_export.py utils/results_ui.py --level error` | **0 errors, 0 warnings, 0 notes**. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | Exit 1 with **13 errors**: 8 engine, 4 DFA page, and the remaining uppercase-`N` MF-DFA page error. The six expected direct-call errors are gone; no unexpected errors appeared. |
| Reviewer order-10 AppTest | **PASS**: visible warning, saved `None`, no exception, saved outcome, and `—` in all three required tables. |

The full numerical validation harness was not rerun because this review was bounded to Sub-feature 0 and the relevant focused suites all passed. `validation/iaaft_phase0.py` was not run under the existing external-oracle waiver. No real participant data or browser-based visual inspection was used.

## 7. Recommended Action Order

1. **Optionally clean up the Low display issue before acceptance:** stringify displayed puzzle orders in both batch table builders and add the mixed-row assertion.
2. **Commit the order-10 AppTest** so R4’s warning and empty-hardness rendering remain protected.
3. **Accept Sub-feature 0** based on the verified mapping, schema, snapshot, export, and manual lifecycle behavior. No redesign or additional implementation is otherwise required.
4. Review later sub-features independently; this report does not evaluate their numerical or safety contracts.

## 8. Remaining Uncertainties

- Browser rendering was not visually inspected; AppTest verified dataframes, warnings, widget state, snapshots, and absence of uncaught exceptions.
- The Arrow issue currently falls back successfully. The recommendation removes warnings and type instability, not a demonstrated wrong displayed value.
- Later pipeline/batch/collection changes in the same working tree remain outside this acceptance assessment and require their own reviews.
