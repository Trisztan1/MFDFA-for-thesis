# Feature: Incremental thesis corpus merge

## Purpose

Thesis participants arrive incrementally. The master thesis corpus is the pair
of exported CSV files (`mfdfa_summary_*.csv` and `mfdfa_q_values_*.csv`; the
current pair in `docs/inbox/` holds 4 participants x 9 puzzles = 36 summary
rows). Today each batch run produces a new standalone export that has to be
merged into the master pair by hand.

This feature lets the user upload the existing master pair on the Upload page,
run a standard batch for one new participant's nine puzzles, and download a
new merged CSV pair containing the old rows unchanged plus the nine new
results. No recomputation, schema change, or numerical change is involved.

## Scope

### In scope

- Dedicated Upload-page upload widgets for the existing summary/q CSV pair,
  separate from the puzzle upload store.
- A pure `utils/accumulation.py` module: strict pair validation, typed
  reconstruction of the guard-relevant snapshot view, the complete-participant
  gate, and pure merging.
- Consultation of valid pair rows by the existing batch guards, and binding
  guard confirmations to the uploaded pair content.
- Client-side downloads of the merged pair with fresh timestamped filenames.
- A validation script covering pure logic and focused Upload-page AppTests.

### Out of scope

- Server-side reads or writes of `docs/inbox/` or any other folder; no
  persistent app store. The user uploads the master pair each session and
  replaces their local files with the merged downloads.
- Automatic recovery, migration, or guessing for schema mismatches.
- Merging manual-collection results, cascades, DFA results, or single-file
  analyses; only the thesis batch workflow is merged.
- Partial-participant accumulation, extending an existing participant with
  additional puzzles, or replacing/correcting existing rows.
- Changing the existing thesis or manual collections, their exports, guard
  rules, batch runner, CSV schemas (179 summary / 11 q columns), snapshot
  schema, or numerical analysis.
- Changes to `mfdfa_engine.py`, UI on the MF-DFA/DFA pages, new dependencies,
  or network access.

## Requirements

- **R1 - Pair uploader isolation.** The Upload page provides dedicated
  single-file summary-CSV and q-CSV upload controls with Hungarian labels and
  instructions. Uploaded pair bytes and any cached parse are stored only under
  dedicated accumulation state. They must never enter
  `st.session_state.database`, `selected_file`, upload-hash metadata, the
  batch preview, or the list of batch candidate files. Puzzle CSV upload and
  processing remain unchanged.

