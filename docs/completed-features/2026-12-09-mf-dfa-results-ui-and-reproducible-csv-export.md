# Feature: MF-DFA results UI and reproducible CSV export

## Purpose

Consolidate the MF-DFA and shuffle-surrogate outputs into a clear results UI and
an analysis-ready export. The primary endpoint is **robust spectrum width
(`delta_alpha_robust`) on a valid prescribed primary band**. Raw spectrum
statistics, h(2), asymmetry, R², sensitivity results, and shuffle-surrogate
results remain secondary descriptors or diagnostics.

Each saved result identifies the participant as `v.sz._<positive integer>`, the
puzzle by chronological order number, and the group as `amateur`, `advanced`, or
`master`. Manual-band exploration remains available but must not be silently
mixed into the primary group-comparison dataset.

**Calibration decision (2026-12-06):** IAAFT calibration is not implemented and
is not a prerequisite for the robust-width comparison. IAAFT p-values are not
used as inferential thesis evidence; the shuffle test remains a secondary
temporal-structure check, not proof of nonlinearity. Calibration remains an
optional future feature if a nonlinearity claim is later required.

## Delivery rules

Implement the following **five sub-features independently and in order**. Only
one sub-feature may be actively implemented at a time. Each must pass its own
checks and be reviewed before work starts on the next. Running `/implement`
approves only the sub-feature selected by the user; if none is named, it means
the next not-started sub-feature, never the whole set. `/complete` applies only
after all five are accepted.

The shared result representation is built first. The UI and CSV exports must
consume that same representation rather than independently recomputing values.

## Overall scope

**In scope:**

- A shared MF-DFA result model, including a non-blocking sensitivity analysis.
- A structured results UI for uploaded and generated-cascade analyses.
- Participant, puzzle-order, group, input-QC, parameter, seed, and software
  provenance.
- Persistent detailed shuffle-test summaries tied to the exact observed-result
  configuration.
- Explicit immutable result snapshots in a multi-result session collection.
- A one-row-per-series summary CSV and a long-format q-results CSV.
- Automated numerical/export checks and focused Streamlit UI probes.

**Out of scope:**

- Group statistical tests, group effect estimates, confidence intervals, or
  treating puzzles from one participant as independent participants.
- Changing MF-DFA mathematics, the accepted band rule, preprocessing, signal
  length, or the frozen analysis protocol.
- Automatic R²/surrogate-based inclusion verdicts, length matching, or choosing
  between primary and sensitivity bands based on the results.
- IAAFT execution, calibration, reliability panels, or page integration. Its
  previously discussed common summaries, relative spectral error, iteration and
  stop diagnostics, `max_iter`, `tol`, and ACF diagnostics remain deferred
  optional work, not a prerequisite for this feature.
- A long-format F(q,s) export, individual surrogate-width export, automatic
  server-side writes, or uploading results/data to an external service.

## Codebase findings guiding implementation

- Reuse `run_mfdfa`, `compute_hq`, `spectrum`, `spectrum_stats`, and
  `spectrum_width_robust`; do not reimplement their mathematics. The engine
  returns α min/max/peak and asymmetry, so left/right widths are derived in the
  result assembler.
- Prefer a small pure module such as `utils/results.py` for result assembly and
  serialization instead of expanding the already large `utils/pages_logic.py`.
  `mfdfa_streamlit_start.py`, `pages/home.py`, `pages/dfa.py`, and the unrelated
  `scripts/` toolchain need no feature changes.
- Both the cascade and upload branches of `pages/mf_dfa.py` must consume the
  same assembler; do not create a third analysis pipeline. The existing
  `mf_band_display_state` no-fit/manual gates remain authoritative.
- The default grid has 99 effective q-values, not 100/101. Always use returned
  `lag_mf`/`q_list` and record requested versus effective counts. Fit ends are
  exclusive; the last fitted scale is `lag_mf[fit_end - 1]`.
- Sensitivity requires its own geometry/F(s)-validity check without adding a new
  scientific threshold. When every R² is NaN, minimum R² and its q are empty;
  do not call `np.nanmin` blindly or invent a value.
- Interactive result tests must use app-grid fixtures (for example
  `validation/default_fit_band.py:app_mf_band`), not accidentally substitute
  `validation/_common.py:standard_run`'s different frozen-protocol grid.
- The surrogate loop is shared with IAAFT. Sub-feature 3 must preserve RNG
  consumption, candidate/retry order, auxiliary diagnostics, positional
  wrappers, and all existing shuffle/IAAFT numerical pins.
- Uploaded DataFrames currently live in `st.session_state.database` keyed by
  filename. Original-file hashes belong in separate metadata storage, which is
  cleared with the database; do not change the DataFrame structure expected by
  `file_check()`. Initialize later result/shuffle state in both MF-DFA branches
  without clearing saved results on file load or analysis reset.
