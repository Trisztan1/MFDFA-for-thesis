# Feature: Batch thesis collection and separate manual results

## Purpose

Two analysis workflows need to coexist without contaminating each other.

- **Thesis workflow:** upload one participant's nine `puzzle_NN.csv` files,
  run the whole prescribed-band pipeline on all nine in one batch, and
  accumulate immutable snapshots across participants. At the end, download the
  complete corpus once.
- **Manual workflow:** upload anything, load one file on the MF-DFA page,
  explore and plot it, and optionally save a snapshot into a separate manual
  collection that is deliberately kept out of the thesis data.

Today there is one undifferentiated snapshot collection and only manual
analysis. That makes the nine-file repetition slow and parameter-fragile, and
a tinkered second version of a puzzle can end up in the thesis export.

This feature separates the two collections, adds a batch runner on the upload
page, adds puzzle hardness to both exports, and gives each collection its own
confirmed clear action. It changes no numerical algorithm.

## Scope

### In scope

- Puzzle hardness metadata: fixed position mapping, persisted snapshot field,
  one new summary column, and a manual dropdown on the MF-DFA page.
- A staged, shared analysis pipeline extracted from the MF-DFA page, with a
  pure preflight contract.
- A batch panel on the upload page: one participant per run, read-only
  protocol, confirmation table, progress, per-file outcome counts.
- The thesis collection and its table, participant breakdown, CSV downloads,
  and confirmed clear action on the upload page.
- The manual collection and its table, CSV downloads, and confirmed clear
  action on the MF-DFA page, including the existing cascade save.
- Split exports with identical schemas and distinct filename prefixes.
- Thesis-only safety: execution identity, exact-duplicate short-circuit,
  changed-content and cross-participant blocks, re-label confirmations,
  protocol fingerprint, legacy-schema block, duplicate-upload warning.
- Reconciliation of the thesis band policy in the protocol, README, and
  architecture documents (documentation only; no numerical algorithm change).

### Out of scope

- On-disk or cross-session persistence; the session remains the unit of work.
- Per-file or per-row snapshot deletion; only per-collection clear-all.
- Manual (exploratory) bands, cascade signals, or the monofractal DFA page in
  batch. Cascade *manual* saves remain in scope.
- Editable batch analysis parameters or editable puzzle-order rows.
- Parallel/background execution, cancellation, or resumable runs.
- A `hardness_source` column or any other new provenance column.
- Changes to `mfdfa_engine.py`, the numerical algorithms, `config_hash`
  semantics, or the q-level CSV schema.
- IAAFT wiring, calibration, or inferential use.
- Real participant names or any personally identifying field.
- New dependencies, network calls, or data leaving the repository.

## Requirements

### Sub-feature 0 — Puzzle hardness metadata

**Status:** Done (2026-12-11). Review:
`docs/reviews/2026-12-11-puzzle-hardness.md`; both Low findings fixed.

- **R1.** A pure mapping in `utils/snapshots.py` defines the fixed presentation
  order, identical for every participant: `1 easy`, `2 medium`, `3 hard`,
  `4 hard`, `5 easy`, `6 medium`, `7 hard`, `8 medium`, `9 easy`. A helper
  `puzzle_hardness(order)` returns `easy | medium | hard`, or `None` for
  `None`, non-integers, and orders outside 1–9. Labels are lowercase.
- **R2.** `build_snapshot` records top-level `puzzle_hardness` and bumps
  `SNAPSHOT_SCHEMA_VERSION` to `"2"`. An explicit `puzzle_hardness` argument
  is validated against the three labels and used as-is (manual workflow);
  otherwise the value is derived from `puzzle_order` (thesis workflow).
  Cascades and out-of-range orders store `None`.
- **R3.** The summary export adds `puzzle_hardness` immediately after
  `puzzle_order`, making 179 columns. The q-level CSV remains 11 columns and
  unchanged. No `hardness_source` column is added; `config_hash` and every
  other field keep their current meaning.
