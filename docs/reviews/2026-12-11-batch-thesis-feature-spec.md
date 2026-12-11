# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-11.
- **Scope:** Specification review of `feature.md`, “Batch thesis collection and separate manual results.” The goal was to determine whether the document is a correct, efficient, and sufficiently precise implementation guide. This was not a review of an already implemented batch feature; no `utils/pipeline.py`, `utils/batch.py`, or `validation/batch.py` exists in the reviewed tree.
- **Git state:** Branch `main`, HEAD `a675ec6c66b30f6dfa38457e3cc0324a1a91594c`, synchronized with `origin/main`. The only tracked working-tree modification was `feature.md`. `git diff --check` passed.
- **Primary documents inspected:** `feature.md`, `architecture.md`, `plan.md`, `README.md`, `validation/iaaft_protocol.json`, and `docs/completed-features/2026-12-09-mf-dfa-results-ui-and-reproducible-csv-export.md`.
- **Implementation inspected:** `pages/mf_dfa.py`, `pages/upload.py`, `utils/pages_logic.py`, `utils/results.py`, `utils/results_ui.py`, `utils/snapshots.py`, `utils/csv_export.py`, and the relevant parts of `mfdfa_engine.py`.
- **Validation inspected:** `validation/_common.py`, `validation/default_fit_band.py`, `validation/snapshots.py`, `validation/export.py`, and `validation/results_ui.py`.
- **Prior reviews consulted:** the 2026-12-08 snapshot review and follow-up, and the 2026-12-09 CSV export review. Their accepted snapshot-key, provenance, and export behavior is treated as the current contract.
- **Streamlit guidance:** loaded the required `developing-with-streamlit` skill and read its session-state, selection-widget, and code-organization references. Installed Streamlit 1.58.0 signatures were inspected directly.
- **Change control:** No source code, existing documentation, configuration, dependency, protocol, or data file was changed. Only this review report was added.

## 2. Executive Summary

**The specification is not ready for implementation. Three high-level decisions/contracts must be corrected first: the thesis numerical protocol, the shared pipeline API, and the thesis duplicate/relabel safety model.**

The document is otherwise strong in scope control and research-data hygiene. It correctly identifies the need for separate thesis/manual collections, derives thesis hardness from a fixed mapping, keeps manual hardness explicit, preserves the q-level schema, reuses immutable snapshots, and avoids engine/dependency/network changes. The proposed 179-column summary is consistent with the verified current 178-column schema plus one field.

The most important findings are:

1. **R12 selects the interactive app grid and band for a “thesis” corpus, while the frozen protocol explicitly designates a different grid/band as the source of truth for every thesis number.** This is an owner decision blocker, not something an implementer should resolve silently.
2. **The proposed one-shot `analyze_signal` API cannot be inserted into the current interactive page without either duplicating MF-DFA work or changing the prescribed page flow.** Fit widgets need the computed lag grid before `analyze_signal` can accept their values.
3. **The safety guards do not block the central changed-data case described in the purpose:** after uploads are cleared, different bytes can be saved again under the same participant and puzzle order without any warning.
4. **R24’s “identical” test omits fields that affect `snapshot_key`.** Group-only, sampling-rate-only, source-name-only, shuffle-result-only, and schema-only changes can therefore create additional thesis rows without the required confirmation.
5. **The exact 19-error typecheck acceptance criterion is incompatible with extracting the two current MF-DFA calls while requiring zero errors in the new module.** Six existing errors should disappear.

There are also correctable ambiguities in shuffle outcome semantics, legacy-schema gating, confirmation lifecycle, clear-after behavior, fingerprint field paths, and preflight contracts. These should be resolved in the specification rather than left to implementation guesses.

## 3. Findings

### The proposed thesis batch conflicts with the frozen thesis protocol

