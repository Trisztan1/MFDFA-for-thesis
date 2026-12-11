"""Pure staged MF-DFA pipeline shared by the interactive page and the batch.

The staged API separates the one expensive computation (``run_mfdfa``) from
the band-dependent assembly. It never calls Streamlit or any plotting
function, so the validation harness can exercise it headless.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from utils import pages_logic as pl
from utils import results as rr

import mfdfa_engine


@dataclass(frozen=True)
class PreparedAnalysis:
    """The one-run MF-DFA output plus its prescribed-band summary."""

    signal: Any
    mfdfa_parameters: Any
    lag_mf: Any
    dfa_mf: Any
    q_list: Any
    longest_run: int
    band_rule: dict[str, Any]


def _validated_parameters(mfdfa_parameters: Any) -> tuple[Any, ...]:
    try:
        parameters = tuple(mfdfa_parameters)
    except TypeError:
        raise ValueError("Az MF-DFA paraméterek érvénytelenek.") from None
    if len(parameters) != 7:
        raise ValueError("Az MF-DFA paraméterek érvénytelenek.")
    return parameters


def prepare_analysis(
    signal: Any, mfdfa_parameters: Any
) -> PreparedAnalysis:
    """Run MF-DFA once and return the arrays, run length, and band rule."""
    parameters = _validated_parameters(mfdfa_parameters)
    lag_mf, dfa_mf, q_list = mfdfa_engine.run_mfdfa(signal, *parameters)
    longest_run = pl.longest_const_run(signal)
    band_rule = pl.mf_band_rule(lag_mf, longest_run, len(signal))
    return PreparedAnalysis(
        signal=signal,
        mfdfa_parameters=parameters,
        lag_mf=lag_mf,
        dfa_mf=dfa_mf,
        q_list=q_list,
        longest_run=longest_run,
        band_rule=band_rule,
    )


def assemble_analysis(
    prepared: PreparedAnalysis,
    band_mode: str,
    fit_start: Any = None,
    fit_end: Any = None,
    q_width_max: float = 4,
    positive_q_only: bool = False,
    f_floor: float = 0.0,
) -> dict[str, Any]:
    """Assemble the shared result without running MF-DFA again."""
    return rr.assemble_mfdfa_result(
        signal=prepared.signal,
        lag_mf=prepared.lag_mf,
        dfa_mf=prepared.dfa_mf,
        q_list=prepared.q_list,
        band_rule=prepared.band_rule,
        band_mode=band_mode,
        mfdfa_parameters=prepared.mfdfa_parameters,
        fit_start=fit_start,
        fit_end=fit_end,
        q_width_max=q_width_max,
        positive_q_only=positive_q_only,
        f_floor=f_floor,
    )


def analyze_signal(
    signal: Any,
    mfdfa_parameters: Any,
    *,
    fit_start: Any = None,
    fit_end: Any = None,
    q_width_max: float = 4,
    positive_q_only: bool = False,
    f_floor: float = 0.0,
) -> tuple[Any, Any, Any, dict[str, Any]]:
    """Run the prescribed-band pipeline and return the batch-facing shape."""
    prepared = prepare_analysis(signal, mfdfa_parameters)
    result = assemble_analysis(
        prepared,
        rr.PRESCRIBED_BAND_MODE,
        fit_start=fit_start,
        fit_end=fit_end,
        q_width_max=q_width_max,
        positive_q_only=positive_q_only,
        f_floor=f_floor,
    )
    return prepared.lag_mf, prepared.dfa_mf, prepared.q_list, result