- **R4.** The thesis table, the batch confirmation table, and the batch outcome
  table show the hardness (empty rendered as `—`). An order outside 1–9 is
  saved with empty hardness and a visible warning in the batch panel; it is not
  blocked.
- **R5.** The MF-DFA page adds a `selectbox` with `easy | medium | hard`, no
  default value, and a placeholder, placed with the existing identity inputs.
  Saving is disabled until a hardness is chosen. The selection resets when a
  new file is loaded. A non-binding caption shows the value implied by the
  entered puzzle order when it is 1–9; it does not prefill or change the
  dropdown. No analysis widget, default band, or default range changes.

### Sub-feature 1 — Staged pure pipeline and preflight

**Status:** Done (2026-12-11). Review:
`docs/reviews/2026-12-11-staged-pipeline-preflight.md`; both Low findings
fixed.

- **R6.** A new pure module `utils/pipeline.py` exposes a staged API:
  - `prepare_analysis(signal, mfdfa_parameters)` runs `run_mfdfa` once and
    returns a prepared value containing the original `signal` and
    `mfdfa_parameters` unchanged, plus `lag_mf`, `dfa_mf`, `q_list`,
    `longest_run`, and `band_rule = mf_band_rule(lag_mf, longest_run, N)`;
  - `assemble_analysis(prepared, band_mode, fit_start=None, fit_end=None,
    q_width_max=4, positive_q_only=False, f_floor=0.0)` passes the prepared
    `signal`, arrays, and `mfdfa_parameters` to `assemble_mfdfa_result` and
    must not call `run_mfdfa`;
  - `analyze_signal(signal, mfdfa_parameters, ...)` composes both stages with
    the prescribed band and returns `(lag_mf, dfa_mf, q_list, result)`, the
    existing batch-facing shape.
- **R7.** The staged functions raise `ValueError` with the existing Hungarian
  messages for invalid input. They must not call `st.*`, `st.stop()`, or any
  plotting function, and must run headless in the validation harness. The
  transitive import of `utils.pages_logic` is acceptable; a Streamlit runtime
  call is not.
- **R8.** `utils/batch.py` exposes
  `preflight(frame, upload_hash) -> PreflightResult(eligible, n_observations,
  reason, signal)`. It reuses the page's conversion semantics
  (`to_numpy().astype(float).ravel()`), requires exactly one column
  (`frame.shape[1] == 1`), catches `TypeError` and `ValueError`, checks
  finiteness, `mfdfa_input_status(N) == "ok"`, and a full lowercase
  64-character SHA-256. Eligible files return the converted 1-D signal so
  execution does not convert twice; reasons are stable Hungarian strings.
  Thesis guards apply only to eligible files.
- **R9.** `pages/mf_dfa.py` uses `prepare_analysis` → band widgets →
  `assemble_analysis` in both the cascade and uploaded branches, so
  `run_mfdfa` is called exactly once per analysis rerun. User-visible
  behavior, snapshot fields, and numerical results are unchanged;
  `mfdfa_input_guard` and the page's display logic stay in the page. No
  changes are made to `mfdfa_engine.py`, `utils/results.py`, the numerical
  algorithms, or dependencies; the protocol-policy reconciliation in the
  Constraints section is documentation-only.

### Sub-feature 2 — Batch happy path and thesis table

**Status:** Done (2026-12-11). Review:
`docs/reviews/2026-12-11-batch-happy-path.md`; the Low finding fixed.

- **R10.** Two session collections exist. The thesis collection reuses
  `mfdfa_saved_results` and is written only by the batch. The manual collection
  uses a new `mfdfa_manual_results` key and is written only by the MF-DFA
  page's save actions. "Delete files" clears neither collection.