- Follow the existing validation style (`validation._common.Check`, exit 0/1)
  and add committed focused AppTest probes rather than relying only on manual
  inspection.

---

## Sub-feature 1 — Shared MF-DFA result model and sensitivity analysis

**Status:** Accepted (2026-12-08). Reviews:
`docs/reviews/2026-12-07-mfdfa-result-model.md`,
`docs/reviews/2026-12-07-mfdfa-result-model-followup.md`.

### Scope

Pure, testable result assembly from the existing MF-DFA pipeline. No new
Streamlit layout, result collection, CSV download, or surrogate-interface change.

### Requirements

1. Assemble one active-band result containing:
   - `analysis_status`: `primary_prescribed`, `manual_exploratory`,
     `invalid_band`, or `invalid_fit`;
   - `is_prespecified_band`: `1` for prescribed mode and `0` for manual mode;
   - `active_band_matches_primary`;
   - `primary_analysis_eligible`: rule available + active primary band + valid
     fit;
   - `exclusion_reason` when applicable.
2. For a valid active band, calculate:
   - **Robust:** `delta_alpha_robust`, `alpha_min_robust`, `alpha_max_robust`,
     `alpha_peak_robust`, `left_width_robust`, `right_width_robust`,
     `asymmetry_robust`, `robust_q_count`, `robust_q_min`, `robust_q_max`;
   - **Raw:** `delta_alpha_raw`, `alpha_min_raw`, `alpha_max_raw`,
     `alpha_peak_raw`, `left_width_raw`, `right_width_raw`, `asymmetry_raw`;
   - **Fit quality:** `h2_q`, `h2`, `h2_r2`, `min_fit_r2`, `min_fit_r2_q`,
     `fit_r2_nan_count`, `fit_q_count`.
3. Use `left = alpha_peak - alpha_min`, `right = alpha_max - alpha_peak`, and
   `asymmetry = right - left`. h(2) uses the nearest available q to 2 and records
   that actual q.
4. Record active and prescribed band indices (exclusive end), fitted scale
   endpoints, point counts, and log10-decade spans. Include:
   - `n_observations`, `zero_pct`, `longest_zero_run`,
     `longest_nonzero_const_run`, `longest_const_run`;
   - `n_quarter`, required `s_min`, `start_ok`, `span_ok`;
   - band-rule constants/version, lag/q parameters, effective lag/q counts,
     DFA order, robust-width settings, and `config_hash`.
5. For a valid prescribed primary analysis, calculate the prescribed sensitivity
   band's robust Δα, α range/peak, left/right widths, asymmetry, h(2), h(2) R²,
   minimum R² and its q, fit status, and band details. Export later as
   `delta_alpha_sensitivity_minus_primary` and
   `sensitivity_status = ok | not_available | invalid_fit`.
6. An unavailable/invalid sensitivity result leaves sensitivity estimates empty
   and does not change primary eligibility or suppress the primary result.
   Manual explorations do not create an additional sensitivity analysis.
7. Construct detailed q-rows for the active band and an available sensitivity
   band: `band_type`, fit indices, `q`, `hq`, `fit_r2`, `tau`, `alpha`,
   `f_alpha`, and `included_in_robust_width`. `result_id` is attached when the
   result is saved/exported.
8. Failed prescribed bands retain the accepted F(s)-only behavior: no
   `compute_hq`, fitted estimates, spectrum summary, or surrogate result. A
   status/QC record may still be assembled with all estimate fields empty.

### Acceptance checks

- Known-input results equal direct calls to the existing engine functions.
- Left/right/asymmetry, h(2), robust-q counts/ranges, and band spans satisfy
  their definitions.
- A valid primary remains valid when sensitivity is unavailable or invalid.
- Manual and failed-band states are represented without fabricated estimates.
- Detailed q-rows align exactly with q, h(q), τ(q), α, f(α), and R².
- New helpers are pure and covered by automated checks; project typecheck and
  relevant existing numerical checks introduce no regressions.

---

## Sub-feature 2 — MF-DFA results UI and identity metadata

**Status:** Accepted (2026-12-08). Reviews:
`docs/reviews/2026-12-08-mfdfa-results-ui.md`,
`docs/reviews/2026-12-08-mfdfa-results-ui-followup.md`.

### Scope

Render the Sub-feature 1 result representation and collect identity metadata.
No saved-result collection, CSV download, or new surrogate functionality yet.

### Requirements

1. Show a compact results panel before the detailed diagnostic plots. Robust Δα
   is prominent for a valid result; raw width and all other values are visually
   secondary.
2. Display every applicable active-band statistic from Sub-feature 1, including
   raw/robust α ranges and peaks, left/right widths, asymmetry, h(2), and fit
   quality. UI rounding must not alter the underlying result values.
