# Architecture

Actual architecture of the MF-DFA thesis app, as verified by reading the code on 2026-12-09. This file documents what exists; it does not describe planned functionality.

## 1. Overview

Single-user Streamlit multipage application for MF-DFA (multifractal detrended fluctuation analysis) of time series, built as a thesis demo. All UI text is Hungarian. The app wraps the `MFDFA` PyPI package (LRydin/MFDFA) for the fluctuation computation and adds its own spectrum, width statistics, surrogate test, and validation code on top. It analyzes two kinds of input:

- **Generated validation signals** with known scaling properties: fractional Ornstein–Uhlenbeck (monofractal) and a random binomial cascade (multifractal, with closed-form theoretical spectrum).
- **Uploaded preprocessed series**: single-column CSVs prepared externally (per `docs/references/data-processing.md`, these come from the separate `gaze_processor` project; e.g. gaze-displacement/velocity series). Two participants' processed series are available under `docs/sample_data/` (local analysis data, not committed).

## 2. Technologies and dependencies

- Python 3.12 (`.python-version`); environment managed with `uv`, virtualenv in `.venv`.
- `requirements.txt` — fully pinned, lock-style list (every transitive dependency; also pins the dev tool `basedpyright`). Rebuild with `uv pip sync requirements.txt`.
- Runtime: `streamlit==1.58.0`, `plotly==6.8.0`, `numpy==2.4.6`, `pandas==3.0.3`, `MFDFA==0.4.3` (also provides `fgn`, fractional Gaussian noise).
- No test framework, no formatter/linter config, no CI. `README.md` documents usage conditions.
- `basedpyright` is pinned but has no config file; typechecking is a manual command:
  `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/`
- `.gitignore` excludes `__pycache__/`, `.venv/`, `.DS_Store`, `.streamlit/secrets.toml`, and agent configuration (`.opencode/`, `opencode.json`). `AGENTS.md` is no longer gitignored.

## 3. Structure

```text
AGENTS.md                  Project rules, environment, verification, and research-data constraints
README.md                  Run instructions and numerical usage/interpretation conditions
architecture.md            Verified description of the code that exists (this file)
plan.md                    Completed work, current specification status, and deferred options
feature.md                 Active feature specification; empty when no feature is being specified
inspection.md              Earlier analytical snapshot; not the current architecture or roadmap
requirements.txt           Fully pinned runtime/dev dependencies
mfdfa_streamlit_start.py   Entry point: st.navigation over the pages
mfdfa_engine.py            All computation + plotting (coupled to Streamlit)
pages/home.py              Intro page
pages/dfa.py               Monofractal (DFA) analysis page
pages/mf_dfa.py             Multifractal (MF-DFA) analysis page
pages/upload.py            CSV upload, preview, selection
utils/pages_logic.py       Shared UI helpers (sidebar/plot wrappers, upload-hash metadata)
utils/results.py           Pure shared MF-DFA result assembly and shuffle/cascade summaries
utils/results_ui.py        Results/shuffle/snapshot rendering, identity metadata, CSV downloads
utils/snapshots.py         Immutable session snapshots, provenance, and idempotency keys
utils/csv_export.py        Pure summary and q-level CSV serialization
utils/__init__.py          Empty package init
validation/                MF-DFA numerical/result harness (22 files: 18 runnable scripts + 3 helpers + 1 data file)
  _common.py               Shared bootstrap, standard pipeline, PASS/FAIL collector
  _protocol.py             Frozen-protocol loading + sha256/commit provenance hashes
  _iaaft_ref.py            Independent IAAFT reimplementation (validation-only, numpy-only)
  iaaft_protocol.json      Frozen analysis protocol (source of truth for reported numbers)
  q_grid.py                q-grid alignment and column-count checks
  package_vs_ref.py        Package vs independent reference implementation
  fgn_width_baseline.py    Monofractal spurious-width baseline (fGn)
  cascade_pipeline.py      Binomial cascade vs closed-form theory (two-tier)
  negative_q_damage.py     Zero-run and constant-run hazard detection
  surrogate_test.py        Surrogate (shuffle) test p-value and behaviour
  iaaft_test.py            IAAFT surrogate unit + behavioural checks; 1e-11 pin tolerance
  iaaft_phase0.py          Phase 0 instrument verification (six experiments + oracle column)
  band_rule.py             Pre-specified MF-DFA band edge cases + constant-run sweep
  default_fit_band.py      Default DFA band + app MF-DFA rule band + fOU checks (F4/F8)
  protocol_check.py        Frozen-protocol field/value checks + hash printout
  fou_subtract_one.py      Slope-convention correctness (subtract_one toggle)
  hq_fit_quality.py        R² fit-quality regression test (append-bug trap)
  results_model.py         Shared result-model and sensitivity checks
  shuffle_results.py       Shuffle summary and lifecycle checks
  snapshots.py             Immutable snapshot/provenance checks
  results_ui.py            Focused AppTests: result UI, shuffle, snapshots, export
  export.py                Summary/q-level CSV schema, precision, and state checks
docs/completed-features/   Archived feature specifications
docs/references/           Reference documents (methodology, data processing, review guidelines)
docs/results/              Dated, hash-stamped experiment records (seeds + versions + hashes)
docs/reviews/              Review reports (written by independent review agents)
docs/sample_data/          Processed gaze series for local analysis (2 participants x 9 puzzles; retained for optional IAAFT work)
```