- **Severity:** High
- **Confidence:** Confirmed
- **Location:** `feature.md:127-131` (R12), `feature.md:262-267` (frozen-numerical-state constraints), `validation/iaaft_protocol.json:3-45`, `validation/_common.py:40-63`, `architecture.md:213`, `architecture.md:291`, and `docs/completed-features/2026-12-09-mf-dfa-results-ui-and-reproducible-csv-export.md:376-378`.
- **Evidence:** R12 fixes `lag_start=0.5`, `lag_num=100`, and the interactive `mf_band_rule`. The frozen protocol specifies `lag_start_log10=1.0`, `count=40`, and fit indices `[lag.size // 8 : int(lag.size / 1.5)]`. Its `role` says it is the “Source of truth for every number reported in the thesis” and that interactive app results are exploratory. `validation/_common.py:40-63` implements that different frozen pipeline. The current app rule and frozen rule are not two names for the same numerical configuration.
- **Problem:** The specification calls the resulting collection and exports “thesis” data while selecting a pipeline that the existing protocol designates as interactive/exploratory. At the same time, it prohibits numerical-protocol changes.
- **Root cause:** The accepted interactive pre-specified band (`utils/pages_logic.mf_band_rule`) is conflated with the older frozen thesis protocol. The README now calls the interactive pre-specified band confirmatory, while the frozen protocol still says all app results are exploratory; the documents require an explicit owner decision.
- **Impact:** A correctly implemented R12 can generate a complete, well-provenanced corpus using the wrong thesis grid and fit band. This is a scientific correctness issue, not a UI detail. Simply substituting frozen fit indices is not sufficient: `utils/results.py:643-657` and `utils/results.py:678-686` classify an active band that differs from `mf_band_rule` as non-primary/manual, so the current result model would not label those records as prescribed primary results.
- **Recommended correction:** Stop and obtain an explicit protocol decision before implementation.
  - If the interactive app rule is now the intended thesis protocol, record that as an approved protocol-policy change and reconcile the frozen protocol’s `role`, architecture, and thesis-reporting language. Do not continue to describe this as merely a UI feature with no protocol implication.
  - If the frozen protocol remains authoritative, redesign R12, result eligibility, and R27 around that protocol. This may require a scoped `utils/results.py`/band-representation change, which conflicts with the current R9 prohibition and must therefore be approved explicitly.
  Do not let the implementer choose between these paths.
- **Regression test:** Pin the chosen batch lag grid and fit indices against the authoritative reference: `validation/_common.standard_run` for the frozen protocol or `validation/default_fit_band.app_mf_band` for the interactive rule. Assert the resulting `analysis_status`, `primary_analysis_eligible`, configuration fields, and a known numerical fixture. Also assert that the documented protocol choice and exported values agree.

### The one-shot `analyze_signal` contract is circular with the interactive fit widgets

- **Severity:** High
- **Confidence:** Confirmed
- **Location:** `feature.md:91-109` (R6–R9), `pages/mf_dfa.py:167-186`, and `utils/pages_logic.py:626-707`.
- **Evidence:** The current order is:
  1. `run_mfdfa` at `pages/mf_dfa.py:170`;
  2. `longest_const_run` at line 171;
  3. `sidebar_fitting_rane_mf` at line 172, which needs `lag_mf` and `longest_run`, computes the band rule, renders the band-mode/manual-fit widgets, and returns `fit_start`, `fit_end`, and `band_mode`;
  4. `assemble_mfdfa_result` at lines 173-186.
  R6 instead requires `analyze_signal` to accept band mode and optional fit indices, compute the lag grid/rule internally, and return only after assembly.
- **Problem:** The page cannot know the manual fit indices before rendering their widgets, but those widgets need the lag grid that the proposed function computes. Calling the page’s existing grid computations before `analyze_signal` would duplicate the expensive MF-DFA call. Calling `analyze_signal` first would provide the grid too late to supply its own band-mode/fit arguments.
- **Root cause:** R6 treats the current code as one synchronous pure sequence, but line 172 is a UI interaction boundary between grid computation and result assembly. The specified four-value return does not model that boundary.
- **Impact:** Likely outcomes are an unnecessary second MF-DFA computation on every interactive rerun, a page that does not actually use the required shared function, or an ad hoc callback that violates R7’s no-Streamlit-runtime requirement. The same mistake would undermine the efficiency goal of the batch refactor.
- **Recommended correction:** Replace the one-shot-only design with a small staged pure API:
  - a preparation stage that runs MF-DFA once and returns `lag_mf`, `dfa_mf`, `q_list`, `longest_run`, and the pure band rule;
  - an assembly stage that accepts the prepared arrays, band mode, and optional explicit fit indices;
  - `analyze_signal` as the composition of those stages for the batch.
  Revise R9 so both interactive branches use the staged helpers, while the batch uses the composed `analyze_signal`. Keep all widget rendering in the page. Do not pass a Streamlit callback into the pure module and do not compute MF-DFA twice.
- **Regression test:** Instrument `run_mfdfa` and assert exactly one call per interactive analysis rerun and one per non-duplicate batch file. Compare prescribed, manual, invalid-band, invalid-fit, cascade, and upload result fields before/after extraction. Existing `validation/results_ui.py` controlled fixtures should continue to intercept the computation through module-level monkeypatching.

### Different bytes for an already saved participant/puzzle are not guarded

