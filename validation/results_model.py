"""Sub-feature 1: shared MF-DFA result model and sensitivity analysis.

Uses the interactive app grid, not the frozen-protocol grid. Checks direct
engine equivalence, derived statistics, status transitions, sensitivity
non-blocking behavior, QC, config hashing, and the failed-band no-fit guard.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from validation._common import Check, engine, print_header  # noqa: E402
from validation.default_fit_band import app_mf, app_mf_band  # noqa: E402
from utils import results as rr  # noqa: E402


def params_for(n):
    pp = app_mf(n)
    return (
        pp["lag_start"], pp["lag_stop"], pp["lag_num"],
        pp["q_start"], pp["q_stop"], pp["q_num"], pp["order"],
    )


def assemble(signal, lag, dfa, q, rule, mode=rr.PRESCRIBED_BAND_MODE,
             start=None, end=None):
    return rr.assemble_mfdfa_result(
        signal=signal,
        lag_mf=lag,
        dfa_mf=dfa,
        q_list=q,
        band_rule=rule,
        band_mode=mode,
        mfdfa_parameters=params_for(len(signal)),
        fit_start=start,
        fit_end=end,
        q_width_max=4,
        positive_q_only=False,
        f_floor=0.0,
    )


def close(a, b):
    return bool(np.isclose(a, b, rtol=0, atol=1e-12))


def main() -> None:
    print_header("results_model")
    print("fixtures: app grid via default_fit_band.app_mf_band; "
          "cascade n_levels=14, p=0.25, seed=0")
    c = Check("results_model")

    # --- App-grid primary result and direct engine equivalence ---
    _, measure = engine.binomial_cascade(n_levels=14, p=0.25, seed=0)
    lag, dfa, q, rule = app_mf_band(measure)
    start = int(rule["fit_start"])
    end = int(rule["fit_end_primary"])
    result = assemble(measure, lag, dfa, q, rule)

    c.ok("primary: prescribed status and flags",
         result["analysis_status"] == "primary_prescribed"
         and result["is_prespecified_band"] == 1
         and result["active_band_matches_primary"]
         and result["primary_analysis_eligible"]
         and result["can_fit"],
         f"status={result['analysis_status']}")
    c.ok("primary: effective q count is 99, requested count is 101",
         result["config"]["q_count_effective"] == 99
         and result["config"]["q_num_requested"] == 101,
         f"effective={result['config']['q_count_effective']}")

    hq, r2 = engine.compute_hq(lag, dfa, q, start, end)
    tau, alpha, f_alpha = engine.spectrum(hq, q)
    raw = engine.spectrum_stats(alpha, f_alpha)
    robust = engine.spectrum_width_robust(
        alpha, f_alpha, q, q_width_max=4,
        positive_q_only=False, f_floor=0.0,
    )
    c.ok("primary: robust width equals direct engine call",
         close(result["delta_alpha_robust"], robust[2]),
         f"assembled={result['delta_alpha_robust']}, engine={robust[2]}")
    c.ok("primary: raw width equals direct engine call",
         close(result["delta_alpha_raw"], raw[2]))
    c.ok("primary: robust alpha range and peak equal engine",
         close(result["alpha_min_robust"], robust[0])
         and close(result["alpha_max_robust"], robust[1])
         and close(result["alpha_peak_robust"], robust[3]))

    left = robust[3] - robust[0]
    right = robust[1] - robust[3]
    c.ok("primary: robust left/right widths and asymmetry identities",
         close(result["left_width_robust"], left)
         and close(result["right_width_robust"], right)
         and close(result["asymmetry_robust"], right - left))
    left_raw = raw[3] - raw[0]
    right_raw = raw[1] - raw[3]
    c.ok("primary: raw left/right widths and asymmetry identities",
         close(result["left_width_raw"], left_raw)
         and close(result["right_width_raw"], right_raw)
         and close(result["asymmetry_raw"], right_raw - left_raw))

    i2 = int(np.argmin(np.abs(q - 2)))
    c.ok("primary: h(2) uses nearest q and matching R²",
         close(result["h2_q"], q[i2])
         and close(result["h2"], hq[i2])
         and close(result["h2_r2"], r2[i2]))
    finite_r2 = np.isfinite(r2)
    min_index = int(np.flatnonzero(finite_r2)[np.argmin(r2[finite_r2])])
    c.ok("primary: minimum R² and its q are correct",
         close(result["min_fit_r2"], r2[min_index])
         and close(result["min_fit_r2_q"], q[min_index])
         and result["fit_r2_nan_count"] == int(np.isnan(r2).sum())
         and result["fit_q_count"] == len(q))

    keep = (np.abs(q) <= 4) & (f_alpha >= 0.0)
    c.ok("primary: robust q mask count and range match definition",
         result["robust_q_count"] == int(keep.sum())
         and close(result["robust_q_min"], q[keep].min())
         and close(result["robust_q_max"], q[keep].max()))

    band = result["active_band"]
    c.ok("primary: exclusive band end, point count, and decades",
         band["fit_start_index"] == start
         and band["fit_end_index_exclusive"] == end
         and close(band["scale_start"], lag[start])
         and close(band["scale_end"], lag[end - 1])
         and band["fit_point_count"] == end - start
         and close(band["fit_decades"],
                   np.log10(lag[end - 1] / lag[start])))

    active_rows = [row for row in result["q_rows"]
                   if row["band_type"] == "active"]
    c.ok("primary: one detailed q-row per effective q",
         len(active_rows) == len(q))
    first = active_rows[0]
    c.ok("primary: detailed q-row values align with direct arrays",
         close(first["q"], q[0]) and close(first["hq"], hq[0])
         and close(first["fit_r2"], r2[0]) and close(first["tau"], tau[0])
         and close(first["alpha"], alpha[0])
         and close(first["f_alpha"], f_alpha[0])
         and first["included_in_robust_width"] == bool(keep[0]))

    # --- Sensitivity result and non-blocking unavailable state ---
    c.ok("sensitivity: valid prescribed primary produces a result",
         result["sensitivity_status"] == "ok"
         and result["sensitivity_metrics"] is not None,
         f"status={result['sensitivity_status']}")
    if result["sensitivity_status"] == "ok":
        sensitivity_metrics = result["sensitivity_metrics"]
        assert sensitivity_metrics is not None
        sensitivity_end = int(rule["fit_end_sensitivity"])
        hq_s, r2_s = engine.compute_hq(lag, dfa, q, start, sensitivity_end)
        _, alpha_s, f_s = engine.spectrum(hq_s, q)
        robust_s = engine.spectrum_width_robust(
            alpha_s, f_s, q, q_width_max=4,
            positive_q_only=False, f_floor=0.0,
        )
        c.ok("sensitivity: width equals direct sensitivity-band engine call",
             close(sensitivity_metrics["delta_alpha_robust"], robust_s[2]))
        c.ok("sensitivity: delta is sensitivity minus primary",
             close(result["delta_alpha_sensitivity_minus_primary"],
                   robust_s[2] - robust[2]))
        sensitivity_rows = [row for row in result["q_rows"]
                            if row["band_type"] == "sensitivity"]
        c.ok("sensitivity: detailed rows use sensitivity band indices",
             len(sensitivity_rows) == len(q)
             and sensitivity_rows[0]["fit_start_index"] == start
             and sensitivity_rows[0]["fit_end_index_exclusive"]
             == sensitivity_end)

    same = assemble(measure, lag, dfa, q, rule)
    c.ok("config: identical input produces identical config hash",
         result["config"]["config_hash"] == same["config"]["config_hash"]
         and len(result["config"]["config_hash"]) == 64)

    unavailable_rule = dict(rule, fit_end_sensitivity=start)
    unavailable = assemble(measure, lag, dfa, q, unavailable_rule)
    c.ok("sensitivity unavailable: primary result and eligibility are preserved",
         unavailable["sensitivity_status"] == "not_available"
         and unavailable["sensitivity_metrics"] is None
         and unavailable["delta_alpha_sensitivity_minus_primary"] is None
         and unavailable["primary_analysis_eligible"]
         and close(unavailable["delta_alpha_robust"],
                   result["delta_alpha_robust"]))
    c.ok("config: sensitivity-band change changes config hash",
         unavailable["config"]["config_hash"]
         != result["config"]["config_hash"])

    original_valid_range = rr.pl.get_valid_fitting_range

    def sensitivity_only_invalid(dfa_arg, start_arg, end_arg):
        if end_arg == rule["fit_end_sensitivity"]:
            return False
        return original_valid_range(dfa_arg, start_arg, end_arg)

    rr.pl.get_valid_fitting_range = sensitivity_only_invalid
    try:
        invalid_sensitivity = assemble(measure, lag, dfa, q, rule)
    finally:
        rr.pl.get_valid_fitting_range = original_valid_range
    c.ok("sensitivity invalid fit: primary result and active q-rows are preserved",
         invalid_sensitivity["sensitivity_status"] == "invalid_fit"
         and invalid_sensitivity["sensitivity_metrics"] is None
         and invalid_sensitivity["primary_analysis_eligible"]
         and close(invalid_sensitivity["delta_alpha_robust"],
                   result["delta_alpha_robust"])
         and len(invalid_sensitivity["q_rows"]) == len(q)
         and all(row["band_type"] == "active"
                 for row in invalid_sensitivity["q_rows"]))

    # --- Prescribed mode must not label a non-primary active band as primary ---
    prescribed_nonprimary = assemble(
        measure, lag, dfa, q, rule,
        mode=rr.PRESCRIBED_BAND_MODE, start=start, end=end - 1,
    )
    c.ok("prescribed non-primary: valid override is exploratory, not primary",
         prescribed_nonprimary["analysis_status"] == "manual_exploratory"
         and prescribed_nonprimary["is_prespecified_band"] == 1
         and not prescribed_nonprimary["active_band_matches_primary"]
         and not prescribed_nonprimary["primary_analysis_eligible"]
         and prescribed_nonprimary["can_fit"]
         and prescribed_nonprimary["sensitivity_status"] == "not_available",
         f"status={prescribed_nonprimary['analysis_status']}")

    # --- Manual exploration, including manual equality with primary ---
    manual = assemble(measure, lag, dfa, q, rule,
                      mode=rr.MANUAL_BAND_MODE, start=start, end=end - 1)
    c.ok("manual: different valid band is exploratory and not primary-eligible",
         manual["analysis_status"] == "manual_exploratory"
         and manual["is_prespecified_band"] == 0
         and not manual["active_band_matches_primary"]
         and not manual["primary_analysis_eligible"]
         and manual["can_fit"]
         and manual["sensitivity_status"] == "not_available")
    c.ok("manual: active q-rows exist but no sensitivity rows",
         len(manual["q_rows"]) == len(q)
         and all(row["band_type"] == "active" for row in manual["q_rows"]))
    c.ok("config: active-band change changes config hash",
         manual["config"]["config_hash"] != result["config"]["config_hash"])

    manual_same = assemble(measure, lag, dfa, q, rule,
                           mode=rr.MANUAL_BAND_MODE)
    c.ok("manual equal to primary: mode is manual but numerical eligibility follows band",
         manual_same["analysis_status"] == "manual_exploratory"
         and manual_same["active_band_matches_primary"]
         and manual_same["primary_analysis_eligible"]
         and manual_same["sensitivity_status"] == "not_available")

    # --- Failed band and invalid fit must not call compute_hq ---
    failed_rule = dict(rule, span_ok=False)
    original_compute_hq = rr.mfdfa_engine.compute_hq

    def forbidden_compute_hq(*args, **kwargs):
        raise AssertionError("compute_hq must not be called for a failed band")

    rr.mfdfa_engine.compute_hq = forbidden_compute_hq
    try:
        failed = assemble(measure, lag, dfa, q, failed_rule)
    finally:
        rr.mfdfa_engine.compute_hq = original_compute_hq
    c.ok("failed rule: invalid_band has empty estimates and no q-rows",
         failed["analysis_status"] == "invalid_band"
         and not failed["can_fit"]
         and failed["delta_alpha_robust"] is None
         and failed["delta_alpha_raw"] is None
         and failed["h2"] is None
         and failed["q_rows"] == []
         and failed["exclusion_reason"] == "prescribed_band_rule_failed")

    invalid = assemble(measure, lag, dfa, q, rule,
                       mode=rr.MANUAL_BAND_MODE,
                       start=0, end=rule["fit_end_max_index"])
    c.ok("invalid fit: known legacy cascade slice is blocked without estimates",
         invalid["analysis_status"] == "invalid_fit"
         and not invalid["can_fit"]
         and invalid["delta_alpha_robust"] is None
         and invalid["q_rows"] == []
         and invalid["exclusion_reason"] == "invalid_fit_slice")

    # --- All-NaN R² handling on a controlled, positive constant-F slice ---
    lag_c = np.array([10, 20, 50, 100, 200, 400, 1000])
    q_c = np.array([-2.0, 2.0, 4.0])
    dfa_c = np.full((len(lag_c), len(q_c)), 2.0)
    signal_c = np.arange(4000, dtype=float)
    rule_c = {
        "fit_start": 1,
        "fit_end_primary": 6,
        "fit_end_sensitivity": 4,
        "fit_end_max_index": 7,
        "max_start": 4,
        "s_min": 10.0,
        "start_ok": True,
        "span_ok": True,
    }
    constant = assemble(signal_c, lag_c, dfa_c, q_c, rule_c)
    c.ok("all R² NaN: minimum and q stay empty while fit itself is valid",
         constant["fit_valid"]
         and constant["fit_r2_nan_count"] == len(q_c)
         and constant["fit_q_count"] == len(q_c)
         and constant["min_fit_r2"] is None
         and constant["min_fit_r2_q"] is None
         and all(row["fit_r2"] is None for row in constant["q_rows"]
                 if row["band_type"] == "active"))

    # --- Input QC definitions ---
    qc_signal = np.array([0, 0, 1, 1, 1, 0, 2, 2, 0, 0, 0], dtype=float)
    qc = rr.signal_qc(qc_signal)
    c.ok("QC: N and zero percentage",
         qc["n_observations"] == 11 and close(qc["zero_pct"], 600 / 11),
         f"zero_pct={qc['zero_pct']}")
    c.ok("QC: zero, nonzero, and overall longest runs",
         qc["longest_zero_run"] == 3
         and qc["longest_nonzero_const_run"] == 3
         and qc["longest_const_run"] == 3,
         f"qc={qc}")
    mixed_qc = rr.signal_qc(
        np.array([1., 2., 3., 0., 4., 4., 0., 5., 6., 7., 8.])
    )
    c.ok("QC: changing nonzero values are not a constant nonzero run",
         mixed_qc["longest_zero_run"] == 1
         and mixed_qc["longest_nonzero_const_run"] == 2
         and mixed_qc["longest_const_run"] == 2,
         f"qc={mixed_qc}")

    qc_cases = [
        ("all zeros", np.zeros(3), (3, 0, 3)),
        ("all equal nonzero", np.full(3, 5.0), (0, 3, 3)),
        ("changing nonzero", np.array([1., 2., 3.]), (0, 1, 1)),
        ("isolated values", np.array([0., 1., 0., 1.]), (1, 1, 1)),
    ]
    for label, values, expected in qc_cases:
        case_qc = rr.signal_qc(values)
        actual = (
            case_qc["longest_zero_run"],
            case_qc["longest_nonzero_const_run"],
            case_qc["longest_const_run"],
        )
        c.ok(f"QC: {label} run decomposition and max identity",
             actual == expected
             and case_qc["longest_const_run"]
             == max(case_qc["longest_zero_run"],
                    case_qc["longest_nonzero_const_run"]),
             f"actual={actual}, expected={expected}")

    empty_qc = rr.signal_qc([])
    c.ok("QC: empty series has zero runs and undefined zero percentage",
         empty_qc["n_observations"] == 0
         and empty_qc["zero_pct"] is None
         and empty_qc["longest_zero_run"] == 0
         and empty_qc["longest_nonzero_const_run"] == 0
         and empty_qc["longest_const_run"] == 0)

    c.finish()


if __name__ == "__main__":
    main()