- **R11.** One batch covers one participant. Panel inputs: participant ID
  (existing `v.sz._<positive integer>` validator), group
  (`amateur | advanced | master`), sampling rate (default 150), shuffle test
  toggle (default on), `n_surrogates` (default 100), surrogate seed (default
  0), and "clear uploaded files after a successful run" (default off). The
  participant field starts empty with a placeholder and resets to empty
  whenever the upload store is cleared ("Delete files" or the clear-after
  cleanup), using an `on_click` callback or a pending-reset flag consumed
  before widget instantiation; it is never prefilled with the previous
  participant. Batch widgets reuse the existing interactive bounds: sampling
  rate integer >= 1, `n_surrogates` integer >= 20, and an integer seed, so
  invalid values are excluded by construction rather than becoming per-file
  failures. Batch widgets use distinct `mfdfa_batch_*` keys and never share
  state with the MF-DFA page's identity inputs.
- **R12.** Batch analysis parameters are fixed and displayed read-only:
  `lag_start=0.5`, `lag_num=100`, `q_start=-5.0`, `q_stop=5.0`, `q_num=101`,
  `order=1`, `q_width_max=4`, `positive_q_only=False`, `f_floor=0.0`, band mode
  `utils.results.PRESCRIBED_BAND_MODE`, and `lag_stop=log10(N//4)` computed per
  file. No batch widget may alter them.
- **R13.** The batch analysis never reads or mutates `selected_file`,
  `analysis_started`, or `surrogate_test_run`. The only exception is the
  explicitly requested clear-after cleanup, which may reset `selected_file`
  through the existing delete-files helper; `analysis_started` and
  `surrogate_test_run` remain untouched.
- **R14.** Puzzle order resolution: a basename matching
  `puzzle_([0-9]+)\.csv` (case-insensitive) is parsed as an integer; a positive
  value is taken and reserved even if the file is later skipped, so leading
  zeros are allowed (`puzzle_03.csv` → 3) while `puzzle_00.csv` is skipped; a
  basename beginning with `puzzle_` that does not yield a positive integer is
  skipped with a reason; remaining eligible unnumbered files receive the
  smallest positive integers not in the reserved set, in insertion order;
  duplicate resolved orders block the run only when they occur among eligible
  files. The read-only table is computed after preflight and shows file, N,
  resolved order, source (`filename` / `position`), derived hardness, and
  preflight status.
- **R15.** Files failing preflight are reported as `skipped` with a Hungarian
  reason and produce no snapshot. The run continues.
- **R16.** A pure `utils/batch.py` runner implements the per-file loop. For
  each eligible file it follows the interactive upload sequence and applies
  this outcome matrix:
  - valid analysis, shuffle off → saved, `not_run`, selected binding retained;
  - valid analysis, shuffle success → saved, `success`;
  - valid analysis, shuffle expected `ValueError` → saved,
    `shuffle_status="failed"`, empty null fields, binding retained;
  - unexpected analysis or shuffle exception → per-file `failed`, no snapshot;
  - invalid band/fit → saved invalid record, no surrogate call, `not_run`
    after the existing sanitization;
  - preflight failure → `skipped`, no snapshot.

  The runner builds `shuffle_binding`, converts a `None` robust width to `NaN`
  before the engine call without importing the UI helper, and then calls
  `build_snapshot` with an identity dict containing `signal_type="upload"`,
  `metadata_valid=True`, participant, puzzle, and group; the source file; the
  original hash; the sampling rate; and the derived hardness.
- **R17.** Invalid-band and invalid-fit results are saved with the existing
  status/QC/empty-estimate behavior and count as `saved`, not as failures.
- **R18.** The run shows per-file progress, then reports `saved`, `duplicates`,
  `skipped`, and `failed` counts and a per-file outcome table (file, puzzle
  order, hardness, status, `result_id` or reason).
- **R19.** The last outcome is stored in `mfdfa_batch_outcome` and re-rendered
  on later reruns without recomputation.
- **R20.** The run button is disabled until the identity is valid, the
  collection passes the safety predicates, and at least one file is eligible,
  with a visible reason. The batch never calls `st.stop()`.