- **Severity:** High
- **Confidence:** Confirmed
- **Location:** `feature.md:15-17` (the stated contamination problem), `feature.md:169-172` (R22), `feature.md:178-189` (R23–R24), `pages/upload.py:99-104`, and `utils/snapshots.py:83-103`.
- **Evidence:** R23 compares different bytes only while the same basename is still present in the upload store. “Delete files” and successful clear-after remove that store but retain thesis snapshots. R24 only examines cases where an incoming file’s SHA-256 already exists in the thesis collection. If the new file has different bytes, its hash does not match, so no R24 guard fires even when `participant_id` and `puzzle_order` are identical to an existing snapshot.
- **Problem:** The central example in the purpose—a tinkered second version of a puzzle entering the thesis export—remains possible:
  1. save `v.sz._1`, puzzle 1;
  2. delete uploads or use clear-after;
  3. upload modified bytes as `puzzle_01.csv`;
  4. run the same participant/puzzle again.
  A different basename with modified bytes has the same gap.
- **Root cause:** Guards are keyed almost entirely by original-file hash, with no check for changed content under an existing thesis `(participant_id, puzzle_order)` label. Duplicate-order checking in R14 covers only files within the current batch, not the existing collection.
- **Impact:** Multiple different signal versions can silently enter the thesis corpus under the same participant and puzzle. Clear-after makes this path more likely, not less.
- **Recommended correction:** Add a pre-computation guard for existing thesis rows with the same `participant_id` and `puzzle_order` but a different `input_file_sha256`. Block it and name the current file, prior source file, participant, and puzzle. If replacement is desired, it needs an explicitly approved replacement workflow; warn-and-append is inconsistent with the stated thesis-purity goal and with the absence of per-row deletion. Align the scope phrase “re-label blocks” at `feature.md:38` with the final policy.
- **Regression test:** After a successful batch, clear uploads and submit modified bytes under the same filename/participant/puzzle. Assert the run is blocked before `analyze_signal` or surrogate execution. Repeat with a different basename. Keep the existing same-hash/different-participant block and same-hash/different-order confirmation tests.

### R24’s equivalence relation misses fields that create new snapshot keys

- **Severity:** High
- **Confidence:** Confirmed
- **Location:** `feature.md:182-189` (R24), `utils/snapshots.py:83-96`, and `utils/snapshots.py:275-303`.
- **Evidence:** `snapshot_key` includes every snapshot field except `result_id`, `created_at_utc`, and `snapshot_key` itself. R24 requires confirmation only for a same-participant hash with a different puzzle order, protocol fingerprint, or surrogate seed/binding. A diagnostic probe using the real `snapshot_key` confirmed that each of these isolated changes produces a different key:
  - `group_label` only;
  - `display_sampling_rate_hz` only;
  - `source_file` only;
  - `schema_version` only;
  - shuffle execution result only, with the same selected binding.
  A shuffle off→on change can therefore produce `not_run` versus `success` with identical `n_surrogates` and seed, yet R24’s listed conditions do not require confirmation. A failed→successful shuffle rerun has the same issue.
- **Problem:** The statement “identical configuration, puzzle order, and seed is … deduplicated” is not equivalent to actual snapshot idempotency. Several unlisted changes create a new row without a warning. Group-only changes are especially important because group is part of thesis identity.
- **Root cause:** Pre-run matching is described as a partial list of fields rather than a defined execution-identity contract aligned with the final snapshot content.
- **Impact:** Additional thesis snapshots can be created without the confirmation that R24 promises, and the UI can claim a duplicate will be deduplicated when `is_duplicate_snapshot` will reject it as new. Re-running an unchanged nine-file batch may also repeat all expensive computations if no pre-run exact-match path is defined.
- **Recommended correction:** Define one canonical batch execution/comparison signature and state its fields explicitly. At minimum address participant, puzzle, group, original hash, source-filename policy, display sampling rate, schema, requested protocol, shuffle enabled/disabled state, surrogate count, and seed; include app/software identity if cross-revision execution in one session is supported. Use it to:
  - identify exact duplicates before computation;
  - require confirmation for any allowed difference that can create a new snapshot;
  - bind the confirmation to the current inputs.
  Keep final `snapshot_key` deduplication after snapshot construction as the authoritative safety net. If source filename or display sampling rate should not affect scientific deduplication, deliberately define a separate thesis dedupe key rather than silently ignoring the existing key behavior. For efficiency, an exact pre-run match should report `duplicate` and reuse the existing `result_id` without calling MF-DFA or the surrogate test.
- **Regression test:** Add isolated group-only, sampling-only, source-only, shuffle-toggle-only, and schema-only cases. Each must follow the explicitly chosen block/warn policy and must not run while confirmation is absent. For nine identical files, assert nine duplicate outcomes, no new snapshots, and zero calls to `analyze_signal` and `shuffled_surrogate_test_details`.