- **R2 - Strict pair validation and reusable parsed pair.** The pure module
  validates the two payloads without Streamlit, engine, or surrogate use:

  - Decode as UTF-8 without BOM (a BOM is rejected). Use comma delimiter, `"`
    quote character, doubled quotes, no escape character, and Python `csv`
    `excel` parsing with `strict=True`. Accept LF or CRLF record terminators
    (mixed allowed); embedded newlines inside quoted fields are valid, while a
    lone CR outside a quoted field is malformed. A single final terminator is
    optional; extra blank records (including whitespace-only lines) are
    rejected.
  - The parsed summary header must equal `csv_export.SUMMARY_COLUMNS` exactly
    and the parsed q header must equal `csv_export.Q_VALUE_COLUMNS` exactly.
    Headers are emitted canonically on merge; existing headers are not copied.
  - Every summary row must have the current snapshot schema version
    (`"2"`), `signal_type == "upload"`, and non-empty, unique `result_id` and
    `snapshot_key`. Every q-row `result_id` must be non-empty and exist in the
    summary. A summary row with no q rows is valid (invalid-band snapshot).
    A header-only pair is a valid empty corpus; q data with no summary is
    dangling.
  - Manual exports have the same content schema as thesis uploads (`signal_type
    == "upload"` too) and no content field distinguishes them. Reject either
    uploaded filename matching `mfdfa_manual_summary_*` or
    `mfdfa_manual_q_values_*` as an accidental-upload filename guard; document
    that a renamed manual export remains content-indistinguishable and
    validates.
  - Validate and type-convert every guard-relevant column up front; unrelated
    metric columns are not parsed. Required non-empty fields for upload rows
    are `schema_version`, `result_id`, `snapshot_key`, `source_file`,
    `input_file_sha256`, `analysis_signal_sha256`, `signal_type`,
    `participant_id`, positive integer `puzzle_order`, `group_label`,
    `display_sampling_rate_hz`, `app_revision`, all five software versions,
    `band_rule_version`, `analysis_status`, `can_fit`, `shuffle_status`,
    `qc_n_observations`, the protocol config inputs
    (`config_lag_start_log10`, `config_lag_stop_log10`,
    `config_lag_num_requested`, `config_q_start`, `config_q_stop`,
    `config_q_num_requested`, `config_dfa_order`,
    `config_robust_q_width_max`, `config_robust_positive_q_only`,
    `config_robust_f_floor`, `config_band_margin_factor`,
    `config_min_decades`, `config_min_band_points`), and the full surrogate
    binding (`method`, `signal_sha256`, `config_hash`, fit indices,
    `n_surrogates`, robust settings, `band_rule_version`) including when
    shuffle state is `not_run`. `app_revision` and software versions may
    legitimately be `"unknown"`. `surrogate_binding_seed` may be empty and
    maps to `None`. Guard-irrelevant fields (shuffle statistics/failure
    fields, `exclusion_reason`, cascade-only fields) are not typed; their
    exported empty cells remain allowed. Booleans are exactly
    `"True"`/`"False"`; integers use optional `-` plus decimal digits and no
    decimal point; floats accept any finite value parsed by Python `float()`
    with no surrounding whitespace (`nan`/`inf` rejected), without requiring
    the original `repr` spelling. Zero values remain zero. Missing or
    malformed required values are rejected.
  - The protocol configuration reconstruction must include
    `analysis_result.config["band_rule_version"]`, taken from the top-level
    `band_rule_version` column because no `config_*` column carries it.
  - Failures produce specific Hungarian messages naming the problem and the
    responsible uploaded file (summary or q). Validation returns a reusable
    immutable result holding counts, participant/ID/key/slot sets, typed
    guard views, and the original raw data bytes.

- **R3 - Guard view parity.** Each validated summary row yields a typed
  snapshot view containing the fields consumed by
  `batch.snapshot_signature` and the existing guards: identity, hashes,
  `result_id`, `snapshot_key`, schema version, protocol config/QC fingerprint
  inputs, shuffle state, surrogate binding, app revision, and software
  versions. The view must produce the same signature as the original snapshot;
  guard behaviour and signature computation remain in the existing code and
  are not duplicated or weakened. Type reconstruction is tested on snapshots
  exported through `csv_export`, including invalid-band/no-q rows, all shuffle
  states, and an app-revision mismatch.

- **R4 - Guards consult the pair, with explicit conflict handling.** When both
  pair files are present and valid, both the pre-run guard evaluation and the
  at-click re-evaluation receive the pair's guard views alongside the session
  thesis collection as prior saved results, in deterministic order (session
  collection first, then unmatched pair rows in file order).

  - A result present in both sources with the same `(result_id, snapshot_key)`
    is included once (the session copy).
  - Pair validation enforces uniqueness only within the pair. During the Upload
    page's guard assembly, the same `result_id` with a different `snapshot_key`,
    or the same `snapshot_key` with a different `result_id`, is a conflicting
    duplicate: block the batch with a Hungarian message rather than silently
    choosing one.
  - An absent, incomplete, or invalid pair contributes no guard views and does
    not block the batch; the batch runs with the existing session-only guards,
    and no merge is offered.
  - Any change to a valid pair, including a q-only change, replacement, removal,
    or invalidation, must invalidate a prior confirmation. The confirmation
    signature stored and compared by the Upload page must therefore bind the
    existing guard signature to
    `sha256(summary_sha256_hex + ":" + q_sha256_hex)`, where each component is
    the SHA-256 hex digest of that payload in fixed summary-then-q order. When
    no valid pair is present, existing signature behavior is unchanged.

  Guard rules and messages themselves are not changed.