- **R21.** The upload page initializes the thesis collection and renders its
  table with the existing columns plus hardness, a total count, and a
  per-participant breakdown. It also renders the thesis CSV downloads.
- **R22.** If the clear-after toggle is on and the outcome has `failed == 0`
  and `skipped == 0`, the upload store is cleared after all files are
  processed, with the same effect as "Delete files", including
  `selected_file=None` and the batch participant field reset to empty (R11).
  A saved `shuffle_status="failed"` does not count as a per-file failure.
  Neither collection is touched; otherwise the toggle is reported as not
  applied.

### Sub-feature 3 — Thesis execution safety and controls

**Status:** Done (2026-12-11). Review:
`docs/reviews/2026-12-11-thesis-execution-safety.md`; no corrective
findings.

- **R23.** When an incoming upload's basename already exists, the bytes are
  hashed and compared with the stored original hash. Identical bytes are
  ignored silently; different bytes trigger a warning naming the ignored file.
  Existing single-file behavior is otherwise unchanged.
- **R24.** One canonical execution signature is derived from the batch inputs
  and the existing thesis collection: participant, puzzle, group, original
  hash, source filename, display sampling rate, schema version, protocol
  fingerprint, canonical shuffle state, `n_surrogates`, seed, and app/software
  identity. Canonical shuffle state is `off` for a valid analysis with
  `shuffle_status="not_run"`, `on` for `success`/`failed`, and
  `not_applicable` for an invalid-band/invalid-fit analysis, where the toggle
  has no execution effect. For the confirmation comparison only, the
  shuffle-state field is ignored when the stored snapshot is invalid
  (`not_applicable`); exact-match duplicate detection still uses the full
  signature, so an invalid duplicate may run MF-DFA once and then dedupe after
  assembly. The signature drives:
  - exact match → `duplicate`, reuse the existing `result_id`, and perform
    zero surrogate calls; valid exact duplicates also perform zero
    `analyze_signal` calls, while an invalid exact duplicate may run MF-DFA
    once because its invalid status is only known after assembly;
  - different original hash under the same participant and puzzle → block,
    naming the current file, prior source, participant, and puzzle;
  - same original hash under a different participant → block;
  - same original hash under the same participant but a different puzzle →
    warn and require confirmation;
  - same original hash and same participant/puzzle but any other signature
    field differs (group, sampling rate, source filename, protocol, shuffle
    state, count, seed, app/software identity) → warn and require
    confirmation. A schema-version difference is a hard block under R26.

  The hash/re-label guards apply to existing thesis rows and pairwise to
  eligible files within the current batch, so two differently named files with
  identical bytes and different resolved orders require one confirmation
  covering the deterministic conflict set. Final `snapshot_key`
  deduplication remains the authoritative safety net.
- **R25.** The confirmation is bound to a deterministic guard signature
  computed from the conflicting rows and all current batch inputs. The run
  requires an exact signature match at click time; the confirmation resets
  when the signature changes or after a run. All blocks and the confirmation
  predicate are recomputed when the run button is handled, not only at an
  earlier render.
- **R26.** Any thesis snapshot with `schema_version != "2"` is a hard pre-run
  block, with a warning in the thesis table and the batch pre-run area and a
  visible disabled reason. Clearing the thesis collection removes the block.
- **R27.** The thesis clear action sits with the thesis table, is gated by a
  confirmation checkbox, is disabled when the collection is empty, and clears
  only `mfdfa_saved_results` and `mfdfa_batch_outcome`. It leaves uploads and
  the manual collection intact, removes the download section while empty, and
  resets its confirmation through an `on_click` callback or a pending-reset
  flag consumed before widget instantiation. It never assigns a keyed
  checkbox's state after that widget is instantiated.