### Legacy-schema handling contradicts the mandatory thesis-collection reset

- **Severity:** High
- **Confidence:** Confirmed
- **Location:** `feature.md:163-165` (R20), `feature.md:195-198` (R26), `feature.md:250-258` (schema and collection constraints), `pages/mf_dfa.py:125-133`, and `pages/mf_dfa.py:307-326`.
- **Evidence:** The constraints say a session containing schema `"1"` snapshots **must clear** the thesis collection before the first real batch. R26 requires only a warning, and R20 does not disable the run for mixed schemas. The current MF-DFA page can place upload and cascade snapshots into the reused `mfdfa_saved_results` key.
- **Problem:** A warning-only implementation can run a new batch into a collection that contains legacy manual/cascade rows. Those rows have different snapshot keys and can also lack the new hardness field, so they neither deduplicate nor satisfy the thesis-only collection invariant.
- **Root cause:** The mandatory-clear constraint was not carried into the run-enabled predicate and acceptance criteria.
- **Impact:** Legacy exploratory records can remain in the thesis table and 179-column thesis export, undermining the separation that the feature is intended to establish.
- **Recommended correction:** Make any thesis snapshot with `schema_version != "2"` a hard pre-run block, accompanied by the R26 warning and a visible disabled reason. Require clearing before the first batch; do not silently migrate or discard records. If mixed thesis collections are intentionally allowed, remove the “must clear” and thesis-purity claims instead, but that is not recommended.
- **Regression test:** Seed schema `"1"` upload and cascade records. Assert warnings in both required locations, a disabled run, and zero computation. After confirmed clear, assert the warning disappears and a batch can run. Acceptance criterion 13 currently checks only the warning and should also check the block.

### Safety confirmation is not bound to the inputs that triggered it

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `feature.md:120-126` (R11), `feature.md:182-189` (R24), and `feature.md:163-165` (R20).
- **Evidence:** R24 requires confirmation for additional results but defines no confirmation key, reset rule, or association with the current files/identity/protocol/surrogate settings. Streamlit widget state persists across reruns on the page.
- **Problem:** A straightforward persistent checkbox can remain checked after the user changes the surrogate seed, group, participant, or uploaded files. The next run would then reuse consent given for a different conflict.
- **Root cause:** Confirmation is specified as a boolean UI gate rather than consent tied to a particular guard result.
- **Impact:** A later, materially different thesis run can proceed without a fresh explicit decision.
- **Recommended correction:** Compute a deterministic guard/warning signature from the conflicting rows and all current batch inputs. Store that signature with the confirmation, require an exact match at click time, and reset confirmation whenever the signature changes or after a run. Recompute all blocks and the confirmation predicate when the run button is handled; do not rely only on an earlier render. Include duplicate eligible orders, cross-participant blocks, changed-content blocks, legacy-schema blocks, and missing confirmation in the complete run-enabled predicate.
- **Regression test:** Trigger a warning and check confirmation. Before running, change only the seed, then repeat separately for group and uploaded files. Assert the run is disabled and a new confirmation is required. Also verify that changing inputs after the table renders cannot bypass a block at click time.

### Resetting clear-confirmation state after widget creation raises in Streamlit 1.58

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `feature.md:190-194` (R25) and `feature.md:228-231` (R30).
- **Evidence:** Both requirements say the confirmation resets after clear. A focused AppTest on installed Streamlit 1.58.0 instantiated `st.checkbox(key="confirm")`, clicked a clear button, and then assigned `st.session_state.confirm = False`. It produced:
  `StreamlitAPIException: st.session_state.confirm cannot be modified after the widget with key confirm is instantiated.`
- **Problem:** The required reset is correct, but the specification gives no lifecycle guidance and the obvious same-rerun implementation fails.
- **Root cause:** Streamlit forbids modifying a keyed widget’s state after that widget has been instantiated in the same run.
- **Impact:** Either clear action can crash precisely when the user tries to reset confirmation, potentially leaving misleading UI state.
- **Recommended correction:** Specify an `on_click` callback, which runs before the next script rerun, or a pending-reset flag consumed before checkbox instantiation. Do not assign the checkbox key after rendering it. Keep collection clearing and the reset in the same controlled action, and leave the other collection/uploads untouched.
- **Regression test:** For each collection, check confirmation and click clear in AppTest. Assert no exception, confirmation false on the next render, only the intended collection keys cleared, downloads absent, and uploads/other collection unchanged.