3. Display active/prescribed band details, input QC, configuration summary, and
   the analysis/eligibility status. Manual results are visibly exploratory.
4. Display sensitivity results and status without blocking a valid primary.
5. Provide an expandable detailed q-table with the Sub-feature 1 q-rows.
6. Add uploaded-result metadata inputs:
   - `participant_id` matching `v.sz._<positive integer>` (example `v.sz._1`);
   - `puzzle_order` as a positive integer chronological position;
   - `group_label` from exactly `amateur`, `advanced`, `master`.
   Hungarian UI labels are allowed, but these canonical English CSV values are
   preserved. Participant/group are never inferred from filenames.
7. Generated-cascade results use `signal_type = cascade` and may have empty
   participant/group/puzzle fields. Uploaded results use `signal_type = upload`.
8. Preserve and display cascade finite-q theoretical raw/robust widths,
   asymptotic theoretical width, and corresponding relative errors. These are
   empty for uploaded series.
9. Failed bands continue to show only the accepted exploratory F(s) view; no
   fitted result cards, spectrum values, or new surrogate claims appear.

### Acceptance checks

- Focused AppTest probes show that displayed numbers come from the shared result
  object and cover prescribed, manual, invalid, sensitivity-unavailable, upload,
  and cascade states.
- Metadata validation accepts `v.sz._1`-style IDs, positive puzzle order, and
  exactly the three group values; invalid inputs cannot be treated as valid
  uploaded-result metadata.
- Existing plots and cascade theoretical comparisons remain available.
- All new UI text is Hungarian; typecheck introduces no new errors.

---

## Sub-feature 3 — Detailed shuffle results and lifecycle

**Status:** Accepted (2026-12-08). Review:
`docs/reviews/2026-12-08-shuffle-results-lifecycle.md`.

### Scope

Add the complete shuffle result panel and its configuration-bound lifecycle.
No result collection or CSV download yet. No IAAFT behavior.

### Requirements

1. Expose and display `shuffle_`-prefixed fields for:
   - method and `not_run | success | failed` status plus failure reason;
   - observed robust Δα, requested/valid surrogate counts, and seed;
   - null-width mean, median, population SD (`ddof=0`, matching `np.std`),
     minimum, maximum, 2.5th percentile, and 97.5th percentile;
   - extreme count `k`, p-value, and `k/n` in the UI;
   - active observed band and `shuffle_band_matches_observed`.
2. Preserve `p = (1 + k)/(n + 1)`. The percentile range is a **surrogate
   reference interval**, not a confidence interval.
3. The current surrogate return does not expose min/max. Add only an additive
   engine/result-interface extension that exposes already computed values;
   existing positional wrappers, random draws, widths, p-values, and numerical
   pins must remain identical. If this requires changing numerical behavior or
   the frozen protocol, stop and ask.
4. Persist the current shuffle summary across ordinary reruns and bind it to the
   signal, active band, numerical parameters, robust settings, and seed.
   Configuration changes invalidate the stale result rather than relabelling it.
5. `not_run` and `failed` remain distinct, with numerical test fields empty in
   both cases. Failed bands cannot acquire a surrogate success.
6. Explanation text uses the selected surrogate count and limits the claim to
   temporal organisation beyond the value distribution. It must not claim proof
   of a nonlinear cascade or a group difference and must not hardcode 100 runs.

### Acceptance checks

- Existing seeded shuffle fixtures remain numerically unchanged.
- Min/max/mean/median/SD/percentiles match the generated null widths; `k`, `n`,
  and p satisfy the rank formula; identical seeds reproduce results.
- Observed and surrogate widths always use the same active band.
- AppTest probes cover success, not-run, failure, and stale-result invalidation.
- Run the full feasible validation harness and typecheck; report unavailable
  checks explicitly.

---

## Sub-feature 4 — Immutable session result collection and provenance

**Status:** Accepted (2026-12-08). Reviews:
`docs/reviews/2026-12-08-session-result-snapshots.md`,
`docs/reviews/2026-12-08-session-result-snapshots-followup.md`.

### Scope

Save complete result snapshots, including optional shuffle outcomes, into a
multi-result session collection. No CSV download yet.

### Requirements

1. Save only through an explicit user action, never automatically on reruns.
2. A saved snapshot is immutable: later widget/file changes cannot alter it.
   Re-saving an unchanged snapshot is idempotent; changed analysis configuration
   requires a new result or an explicit replacement action.
3. Uploaded-result saving requires valid participant ID, positive puzzle order,
   and group label. Invalid/empty input preflight remains unchanged.
4. Failed-band snapshots may be saved for exclusion tracking, but contain only
   metadata/QC/status and empty estimate/surrogate fields.
5. Attach a unique `result_id`, UTC creation timestamp, source filename, signal
   type, and `schema_version`. For uploads, `input_file_sha256` hashes the
   original uploaded file bytes without modifying the uploaded DataFrame.