- **R5 - Complete-new-participant gate.** A pure gate function renders the
  merge/download controls only when all of the following hold:

  - the uploaded pair is paired and valid;
  - the latest batch outcome has 9 saved results and 0 duplicates, 0 skipped,
    0 failed files, and its saved rows resolve to nine snapshots still present
    in the session thesis collection (matched by `result_id`);
  - those snapshots have one valid `participant_id` and puzzle orders exactly
    `{1, ..., 9}`, with non-empty unique `result_id`/`snapshot_key`;
  - no new `result_id` or `snapshot_key` exists in the pair, no new
    `(participant_id, puzzle_order)` slot exists, and the participant does not
    already appear in the pair.

  A saved result with a failed shuffle test remains eligible; only
  failed/skipped/duplicate files block. The gate must not depend on the current
  participant input, `database`, or puzzle uploader state, so it still works
  after clear-after has emptied the upload store and reset the participant
  field. Without a complete successful batch, uploading the pair alone shows
  only validation status and summary counts (summary rows, q rows, distinct
  participants), with no merge controls. Invalid/missing pair, partial batch,
  or any failure hides the controls.

- **R6 - Pure merge.** A pure function merges the validated pair with exactly
  nine saved snapshots and a validated export ID. It enforces the same
  completeness, single-participant, 1-9 order, and append-only uniqueness
  invariants itself, refusing violations with a Hungarian `ValueError`. It
  performs no MF-DFA, fit, surrogate, or snapshot construction.

  - Emit each canonical header once. Preserve every existing data record
    byte-for-byte in original order, including embedded newlines, quoting, and
    line endings. If the preserved old data is non-empty and does not end in a
    record terminator, insert exactly `b"\n"` before the new data without
    altering the old record bytes.
  - Serialize the nine new snapshots through `csv_export`'s existing row
    serialization/column order and append their q rows in matching summary
    order; the new bytes must match the exporter's output for those snapshots.

- **R7 - Output files.** The merged pair is offered as two client-side downloads
  (`on_click="ignore"`) using one fresh UTC export ID from `csv_export`, named
  `mfdfa_summary_<id>.csv` and `mfdfa_q_values_<id>.csv` (no manual prefix).
  Show total summary/q row counts. Uploaded files are never renamed or
  overwritten; browser downloads are new files.

- **R8 - Existing behavior unchanged.** The batch runner still appends only new
  snapshots to the session thesis collection; existing collection tables,
  exports, clear actions, and manual exports are unchanged. The merged
  download is an additional output. Pair files are never added to either
  collection, and clear-after does not remove the uploaded pair.

- **R9 - Reuse across reruns.** The Upload page caches the validated pair in
  dedicated session state keyed by the ordered pair of file content hashes
  `(summary_sha256, q_sha256)`, so ordinary reruns do not re-parse unchanged
  files. Changing either content or removing a file invalidates/revalidates
  the cache. Cache state is session-only. Guard views and lookup sets are
  computed once per validated pair, and the at-click path reuses that object
  while still re-evaluating guards.

- **R10 - Validation.** New `validation/accumulation.py` is self-contained and
  does not require untracked `docs/inbox/` files; it may optionally check that
  pair when present. It covers:

  - validation: strict CSV dialect (BOM, quoting, lone CR, extra blank
    records, LF/CRLF, quoted newlines), headers, schema version, duplicate IDs
    and keys, dangling q rows, manual filename-prefix rejection, required and
    optional guard fields/types (including finite `float()` forms, zero values,
    `"unknown"` revisions/versions, `None` seed), header-only pairs, counts,
    participant counts, and Hungarian file-specific errors;
  - guard parity using exported synthetic snapshots across relevant states,
    deduplication/conflict handling, pair-only block/confirmation cases,
    revision mismatch, and changed/removed-pair confirmation invalidation;
  - gate cases for valid 9-puzzle batches, 1-8 puzzles, failed/skipped/duplicate
    files, failed shuffle allowed, missing/invalid pair, existing participant,
    slot, ID or key, cleared collection, and clear-after state;
  - merge byte preservation (including no trailing newline and embedded
    quoting/newlines), header-once, counts, new-row equivalence with
    `build_export_bundle`, all refusals, and zero engine/fit/surrogate calls;
  - focused AppTests using actual file-uploader controls: uploader isolation
    from `database`/metadata/preview, pair-only status, hidden options for
    invalid/partial cases, and shown downloads for a valid fake-engine
    9-puzzle batch with shared fresh filenames.