### Shuffle failure, invalid-band, and clear-after outcome semantics are internally ambiguous

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `feature.md:146-157` (R16–R17), `feature.md:169-172` (R22), `feature.md:303-305` (acceptance criterion 4), `pages/mf_dfa.py:226-275`, `utils/snapshots.py:178-190`, and `mfdfa_engine.py:206-215`.
- **Evidence:** R16 says eligible files run the shuffle test when enabled and attach a success or `failed_shuffle_summary`, then build a snapshot. R17 says invalid-band/invalid-fit records count as saved. Existing snapshot construction sanitizes those invalid records back to `not_run`. The interactive page runs a surrogate only inside `display["can_show_full"]`, not on invalid bands. Acceptance criterion 4’s phrase “a forced shuffle failure marks that snapshot `failed`” does not distinguish outcome status from `shuffle_status`.
  The interactive call also passes `rui.nan_if_missing(result["delta_alpha_robust"])` at `pages/mf_dfa.py:234`. Passing `None` directly to the engine’s `np.isfinite` check would raise `TypeError`, not the expected Hungarian `ValueError` path.
- **Problem:** An implementer cannot determine whether an expected shuffle `ValueError` means a saved snapshot with `shuffle_status="failed"` or a per-file `failed` outcome with no snapshot; whether invalid bands attempt the surrogate; or whether a saved failed shuffle permits clear-after.
- **Root cause:** Execution outcome, analysis validity, and surrogate execution status are compressed into the word “failed,” and one interactive adapter is omitted from the batch contract.
- **Impact:** Different valid interpretations produce different snapshot counts, exports, error handling, and upload deletion behavior.
- **Recommended correction:** Add an explicit outcome matrix:
  - valid analysis + shuffle off: saved, `not_run`, selected binding retained;
  - valid analysis + shuffle success: saved, `success`;
  - valid analysis + expected shuffle `ValueError`: saved, `shuffle_status="failed"`, empty numerical null fields;
  - unexpected analysis/shuffle exception: per-file outcome `failed`, no snapshot, continue;
  - invalid band/fit: saved invalid record, no surrogate call, `not_run` after existing sanitization;
  - preflight failure: `skipped`, no snapshot.
  State whether a saved failed shuffle prevents clear-after; R22 currently permits clearing because its outcome `failed` count remains zero. Preserve the interactive `None`→`NaN` adapter in the pure batch path without importing the UI helper.
- **Regression test:** Cover every matrix row, including forced `ValueError` and forced `RuntimeError`, invalid-band no-call behavior, and an empty robust width that must produce the existing failed summary rather than `TypeError`. Add clear-after assertions for both shuffle policies.

### R13’s state-isolation rule conflicts with R22 clear-after cleanup

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `feature.md:132-134` (R13), `feature.md:169-172` (R22), and `pages/upload.py:99-104`.
- **Evidence:** R13 says the batch never mutates `selected_file`. R22 requires clear-after to have the same effect as “Delete files,” whose callback sets `selected_file = None` in addition to clearing the database, hashes, and uploader generation.
- **Problem:** Both statements cannot hold for a clear-after run without an explicit exception.
- **Root cause:** The state-isolation requirement was written for analysis and then applied without qualification to cleanup.
- **Impact:** An implementation must choose which requirement to violate or invent a cleanup that is not actually equivalent to “Delete files.”
- **Recommended correction:** State that the batch analysis itself never reads or mutates those analysis-selection keys, except that the explicitly requested clear-after cleanup may reset `selected_file` through the existing delete-files helper. `analysis_started` and `surrogate_test_run` should remain outside batch mutation unless separately approved.
- **Regression test:** With clear-after on and no skipped/failed outcomes, assert database/hash removal, uploader-key advancement, and `selected_file is None`, while both collections and analysis flags retain their specified state. With the toggle off or unsuccessful outcome, assert no upload/selection state changes.

### The fingerprint requirement names a nonexistent QC path and lacks an incoming-config contract

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `feature.md:199-210` (R27), `utils/results.py:659-695`, `utils/results_ui.py:235-241`, and `utils/snapshots.py:106-113`.
- **Evidence:** R27 refers to `input_qc.n_observations`. The actual result field is `analysis_result["qc"]["n_observations"]`, constructed at `utils/results.py:659-665` and stored at line 687; there is no `input_qc` object. R24 also needs the incoming protocol fingerprint before analysis, while R27 defines only `protocol_fingerprint(snapshot)` for an already built snapshot. The existing mixed-config warning considers only primary-eligible snapshots.
- **Problem:** Literal implementation of the QC path fails. Separately, an implementer may either recompute analysis before the guard—violating the before-computation safety goal—or invent a second, potentially divergent fingerprint serialization. The requirement also does not say whether the existing primary-eligible filter remains authoritative.
- **Root cause:** The helper is described at the snapshot level only, without sharing its canonical payload with pre-run requested-configuration comparison.
- **Impact:** Runtime key errors, unnecessary computation before blocks, inconsistent fingerprints between UI guards and saved rows, or warnings from invalid/manual records that were previously excluded.
- **Recommended correction:** Correct the path to `analysis_result["qc"]["n_observations"]`. Define one canonical protocol-payload serializer used both for saved snapshots and for the incoming fixed batch configuration; the incoming path should be able to emit the `N//4` token without running MF-DFA. Preserve the existing primary-eligible-only warning scope unless a broader warning is explicitly intended. Reconcile the field set with the protocol decision in the first finding.
- **Regression test:** Verify equal fingerprints across different lengths, differences for every listed requested parameter/rule change, and exact use of `qc.n_observations`. Assert guard comparison happens with zero analysis calls and that non-primary snapshots do not trigger the mixed-primary warning unless the specification explicitly changes that policy.