6. Record app revision, MFDFA/NumPy/pandas/Streamlit/Python versions, protocol or
   configuration version/hash, and all analysis/surrogate parameters and seeds.
   Cascade rows also record `n_levels`, split `p`, and generation seed.
7. Display-only sampling rate, if saved, is named `display_sampling_rate_hz` and
   is not treated as an MF-DFA parameter. Scales remain retained observations,
   not seconds; unavailable upstream fields such as `removed_pct` are not
   reconstructed from the single-column signal.
8. Show a saved-results table and warn when primary-eligible rows have differing
   `config_hash` values. Do not silently discard or harmonize them.
9. A saved surrogate result must still match the snapshot's signal/config/band;
   stale surrogate results cannot be attached.

### Acceptance checks

- Snapshot immutability, idempotent re-saving, explicit replacement/new-result
  behavior, and stale-surrogate rejection are covered by automated checks.
- Original input bytes and uploaded DataFrames remain unmodified.
- Saved upload/cascade/invalid records retain the required provenance.
- Mixed primary configurations produce a visible warning.
- AppTest probes cover save/rerun/change-file/change-config behavior; typecheck
  introduces no new errors.

---

## Sub-feature 5 — Summary and q-level CSV export

**Status:** Accepted (2026-12-09). Review:
`docs/reviews/2026-12-09-mfdfa-csv-export.md`.

### Scope

Serialize the accepted session snapshots into the two client-side downloads and
complete the integrated verification. No new analysis or surrogate behavior.

### Requirements

1. Provide downloads named `mfdfa_summary_<export_id>.csv` and
   `mfdfa_q_values_<export_id>.csv`; `export_id` is a filesystem-safe UTC
   timestamp shared by the pair.
2. The summary CSV has one row per saved series/result and contains:
   - `schema_version`, `result_id`, `source_file`, `input_file_sha256`,
     `signal_type`, participant/puzzle/group fields, analysis status/eligibility,
     exclusion reason, and UTC creation timestamp;
   - every applicable active-band, sensitivity, band, QC, and configuration field
     from Sub-feature 1;
   - every applicable shuffle field from Sub-feature 3;
   - all provenance from Sub-feature 4;
   - cascade finite-q theoretical raw/robust widths, asymptotic width, and
     corresponding relative errors only for cascade rows.
3. The q-results CSV contains one row per `result_id × band × q`:
   `result_id`, `band_type`, `fit_start_index`, `fit_end_index_exclusive`, `q`,
   `hq`, `fit_r2`, `tau`, `alpha`, `f_alpha`, `included_in_robust_width`.
4. Use UTF-8, stable documented column order, `index=False`, empty fields for
   unavailable values, and full numerical precision. `result_id` joins summary
   and detail rows. No index column, nested list/dict cell, q-specific wide
   columns, or raw signal data is exported.
5. Invalid records retain status/QC with empty estimates and no detailed q-rows.
   `not_run`, failed tests, unavailable sensitivity, and missing cascade theory
   remain distinguishable through statuses and empty values.
6. Downloads are client-side; no result is written to disk automatically.

### Acceptance checks

- Summary/detail joins, stable schema, full-precision round trip, filenames, and
  empty-value/status behavior pass automated checks.
- Displayed and exported values come from the same saved snapshot; CSV export
  performs no MF-DFA or surrogate recomputation.
- Manual/invalid/not-run/sensitivity-unavailable/cascade rows export correctly.
- New export/state checks and focused AppTest probes pass; the full feasible
  validation harness passes; typecheck introduces no new errors above the
  documented baseline. Report unavailable checks explicitly.

## Constraints applying to every sub-feature

- All UI text is Hungarian; result/CSV identifiers remain canonical English.
- Keep pages as thin shells. Result assembly and serialization are pure,
  testable helpers. **The `developing-with-streamlit` skill is required before
  every Streamlit UI/state change in Sub-features 2–5**; read its relevant
  layout, data-display, session-state, multipage, and performance references as
  needed. Verify unfamiliar APIs against installed Streamlit 1.58. New UI code
  must not add `use_container_width`; existing calls stay unchanged, with no
  mass rewrite of plotting calls.
- Raw uploaded data and `st.session_state.database` remain read-only. No new
  dependency, network call, protocol promotion, or silent analysis-parameter
  change is allowed.
- Frozen numerical algorithms and `validation/iaaft_protocol.json` remain
  unchanged. Only the explicitly scoped additive shuffle result-interface
  extension is permitted.
- The UI's primary/eligible label describes band selection and numerical
  validity; it does not override the protocol statement that interactive app
  results are exploratory for thesis reporting.
- Do not update `architecture.md` until the completion stage. Record actual
  verification after each sub-feature; never claim an unrun check passed.