## Constraints

- Follow the project rules: Hungarian UI text, pinned dependencies unchanged,
  no new packages, no network calls, and no raw upload modification.
- Load the `developing-with-streamlit` skill before UI work; follow its
  patterns (no new `use_container_width` calls). Verify unfamiliar APIs against
  Streamlit 1.58.
- Purity is import-level for the new module: `utils/accumulation.py` must not
  import Streamlit, `mfdfa_engine`, or modules that pull them transitively
  (`utils.batch`, `utils.snapshots`, `utils.results`, `utils.pages_logic`).
  Use the standard library and the already pure `utils.csv_export`; the
  current schema-version value must be exposed or accepted without a
  Streamlit-coupled import and tested equal to
  `utils.snapshots.SNAPSHOT_SCHEMA_VERSION`. The Upload page performs the
  Streamlit wiring and calls the existing guard/signature code.
- Existing rows are trusted only after strict header/schema validation; no
  column guessing, coercion beyond the documented CSV representation, or
  migration. Schema changes require a future explicit feature.
- Efficiency: validation runs in time linear in the CSV size and retains raw
  data bytes plus summary-level metadata rather than parsed q-row dictionaries;
  merging serializes only the nine new snapshots.
- The merge invariant is authoritative for append-only uniqueness: any
  existing participant/puzzle slot blocks a merge even if the existing guard's
  full signature would differ (for example because `app_revision` changed).
- Architecture change (document only after acceptance): the Upload page gains
  a second, non-puzzle CSV path and a dependency-free accumulation module;
  cross-session corpus accumulation becomes possible while the app stays
  session-only and writes no files. Existing snapshot/CSV schemas and guard
  rules remain authoritative.
- Verification: `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/` and
  every runnable `validation/*.py`, including the new script, must pass; any
  pre-existing typecheck baseline errors must be reported explicitly.

## Acceptance criteria

1. Uploading the `docs/inbox/` pair succeeds with 36 summary rows and 7,128 q
   rows and shows four participants. Corrupt dialect, wrong headers, wrong
   schema, duplicate IDs/keys, dangling q rows, a manual-prefixed filename, and
   malformed required guard values are rejected with specific file-naming
   Hungarian messages. A header-only pair is valid; a header-only q CSV with
   summary rows is valid.
2. Pair files uploaded through the dedicated controls never appear in
   `st.session_state.database`, `selected_file`, upload metadata, batch preview,
   or batch candidate processing. Puzzle upload/processing works unchanged.
   Unchanged pair bytes are not re-parsed on ordinary reruns.
3. A valid 9-puzzle batch for a new participant with the valid pair produces
   merged CSVs with 45 summary rows and 8,910 q rows. The original 36 summary
   rows and 7,128 q rows are byte-identical, first, and in order; new rows match
   `csv_export` output for those nine snapshots; filenames share one fresh ID.
4. Guard-view signatures match original snapshots, and existing blocks and
   confirmations (changed content, cross-participant duplicate bytes,
   protocol/config change, app-revision change) work when the conflict exists
   only in the uploaded pair. Exact session/pair duplicates count once;
   conflicting duplicates block. Any pair change or removal invalidates an
   existing confirmation. Re-running an already-merged participant cannot
   produce a merge or duplicate slot.
5. Merge/download controls render only for a complete, successful,
   new-participant 9-puzzle batch with a valid pair, including after
   clear-after. They are absent for 1-8 puzzles, any failed/skipped/duplicate
   file, an invalid/missing/incomplete pair, an existing participant/slot/key/ID,
   before any batch run, or after clearing the collection. Uploading only the
   pair shows status and summary counts, no merge controls; an invalid pair
   does not block the batch but disables merging.
6. Direct validation and merge make zero MF-DFA, fit, or surrogate calls.
   `utils/accumulation.py` has no Streamlit/engine dependency, and no existing
   validation script, snapshot schema, CSV schema constant, guard rule, or
   export behavior changes.
7. `validation/accumulation.py`, the full feasible validation harness, and the
   documented typecheck pass; existing UI exports and collection behaviour
   remain unchanged.
