"""Sub-feature 3: detailed shuffle results, binding, and summary lifecycle.

Uses the app-grid fixture (not the frozen protocol grid). The engine checks
run the real shuffled-surrogate loop and compare the additive details with
the widths actually generated. No Streamlit runtime is needed for the pure
binding/summary checks; the AppTest lifecycle probes live in
``validation/results_ui.py``.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from validation._common import (  # noqa: E402
    Check,
    engine,
    hq_and_spectrum,
    print_header,
)
from validation.default_fit_band import app_mf, app_mf_band  # noqa: E402
from utils import results as rr  # noqa: E402
from MFDFA import fgn  # noqa: E402

N_SURROGATES = 20
SURROGATE_SEED = 5
FGN_SEED = 11
FGN_N = 2048


def close(a, b):
    return bool(np.isclose(a, b, rtol=0, atol=1e-12))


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


def run_with_width_capture(fn, *args, **kwargs):
    """Run a surrogate function while recording each accepted null width."""
    widths = []
    original = engine.spectrum_width_robust

    def tracked(*inner_args, **inner_kwargs):
        out = original(*inner_args, **inner_kwargs)
        widths.append(float(out[2]))
        return out

    engine.spectrum_width_robust = tracked
    try:
        result = fn(*args, **kwargs)
    finally:
        engine.spectrum_width_robust = original
    return result, widths


def main() -> None:
    print_header("shuffle_results")
    print(f"fixture: fGn H=0.7 N={FGN_N} | n_surrogates={N_SURROGATES} | "
          f"seed={SURROGATE_SEED}")
    c = Check("shuffle_results")

    np.random.seed(FGN_SEED)
    signal = fgn(FGN_N, 0.7)
    lag, dfa, q, rule = app_mf_band(signal)
    start = int(rule["fit_start"])
    end = int(rule["fit_end_primary"])
    params = params_for(len(signal))
    sp = hq_and_spectrum({
        "lag_mf": lag, "dfa_mf": dfa, "q_list": q,
        "fit_start": start, "fit_end": end,
    })
    observed = float(sp["width_robust"])

    details, widths = run_with_width_capture(
        engine.shuffled_surrogate_test_details,
        signal, N_SURROGATES, observed, params, start, end,
        seed=SURROGATE_SEED,
    )
    legacy, legacy_widths = run_with_width_capture(
        engine.shuffled_surrogate_test,
        signal, N_SURROGATES, observed, params, start, end,
        seed=SURROGATE_SEED,
    )

    c.ok("details: requested and valid counts are correct",
         details["n_requested"] == N_SURROGATES
         and details["n_valid"] == N_SURROGATES
         and len(widths) == N_SURROGATES,
         f"details={details['n_requested']}/{details['n_valid']}, "
         f"captured={len(widths)}")

    null = np.asarray(widths)
    c.ok("details: mean/median/population SD match the generated widths",
         close(details["mean"], np.mean(null))
         and close(details["median"], np.median(null))
         and close(details["std"], np.std(null)),
         f"mean={details['mean']}, median={details['median']}, "
         f"std={details['std']}")
    c.ok("details: minimum/maximum match the generated widths",
         close(details["minimum"], np.min(null))
         and close(details["maximum"], np.max(null))
         and close(details["minimum"], min(widths))
         and close(details["maximum"], max(widths)))
    c.ok("details: 2.5/97.5 percentiles match the generated widths",
         close(details["lower"], np.percentile(null, 2.5))
         and close(details["upper"], np.percentile(null, 97.5)))

    k = int(np.sum(null >= observed))
    p_value = (1 + k) / (len(null) + 1)
    c.ok("details: k and p satisfy the rank formula",
         details["k"] == k
         and 0 <= k <= N_SURROGATES
         and close(details["p_value"], p_value),
         f"k={details['k']}, p={details['p_value']}")

    c.ok("legacy wrapper: six-value tuple is unchanged",
         len(legacy) == 6
         and all(close(actual, expected) for actual, expected in zip(
             legacy, (details["mean"], details["median"], details["std"],
                      details["lower"], details["upper"], details["p_value"])
         )))
    c.ok("identical seeds reproduce the generated null widths",
         np.array_equal(np.asarray(widths), np.asarray(legacy_widths))
         and close(min(widths), min(legacy_widths))
         and close(max(widths), max(legacy_widths)))

    # --- Pure binding and summary model ---
    result = assemble(signal, lag, dfa, q, rule, start=start, end=end)
    binding = rr.shuffle_binding(signal=signal, result=result,
                                 n_surrogates=N_SURROGATES,
                                 seed=SURROGATE_SEED)
    c.ok("binding: carries signal, config, band, count, and seed",
         binding["method"] == "shuffle"
         and binding["signal_sha256"] == rr.analysis_signal_sha256(signal)
         and binding["config_hash"] == result["config"]["config_hash"]
         and binding["fit_start_index"] == start
         and binding["fit_end_index_exclusive"] == end
         and binding["n_surrogates"] == N_SURROGATES
         and binding["seed"] == SURROGATE_SEED)

    summary = rr.build_shuffle_summary(details, result, binding)
    c.ok("summary: success status fields are complete",
         summary["shuffle_status"] == rr.SHUFFLE_SUCCESS
         and summary["shuffle_method"] == "shuffle"
         and summary["shuffle_n_requested"] == N_SURROGATES
         and summary["shuffle_n_valid"] == N_SURROGATES
         and summary["shuffle_k"] == k
         and summary["shuffle_k_over_n"] == k / N_SURROGATES
         and summary["shuffle_band_matches_observed"] is True
         and summary["shuffle_active_band"] == result["active_band"])
    c.ok("summary: observed value and null statistics are present",
         close(summary["shuffle_observed_delta_alpha_robust"], observed)
         and close(summary["shuffle_mean"], details["mean"])
         and close(summary["shuffle_min"], details["minimum"])
         and close(summary["shuffle_max"], details["maximum"]))
    c.ok("binding: matching summary is accepted",
         rr.shuffle_summary_matches(summary, binding))

    changed_signal = np.array(signal, copy=True)
    changed_signal[0] += 1e-6
    c.ok("binding: changed signal, count, or seed is rejected",
         not rr.shuffle_summary_matches(
             summary, rr.shuffle_binding(result, changed_signal,
                                         N_SURROGATES, SURROGATE_SEED)
         )
         and not rr.shuffle_summary_matches(
             summary, rr.shuffle_binding(result, signal,
                                         N_SURROGATES + 1, SURROGATE_SEED)
         )
         and not rr.shuffle_summary_matches(
             summary, rr.shuffle_binding(result, signal,
                                         N_SURROGATES, SURROGATE_SEED + 1)
         ))

    manual = assemble(signal, lag, dfa, q, rule, mode=rr.MANUAL_BAND_MODE,
                      start=start, end=end - 1)
    c.ok("binding: changed active band or robust setting is rejected",
         not rr.shuffle_summary_matches(
             summary, rr.shuffle_binding(manual, signal,
                                         N_SURROGATES, SURROGATE_SEED)
         )
         and not rr.shuffle_summary_matches(
             summary, rr.shuffle_binding(
                 {**result, "config": {**result["config"],
                                       "robust_q_width_max": 3.0}},
                 signal, N_SURROGATES, SURROGATE_SEED,
             )
         ))

    empty = rr.empty_shuffle_summary()
    c.ok("summary: not_run is distinct and numerical fields are empty",
         empty["shuffle_status"] == rr.SHUFFLE_NOT_RUN
         and empty["shuffle_n_valid"] is None
         and empty["shuffle_mean"] is None
         and empty["shuffle_p_value"] is None
         and empty["shuffle_binding"] is None)

    failed = rr.failed_shuffle_summary(
        result, binding,
        ValueError("Nem sikerült elegendő érvényes surrogate mintát "
                   "létrehozni."),
    )
    c.ok("summary: failed keeps requested count but empties test fields",
         failed["shuffle_status"] == rr.SHUFFLE_FAILED
         and failed["shuffle_failure_reason"] == rr.SHUFFLE_INSUFFICIENT_VALID
         and failed["shuffle_n_requested"] == N_SURROGATES
         and failed["shuffle_n_valid"] is None
         and failed["shuffle_mean"] is None
         and failed["shuffle_p_value"] is None
         and failed["shuffle_band_matches_observed"] is True)
    invalid_width = rr.failed_shuffle_summary(
        {**result, "delta_alpha_robust": None}, binding,
        ValueError("A mért robusztus spektrumszélesség nem véges (NaN vagy "
                   "inf), ezért a surrogate teszt nem értelmezhető."),
    )
    c.ok("summary: invalid-width failure is classified and observed empty",
         invalid_width["shuffle_failure_reason"]
         == rr.SHUFFLE_INVALID_OBSERVED_WIDTH
         and invalid_width["shuffle_observed_delta_alpha_robust"] is None)

    attached = rr.with_shuffle_summary(result, summary)
    c.ok("summary: attach is additive and does not mutate the source result",
         attached is not result
         and attached["shuffle_status"] == rr.SHUFFLE_SUCCESS
         and "shuffle_status" not in result)

    c.finish()


if __name__ == "__main__":
    main()
