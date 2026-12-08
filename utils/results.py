"""Pure result assembly for the MF-DFA results UI and export.

This module reuses the existing engine calculations. It does not run MF-DFA,
call Streamlit, mutate input arrays, or manage saved results/surrogates.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

import numpy as np

import mfdfa_engine
from utils import pages_logic as pl


BAND_RULE_VERSION = "2026-12-02"
PRESCRIBED_BAND_MODE = "Előírt sáv"
MANUAL_BAND_MODE = "Kézi sáv"

SHUFFLE_METHOD = "shuffle"
SHUFFLE_NOT_RUN = "not_run"
SHUFFLE_SUCCESS = "success"
SHUFFLE_FAILED = "failed"

SHUFFLE_INVALID_OBSERVED_WIDTH = "invalid_observed_width"
SHUFFLE_INSUFFICIENT_VALID = "insufficient_valid_surrogates"
SHUFFLE_VALUE_ERROR = "value_error"

_SHUFFLE_BINDING_KEYS = (
    "method",
    "signal_sha256",
    "config_hash",
    "fit_start_index",
    "fit_end_index_exclusive",
    "n_surrogates",
    "seed",
    "robust_q_width_max",
    "robust_positive_q_only",
    "robust_f_floor",
    "band_rule_version",
)

_METRIC_FIELDS = (
    "delta_alpha_robust",
    "alpha_min_robust",
    "alpha_max_robust",
    "alpha_peak_robust",
    "left_width_robust",
    "right_width_robust",
    "asymmetry_robust",
    "robust_q_count",
    "robust_q_min",
    "robust_q_max",
    "delta_alpha_raw",
    "alpha_min_raw",
    "alpha_max_raw",
    "alpha_peak_raw",
    "left_width_raw",
    "right_width_raw",
    "asymmetry_raw",
    "h2_q",
    "h2",
    "h2_r2",
    "min_fit_r2",
    "min_fit_r2_q",
    "fit_r2_nan_count",
    "fit_q_count",
)


def _empty_metrics() -> dict[str, Any]:
    return {field: None for field in _METRIC_FIELDS}


def empty_metrics() -> dict[str, Any]:
    """Return all active-band estimate fields as unavailable."""
    return _empty_metrics()


def _finite_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def analysis_signal_sha256(signal: Any) -> str:
    """Hash the numeric analysis signal, not the original source file."""
    arr = np.ascontiguousarray(np.asarray(signal, dtype="<f8"))
    return hashlib.sha256(arr.tobytes()).hexdigest()


def empty_shuffle_summary() -> dict[str, Any]:
    """Return the explicit not-run shuffle state with empty numeric fields."""
    return {
        "shuffle_method": SHUFFLE_METHOD,
        "shuffle_status": SHUFFLE_NOT_RUN,
        "shuffle_failure_reason": None,
        "shuffle_failure_message": None,
        "shuffle_observed_delta_alpha_robust": None,
        "shuffle_n_requested": None,
        "shuffle_n_valid": None,
        "shuffle_seed": None,
        "shuffle_mean": None,
        "shuffle_median": None,
        "shuffle_std": None,
        "shuffle_min": None,
        "shuffle_max": None,
        "shuffle_percentile_2_5": None,
        "shuffle_percentile_97_5": None,
        "shuffle_k": None,
        "shuffle_p_value": None,
        "shuffle_k_over_n": None,
        "shuffle_active_band": None,
        "shuffle_band_matches_observed": None,
        "shuffle_binding": None,
    }


def shuffle_binding(
    result: dict[str, Any],
    signal: Any,
    n_surrogates: int,
    seed: int | None,
) -> dict[str, Any]:
    """Bind a shuffle summary to the signal, active band, and parameters."""
    config = result["config"]
    band = result["active_band"]
    return {
        "method": SHUFFLE_METHOD,
        "signal_sha256": analysis_signal_sha256(signal),
        "config_hash": str(config["config_hash"]),
        "fit_start_index": int(band["fit_start_index"]),
        "fit_end_index_exclusive": int(band["fit_end_index_exclusive"]),
        "n_surrogates": int(n_surrogates),
        "seed": None if seed is None else int(seed),
        "robust_q_width_max": float(config["robust_q_width_max"]),
        "robust_positive_q_only": bool(config["robust_positive_q_only"]),
        "robust_f_floor": float(config["robust_f_floor"]),
        "band_rule_version": str(config["band_rule_version"]),
    }


def shuffle_summary_matches(
    summary: dict[str, Any], binding: dict[str, Any]
) -> bool:
    """Whether a stored summary belongs to the current analysis binding."""
    stored = summary.get("shuffle_binding")
    if not isinstance(stored, dict):
        return False
    return all(stored.get(key) == binding.get(key)
               for key in _SHUFFLE_BINDING_KEYS)


def build_shuffle_summary(
    details: dict[str, Any],
    result: dict[str, Any],
    binding: dict[str, Any],
) -> dict[str, Any]:
    """Build a successful shuffle summary from engine details."""
    summary = empty_shuffle_summary()
    summary.update({
        "shuffle_method": binding["method"],
        "shuffle_status": SHUFFLE_SUCCESS,
        "shuffle_observed_delta_alpha_robust": _finite_float(
            result["delta_alpha_robust"]
        ),
        "shuffle_n_requested": int(details["n_requested"]),
        "shuffle_n_valid": int(details["n_valid"]),
        "shuffle_seed": binding["seed"],
        "shuffle_mean": _finite_float(details["mean"]),
        "shuffle_median": _finite_float(details["median"]),
        "shuffle_std": _finite_float(details["std"]),
        "shuffle_min": _finite_float(details["minimum"]),
        "shuffle_max": _finite_float(details["maximum"]),
        "shuffle_percentile_2_5": _finite_float(details["lower"]),
        "shuffle_percentile_97_5": _finite_float(details["upper"]),
        "shuffle_k": int(details["k"]),
        "shuffle_p_value": _finite_float(details["p_value"]),
        "shuffle_k_over_n": (
            float(details["k"]) / int(details["n_valid"])
            if int(details["n_valid"]) > 0 else None
        ),
        "shuffle_active_band": dict(result["active_band"]),
        "shuffle_band_matches_observed": True,
        "shuffle_binding": dict(binding),
    })
    return summary


def _classify_shuffle_failure(message: str) -> str:
    if "nem véges" in message:
        return SHUFFLE_INVALID_OBSERVED_WIDTH
    if "Nem sikerült elegendő érvényes surrogate" in message:
        return SHUFFLE_INSUFFICIENT_VALID
    return SHUFFLE_VALUE_ERROR


def failed_shuffle_summary(
    result: dict[str, Any],
    binding: dict[str, Any],
    error: ValueError,
) -> dict[str, Any]:
    """Build a failed shuffle summary, keeping numeric test fields empty."""
    summary = empty_shuffle_summary()
    summary.update({
        "shuffle_method": binding["method"],
        "shuffle_status": SHUFFLE_FAILED,
        "shuffle_failure_reason": _classify_shuffle_failure(str(error)),
        "shuffle_failure_message": str(error),
        "shuffle_observed_delta_alpha_robust": _finite_float(
            result["delta_alpha_robust"]
        ),
        "shuffle_n_requested": int(binding["n_surrogates"]),
        "shuffle_n_valid": None,
        "shuffle_seed": binding["seed"],
        "shuffle_active_band": dict(result["active_band"]),
        "shuffle_band_matches_observed": True,
        "shuffle_binding": dict(binding),
    })
    return summary


def with_shuffle_summary(
    result: dict[str, Any], summary: dict[str, Any]
) -> dict[str, Any]:
    """Return a result with flat ``shuffle_``-prefixed fields attached."""
    enriched = dict(result)
    enriched.update(summary)
    return enriched


def _const_run_lengths(arr: np.ndarray) -> tuple[int, int]:
    """Return longest exact-equality runs whose shared value is zero/nonzero."""
    longest_zero = 0
    longest_nonzero = 0
    if arr.size == 0:
        return (0, 0)

    run_value = arr[0]
    run_length = 1
    for i in range(1, arr.size + 1):
        if i < arr.size and arr[i] == run_value:
            run_length += 1
            continue

        if run_value == 0.0:
            longest_zero = max(longest_zero, run_length)
        else:
            longest_nonzero = max(longest_nonzero, run_length)

        if i < arr.size:
            run_value = arr[i]
            run_length = 1

    return (int(longest_zero), int(longest_nonzero))


def signal_qc(signal: Any) -> dict[str, Any]:
    """Return input QC using the same exact-equality run definition as the app."""
    arr = np.asarray(signal)
    if arr.ndim != 1:
        raise ValueError("A bemeneti QC számításhoz 1-D sorozat szükséges.")
    if not np.isfinite(arr).all():
        raise ValueError("A bemeneti QC nem számítható nem véges értékekkel.")

    n = int(arr.size)
    zero_count = int(np.count_nonzero(arr == 0.0))
    longest_zero, longest_nonzero = _const_run_lengths(arr)
    return {
        "n_observations": n,
        "zero_pct": (100.0 * zero_count / n) if n else None,
        "longest_zero_run": longest_zero,
        "longest_nonzero_const_run": longest_nonzero,
        "longest_const_run": pl.longest_const_run(arr),
    }


def band_summary(lag_mf: Any, fit_start: Any, fit_end: Any) -> dict[str, Any]:
    """Describe an exclusive [fit_start, fit_end) band without fitting it."""
    lag = np.asarray(lag_mf)
    start = int(fit_start)
    end = int(fit_end)
    size = int(lag.size)

    scale_start = _finite_float(lag[start]) if 0 <= start < size else None
    scale_end = (
        _finite_float(lag[end - 1])
        if end > start and 0 <= end - 1 < size
        else None
    )
    decades = None
    if (
        end > start
        and scale_start is not None
        and scale_end is not None
        and scale_start > 0
        and scale_end > 0
    ):
        decades = float(np.log10(scale_end / scale_start))

    return {
        "fit_start_index": start,
        "fit_end_index_exclusive": end,
        "scale_start": scale_start,
        "scale_end": scale_end,
        "fit_point_count": int(max(0, end - start)),
        "fit_decades": decades,
    }


def _fit_geometry_ok(lag_mf: Any, fit_start: int, fit_end: int) -> bool:
    return bool(
        0 <= fit_start < fit_end <= int(np.asarray(lag_mf).size)
        and fit_end - fit_start >= 2
    )


def _robust_mask(
    q_list: np.ndarray,
    f_alpha: np.ndarray,
    q_width_max: float,
    positive_q_only: bool,
    f_floor: float,
) -> np.ndarray:
    keep = np.abs(q_list) <= q_width_max
    if positive_q_only:
        keep &= q_list > 0
    keep &= f_alpha >= f_floor
    return keep


def _q_rows(
    band_type: str,
    band: dict[str, Any],
    q_list: np.ndarray,
    hq: np.ndarray,
    r2: np.ndarray,
    tau: np.ndarray,
    alpha: np.ndarray,
    f_alpha: np.ndarray,
    robust_keep: np.ndarray,
) -> list[dict[str, Any]]:
    rows = []
    for i in range(len(q_list)):
        rows.append({
            "band_type": band_type,
            "fit_start_index": band["fit_start_index"],
            "fit_end_index_exclusive": band["fit_end_index_exclusive"],
            "q": _finite_float(q_list[i]),
            "hq": _finite_float(hq[i]),
            "fit_r2": _finite_float(r2[i]),
            "tau": _finite_float(tau[i]),
            "alpha": _finite_float(alpha[i]),
            "f_alpha": _finite_float(f_alpha[i]),
            "included_in_robust_width": bool(robust_keep[i]),
        })
    return rows


def _fit_metrics(
    band_type: str,
    band: dict[str, Any],
    lag_mf: np.ndarray,
    dfa_mf: np.ndarray,
    q_list: np.ndarray,
    q_width_max: float,
    positive_q_only: bool,
    f_floor: float,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Fit one already validated band and derive all summary and q-level values."""
    fit_start = band["fit_start_index"]
    fit_end = band["fit_end_index_exclusive"]
    hq, r2 = mfdfa_engine.compute_hq(
        lag_mf, dfa_mf, q_list, fit_start=fit_start, fit_end=fit_end
    )
    tau, alpha, f_alpha = mfdfa_engine.spectrum(hq=hq, q_list=q_list)

    (
        alpha_min_raw,
        alpha_max_raw,
        width_raw,
        alpha_peak_raw,
        asymmetry_raw,
    ) = mfdfa_engine.spectrum_stats(alpha=alpha, f_alpha=f_alpha)
    (
        alpha_min_robust,
        alpha_max_robust,
        width_robust,
        alpha_peak_robust,
        asymmetry_robust,
    ) = mfdfa_engine.spectrum_width_robust(
        alpha=alpha,
        f_alpha=f_alpha,
        q_list=q_list,
        q_width_max=q_width_max,
        positive_q_only=positive_q_only,
        f_floor=f_floor,
    )
    robust_keep = _robust_mask(
        q_list, f_alpha, q_width_max, positive_q_only, f_floor
    )
    kept_q = q_list[robust_keep]

    i2 = int(np.argmin(np.abs(q_list - 2)))
    finite_r2 = np.isfinite(r2)
    if finite_r2.any():
        finite_indices = np.flatnonzero(finite_r2)
        min_index = int(finite_indices[np.argmin(r2[finite_r2])])
        min_r2 = _finite_float(r2[min_index])
        min_r2_q = _finite_float(q_list[min_index])
    else:
        min_r2 = None
        min_r2_q = None

    metrics = {
        "delta_alpha_robust": _finite_float(width_robust),
        "alpha_min_robust": _finite_float(alpha_min_robust),
        "alpha_max_robust": _finite_float(alpha_max_robust),
        "alpha_peak_robust": _finite_float(alpha_peak_robust),
        "left_width_robust": _finite_float(alpha_peak_robust - alpha_min_robust),
        "right_width_robust": _finite_float(alpha_max_robust - alpha_peak_robust),
        "asymmetry_robust": _finite_float(asymmetry_robust),
        "robust_q_count": int(robust_keep.sum()),
        "robust_q_min": _finite_float(kept_q.min()) if kept_q.size else None,
        "robust_q_max": _finite_float(kept_q.max()) if kept_q.size else None,
        "delta_alpha_raw": _finite_float(width_raw),
        "alpha_min_raw": _finite_float(alpha_min_raw),
        "alpha_max_raw": _finite_float(alpha_max_raw),
        "alpha_peak_raw": _finite_float(alpha_peak_raw),
        "left_width_raw": _finite_float(alpha_peak_raw - alpha_min_raw),
        "right_width_raw": _finite_float(alpha_max_raw - alpha_peak_raw),
        "asymmetry_raw": _finite_float(asymmetry_raw),
        "h2_q": _finite_float(q_list[i2]),
        "h2": _finite_float(hq[i2]),
        "h2_r2": _finite_float(r2[i2]),
        "min_fit_r2": min_r2,
        "min_fit_r2_q": min_r2_q,
        "fit_r2_nan_count": int(np.isnan(r2).sum()),
        "fit_q_count": int(len(q_list)),
    }
    rows = _q_rows(
        band_type, band, q_list, hq, r2, tau, alpha, f_alpha, robust_keep
    )
    return metrics, rows