### The verification criteria are incompatible with the refactor and omit modified utility modules

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `feature.md:279-286` and `feature.md:344-348`.
- **Evidence:** The executed baseline command produced 19 errors: 8 in `mfdfa_engine.py`, 4 in `pages/dfa.py`, and 7 in `pages/mf_dfa.py`. Six of the MF-DFA page errors are the argument-type diagnostics on the two direct `run_mfdfa` calls at lines 42 and 170 that R6/R9 remove. The seventh is the uppercase `N` assignment. Requiring zero errors in the new pipeline module while requiring the full count to remain exactly 19 is therefore inconsistent. The separate zero-error command names only `utils/pipeline.py` and `utils/batch.py`, although this feature also edits `utils/snapshots.py`, `utils/csv_export.py`, and `utils/results_ui.py`.
- **Problem:** The acceptance criterion can force preservation of stale errors or rejection of a correct error-count reduction. Modified utility modules can also regress without a direct zero-error check.
- **Root cause:** The old aggregate baseline was copied without accounting for diagnostics removed by extraction.
- **Impact:** False acceptance failure, pressure to retain duplicate direct calls, or missed type errors in the most important modified modules.
- **Recommended correction:** Require **no new or unexpected errors**, explicitly allow the six removed MF-DFA argument errors, and record the actual new baseline with remaining locations. If nothing else changes, the expected count is 13 because the uppercase-`N` diagnostic remains, but the implementation should report rather than force that number. Extend the focused command to all modified utility modules: `utils/pipeline.py`, `utils/batch.py`, `utils/snapshots.py`, `utils/csv_export.py`, and `utils/results_ui.py`.
- **Regression test:** Run the documented full command and compare errors by file/rule/location, not only aggregate count. Run the focused utility command with zero errors. The three currently modified-in-the-future utility modules were independently checked in this review and are currently at zero errors, so this stricter check is feasible.

### Preflight and eligibility need a narrower executable contract

- **Severity:** Low
- **Confidence:** Confirmed
- **Location:** `feature.md:102-105` (R8), `feature.md:135-155` (R14–R16), `feature.md:182-189` (R24), `pages/mf_dfa.py:150-166`, and `utils/snapshots.py:247-254`.
- **Evidence:** R8 does not assign `preflight` to a module, define its result shape/reason priority, or say whether “non-numeric” means numeric dtype or the page’s existing float-convertible behavior. It mentions a missing hash, while `build_snapshot` requires a lowercase 64-character SHA-256. R24 says “batch files” without explicitly limiting guards to eligible files.
- **Problem:** Different implementations can reject numeric strings accepted by the interactive page, allow malformed hashes through preflight only to fail later, duplicate conversion work, or block a run because of a file that would have been skipped anyway.
- **Root cause:** Preflight is described as a list of checks rather than a pure input/output contract shared by ordering, guards, and execution.
- **Impact:** Inconsistent manual/batch behavior, avoidable per-file failures, and surprising blocks from irrelevant skipped files.
- **Recommended correction:** Place preflight explicitly in the pure batch layer. Reuse the interactive conversion semantics (`to_numpy().astype(float).ravel()`), catch conversion `TypeError`/`ValueError`, then check finiteness and `mfdfa_input_status(N)`. Validate the full SHA-256 format, not only presence. Return eligibility, N, reason, and the converted one-dimensional signal for eligible files so execution need not convert twice. Apply thesis guards only to eligible run candidates; still reserve filename-derived orders and report skipped files as required.
- **Regression test:** Cover numeric strings for parity with the page, non-convertible values, missing values, non-finite values, multi-column/empty/short frames, missing/malformed hashes, and a skipped file whose hash conflicts with an old snapshot but which must not block eligible candidates.

## 4. Diagnostic Investigation

### Protocol trace