## 4. Modules and responsibilities

### mfdfa_engine.py — compute layer

- `generate_fou(t_final, delta_t, theta, sigma, H)` — fractional Ornstein–Uhlenbeck process via Euler integration of `fgn` increments; monofractal test signal.
- `binomial_cascade(n_levels, p, seed)` — 1D random binomial (multiplicative) cascade measure of length `2**n_levels`; multifractal validation signal.
- `cascade_theoretical_width(p)` — asymptotic spectrum width Δα assuming an infinite q-range.
- `cascade_theoretical_spectrum(p, q_list)` — theoretical τ(q), α, f(α) over the finite q-range actually used, via the same Legendre steps as the empirical pipeline.
- `run_mfdfa(y, lag_start, lag_stop, lag_num, q_start, q_stop, q_num, order)` — builds an integer, `np.unique` log-spaced lag list; builds `q_list = np.linspace(q_start, q_stop, q_num)` and drops `|q| <= 0.1` (q≈0 is unstable); calls `MFDFA(y, lag=lag, q=q_list, order=order)`; returns `(lag_mf, dfa_mf, q_list)`.
- `get_dfa(dfa_mf, q_list)` — slices the q≈2 column out of the MF run; the DFA (monofractal) page reuses the MF result instead of a separate computation.
- `fit_dfa_exponent(lag_mf, dfa, fit_start, fit_end, subtract_one)` — log-log linear fit over the selected index band; returns `(slope, intercept, H, R²)` where `H = slope - 1` if `subtract_one` else `slope`.
- `get_q_show()` — default q values highlighted in the fluctuation plot `(-5, -2, -1, 1, 2, 5)`.
- `compute_hq(lag_mf, dfa_mf, q_list, fit_start, fit_end)` — per-q log-log slopes h(q) and R². **Fixed 2026-11-21:** a conditional-expression-as-statement bug (`r2.append(...) if ... else np.nan`) was silently skipping appends when `var(yv)==0` or `yv` contained NaN/inf — the third closing `)` was one character too early, making `r2` shorter than `hq`/`q_list`. Fixed to `r2.append(... if ... else np.nan)` with `np.nanmin` in both consumer sites.
- `spectrum(hq, q_list)` — Legendre transform: `tau = q*h(q) - 1`, `alpha = np.gradient(tau, q)`, `f(alpha) = q*alpha - tau`.
- `spectrum_stats(alpha, f_alpha)` — returns `(alpha_min, alpha_max, width_raw, alpha_peak, asymmetry)` for the raw spectrum. Left/right widths are computed internally to form `asymmetry = right - left` but are not returned separately.
- `spectrum_width_robust(alpha, f_alpha, q_list, q_width_max, positive_q_only, f_floor)` — trimmed analogue returning `(r_alpha_min, r_alpha_max, width_robust, r_alpha_peak, asymmetry_robust)`: drops fragile extreme-q points (`|q| > q_width_max`, optionally q≤0) and `f < f_floor`. The retained-q mask is not returned.
- `_surrogate_widths(signal, n_surrogates, robust_width, mfdfa_parameters, fit_start, fit_end, generate, seed)` — shared surrogate-test loop used by both tests: the F3 non-finite-width guard, invalid-candidate skipping (up to `5*n` attempts), the per-surrogate MF-DFA pipeline, and the p-value `(1 + #{widths >= observed}) / (n + 1)`. Returns `(mean, median, std, lower, upper, p_value, accepted_aux, details)`, where the percentiles are 2.5/97.5, `std` is population SD (`np.std`, ddof=0), and `details = {k, n_requested, n_valid, minimum, maximum}`. The full null-width array and attempt count are not returned; `accepted_aux` carries IAAFT diagnostics. Raises a Hungarian `ValueError` if too few valid surrogates.
- `shuffled_surrogate_test(signal, n_surrogates, robust_width, mfdfa_parameters, fit_start, fit_end, seed)` — thin wrapper over `_surrogate_widths`: permutation surrogates (distribution preserved, temporal order destroyed); returns the legacy six-value tuple (byte-identical results).
- `shuffled_surrogate_test_details(signal, n_surrogates, robust_width, mfdfa_parameters, fit_start, fit_end, seed)` — same draw/loop as `shuffled_surrogate_test`, returning a dict with the six statistics plus `k`, requested/valid counts, and the null minimum/maximum. Reporting-only: random draws, widths, and p-values are unchanged.
- `_iaaft_generate(signal, rng, max_iter, tol)` — one IAAFT surrogate drawn from `rng`: spectrum step (impose target amplitudes, keep current phases, zero-magnitude bins handled without division) and distribution step (stable rank-order back onto the original values → exact value multiset); stops on rank-order stability, relative spectral-error change below `tol`, or `max_iter`. **Changed 2026-11-22:** returns `(surrogate, iterations, rel_spectral_error, stop_reason)` where `rel_spectral_error = mean((A - A_s)²) / mean(A²)` (scale invariant) and `stop_reason ∈ {rank_fixed_point, tolerance, cap}` (rank fixed point wins ties; checked first). Reporting only — p-values are byte-identical.
- `iaaft_surrogate(signal, seed=None, max_iter=500, tol=1e-6)` — seeded public wrapper around `_iaaft_generate`, same four-value return.
- `iaaft_surrogate_test(signal, n_surrogates, robust_width, mfdfa_parameters, fit_start, fit_end, seed=None, max_iter=500, tol=1e-6)` — same contract as `shuffled_surrogate_test`; returns a 7-tuple: the six statistics plus `diagnostics = (mean_iterations, max_iterations_used, mean_rel_spectral_error, max_rel_spectral_error, stop_counts)` with `stop_counts = (n_rank_fixed_point, n_tolerance, n_capped)`; `n_capped` counts only surrogates that reached `max_iter` without meeting a stopping rule (IAAFT F5). See the IAAFT review subsection in §7 for the calibration caveat.

