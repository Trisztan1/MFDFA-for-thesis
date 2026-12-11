# Thesis MF-DFA band policy — app pre-specified band

Date: 2026-12-11. Owner decision. Feature: `feature.md` (batch thesis
collection and separate manual results).

## Decision

The thesis MF-DFA band is the app's pre-specified band: lag start 0.5,
100 lags, and `utils.pages_logic.mf_band_rule` (constant-run start
`max(10, 2*L + 1)`, primary end `max(int(n_fit / 1.5), one-decade floor)`,
sensitivity end `int(n_fit / 2)`, capped at `N//4`). Manual-band analyses
remain exploratory and are not thesis results.

## Protocol provenance

- Old protocol SHA-256:
  `cef635c4d30f64432103f996617b211f27af92487325626c7868b5584da6dabc`
- New protocol SHA-256:
  `50c5cb5cf93b96f0237b6391d3d38ee57a6907497ffd13efa795a81880d4c30f`
- Engine commit at the reconciliation:
  `9b908082cd28c871e7e3cf44eb0a57ec229deaad`

## What changed

`validation/iaaft_protocol.json` changed only its documentation fields:

- `role` now states that the app's pre-specified band is the thesis protocol,
  that manual bands remain exploratory, and that the top-level
  `lag_grid`/`fit_band`/IAAFT fields are frozen harness/calibration settings.
- `app_defaults.mf_dfa` now describes the per-signal `log10(N//4)` lag stop
  and the `mf_band_rule` fit start/end instead of the old slider defaults.
- `app_defaults.note` records the same distinction.

`validation/_protocol.py`, `README.md`, and `architecture.md` were reconciled
to the same wording.

## What stayed frozen

The numerical and calibration fields are unchanged: `lag_grid`, `q_grid`,
`fit_band`, `order`, `robust_width`, `iaaft`, `seed_policy`, and
`preprocessing`. This is a documentation/policy change, not a numerical
algorithm change. No engine, numerical-algorithm, or dependency change was
made.

## Verification

- `validation/protocol_check.py`: PASS (protocol loads; IAAFT settings
  `n_surrogates=39`, `max_iter=500`, `tol=1e-6`; harness fit-band rule intact;
  role/app_defaults recorded; hashes computed).
- `validation/default_fit_band.py`: PASS (app rule band matches
  `mf_band_rule`; fOU and fGn checks pass; the absent real-series fixtures are
  skipped).
- `validation/batch.py` and `validation/snapshots.py` cover the protocol
  fingerprint and the fixed batch parameters.

## Consequences

- The batch thesis collection uses the fixed app band and is the thesis
  corpus.
- The MF-DFA page's manual collection remains exploratory; its snapshots
  record `is_prespecified_band` and `analysis_status` as before.
- The IAAFT calibration fields remain the harness/calibration settings and
  are not the thesis batch grid.
