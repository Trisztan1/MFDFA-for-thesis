# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-11.
- **Scope:** Sub-feature 2, “Batch happy path and thesis table,” reviewed against `feature.md` R10–R22 and related acceptance criteria. The review covers collection ownership, batch inputs/protocol, puzzle-order resolution, per-file analysis and outcomes, progress, thesis table/downloads, persisted outcomes, and clear-after behavior. Sub-feature 3’s execution-safety guards were used by the page but were not independently accepted in this review.
- **Git state:** Branch `batch-thesis-collection`, HEAD `9b908082cd28c871e7e3cf44eb0a57ec229deaad`, with uncommitted feature implementation. `git diff --check` passed.
- **Files inspected:** `utils/batch.py` (ordering, runner, outcome structures), `pages/upload.py` (batch panel, progress, outcome, thesis collection), `utils/results_ui.py` (collection/table/download helpers), `utils/pipeline.py`, `utils/snapshots.py`, and `validation/batch.py`.
- **Specification:** `feature.md:125-196` (R10–R22), especially the outcome matrix at R16 and table/progress requirements at R18–R22.
- **Change control:** No source code, existing documentation, configuration, dependency, protocol, or data file was changed. Only this review report was added.

## 2. Executive Summary

**Sub-feature 2 is functionally correct and recommended for acceptance with one Low-severity progress-reporting correction.**

The implementation satisfies the core batch contract:

- thesis and manual collections are separate, and upload deletion leaves both intact;
- batch widgets have independent keys, appropriate bounds, fixed numerical parameters, and participant reset behavior;
- filename/fallback puzzle ordering, reservation, duplicate detection, and skip handling are correct;
- eligible files use the shared staged pipeline once and produce schema-2 snapshots with the required identity, source, hash, band, hardness, and surrogate binding;
- expected shuffle failures save a failed summary, unexpected exceptions become per-file failures without aborting later files, and invalid bands/fits save without surrogate execution;
- counts and per-file outcome rows are correct and persist across reruns;
- the thesis table includes existing fields, hardness, total and participant counts, and paired downloads; and
- clear-after follows the failed/skipped rules, resets uploads and participant state, and leaves both collections otherwise intact.

A real-engine run with nine fixed-seed synthetic files produced nine `primary_prescribed` snapshots, the correct hardness sequence, and one protocol fingerprint. A separate real 20-surrogate run succeeded with matching active band and bindings.

The only confirmed defect is that an exception bypasses the per-file progress-completion callback. If the last eligible file fails, the progress bar never reaches 100%, although the final outcome and counts are still correct.

## 3. Findings

### A failed eligible file does not emit its progress-completion update

- **Severity:** Low
- **Confidence:** Confirmed
- **Location:** `utils/batch.py:822-850`, compared with normal completion at `utils/batch.py:875-876`; UI callback at `pages/upload.py:392-398`.
- **Evidence:** A reviewer batch with two eligible files and a forced `RuntimeError` on both returned `saved=0`, `failed=2`, but progress events were only:
  ```text
  [(0, 2, 'puzzle_01.csv'), (1, 2, 'puzzle_02.csv')]
  ```
  There was no terminal `(2, 2, 'puzzle_02.csv')` event.
- **Problem:** `progress(processed, total, filename)` is called after successful/duplicate processing, but the `except Exception` path appends the failure row and immediately continues without a corresponding completion call.
- **Root cause:** Progress completion is implemented only on the normal path rather than guaranteed for every eligible outcome.
- **Impact:** A failure on the last eligible file leaves visible progress below 100%. Later files still run, counts/outcome rows remain correct, and clear-after is correctly withheld when failures exist. The issue is limited to progress reporting.
- **Recommended correction:** Emit the completion callback in the exception path before continuing, or restructure per-file processing so completion occurs in a `finally` block exactly once for every eligible file. Preserve the current start callback and avoid double completion on normal paths.
- **Regression test:** Force an exception on the last of two eligible files, record callbacks, and assert the last event is `(2, 2, filename)`. Assert `saved`/`failed` counts and later-file continuation as before. Include saved, duplicate, skipped, and failed outcomes in a progress-sequence test.

## 4. Diagnostic Investigation

### R10–R13: collections, inputs, and state ownership

`pages/upload.py:78-105` initializes thesis and batch state independently of the manual collection. Batch widget keys are all under `mfdfa_batch_*`; the participant begins empty and uses a placeholder rather than persisted identity. Numeric widgets enforce sampling rate ≥1, surrogate count ≥20, and integer stepping.

The fixed protocol in `utils/batch.py:24-33` and `684-694` matches R12, including per-file `lag_stop_default(N)`. Batch processing reads the upload database directly. Only clear-after invokes upload cleanup; analysis flags remain untouched.

### R14–R15: ordering and skipped inputs

`resolve_orders` first parses every filename and reserves every positive `puzzle_N` order before assigning fallback positions. A second pass assigns the smallest unreserved positive integers to eligible unnumbered files in insertion order. `puzzle_00` and malformed `puzzle_` names receive skip reasons. Positive filename orders remain reserved even when preflight later makes the file ineligible.

`run_batch` counts every ineligible/order-skipped item as `skipped`, includes its reason, and continues without calling analysis. Duplicate eligible orders are detected separately and disable the page’s run action.