### mfdfa_engine.py — presentation layer

All plotting functions call `st.plotly_chart` directly, so the engine module is coupled to a Streamlit runtime:

`plot_signal_raw`, `plot_signal_cum_sum` (mean-centered cumulative sum), `plot_fluctuation` (F(s) log-log with fitted line), `plot_fluctuation_mf` (per-q F(s) curves, fit-line overlays, fit-band highlight, min fit R²), `plot_hq`, `plot_tau`, `plot_spectrum`, `plot_spectrum_stats` (raw vs robust columns, surrogate result table, cascade theoretical-error columns; Hungarian labels).

### pages/

- `home.py` — `set_page_config`, title, one-line intro, and a "Mi is az az MFDFA?" header with no content under it yet.
- `dfa.py` — monofractal page. Sidebar toggle "Generálj jelet": **on** → fOU parameters, `generate_fou`, `run_mfdfa` (default q-range −5..5), `get_dfa`, `fit_dfa_exponent` with default `subtract_one=True` (fOU is level-like; slope ≈ H+1). **off** → uploaded-data branch: session checks, `file_check`, validation (exactly 1 column, numeric, all finite — otherwise `st.error` + `st.stop`), sampling-rate-derived time axis, same pipeline with `subtract_one=False` (uploaded signals are increment-like, e.g. velocity; slope ≈ H).
- `mf_dfa.py` — multifractal page with parallel cascade and upload branches that both feed the shared `utils.results.assemble_mfdfa_result` assembler; there is no third analysis pipeline. Both use the pre-specified MF-DFA band rule from `utils.pages_logic` (`mf_band_rule`): `fit_start` defaults to the constant-run start, `fit_end` to the primary end, and the fit-end slider is capped at the exclusive `N/4` end. The sidebar offers prescribed/manual band mode and shows `L`, `s_min`, primary/sensitivity ranges and `N//4`.
  - **Cascade branch:** `binomial_cascade`, shared result assembly, `with_cascade_reference` for finite-q/asymptotic theoretical widths and relative errors, the results panel/plots, and an explicit cascade snapshot save action.
  - **Uploaded branch:** shared result assembly plus identity metadata (`utils.results_ui.metadata_inputs`), the persistent shuffle summary bound to the signal/config/band/seed, the results and shuffle panels, and an explicit upload snapshot save action. A changed binding clears the stale shuffle summary; failed bands cannot acquire a surrogate success.
  - **Band states:** a failed pre-specified rule shows only raw F(s) curves from the no-fit helper; it does not call `compute_hq`, draw fit lines/R², report a valid width/spectrum, or run the surrogate. It can still be saved as an invalid-band record with status/QC and empty estimates. Short/empty inputs stop at `mfdfa_input_guard`; manual changes are exploratory, and the surrogate uses the same active `fit_start`/`fit_end` as the observed width.
  - **Sensitivity:** the shared assembler calculates the prescribed sensitivity band only for a valid prescribed primary and records `sensitivity_status = ok | not_available | invalid_fit`; an unavailable/invalid sensitivity never blocks the primary, and manual analyses do not create one.
  - **Saved results/export:** `utils.results_ui.render_saved_results` shows the session table and the mixed-config warning; `render_export_downloads` builds the summary/q CSV pair from saved snapshots only. Downloads are client-side and share one per-render UTC export ID.
  - Robustness knobs `q_width_max = 4`, `positive_q_only = False` are hardcoded at the top of `main()`.
- `upload.py` — multi-file CSV uploader stored as DataFrames in `st.session_state.database` keyed by filename; selectbox + "Load file" sets `selected_file`; "Delete files" clears the database and the separate original-byte hash store, then bumps `uploader_key_version` to force a fresh uploader widget; loading a file resets `analysis_started` and `surrogate_test_run`, never the saved-results collection. Each upload's original bytes are SHA-256 hashed and recorded in `pl.UPLOAD_METADATA_KEY` (`mfdfa_upload_metadata`) separately from the DataFrame. Participant/puzzle/group metadata are entered on the MF-DFA page and retained only inside explicit result snapshots.

### utils/pages_logic.py