- **R28.** A pure `protocol_fingerprint(snapshot)` helper in
  `utils/snapshots.py` hashes the requested protocol fields from
  `analysis_result.config`: `lag_start_log10`, `lag_num_requested`, `q_start`,
  `q_stop`, `q_num_requested`, `dfa_order`, `robust_q_width_max`,
  `robust_positive_q_only`, `robust_f_floor`, `band_margin_factor`,
  `min_decades`, `min_band_points`, `band_rule_version`, and a lag-stop token:
  `"N//4"` when `lag_stop_log10` equals
  `log10(analysis_result["qc"]["n_observations"] // 4)` within `1e-12`,
  otherwise the literal value. Effective counts, band indices, and
  `config_hash` are excluded. The same canonical payload is computed for the
  incoming fixed batch configuration without running MF-DFA. The thesis
  mixed-configuration warning groups primary-eligible snapshots by this
  fingerprint instead of `config_hash`; the existing primary-eligible scope is
  preserved.

### Sub-feature 4 — Manual collection and split exports

**Status:** Done (2026-12-11). Review:
`docs/reviews/2026-12-11-manual-collection-split-exports.md`; no corrective
findings.

- **R29.** The MF-DFA page's save actions write to `mfdfa_manual_results`, not
  to the thesis collection. Upload saves pass the explicitly chosen hardness
  to `build_snapshot` and still require valid participant, puzzle, and group
  identity and the original-file hash. Cascade saves keep the existing
  identity-free path and store `puzzle_hardness=None`. Because
  `puzzle_hardness` is part of the snapshot content and `snapshot_key`, a
  manual re-save with a different hardness is a distinct snapshot; there is no
  per-row replacement.
- **R30.** The MF-DFA page renders the manual table (total count, hardness
  column, existing columns; cascade rows show `—` for
  participant/puzzle/group/hardness) and the manual CSV downloads. The exporter
  gains a filename prefix parameter: thesis files keep
  `mfdfa_summary_<id>.csv` / `mfdfa_q_values_<id>.csv`; manual files become
  `mfdfa_manual_summary_<id>.csv` / `mfdfa_manual_q_values_<id>.csv`. Both
  collections use the identical 179/11-column schema.
- **R31.** The manual clear action sits with the manual table, is gated by a
  confirmation checkbox, is disabled when empty, and clears only
  `mfdfa_manual_results`. It leaves uploads and the thesis collection intact,
  removes the manual download section while empty, and resets its confirmation
  through the same callback or pending-reset pattern as R27.
- **R32.** The manual collection has no protocol fingerprint warning, no
  cross-participant hash guard, no execution-identity guard, and no batch
  outcome. The MF-DFA page no longer renders the thesis table or thesis
  downloads; those live on the upload page.
- **R33.** The MF-DFA page's analysis defaults, band widgets, ranges, and
  numerical behavior are unchanged. Manual tinkering remains recorded in the
  snapshot through the existing `is_prespecified_band` and `analysis_status`
  fields. The only MF-DFA page additions are the hardness dropdown and the
  manual table/downloads/clear section.

## Constraints

- **Protocol policy (owner decision, 2026-12-11):** the thesis MF-DFA band is
  the app's pre-specified band (lag start 0.5, 100 lags, `mf_band_rule`). A
  dated decision record must be added under `docs/results/`, recording the
  old/new protocol SHA-256 values and confirming that the numerical and
  calibration fields are unchanged. `validation/iaaft_protocol.json` (`role`
  and `app_defaults`), `validation/_protocol.py`, `README.md`, and
  `architecture.md` must be reconciled to say that app **pre-specified**
  results are the thesis protocol while manual-band analyses remain
  exploratory, and that the JSON's top-level `lag_grid`/`fit_band`/IAAFT
  fields remain frozen validation-harness/calibration settings, not the thesis
  batch grid. This is a documentation/policy change, not a numerical
  algorithm change; `validation/protocol_check.py` must still pass.
- **Architecture change:** new `utils/pipeline.py` and `utils/batch.py`; edits
  to `pages/mf_dfa.py`, `pages/upload.py`, `utils/results_ui.py`,
  `utils/snapshots.py`, and `utils/csv_export.py`; new `validation/batch.py`
  and updates to `validation/export.py`, `validation/snapshots.py`, and
  `validation/results_ui.py`. This exceeds three files, so this specification
  is the required short plan. `architecture.md` is updated only at feature
  completion, except for the protocol-policy reconciliation above.