The observed repository state contains two distinct numerical configurations:

| Setting | Interactive app / R12 | Frozen protocol |
|---|---:|---:|
| Lag start (log10) | 0.5 | 1.0 |
| Requested lag count | 100 | 40 |
| Fit selection | `mf_band_rule` primary | `[lag.size // 8 : int(lag.size / 1.5)]` |
| q grid | −5…5, 101 requested | −5…5, 101 requested |
| Robust settings | 4 / false / 0.0 | 4 / false / 0.0 |

The issue is therefore not q-grid or robust-width drift. It is specifically the lag grid, fit-band definition, and thesis eligibility meaning. The remaining uncertainty is which protocol the owner now intends; the conflict itself is verified.

### Pipeline execution-path trace

The current page has a necessary UI boundary after grid computation:

`run_mfdfa` → `longest_const_run` → sidebar band/fit selection → `assemble_mfdfa_result`.

R6 moves the boundary inside a function that also requires the boundary’s outputs as arguments. A staged pure API resolves this without changing any numerical code. A second full `analyze_signal` call after widget selection would be an unacceptable workaround because it repeats MF-DFA.

### Snapshot identity probe

Using the actual `utils.snapshots.snapshot_key` on a controlled base dictionary, isolated changes to group, sampling rate, source filename, schema version, and shuffle result all returned a different hash (`True` for “changed” in every probe). This confirms that the omissions in R24 are material to the existing deduplication implementation; they are not hypothetical fields ignored by the serializer.

### Streamlit confirmation-reset probe

A focused Streamlit 1.58 AppTest reproduced the widget-state restriction exactly. Assigning a checkbox’s key after instantiation and on button click raised `StreamlitAPIException`, and the checkbox remained true. This establishes the need for a callback or pre-instantiation reset, not merely a test-style preference.

### Areas checked with no defect found

- The current summary schema is exactly 178 columns and the q schema is exactly 11; adding one hardness column yields the specified 179/11 contract.
- `surrogate_binding` is already retained independently of `not_run`/success/failed execution fields, so R16 can reuse it without inventing another provenance field.
- Snapshot construction deep-copies results and excludes only ID/timestamp/key from the canonical hash.
- Streamlit 1.58.0 supports `st.selectbox(..., index=None, placeholder=...)`, so R5’s empty initial hardness selection is feasible without a new dependency or custom component.
- Existing “Delete files” already leaves the saved collection untouched, which is consistent with R10.

## 5. Architectural Observations

### Recommended pure/UI boundaries

- `utils/pipeline.py` should contain only staged numerical orchestration and no session or plotting calls. `utils/results.py` and `mfdfa_engine.py` should remain untouched unless the protocol decision explicitly changes scope.
- `utils/batch.py` should accept immutable/upload-record inputs and a read-only view of existing thesis snapshots, then return new snapshots plus per-file outcomes. An optional progress callback can report file start/completion without importing Streamlit. The page should own all `st.session_state` reads/writes, collection commits, downloads, confirmations, and upload cleanup.
- Returning new snapshots for the page to append avoids a nominally “pure” runner that secretly mutates session state. It also makes forced-exception and no-partial-append tests straightforward.

### Reuse `results_ui` through explicit parameters, not duplicated renderers

The current helpers are hard-wired to `SAVED_RESULTS_KEY`, the thesis mixed-config warning, fixed download keys, and default filenames (`utils/results_ui.py:27-29`, `145-173`, `199-295`). The feature should explicitly parameterize:

- collection session key;
- table heading/count presentation;
- whether the protocol warning is enabled;
- export filename prefix;
- download widget-key namespace.

The thesis and manual pages can then share one table/download implementation while preserving different guards and filenames. A second copy of the 179-column table/download logic would create unnecessary drift.

### Efficient duplicate handling belongs before numerical execution

The largest avoidable cost is an identical rerun with nine files × 100 surrogates. Caching or parallel execution is unnecessary and out of scope. A deterministic exact-execution match should short-circuit those files as duplicates before MF-DFA. Non-identical files should still use the same pure pipeline once each, with final `snapshot_key` deduplication retained as a safety net.

### Correct existing design choices to preserve

- Fixed code-owned thesis hardness and explicit manual-only dropdown hardness.
- Top-level snapshot hardness, participating in schema `"2"` snapshot identity.
- No `hardness_source` column and no q-level schema change.
- Pure CSV serialization from snapshots only.
- Separate clear actions with narrow key ownership.
- No raw signal in snapshots, no disk persistence, no network, and no dependency additions.

## 6. Testing and Verification

### Commands and probes executed