### R16–R17: analysis and outcome matrix

`_analyze_file` uses `pipeline.analyze_signal` with the fixed parameters, sets upload identity, creates the existing shuffle binding, and uses the result’s active band for the surrogate. A missing robust width becomes `np.nan` before the engine call. Expected `ValueError` produces `failed_shuffle_summary`; shuffle-off/invalid-fit paths use `empty_shuffle_summary`. Snapshot construction receives source filename, original hash, sampling rate, and derived hardness.

`run_batch` catches unexpected exceptions per file and continues. Its post-build `snapshot_key` check remains a second deduplication safety net. Invalid records are built through the existing snapshot sanitizer and counted as saved, not failed.

A real seeded reviewer run (`np.random.seed(23)`) produced:

- `saved=9`, `duplicates=0`, `skipped=0`, `failed=0`;
- nine `primary_prescribed` statuses;
- hardness `easy, medium, hard, hard, easy, medium, hard, medium, easy`; and
- one protocol fingerprint across different signal lengths.

A separate real run with 20 surrogates and seed 7 produced `shuffle_status="success"`, `shuffle_n_valid=20`, matching top-level/analysis bindings, and identical observed/surrogate active bands.

### R18–R20: outcomes, progress, and gating

The outcome rows contain file, numeric stored puzzle order, hardness, status, result ID, and reason. The UI renders these fields with string/dash formatting and reports all four counts. The last outcome is converted to a session dictionary before the rerun and rendered without recomputation.

The run button is disabled for invalid identity, guard blocks, no eligible files, duplicate orders, or missing required confirmation. No batch path calls `st.stop()`.

The progress defect is specifically the missing terminal update on exceptions; ordinary saved and pre-run duplicate paths emit completion correctly.

### R21–R22: thesis table and clear-after

The upload page initializes and renders the thesis collection through shared table/download helpers. The table includes hardness and a total count, and the optional participant breakdown counts snapshots per participant. Thesis downloads retain the default filename prefix.

Clear-after is computed only when `failed == 0` and `skipped == 0`. Saved failed-shuffle records do not increment per-file `failed`, so they permit cleanup as required. The page appends produced snapshots before storing the outcome and clearing the upload store. Participant reset uses a pending flag consumed before widget instantiation on the next rerun. A requested but unapplied cleanup is displayed as a warning.

## 5. Architectural Observations

- The pure batch module owns deterministic computation and outcome construction; the page owns Streamlit state, progress, collection commits, and cleanup. This is the intended separation.
- Reusing the staged pipeline avoids a second numerical implementation and allows exact duplicate short-circuiting to remain outside the expensive path.
- Returning produced snapshots separately from outcome rows lets the page commit thesis results without giving the runner session-state access.
- Final `snapshot_key` deduplication complements, rather than replaces, pre-run execution identity.
- Shared table/export helpers preserve the existing schema and prevent thesis/manual presentation drift.
- No new dependency, network call, disk persistence, raw-signal snapshot, or engine change was introduced.

## 6. Testing and Verification

### Reviewer probes

| Probe | Result |
|---|---|
| Real engine, nine fGn fixtures, fixed seed 23, distinct lengths, shuffle off | **PASS**: nine saved primary snapshots, correct hardness, one protocol fingerprint. |
| Real engine, one upload fixture, 20 surrogates, seed 7 | **PASS**: success, 20 valid, seed retained, bindings and active bands match. |
| Two eligible files with forced exceptions and progress callback | Counts correctly `saved=0`, `failed=2`; **Low defect confirmed**: no terminal 100% event. |
| `git diff --check` | **PASS**, no output. |

### Existing validation and typechecks

- `.venv/bin/python validation/batch.py` — **PASS**, including nine-file happy path, ordering, all outcome-matrix variants, exact duplicates, clear-after, thesis table/downloads, participant reset, and mixed table display.
- `.venv/bin/python validation/results_ui.py` — **PASS**.
- All 18 feasible validation scripts passed during the Sub-feature 1 review. The two affected suites were rerun after the subsequent preflight/test corrections and passed.
- `.venv/bin/basedpyright utils/pipeline.py utils/batch.py utils/snapshots.py utils/csv_export.py utils/results_ui.py --level error` — **0 errors**.
- `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` — **13 expected errors**, no unexpected errors.
- `validation/iaaft_phase0.py` remains unrun under the external-oracle waiver. No real participant data was used.

## 7. Recommended Action Order

1. **Guarantee one terminal progress update for every eligible file**, including exceptions, and add the last-file-failure regression.
2. **Accept Sub-feature 2** based on the verified numerical snapshots, outcomes, table/export behavior, and cleanup semantics. No batch redesign is needed.
3. Review Sub-feature 3 independently, especially guard comparisons and click-time confirmation behavior; those are not accepted by this report.

## 8. Remaining Uncertainties

- Browser visuals were not inspected; progress behavior was verified through the pure callback contract and outcome UI through AppTests.
- Sub-feature 3 guards were exercised by existing tests but not subjected to a separate adversarial review here.
- The real-engine checks used synthetic fixed-seed signals, not participant data, and did not benchmark a full nine-file × 100-surrogate production run.