- **Schema change:** snapshot schema `"2"`; summary schema 179 columns with
  `puzzle_hardness` after `puzzle_order`; q-level CSV stays 11 columns.
  `config_hash` semantics are unchanged. A thesis collection containing
  schema `"1"` snapshots is blocked (R26) until it is cleared.
- **Collection invariant:** the thesis collection is batch-only; the manual
  collection is written only by the MF-DFA page. No code path may write to the
  other collection, and neither clear action may touch the other collection or
  the upload store.
- **Hardness invariant:** the mapping is fixed code, not user-editable. Thesis
  hardness is always derived; manual upload hardness is always the explicit
  dropdown choice; cascades store `None`. No `hardness_source` column is added.
- **Numerical freeze:** no engine, numerical-algorithm, or dependency changes.
  Numerical outputs and seeded shuffle/IAAFT pins must be unchanged. The
  protocol-policy reconciliation is documentation-only.
- **Correction to an earlier assumption:** `config_hash` includes derived
  per-signal fields (`lag_stop_log10`, effective lag/q counts, band indices),
  so files of different lengths legitimately have different `config_hash`
  values. R28 is required; otherwise the warning would fire after every normal
  batch.
- **Research-data rules:** snapshots contain no raw signal; provenance keeps
  the original-file hash; participant identifiers remain pseudonymous; no file
  leaves the repository; no network.
- **Session-only state:** all collections, outcomes, signatures, and
  confirmations live in `st.session_state`; no disk persistence is added.
- **UI conventions:** Hungarian text; Streamlit 1.58 APIs only; load the
  `developing-with-streamlit` skill before UI work and verify unfamiliar APIs
  against the installed version. Do not add `use_container_width`.
- **Reuse over duplication:** the batch must call the same staged pipeline as
  the interactive page; no second copy of the analysis sequence.
- **Verification:** run `.venv/bin/basedpyright mfdfa_engine.py pages/
  validation/ --level error` and require no new or unexpected errors. The
  current baseline is 19 errors; the six `run_mfdfa` argument errors at
  `pages/mf_dfa.py:42` and `:170` are expected to disappear, leaving 13, and
  the staged call must not move them into `utils/pipeline.py`. Report the
  actual remaining errors by file, rule, and location. Run
  `.venv/bin/basedpyright utils/pipeline.py utils/batch.py utils/snapshots.py
  utils/csv_export.py utils/results_ui.py --level error` with zero errors. Run
  all feasible `validation/*.py` scripts, including the new `batch.py`;
  `iaaft_phase0.py` stays under the external-oracle waiver. Tests use fixed
  seeds and synthetic fixtures; `docs/sample_data/` is not present in this
  checkout and must not be assumed.

## Acceptance criteria

1. Nine synthetic single-column fixtures for `v.sz._1` / `amateur` (distinct
   lengths, all eligible) produce nine thesis snapshots with correct
   participant, puzzle order, group, source file, original hash,
   `signal_type="upload"`, the app pre-specified band, derived hardness, and
   one protocol fingerprint.
2. Filename-derived puzzle numbers are respected; a skipped `puzzle_03.csv`
   still reserves order 3, so fallback numbering does not reuse it; duplicate
   resolved numbers block only among eligible files; `puzzle_00.csv` is skipped
   with a reason. Order 10 stores empty hardness with a visible warning.
3. The outcome matrix is covered: preflight skip, per-file unexpected
   exception, invalid band/fit, valid analysis with shuffle off, shuffle
   success, and expected shuffle `ValueError`. Counts match, no `st.stop()` is
   called, and later files still run.
4. Invalid bands never call the surrogate; a `None` robust width produces the
   existing failed summary rather than a `TypeError`.