Shared UI helpers used by both analysis pages: session-state init (`session_checks`), file access (`file_check`), upload metadata (`UPLOAD_METADATA_KEY`, `initialize_upload_metadata`, `uploaded_file_sha256`, `record_uploaded_file_sha256`, `clear_upload_metadata`), time-axis construction (`getting_time`), signal length display, fitting-range validity (`get_valid_fitting_range`, `valid_conditional_display`), the DFA default-band helper (`default_fit_start`: first lag ≥ 10, clamped to the slider maximum), the MF-DFA band rule (`longest_const_run`, `band_min_scale`, `band_start_index`, `band_rule_satisfied`, `lag_stop_default`, `fit_end_max_index`, `band_end_indices`, `band_span_ok`, `mf_band_rule`), short-input preflight (`mfdfa_input_status`, `mfdfa_input_guard`), exploratory/confirmatory state (`mf_band_display_state` with `can_show_curves`, `can_fit`, `can_show_full`), sidebar widgets (fOU / cascade parameters, DFA / MF-DFA parameters, band-mode/preset, fitting-range sliders, sampling rate, step, surrogate parameters, analysis/clear buttons), and plot wrappers (`raw_signal_plot`, `integrated_signal_plot`, `fluctuation_function_plot`, `fluctuation_mfdfa_plot`, `exploratory_fluctuation_plot`, `gen_hurst_plot`, `mass_exponent_plot`, `singularity_spectrum_plot`, `spectrum_statistics_plot`). The wrappers add Hungarian captions; the normal fitted wrappers delegate to `mfdfa_engine`, while `exploratory_fluctuation_plot` is an additive no-fit F(s) renderer for failed MF-DFA bands.

### utils/results.py

Pure result assembly that reuses the existing engine calculations and
`utils.pages_logic` helpers; it does not render UI or manage saved-result
state:

- `assemble_mfdfa_result(signal, lag_mf, dfa_mf, q_list, band_rule, band_mode,
  mfdfa_parameters, fit_start=None, fit_end=None, q_width_max=4,
  positive_q_only=False, f_floor=0.0)` — active-band status/eligibility,
  raw/robust spectrum metrics, h(2)/fit quality, input QC, band/config
  provenance and `config_hash`, active q-rows, and the prescribed sensitivity
  result (`ok | not_available | invalid_fit`) for a valid primary.
- `signal_qc`, `band_summary`, `empty_metrics`, and `analysis_signal_sha256`.
- Shuffle helpers: `empty_shuffle_summary`, `shuffle_binding`,
  `shuffle_summary_matches`, `build_shuffle_summary`,
  `failed_shuffle_summary`, and `with_shuffle_summary`.
- `with_cascade_reference` — finite-q theoretical spectrum/widths and
  relative errors; upload results leave these empty.

### utils/results_ui.py

Streamlit rendering and state for the results feature:

- identity validation and `metadata_inputs` for upload results;
- persistent shuffle state (`mfdfa_shuffle_summary`, `mfdfa_shuffle_notice`)
  with stale invalidation notices;
- saved-results state (`mfdfa_saved_results`), `render_save_action`,
  `render_saved_results`, and the mixed-config warning;
- `render_results_panel`, `render_shuffle_panel`, the detailed q-table,
  cascade theory table, and sensitivity panel;
- `render_export_downloads`: both client-side CSVs from saved snapshots,
  Hungarian labels, a shared per-render export ID, `on_click="ignore"`, and a
  header-only q CSV message when no q rows exist;
- `legacy_spectrum_args` and `active_fit_arrays` adapters for the existing
  plotting functions.

### utils/snapshots.py

Pure immutable snapshot builder and provenance:

- `SNAPSHOT_SCHEMA_VERSION = "1"`.
- `build_snapshot` deep-copies the shared result, sanitizes invalid-band
  estimate/q/cascade/sensitivity/shuffle fields, requires valid upload
  identity and original-file hash, requires cascade generation, and attaches
  `result_id`, UTC timestamp, source file, original-file and analysis-signal
  hashes, signal type, identity, display sampling rate, app revision,
  software versions, config/band provenance, and the selected
  `surrogate_binding` (including `not_run`; `None` for cascades).
- `snapshot_key`, `is_duplicate_snapshot`, and `primary_config_hashes`.
- `app_revision` uses `git rev-parse HEAD` with an `unknown` fallback.
- Stale shuffle summaries are rejected against the current
  signal/config/band binding before saving.

### utils/csv_export.py

Pure serialization of saved snapshots; no engine or Streamlit imports and no
recomputation:

- `new_export_id` (UTC `YYYYMMDDTHHMMSSZ`).
- `build_export_bundle` returns `ExportBundle` with
  `mfdfa_summary_<id>.csv`, `mfdfa_q_values_<id>.csv`, both UTF-8 byte
  payloads, and row counts.
- `SUMMARY_COLUMNS` (178 stable columns) and `Q_VALUE_COLUMNS` (11
  long-format columns) are the documented schema constants.
- Nested dicts are flattened with stable prefixes; unavailable values become
  empty fields; finite floats use `repr` for exact round-trips; unsupported
  nested cells raise.
- The summary exports the canonical snapshot-level status/eligibility/
  exclusion/config/version fields once, the sensitivity band as
  `prescribed_sensitivity_band_*`, and the seven cascade width/error fields
  (top-level `split_p` is the cascade parameter).

## 5. Relationships and data flow