| Command / probe | Result |
|---|---|
| `git status --short --branch` | `## main...origin/main`; only `M feature.md`. |
| `git rev-parse HEAD` | `a675ec6c66b30f6dfa38457e3cc0324a1a91594c`. |
| `git diff --check` | Passed, no output. |
| `.venv/bin/python validation/snapshots.py` | **PASS**, all 22 checks. |
| `.venv/bin/python validation/export.py` | **PASS**, all 53 checks; current schemas confirmed at 178 and 11 columns. |
| `.venv/bin/python validation/results_ui.py` | **PASS**, all 61 checks. Existing `use_container_width` warnings came from unchanged current code. |
| `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/ --level error` | Exit 1 with the documented **19 errors**: 8 engine, 4 DFA page, 7 MF-DFA page. |
| `.venv/bin/basedpyright utils/snapshots.py utils/csv_export.py utils/results_ui.py --level error` | **0 errors, 0 warnings, 0 notes**. |
| Installed Streamlit signature inspection | Streamlit **1.58.0**; selectbox supports `index=None` and `placeholder`. |
| Streamlit checkbox-reset AppTest | Reproduced `StreamlitAPIException` when resetting a keyed checkbox after instantiation. |
| Actual `snapshot_key` variant probe | Confirmed key changes for group-only, sampling-only, source-only, schema-only, and shuffle-result-only variants. |

### Tests not run and limitations

- The full numerical validation harness was not rerun because this was a specification review and focused existing suites were sufficient to verify the integration assumptions. No claim is made about unrun scripts.
- `validation/iaaft_phase0.py` was not run; the established external-oracle waiver remains unchanged.
- No new batch/pipeline acceptance test could be run because those modules do not yet exist.
- No browser-based visual inspection or real participant data was used.
- No performance timing was measured. The efficiency recommendation follows from avoiding repeated MF-DFA/surrogate calls, not from a benchmark.

## 7. Recommended Action Order

1. **Resolve the thesis protocol decision first.** It determines R12, result eligibility, R27, and acceptance fixtures. Do not start implementation while the app/frozen protocol conflict remains.
2. **Rewrite R6–R9 as a staged pipeline contract.** Add the one-call-per-analysis regression before building the batch on top of it.
3. **Define the thesis execution identity and guard matrix.** Include changed-content participant/puzzle blocks, group and other missing fields, exact-duplicate short-circuiting, legacy-schema hard block, and input-bound confirmation.
4. **Clarify lifecycle semantics.** Add the shuffle outcome matrix, the R13 clear-after exception, callback-based clear-confirmation resets, and the full run-enabled predicate.
5. **Correct R27 and the verification section.** Use `qc.n_observations`, share fingerprint serialization with incoming guards, replace the fixed 19-error requirement with a location-aware no-new-errors rule, and typecheck every modified utility.
6. **Implement in dependency order, one reviewed increment at a time:**
   - staged pipeline with behavior-preservation checks;
   - hardness/schema/export changes;
   - manual collection split, so new manual saves no longer enter the thesis key;
   - pure preflight/order resolution/batch runner plus all safety guards;
   - upload/thesis UI, outcome persistence, downloads, and clear actions;
   - integrated AppTests and full feasible validation.
7. **Add the missing adversarial acceptance cases before using real data:** modified bytes after clear, group-only changes, shuffle-toggle changes, stale confirmation, schema-1 block, clear-reset exceptions, and no-computation exact duplicates.

Findings 1 and 2 are independent design blockers. Findings 3–6 should be corrected together because they share the same guard/confirmation model. The UI work should not begin against an unsettled snapshot or protocol contract.

## 8. Remaining Uncertainties

- **Authoritative protocol:** The owner must decide whether the frozen protocol or the interactive pre-specified rule governs thesis output. The documents currently support conflicting interpretations.
- **Changed-content replacement policy:** This report recommends blocking different bytes under an existing participant/puzzle because per-row replacement is out of scope. If the owner wants versions, an explicit selection/replacement/export policy is needed.
- **Source/display-only deduplication:** The owner should decide whether source filename and display sampling rate are execution-identity differences requiring confirmation or fields to exclude from a separate thesis dedupe key. Current `snapshot_key` includes both.
- **Failed-shuffle cleanup:** R22 currently permits clear-after when the analysis saved but its shuffle failed. The owner should confirm that this is intentional.
- **Roadmap status:** `plan.md:96-99` still says there is no active feature and that `feature.md` is empty. It has not been synchronized with the new proposed specification; this review did not modify it.
- **Documentation chronology:** The frozen protocol’s `app_defaults` fit-rule description predates the current interactive band rule, while its `role` and frozen numerical fields remain explicit. This reinforces the need for an owner-approved reconciliation rather than inferring intent from one document alone.