def _json_native(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_native(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_native(item) for item in value]
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return _finite_float(value)
    return value


def _config_with_hash(
    mfdfa_parameters: Any,
    lag_mf: np.ndarray,
    q_list: np.ndarray,
    active_band: dict[str, Any],
    primary_band: dict[str, Any],
    sensitivity_band: dict[str, Any],
    q_width_max: float,
    positive_q_only: bool,
    f_floor: float,
) -> dict[str, Any]:
    (
        lag_start,
        lag_stop,
        lag_num,
        q_start,
        q_stop,
        q_num,
        order,
    ) = mfdfa_parameters
    config = {
        "lag_start_log10": float(lag_start),
        "lag_stop_log10": float(lag_stop),
        "lag_num_requested": int(lag_num),
        "lag_count_effective": int(lag_mf.size),
        "q_start": float(q_start),
        "q_stop": float(q_stop),
        "q_num_requested": int(q_num),
        "q_count_effective": int(q_list.size),
        "dfa_order": int(order),
        "robust_q_width_max": float(q_width_max),
        "robust_positive_q_only": bool(positive_q_only),
        "robust_f_floor": float(f_floor),
        "band_margin_factor": int(pl.BAND_MARGIN_FACTOR),
        "min_decades": float(pl.MIN_DECADES),
        "min_band_points": int(pl.MIN_BAND_POINTS),
        "band_rule_version": BAND_RULE_VERSION,
    }
    payload = {
        "config": config,
        "active_band": active_band,
        "prescribed_primary_band": primary_band,
        "prescribed_sensitivity_band": sensitivity_band,
    }
    serialized = json.dumps(
        _json_native(payload),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )
    config["config_hash"] = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return config


def with_cascade_reference(
    result: dict[str, Any], p: float, q_list: Any
) -> dict[str, Any]:
    """Return a result with cascade theory on the empirical finite q-grid.

    The empirical result and robust settings come from the shared result model;
    theoretical values use the existing engine functions.
    """
    q_values = np.asarray(q_list)
    _, theoretical_alpha, theoretical_f = mfdfa_engine.cascade_theoretical_spectrum(
        p, q_values
    )
    config = result["config"]
    (
        theoretical_alpha_min_robust,
        theoretical_alpha_max_robust,
        theoretical_width_robust,
        _,
        _,
    ) = mfdfa_engine.spectrum_width_robust(
        alpha=theoretical_alpha,
        f_alpha=theoretical_f,
        q_list=q_values,
        q_width_max=config["robust_q_width_max"],
        positive_q_only=config["robust_positive_q_only"],
        f_floor=config["robust_f_floor"],
    )
    (
        theoretical_alpha_min_raw,
        theoretical_alpha_max_raw,
        theoretical_width_raw,
        _,
        _,
    ) = mfdfa_engine.spectrum_stats(
        alpha=theoretical_alpha, f_alpha=theoretical_f
    )
    theoretical_asymptotic = mfdfa_engine.cascade_theoretical_width(p)

    def relative_error(empirical: Any, theoretical: Any) -> float | None:
        observed = _finite_float(empirical)
        reference = _finite_float(theoretical)
        if observed is None or reference is None or reference == 0.0:
            return None
        return float(abs(observed - reference) / reference * 100.0)

    enriched = dict(result)
    enriched["cascade_reference"] = {
        "p": float(p),
        "theoretical_delta_alpha_robust": _finite_float(
            theoretical_width_robust
        ),
        "theoretical_delta_alpha_raw": _finite_float(theoretical_width_raw),
        "theoretical_delta_alpha_asymptotic": _finite_float(
            theoretical_asymptotic
        ),
        "theoretical_alpha_min_robust": _finite_float(
            theoretical_alpha_min_robust
        ),
        "theoretical_alpha_max_robust": _finite_float(
            theoretical_alpha_max_robust
        ),
        "theoretical_alpha_min_raw": _finite_float(theoretical_alpha_min_raw),
        "theoretical_alpha_max_raw": _finite_float(theoretical_alpha_max_raw),
        "relative_error_robust_finite_pct": relative_error(
            result["delta_alpha_robust"], theoretical_width_robust
        ),
        "relative_error_raw_finite_pct": relative_error(
            result["delta_alpha_raw"], theoretical_width_raw
        ),
        "relative_error_robust_asymptotic_pct": relative_error(
            result["delta_alpha_robust"], theoretical_asymptotic
        ),
        "relative_error_raw_asymptotic_pct": relative_error(
            result["delta_alpha_raw"], theoretical_asymptotic
        ),
    }
    return enriched


def assemble_mfdfa_result(
    signal: Any,
    lag_mf: Any,
    dfa_mf: Any,
    q_list: Any,
    band_rule: dict[str, Any],
    band_mode: str,
    mfdfa_parameters: Any,
    fit_start: Any = None,
    fit_end: Any = None,
    q_width_max: float = 4,
    positive_q_only: bool = False,
    f_floor: float = 0.0,
) -> dict[str, Any]:
    """Assemble active and sensitivity results without running MF-DFA itself.

    ``mfdfa_parameters`` follows the engine tuple:
    ``(lag_start, lag_stop, lag_num, q_start, q_stop, q_num, order)``.
    ``fit_start``/``fit_end`` default to the prescribed primary band.
    """
    if band_mode not in (PRESCRIBED_BAND_MODE, MANUAL_BAND_MODE):
        raise ValueError(f"Ismeretlen sávmód: {band_mode}")

    lag = np.asarray(lag_mf)
    dfa = np.asarray(dfa_mf)
    q_values = np.asarray(q_list)
    start = int(band_rule["fit_start"] if fit_start is None else fit_start)
    end = int(
        band_rule["fit_end_primary"] if fit_end is None else fit_end
    )
    active_band = band_summary(lag, start, end)
    primary_band = band_summary(
        lag, band_rule["fit_start"], band_rule["fit_end_primary"]
    )
    sensitivity_band = band_summary(
        lag, band_rule["fit_start"], band_rule["fit_end_sensitivity"]
    )

    fit_geometry_ok = _fit_geometry_ok(lag, start, end)
    fit_valid = bool(
        fit_geometry_ok and pl.get_valid_fitting_range(dfa, start, end)
    )
    display = pl.mf_band_display_state(band_rule, start, end, fit_valid)
    rule_available = bool(display["rule_available"])

    if not rule_available:
        analysis_status = "invalid_band"
        exclusion_reason = "prescribed_band_rule_failed"
    elif not fit_valid:
        analysis_status = "invalid_fit"
        exclusion_reason = "invalid_fit_slice"
    elif band_mode == PRESCRIBED_BAND_MODE and display["confirmatory"]:
        analysis_status = "primary_prescribed"
        exclusion_reason = None
    else:
        analysis_status = "manual_exploratory"
        exclusion_reason = None

    qc = signal_qc(signal)
    qc.update({
        "n_quarter": int(qc["n_observations"] // 4),
        "s_min": _finite_float(band_rule["s_min"]),
        "start_ok": bool(band_rule["start_ok"]),
        "span_ok": bool(band_rule["span_ok"]),
    })
    config = _config_with_hash(
        mfdfa_parameters,
        lag,
        q_values,
        active_band,
        primary_band,
        sensitivity_band,
        q_width_max,
        positive_q_only,
        f_floor,
    )

    result: dict[str, Any] = {
        "analysis_status": analysis_status,
        "is_prespecified_band": int(band_mode == PRESCRIBED_BAND_MODE),
        "active_band_matches_primary": bool(display["active_is_primary"]),
        "primary_analysis_eligible": bool(display["confirmatory"]),
        "rule_available": rule_available,
        "fit_valid": fit_valid,
        "can_fit": bool(display["can_fit"]),
        "exclusion_reason": exclusion_reason,
        "qc": qc,
        "active_band": active_band,
        "prescribed_primary_band": primary_band,
        "prescribed_sensitivity_band": sensitivity_band,
        "sensitivity_status": "not_available",
        "sensitivity_band": sensitivity_band,
        "sensitivity_metrics": None,
        "delta_alpha_sensitivity_minus_primary": None,
        "config": config,
        "q_rows": [],
        **_empty_metrics(),
    }

    if display["can_fit"]:
        metrics, active_rows = _fit_metrics(
            "active",
            active_band,
            lag,
            dfa,
            q_values,
            q_width_max,
            positive_q_only,
            f_floor,
        )
        result.update(metrics)
        result["q_rows"].extend(active_rows)

    # Sensitivity is meaningful only for the valid prescribed primary analysis.
    if analysis_status == "primary_prescribed" and display["confirmatory"]:
        sensitivity_start = int(band_rule["fit_start"])
        sensitivity_end = int(band_rule["fit_end_sensitivity"])
        sensitivity_geometry_ok = _fit_geometry_ok(
            lag, sensitivity_start, sensitivity_end
        )
        if sensitivity_geometry_ok:
            sensitivity_valid = bool(
                pl.get_valid_fitting_range(
                    dfa, sensitivity_start, sensitivity_end
                )
            )
            if sensitivity_valid:
                sensitivity_metrics, sensitivity_rows = _fit_metrics(
                    "sensitivity",
                    sensitivity_band,
                    lag,
                    dfa,
                    q_values,
                    q_width_max,
                    positive_q_only,
                    f_floor,
                )
                result["sensitivity_status"] = "ok"
                result["sensitivity_metrics"] = sensitivity_metrics
                result["q_rows"].extend(sensitivity_rows)
                primary_width = result["delta_alpha_robust"]
                sensitivity_width = sensitivity_metrics["delta_alpha_robust"]
                if primary_width is not None and sensitivity_width is not None:
                    result["delta_alpha_sensitivity_minus_primary"] = float(
                        sensitivity_width - primary_width
                    )
            else:
                result["sensitivity_status"] = "invalid_fit"

    return result