- `mfdfa_streamlit_start.py` registers the four pages via `st.navigation`; each page's `main()` reads sidebar parameters through `utils.pages_logic`, computes through `mfdfa_engine` (the MF-DFA page also through `utils.results`), and renders through the engine's plotting functions (the MF-DFA page also through `utils.results_ui`).
- **Upload flow:** `upload.py` → `st.session_state.database[filename]` → `selected_file` → `dfa.py`/`mf_dfa.py` read the DataFrame via `file_check()` → validation → 1-D float signal → MF-DFA pipeline → shared result/plots. `sampling_rate` (default 150 Hz) only builds the time axis (`getting_time`); no coordinate processing happens in the pages. Each upload's original bytes are hashed into `mfdfa_upload_metadata`; saved snapshots carry that hash separately from the DataFrame.
- **Analysis gating and state:** `analysis_started` (set by "Analízis megkezdése", cleared by "Analízis törlése" or by loading a new file) controls whether uploaded analysis runs. `surrogate_test_run` (set by "Run surrogate test") triggers one computation and resets to `False`; the resulting summary is persisted in `mfdfa_shuffle_summary` and invalidated when its signal/config/band/seed binding changes. `utils.pages_logic.session_checks` initializes these flags in the upload branch, while the cascade branch assigns the surrogate flag directly. Upload-related state (`database`, `selected_file`, `uploader_key_version`, `mfdfa_upload_metadata`) is initialized separately in `pages/upload.py`/`utils.pages_logic`. The MF-DFA page also owns `mfdfa_saved_results`; loading a file or clearing an analysis does not clear saved results.
- **Monofractal pipeline:** `run_mfdfa` (full q grid) → `get_dfa` (q=2 column) → `fit_dfa_exponent` → F(s) plot with fit line, H and R² readout.
- **Multifractal pipeline:** `run_mfdfa` → `longest_const_run` → `mf_band_rule` → `utils.results.assemble_mfdfa_result` → results panel/plots. The assembler computes raw/robust metrics, h(2), QC, config hash, active q-rows, and the sensitivity band for a valid primary. Upload results add identity and a persistent shuffle summary (`shuffled_surrogate_test_details`, same active band); cascade results add `with_cascade_reference`. If the rule fails (`start_ok`/`span_ok`) the page takes the no-fit exploratory branch: raw F(s) curves only, no h(q) fit, width, spectrum or surrogate; such records can still be saved as invalid-band snapshots. Valid manual bands remain exploratory. The IAAFT test (`iaaft_surrogate_test`) exists in the engine and harness but has no page wiring and is not used as inferential thesis evidence. The engine state was frozen on 2026-11-22 (protocol `validation/iaaft_protocol.json`, tag `v0.2-engine-frozen`); calibration is an optional deferred option. The app's pre-specified MF-DFA band is the thesis protocol (owner decision 2026-12-11); manual bands remain exploratory. The protocol JSON's top-level `lag_grid`/`fit_band`/IAAFT fields are frozen harness/calibration settings, not the thesis batch grid.
- **Slope convention:** `fit_dfa_exponent(subtract_one=...)` — `True` for integrated/level signals (generated fOU; slope ≈ H+1), `False` for increment/noise-like signals (uploaded series; slope ≈ H).
- **Effective q-grid:** requested and effective q counts differ. With the default `q_num=101`, floating-point filtering around zero leaves 99 values (negative side ends at −0.2, positive side starts at +0.1); `validation/q_grid.py` pins this and the `dfa_mf.shape[1] == len(q_list)` invariant. Downstream code must use returned `lag_mf`/`q_list`, not reconstructed widget grids.
- **Result lifecycle:** the shared result is assembled once per analysis. Explicit save buttons call `utils.snapshots.build_snapshot`, which deep-copies the result and attaches `result_id`, UTC timestamp, source/hash, identity, app/software versions, config/band provenance, and the selected surrogate binding. Snapshots live in `mfdfa_saved_results` (session-only) and are immutable; unchanged content is idempotent through `snapshot_key`. Upload snapshots retain the selected `surrogate_binding` separately from execution-result fields, including `not_run` and failed-band cases. `utils.csv_export.build_export_bundle` reads only these snapshots and serializes the 178-column summary and 11-column q CSV; it performs no MF-DFA or surrogate recomputation. Invalid snapshots keep status/QC with empty estimates and no q rows; `not_run`, failed, unavailable sensitivity, and missing cascade theory remain distinguishable through statuses and empty values.

## 6. Entry points and validation

- Application: `mfdfa_streamlit_start.py` — run with `.venv/bin/streamlit run mfdfa_streamlit_start.py`. Running a `pages/*.py` file directly bypasses the navigation sidebar.
- Validation harness: 22 files under `validation/` — 18 runnable scripts plus the helpers `_common.py` (shared bootstrap), `_protocol.py` (frozen-protocol hashes), `_iaaft_ref.py` (independent IAAFT reimplementation), and the frozen `iaaft_protocol.json` — run individually (`.venv/bin/python validation/<script>.py`) or inspect for per-check thresholds. Each exits 0 on pass, 1 on fail. Import only compute-layer functions; never call plotting functions. 17 runnable scripts are feasible in the current environment; `iaaft_phase0.py` requires external oracle fixtures and remains under the owner-approved waiver for experiments 3–6 in `docs/results/2026-12-02-band-rule.md`.
- No CLI, no package build, no test entry points.

## 7. Testing

