"""Pre-specified MF-DFA fit band: helper checks + constant-run sweep.

Feature: feature.md R6 plus review follow-up R10-R15. Run with:

    .venv/bin/python validation/band_rule.py

The helper cases pin R1-R4 (constant runs, start index, N/4 grid default,
primary/sensitivity ends, one-decade guard), the short-input boundaries, and
the confirmatory/exploratory display states. The sweep decides whether the
minimal L+1 rule needs a margin (BAND_MARGIN_FACTOR 2 or 3) on the same
gamma-plus-constant-runs construction as validation/negative_q_damage.py.
Exit 0 on pass, 1 on fail.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # repo root
from validation._common import (  # noqa: E402
    Check,
    engine,
    h_at,
    hq_and_spectrum,
    print_header,
    standard_run,
)
from validation.default_fit_band import app_mf_band  # noqa: E402
from utils import pages_logic as pl  # noqa: E402
from utils.pages_logic import get_valid_fitting_range  # noqa: E402


H_M4_TOL = 0.05
SWEEP_L = 15
SWEEP_FACTORS = (1, 2, 3)


def span_case(N, n_lag=40):
    """Return (span_ok, fit_start, primary, fit_end_max) for a log grid."""
    high = N // 4
    if high < 10:
        lag = np.array([], dtype=int)
    else:
        lag = np.unique(np.logspace(1, np.log10(high), n_lag).astype(int))
    fit_end_max = pl.fit_end_max_index(lag, N)
    max_start = max(0, min(lag.size - 1, fit_end_max - 3))
    fit_start = pl.band_start_index(lag, 0, max_index=max_start)
    primary, _ = pl.band_end_indices(lag, fit_start, fit_end_max)
    return (pl.band_span_ok(lag, fit_start, primary, fit_end_max),
            fit_start, primary, fit_end_max)


def main() -> None:
    print_header("band_rule")
    print(f"command: .venv/bin/python validation/band_rule.py")
    c = Check("band_rule")

    # --- R1: longest constant run ---
    c.ok("longest_const_run: empty -> 0", pl.longest_const_run([]) == 0)
    c.ok("longest_const_run: single -> 1", pl.longest_const_run([5.0]) == 1)
    c.ok("longest_const_run: all equal -> N",
         pl.longest_const_run([2.0] * 7) == 7)
    c.ok("longest_const_run: mixed runs -> 3",
         pl.longest_const_run([1.0, 1.0, 2.0, 2.0, 2.0, 1.0]) == 3)
    c.ok("longest_const_run: zeros count", pl.longest_const_run([0.0, 0.0, 0.0, 1.0]) == 3)
    c.ok("longest_const_run: alternating -> 1",
         pl.longest_const_run([1.0, 2.0, 1.0, 2.0]) == 1)
    try:
        pl.longest_const_run([1.0, np.nan])
        nonfinite_raises = False
    except ValueError:
        nonfinite_raises = True
    c.ok("longest_const_run: non-finite raises", nonfinite_raises)

    # --- R2: start index and rule satisfaction ---
    c.ok("band_min_scale: L=0 -> s>=10", pl.band_min_scale(0) == 10.0)
    c.ok("band_min_scale: L=3 -> s>=10", pl.band_min_scale(3) == 10.0)
    c.ok("band_min_scale: L=15, factor 1 -> 16",
         pl.band_min_scale(15, margin_factor=1) == 16.0)
    c.ok("band_min_scale: L=15, default constant -> 31",
         pl.band_min_scale(15) == 31.0)
    c.ok("band_min_scale: L=15, factor 2 -> 31",
         pl.band_min_scale(15, margin_factor=2) == 31.0)

    lag_small = np.array([3, 4, 5, 10, 20, 21, 40])
    c.ok("band_start_index: L=2 -> first s>=10",
         pl.band_start_index(lag_small, 2) == 3,
         f"index={pl.band_start_index(lag_small, 2)}")
    c.ok("band_start_index: L=20, factor 1 -> first s>=21",
         pl.band_start_index(lag_small, 20, margin_factor=1) == 5,
         f"index={pl.band_start_index(lag_small, 20, margin_factor=1)}")
    c.ok("band_start_index: no lag reaches threshold -> max_index",
         pl.band_start_index(lag_small, 100, max_index=5) == 5)
    c.ok("band_rule_satisfied: false when no lag reaches threshold",
         pl.band_rule_satisfied(lag_small, 100) is False)
    c.ok("band_rule_satisfied: factor 1 true on a normal grid",
         pl.band_rule_satisfied(lag_small, 20, margin_factor=1) is True)

    # --- R3: N/4 grid default ---
    c.ok("lag_stop_default: N=714 -> log10(178)",
         np.isclose(pl.lag_stop_default(714), np.log10(714 // 4)))
    c.ok("lag_stop_default: N=4096 -> log10(1024)",
         np.isclose(pl.lag_stop_default(4096), np.log10(4096 // 4)))
    c.ok("lag_stop_default: N=17224 -> log10(4306)",
         np.isclose(pl.lag_stop_default(17224), np.log10(17224 // 4)))

    # --- R10: preflight boundaries ---
    c.ok("mfdfa_input_status: N=0 -> empty",
         pl.mfdfa_input_status(0) == "empty")
    for n in (1, 12, 15):
        c.ok(f"mfdfa_input_status: N={n} -> too_short",
             pl.mfdfa_input_status(n) == "too_short")
    for n in (16, 39):
        c.ok(f"mfdfa_input_status: N={n} -> short",
             pl.mfdfa_input_status(n) == "short")
    c.ok("mfdfa_input_status: N=714 -> ok",
         pl.mfdfa_input_status(714) == "ok")
    c.ok("N=15 has no legal default lag stop; N=16 does",
         pl.lag_stop_default(15) < 0.6 <= pl.lag_stop_default(16))

    # --- R11: confirmatory vs exploratory states ---
    base_rule = {"start_ok": True, "span_ok": True,
                 "fit_start": 7, "fit_end_primary": 60}
    primary_state = pl.mf_band_display_state(base_rule, 7, 60, True)
    c.ok("display state: valid primary band is confirmatory",
         bool(primary_state["confirmatory"]
              and primary_state["can_show_full"]
              and not primary_state["exploratory"]),
         f"state={primary_state}")
    c.ok("display state: valid primary band can show curves and fit",
         bool(primary_state["can_show_curves"]
              and primary_state["can_fit"]),
         f"state={primary_state}")
    manual_state = pl.mf_band_display_state(base_rule, 5, 60, True)
    c.ok("display state: different valid band is exploratory but full",
         bool(not manual_state["confirmatory"]
              and manual_state["exploratory"]
              and manual_state["can_show_full"]),
         f"state={manual_state}")
    c.ok("display state: valid manual band can show curves and fit",
         bool(manual_state["can_show_curves"]
              and manual_state["can_fit"]),
         f"state={manual_state}")
    failed_rule = dict(base_rule, span_ok=False)
    failed_state = pl.mf_band_display_state(failed_rule, 7, 60, True)
    c.ok("display state: failed rule keeps fluctuation only",
         bool(not failed_state["confirmatory"]
              and failed_state["can_show_fluctuation"]
              and not failed_state["can_show_full"]),
         f"state={failed_state}")
    c.ok("display state: failed rule enables curves but not fitting",
         bool(failed_state["can_show_curves"]
              and not failed_state["can_fit"]),
         f"state={failed_state}")
    invalid_state = pl.mf_band_display_state(base_rule, 7, 60, False)
    c.ok("display state: invalid fit slice is not renderable",
         bool(not invalid_state["can_show_fluctuation"]
              and not invalid_state["can_show_full"]),
         f"state={invalid_state}")
    c.ok("display state: invalid fit slice cannot show curves or fit",
         bool(not invalid_state["can_show_curves"]
              and not invalid_state["can_fit"]),
         f"state={invalid_state}")

    # --- R4: fit end max, ends, one-decade guard ---
    lag4 = np.array([10, 20, 50, 100, 200])
    c.ok("fit_end_max_index: N/4 is exclusive end",
         pl.fit_end_max_index(lag4, 400) == 4)
    c.ok("fit_end_max_index: short N caps below the grid",
         pl.fit_end_max_index(lag4, 200) == 3)

    lag40 = np.geomspace(10, 1024, 40)
    ends40 = pl.band_end_indices(lag40, 5, 40)
    c.ok("band_end_indices: 40 eligible lags -> (26, 20)",
         ends40 == (26, 20), f"ends={ends40}")
    lag100 = np.geomspace(10, 1024, 100)
    ends100 = pl.band_end_indices(lag100, 12, 100)
    c.ok("band_end_indices: 100 eligible lags -> (66, 50)",
         ends100 == (66, 50), f"ends={ends100}")
    c.ok("band_end_indices: too-short grid returns the cap",
         pl.band_end_indices(np.array([10, 20, 50]), 2, 3) == (3, 3))

    ok714, start714, primary714, max714 = span_case(714)
    c.ok("band_span_ok: N=714 passes with the one-decade floor",
         ok714, f"start={start714}, primary={primary714}, max={max714}")
    ok200, start200, primary200, max200 = span_case(200)
    c.ok("band_span_ok: N=200 fails (max span < 1 decade)",
         not ok200, f"start={start200}, primary={primary200}, max={max200}")
    ok100, start100, primary100, max100 = span_case(100)
    c.ok("band_span_ok: N=100 fails (max span < 1 decade)",
         not ok100, f"start={start100}, primary={primary100}, max={max100}")

    lag_tiny = np.array([10, 12, 15, 20])
    tiny_primary, _ = pl.band_end_indices(lag_tiny, 0, len(lag_tiny))
    c.ok("band_span_ok: tiny grid fails MIN_BAND_POINTS",
         not pl.band_span_ok(lag_tiny, 0, tiny_primary, len(lag_tiny)),
         f"primary={tiny_primary}, points={tiny_primary}")

    rule714 = pl.mf_band_rule(lag40, 0, 714)
    c.ok("mf_band_rule: N=714 summary is valid",
         bool(rule714["start_ok"] and rule714["span_ok"]),
         f"rule={rule714}")

    # --- R12/R15: app-grid rule selection ---
    _, measure = engine.binomial_cascade(n_levels=14, p=0.25, seed=0)
    lag_app, _, _, rule_app = app_mf_band(measure)
    expected_start = pl.band_start_index(
        lag_app, pl.longest_const_run(measure),
        max_index=rule_app["max_start"],
    )
    expected_primary, _ = pl.band_end_indices(
        lag_app, expected_start, rule_app["fit_end_max_index"],
    )
    c.ok("app grid: mf_band_rule selects the expected primary band",
         (rule_app["fit_start"], rule_app["fit_end_primary"])
         == (expected_start, expected_primary),
         f"rule=({rule_app['fit_start']}, {rule_app['fit_end_primary']}), "
         f"expected=({expected_start}, {expected_primary})")
    c.ok("app grid: primary band stays inside N/4",
         bool(0 <= rule_app["fit_start"] < rule_app["fit_end_primary"]
              <= rule_app["fit_end_max_index"]),
         f"rule={rule_app}")

    # --- constant-run sweep ---
    print("\n-- constant-run sweep (gamma baseline, seed 1) --")
    N = 6000
    rng = np.random.default_rng(1)
    base = rng.gamma(shape=0.6, scale=0.02, size=N)
    const = base.copy()
    positions = rng.choice(np.arange(100, N - 100, 250), 20, replace=False)
    for start in positions:
        const[start:start + SWEEP_L] = const[start]

    longest = pl.longest_const_run(const)
    c.ok(f"sweep signal: 20 x {SWEEP_L}-sample constant runs give L={SWEEP_L}",
         longest == SWEEP_L, f"L={longest}")

    clean_run = standard_run(base)
    clean_sp = hq_and_spectrum(clean_run)
    clean_h4 = h_at(clean_sp, clean_run["q_list"], -4.0)
    print(f"clean protocol baseline: h(-4)={clean_h4:.3f}, "
          f"width={clean_sp['width_robust']:.3f}")

    damaged_run = standard_run(const)
    fixed_end = int(damaged_run["lag_mf"].size / 1.5)
    chosen = None
    for factor in SWEEP_FACTORS:
        fit_start = pl.band_start_index(
            damaged_run["lag_mf"], longest, margin_factor=factor)
        s_min = pl.band_min_scale(longest, margin_factor=factor)
        if fit_start >= fixed_end:
            print(f"factor {factor}: s_min={s_min:.0f}, fit_start={fit_start} "
                  f">= fixed end {fixed_end} -> skipped")
            continue

        clean_band = dict(clean_run)
        clean_band["fit_start"] = fit_start
        clean_band["fit_end"] = fixed_end
        clean_sp_band = hq_and_spectrum(clean_band)
        clean_h4_band = h_at(clean_sp_band, clean_run["q_list"], -4.0)

        damaged_band = dict(damaged_run)
        damaged_band["fit_start"] = fit_start
        damaged_band["fit_end"] = fixed_end
        damaged_sp = hq_and_spectrum(damaged_band)
        damaged_h4 = h_at(damaged_sp, damaged_run["q_list"], -4.0)

        gate = get_valid_fitting_range(
            damaged_run["dfa_mf"], fit_start, fixed_end)
        diff = abs(damaged_h4 - clean_h4_band)
        band = (f"s={damaged_run['lag_mf'][fit_start]:.0f}->"
                f"{damaged_run['lag_mf'][fixed_end - 1]:.0f}")
        print(f"factor {factor}: s_min={s_min:.0f}, fit_start={fit_start}, "
              f"band {band}, h(-4)={damaged_h4:.3f} "
              f"(clean matched={clean_h4_band:.3f}), diff={diff:.3f}, "
              f"h(-2)={h_at(damaged_sp, damaged_run['q_list'], -2.0):.3f}, "
              f"width={damaged_sp['width_robust']:.3f}, "
              f"gate={'OK' if gate else 'BLOCKED'}")
        if chosen is None and diff <= H_M4_TOL:
            chosen = factor

    c.ok("constant-run sweep: a factor in 1/2/3 meets H_M4_TOL=0.05",
         chosen is not None, f"chosen={chosen}")
    c.ok("BAND_MARGIN_FACTOR matches the sweep",
         chosen == pl.BAND_MARGIN_FACTOR,
         f"chosen={chosen}, constant={pl.BAND_MARGIN_FACTOR}")

    c.finish()


if __name__ == "__main__":
    main()