5. Re-running the identical batch reports nine duplicates and adds nothing,
   with zero surrogate calls; valid exact duplicates also perform zero
   `analyze_signal` calls. Saving the same invalid fixture with shuffle on and
   off yields one duplicate and zero surrogate calls, because both
   canonicalize to `not_applicable`. A saved `shuffle_status="failed"` still
   permits clear-after.
6. Changed bytes under an existing participant and puzzle are blocked before
   computation, naming the current file, prior source, participant, and
   puzzle. The same hash under a different participant is blocked. The same
   hash under the same participant with a different puzzle warns and requires
   confirmation. Two differently named eligible files with identical bytes and
   different resolved orders in the current batch require the same
   confirmation before any computation; identical resolved orders remain a
   hard block under R14.
7. Group-only, sampling-rate-only, source-filename-only, and
   shuffle-toggle-only changes each require confirmation when the toggle is
   applicable; changing the seed or the uploaded files after confirming resets
   the confirmation. A toggle-only change on an invalid analysis does not
   require confirmation and does not create a new snapshot. A schema-only
   difference is a hard block, covered by criterion 8.
8. A thesis collection containing a schema `"1"` snapshot blocks the run in
   both the thesis table and the batch pre-run area; clearing removes the
   block and a batch can run.
9. The thesis clear requires confirmation, removes all thesis snapshots and the
   batch outcome, leaves uploads and the manual collection intact, hides the
   thesis download section, and resets its confirmation without a Streamlit
   exception.
10. Loading one file on the MF-DFA page, entering identity, choosing a hardness,
    and saving creates one manual snapshot with that hardness and leaves the
    thesis collection unchanged.
11. A cascade save on the MF-DFA page writes to the manual collection with empty
    identity and hardness, appears in the manual table and export with dashes,
    and leaves the thesis collection unchanged.
12. The hardness dropdown starts empty, saving is disabled until a value is
    chosen, and the selection resets when a new file is loaded. The reference
    caption does not prefill it. The default band, ranges, and all other
    analysis widgets behave exactly as before.
13. The manual clear requires confirmation, removes only manual snapshots,
    leaves the thesis collection and uploads intact, hides the manual download
    section, and resets without a Streamlit exception.
14. Both exports have 179 summary columns and 11 q columns, with
    `puzzle_hardness` immediately after `puzzle_order` and no
    `hardness_source`. Manual filenames carry the `mfdfa_manual_` prefix; thesis
    filenames are unchanged. A two-participant thesis export contains 18
    summary rows.
15. The fingerprint is equal for identical requested parameters across
    different signal lengths, differs when `q_num`, `dfa_order`, a robust
    setting, the band-rule version, or a non-default lag-stop is changed, and
    uses `analysis_result["qc"]["n_observations"]`. The warning fires only when
    the parameters differ, and exported `config_hash` values are unchanged.
16. Re-sending identical upload bytes is silent; uploading different bytes
    under an existing basename warns and is ignored.
17. The protocol decision record exists, records the old/new protocol hashes,
    and the protocol, `validation/_protocol.py`, README, and architecture
    agree that the app pre-specified band is the thesis protocol while manual
    bands remain exploratory. The frozen harness/calibration fields are
    unchanged, `validation/protocol_check.py` passes, and a fixed fixture
    matches `validation/default_fit_band.app_mf_band`; no numerical algorithm
    changed.
18. The `pages/mf_dfa.py` refactor is behavior-preserving: exactly one
    `run_mfdfa` call per interactive rerun, the existing
    `validation/results_ui.py` checks pass after adaptation, a fixed fixture
    yields the same result fields as before, the typecheck has no new or
    unexpected errors (the six `run_mfdfa` argument errors are expected to
    disappear), all feasible validation scripts pass, and there are no engine,
    numerical-algorithm, or dependency changes.
19. After "Delete files" or a successful clear-after, the batch participant
    field is empty, the run button is disabled until a valid ID is entered,
    and the reset does not raise a Streamlit exception. A stale participant ID
    is never reused for the next upload set.