The `validation/` harness (18 runnable scripts + `_common.py`, `_protocol.py`, `_iaaft_ref.py`, and `iaaft_protocol.json`) exercises the app's own compute-layer functions against known ground truths: fGn (monofractal width baseline), binomial cascade (closed-form h(q)/τ(q)), and the installed MFDFA package vs an independent reference implementation. It also covers q-grid alignment, slope conventions, surrogate-test correctness, zero/constant-run hazard detection, the pre-specified MF-DFA band rule, and the no-fit exploratory state. The accepted results feature adds `results_model.py` (37 checks), `shuffle_results.py` (17), `snapshots.py` (22), `results_ui.py` (61 focused AppTest checks), and `export.py` (53). At the 2026-12-09 feature acceptance, all 17 feasible runnable scripts passed, the new export/UI/test modules had 0 typecheck errors, and the full documented command remained at the 19-error baseline. `iaaft_phase0.py` is the 18th runnable script and remains under the owner-approved waiver for unavailable external oracle fixtures. At the 2026-12-02 band-rule acceptance, the 11 pre-feature standing scripts passed and `band_rule.py` passed separately; `iaaft_test.py` uses the approved environment-tolerant statistic comparison.

**Fixture grids are intentionally different:** `validation/_common.py:standard_run` uses the frozen protocol (40 lags from log10 = 1.0 and protocol fit indices), while `validation/default_fit_band.py:app_mf`/`app_mf_band` reproduces the interactive app's 100-lag default grid and `mf_band_rule`. UI/result checks must not silently substitute one for the other.

There is no test framework, no CI, no pre-commit hooks. `basedpyright` is available for manual typechecking: `.venv/bin/basedpyright mfdfa_engine.py pages/ validation/`.

### MF-DFA results UI and reproducible CSV export (accepted 2026-12-09)

- **Status:** Accepted; archived at
  `docs/completed-features/2026-12-09-mf-dfa-results-ui-and-reproducible-csv-export.md`.
  Reviews: `docs/reviews/2026-12-07-mfdfa-result-model.md`,
  `docs/reviews/2026-12-07-mfdfa-result-model-followup.md`,
  `docs/reviews/2026-12-08-mfdfa-results-ui.md`,
  `docs/reviews/2026-12-08-mfdfa-results-ui-followup.md`,
  `docs/reviews/2026-12-08-shuffle-results-lifecycle.md`,
  `docs/reviews/2026-12-08-session-result-snapshots.md`,
  `docs/reviews/2026-12-08-session-result-snapshots-followup.md`, and
  `docs/reviews/2026-12-09-mfdfa-csv-export.md`.
- **Delivered:** shared result model and sensitivity analysis; results/
  identity UI; detailed shuffle summary and lifecycle; immutable session
  snapshots with provenance; client-side summary and q-level CSV export.
- **Verification:** 37 result-model and 25 UI checks (Sub-features 1–2);
  17 shuffle and 36 UI checks (Sub-feature 3); 22 snapshot and 52 UI checks
  (Sub-feature 4); 53 export and 61 UI checks (Sub-feature 5); all 17 feasible
  validation scripts passed; the new modules had 0 typecheck errors and the
  documented full command remained at the 19-error baseline.
  `validation/iaaft_phase0.py` was not run under the external-oracle waiver.
- **Numerical freeze:** numerical algorithms and
  `validation/iaaft_protocol.json` are unchanged; the only engine change is
  the explicitly scoped additive shuffle-details interface
  (`shuffled_surrogate_test_details`, details return, and the
  `_shuffle_generate` helper extraction), with seeded shuffle/IAAFT pins
  unchanged. No dependency changes; IAAFT remains deferred and out of scope.

### Pre-specified MF-DFA fit band (accepted 2026-12-02)

- **Status:** Accepted; archived at
  `docs/completed-features/2026-12-02-pre-specified-mf-dfa-fit-band.md`.
  Results: `docs/results/2026-12-02-band-rule.md`. Reviews:
  `docs/reviews/2026-12-02-band-rule.md`,
  `docs/reviews/2026-12-02-band-rule-followup.md`, and
  `docs/reviews/2026-12-02-band-rule-closure.md`.
- **Rule:** constant-run start `max(10, 2*L + 1)`, primary end
  `max(int(n_fit / 1.5), one-decade floor)`, sensitivity end
  `int(n_fit / 2)`, all capped within `N//4`; factor 2 was selected by the
  dated sweep. `MIN_DECADES = 1.0`, `MIN_BAND_POINTS = 6`.
- **UI:** prescribed/manual band mode, `N/4` fit cap, short/empty preflight,
  and captions for `L`, `s_min`, both bands and `N//4`. A failed rule shows
  raw F(s) curves only, with no `compute_hq`, fit line, R², valid
  width/spectrum or surrogate execution. A valid manual band remains
  exploratory and uses the same active band for width and surrogate.
- **Verification:** `validation/band_rule.py` covers the helper/short-state
  cases and sweep; `validation/default_fit_band.py` checks the app MF band;
  the 11-script standing harness passes after the approved `1e-11` IAAFT
  statistic tolerance. `validation/iaaft_phase0.py` has an owner-approved
  waiver for experiments 3–6 because the external NoLiTSA oracle fixtures are
  unavailable; the earlier 2026-11-23 record remains the reference evidence.
- **Freeze:** no changes to `mfdfa_engine.py`; the 2026-12-11 policy
  reconciliation updates only the protocol's `role`/`app_defaults`
  documentation fields, leaving `lag_grid`/`fit_band`/IAAFT numerically
  frozen; no dependency changes.

### Findings from the 2026-11-21 engine review (docs/reviews/2026-11-21-engine-review.md)

- **Constant-value runs (F2, upstream):** no `s_min` guard exists in the engine or the package. The page-level fit-band gate (`utils/pages_logic.get_valid_fitting_range`) blocks exact-zero runs deterministically, but constant-value runs (from linear interpolation upstream) pass it unguarded and silently inflate h(−4) (measured 0.643 → 0.948 in `validation/negative_q_damage.py`). Resolution (owner decision): handled upstream in the gaze processor (cap interpolated gaps below the smallest fitted scale); the app itself has no defense.
- **NaN observed width (F3, fixed 2026-11-21):** `shuffled_surrogate_test` now raises a Hungarian `ValueError` before any surrogate is generated if the observed robust width is non-finite (`mfdfa_engine.py:206-211`, inside `_surrogate_widths`). The page catches it and shows `st.warning` (`pages/mf_dfa.py:118-124`); the same handler catches the pre-existing insufficient-surrogates error. Regression test: `validation/surrogate_test.py` (NaN → raises, healthy path byte-identical).
- **Fit-end exclusivity (F1, fixed 2026-11-21):** the fit slice `[fit_start:fit_end]` remains exclusive (unchanged numerically), but the sidebar captions (`sidebar_fitting_range`, `sidebar_fitting_rane_mf`) and the gray band's right edge (`mfdfa_engine.py:451-452`) now report `lag_mf[fit_end - 1]` — the last point actually fitted. Old caption overstated by one index at every slider position.
- **Usage conditions:** fit band from s ≥ 10; report the robust width (raw is set by the one-sided gradient edge estimates at q = ±5) and the q-grid with it; keep the fOU DFA fit band below 1/(theta × delta_t) samples; check the asymmetry sign convention against the cited paper. Stated in `README.md`.
- **Surrogate null:** the shuffle test answers only "is there any temporal structure"; it cannot separate linear correlation from nonlinear structure. The IAAFT engine test was implemented on 2026-11-21 (see §4) but is not calibrated for the gaze data class, has no page wiring, and is not used as inferential evidence — see the IAAFT review subsection below.

### Findings from the 2026-11-21 IAAFT review (docs/reviews/2026-11-21-iaaft-review.md)

- **Algorithm:** confirmed correct — spectrum step, rank/distribution step (ties, stable sort), DC/Nyquist bins, seeding, exact value multiset; the `_surrogate_widths` refactor left shuffle outputs byte-identical (fGn p=0.9032/k=27, cascade p=0.0323/k=0).
- **Calibration (F2, Phase 0 verdict 2026-11-23):** the test is anti-conservative on heavy-tailed correlated data — on lognormal-of-fGn, where the IAAFT null is exactly true, it rejected 82.5% at a nominal 5% (review) and 70% [54.6–81.9%] in our reproduction. **Phase 0 confirmed this is a property of the published algorithm, not a defect in our engine** (see the Phase 0 subsection below). Gaze displacement series are in that class; an IAAFT p-value must not be read as evidence of nonlinear structure on heavy-tailed data.
- **Diagnostics (F1, fixed 2026-11-22):** for non-Gaussian marginals the iteration stops on a plateau with a large relative spectral error (cascade: 0.122 mean / 0.134 max, all 30 surrogates via `tolerance`) while the old absolute-error readout looked tiny; the diagnostics now report relative error and stop reason in every run.
- **Status:** the engine state is frozen (2026-11-22, `v0.2-engine-frozen`); Phase 0 (2026-11-23) verified the instrument — the anti-conservatism is a genuine limitation, not a bug. No calibration feature is currently planned; IAAFT remains engine/harness-only and is not used inferentially. Any future calibration would be optional and would need both size and power evidence before UI integration.

### Findings from the 2026-11-22 engine-freeze review (docs/reviews/2026-11-22-engine-freeze-review.md)

- **Verdict:** approved as the frozen state — R1 is reporting-only (the byte-identical pins were independently reproduced), R2 reproduces the reviewer's own earlier probe number-for-number (h(−4)=1.781, robust 1.623, raw 1.640, min R² 0.979), 11/11 scripts pass, typecheck at the 19-error baseline.
- **Blocking provenance action (owner):** at review time the results stamp recorded the pre-change HEAD, so the freeze is in force only after: commit → rerun `validation/protocol_check.py` → update the `engine_commit` line in `docs/results/2026-11-22-engine-freeze.md` → tag `v0.2-engine-frozen`.
- **Finding 2 was checked and refuted (stale docs):** the review reported the captions/plot as an unrequested `fit_end` → `fit_end − 1` change; that display fix landed 2026-11-21 in commit `97d79ea` (the diff's pre-change caption already used `lag_mf[fit_end − 1]`; both gray bands use it and `grep "min(fit_end"` finds nothing). The reviewer read no `.md` files.
- **Accepted minor notes:** `default_fit_start` can clamp below s = 10 on a pathological narrow grid without the warning firing (cannot happen with the current 85–90-lag grids; documented, no code change); the pre-change "fails before" state was an `AttributeError` rather than an assertion (acceptable, stated in the results file); the app default band measurably differs from the protocol band (fGn H +0.02..+0.055) — handled by the protocol's `role` declaration: thesis numbers quote only the protocol pipeline.

### Phase 0 — IAAFT instrument verification (2026-11-23, docs/results/2026-11-23-iaaft-phase0.md)

- **Verdict: limitation confirmed.** On lognormal-of-fGn (σ=1.5, H=0.8, N=4096) the surrogate null sits 1.3–2.4 sd_true below the true-null cloud in our engine, in an independently structured reimplementation (trajectory-identical to the engine — evidence of faithful implementation, not independent evidence), and in the published third-party NoLiTSA implementation (run unmodified, BSD-3-Clause, in a throwaway environment outside the repo; the run record and script text are embedded in the results file; the environment was deleted and the uv cache pruned). On the Gaussian control the machinery is clean: "no bias found" on all draws and a 5.5% [3.1–9.6%] false-alarm rate at R=200, n=39.
- **Exonerated:** the stopping rule (widths do not move at `tol=0`, `max_iter=5000`) and the Gaussian machinery end to end. The clustering-erosion hypothesis is not supported by the replacement gap statistics; the mechanism behind the width shortfall stays open.
- **Harness changes:** `validation/_iaaft_ref.py` (numpy-only reimplementation; must not import or call engine IAAFT code) and `validation/iaaft_phase0.py` (six pre-registered experiments, five assertions; a failed assertion exits 1 and stops the feature for review). No engine, page, or protocol changes; the freeze tag stays valid.

## 8. Conventions

- UI text Hungarian; identifiers and most comments English (some Hungarian comments in the engine).
- Engine functions return plain tuples; pages unpack them positionally.
- `fit_start`/`fit_end` are integer slider indices into `lag_mf`, passed directly into all fitting functions; the resulting scale window is shown via a sidebar caption. The MF-DFA fit band defaults to the `mf_band_rule` primary band; a manual band remains available and is labelled exploratory. The DFA page retains the validated lower bound (`default_fit_start`: first lag with s ≥ 10). The MF-DFA fit-end slider is capped at the exclusive `N/4` index; the display grid may still be extended.
- The frozen protocol `validation/iaaft_protocol.json` is the source of truth for the thesis MF-DFA band and for all IAAFT calibration results. The app's pre-specified band is the thesis protocol; manual bands remain exploratory. The JSON's top-level `lag_grid`/`fit_band`/IAAFT fields are frozen harness/calibration settings, not the thesis batch grid; the app's remaining widget defaults are recorded in `app_defaults`. Every experiment writes a dated, hash-stamped record under `docs/results/`.
- q≈0 is excluded by construction (`run_mfdfa` drops `|q| <= 0.1`; the q-range widgets cannot produce 0 either). With default `q_num=101`, the effective grid is 99 values; always use the returned q array and its matching `dfa_mf` columns.
- Dependencies are fully pinned; environment rebuilt via `uv pip sync requirements.txt`.
- Saved results are session-only and immutable; CSV export reads only those snapshots, never the live result. The two schemas are pinned by `utils/csv_export.SUMMARY_COLUMNS`/`Q_VALUE_COLUMNS` and `validation/export.py`; keep them stable for downstream analysis.
- Upload snapshots retain the selected surrogate binding separately from the execution-result fields; `not_run` never fabricates numerical test values.

## Uncertainties

- The purpose of the `t_final ** H` amplitude scaling inside `generate_fou` is not documented in the code; it is reproduced as-is above without interpreting it.
- The default 150 Hz sampling rate is only a display assumption for uploaded series; the code does not verify it against the actual data.
- Snapshot `app_revision` records `git rev-parse HEAD`; uncommitted working-tree changes are not represented. This is a documented provenance limitation.

## Literature corpus (`docs/papers/`)

Raw paper PDFs, extracted text and short notes, maintained by the `researcher` subagent. The subagent writes only under `docs/papers/`, reads the commands below from this file, and uses the project-local `arxiv` MCP only for explicit arXiv, mathematics or LaTeX requests (the global `papers` MCP is the default for searches). The toolchain under `schemas/` and `scripts/` is a read-only copy of `~/.config/opencode/literature/`; never edit the project copies.

```text
docs/papers/raw/          immutable source PDFs (gitignored: *.pdf)
docs/papers/text/         full extracted text (<id>.md)
docs/papers/notes/        short notes
docs/papers/index/        bibliography.jsonl (single source of truth), provenance.jsonl
                          (append-only event log), topics.md + reading-queue.md (regenerated)
docs/papers/.venv/        project-local Python environment (gitignored)
docs/papers/.mcp-papers/  arxiv MCP storage (gitignored, server-managed)
schemas/                  JSON schemas (read-only copy)
scripts/                  toolchain scripts (read-only copy)
```

Commands:

```sh
docs/papers/.venv/bin/python scripts/fetch_paper.py --id <id> --url <url>
docs/papers/.venv/bin/python scripts/extract_paper.py --probe
docs/papers/.venv/bin/python scripts/extract_paper.py --id <id>
docs/papers/.venv/bin/python scripts/extract_paper.py --id <id> --import docs/papers/.mcp-papers/<id>.md
docs/papers/.venv/bin/python scripts/extract_paper.py --check docs/papers/text/<id>.md
docs/papers/.venv/bin/python scripts/validate_index.py
docs/papers/.venv/bin/python scripts/rebuild_index.py
```
