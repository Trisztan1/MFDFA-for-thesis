"""Sub-feature 2: result UI and identity metadata checks.

AppTest uses controlled positive F(q,s) arrays so the probes exercise UI/state
without re-running the MFDFA package or relying on participant data.
"""
import sys
from pathlib import Path
from typing import cast

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from streamlit.testing.v1 import AppTest  # noqa: E402
from validation._common import Check, engine, print_header  # noqa: E402
from utils import results as rr  # noqa: E402
from utils import results_ui as rui  # noqa: E402
from utils import pages_logic as pl  # noqa: E402

PAGE = Path(__file__).resolve().parent.parent / "pages" / "mf_dfa.py"


def fake_run_mfdfa(y, lag_start, lag_stop, lag_num, q_start, q_stop, q_num,
                   order, damage=False, empty_robust=False):
    lag = np.unique(np.logspace(lag_start, lag_stop, lag_num).astype(int))
    if empty_robust:
        q = np.array([0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
        dfa = np.column_stack([lag ** (-5 * qv) for qv in q])
    else:
        q = np.linspace(q_start, q_stop, q_num)
        q = q[(q < -0.1) | (q > 0.1)]
        dfa = np.column_stack([
            lag ** (0.65 + 0.02 * qv) for qv in q
        ])
    if damage and lag.size > 8:
        dfa[7:60, 0] = 0.0
    return lag, dfa, q


def run_app(n=714, generated=False, manual=False,
            sensitivity_unavailable=False, damage=False,
            empty_robust=False, manual_primary_equal=False,
            trigger_surrogate=False, n_surrogates=20,
            rerun_after_surrogate=False, change_after_surrogate=None):
    seen = {"assembled": [], "rendered": []}
    original_run = engine.run_mfdfa
    original_assemble = rr.assemble_mfdfa_result
    original_render = rui.render_results_panel
    original_ends = pl.band_end_indices

    def tracked_run(y, lag_start, lag_stop, lag_num, q_start, q_stop, q_num,
                    order):
        return fake_run_mfdfa(
            y, lag_start, lag_stop, lag_num, q_start, q_stop, q_num,
            order, damage=damage, empty_robust=empty_robust,
        )

    def tracked_assemble(*args, **kwargs):
        result = original_assemble(*args, **kwargs)
        seen["assembled"].append(result)
        return result

    def tracked_render(result):
        seen["rendered"].append(result)
        return original_render(result)

    def shortened_sensitivity(lag_mf, fit_start, fit_end_max_index):
        primary, _ = original_ends(lag_mf, fit_start, fit_end_max_index)
        return primary, int(fit_start)

    engine.run_mfdfa = tracked_run
    rr.assemble_mfdfa_result = tracked_assemble
    rui.render_results_panel = tracked_render
    if sensitivity_unavailable:
        pl.band_end_indices = shortened_sensitivity

    at = AppTest.from_file(str(PAGE))
    try:
        if not generated:
            at.session_state["database"] = {
                "series.csv": pd.DataFrame({
                    "distance": np.linspace(0.001, 0.02, n)
                })
            }
            at.session_state["selected_file"] = "series.csv"
            at.session_state["analysis_started"] = True
            at.session_state["surrogate_test_run"] = False
        at.run()
        if generated:
            at.toggle[0].set_value(True)
            at.run()
        if manual:
            at.radio[0].set_value("Kézi sáv")
            at.run()
            if not manual_primary_equal:
                for slider in at.slider:
                    if slider.label == "fit end (index)":
                        slider.set_value(cast(int, slider.value) - 1)
                        break
                at.run()
        if trigger_surrogate:
            for element in at.number_input:
                if element.label == "n_surrogates":
                    element.set_value(n_surrogates)
                    break
            else:
                raise AssertionError("n_surrogates widget not found")
            at.run()
            at.session_state["surrogate_test_run"] = True
            at.run()
        if rerun_after_surrogate:
            at.run()
        if change_after_surrogate is not None:
            change_after_surrogate(at)
            at.run()
    finally:
        engine.run_mfdfa = original_run
        rr.assemble_mfdfa_result = original_assemble
        rui.render_results_panel = original_render
        pl.band_end_indices = original_ends
    return at, seen


def subheaders(at):
    return [element.value for element in at.subheader]


def text_values(at):
    values = []
    for name in ("markdown", "caption", "info", "warning", "success", "error"):
        values.extend(str(element.value) for element in getattr(at, name, []))
    values.extend(str(table.value) for table in at.table)
    return values


def raises(fn) -> bool:
    try:
        fn()
    except ValueError:
        return True
    return False


def main() -> None:
    print_header("results_ui")
    c = Check("results_ui")

    # --- Identity validation ---
    identity = rui.validate_identity_metadata(" v.sz._12 ", "3", "advanced")
    c.ok("metadata: valid participant, puzzle, and group survive validation",
         identity == {
             "participant_id": "v.sz._12",
             "puzzle_order": 3,
             "group_label": "advanced",
         }, f"identity={identity}")
    c.ok("metadata: all canonical groups are accepted",
         all(rui.validate_group_label(group) == group
             for group in rui.GROUP_LABELS)
         and rui.GROUP_LABELS == ("amateur", "advanced", "master"))
    c.ok("metadata: participant format rejects invalid IDs",
         all(raises(lambda value=value: rui.validate_participant_id(value))
             for value in ("", "v.sz._0", "participant1", "v.sz._1x")))
    c.ok("metadata: puzzle order accepts only positive integers",
         rui.validate_puzzle_order(1) == 1
         and rui.validate_puzzle_order("9") == 9
         and all(raises(lambda value=value: rui.validate_puzzle_order(value))
                 for value in (0, -1, 1.5, "x", True)))
    c.ok("metadata: unknown group labels are rejected",
         all(raises(lambda value=value: rui.validate_group_label(value))
             for value in ("amatuer", "AMATEUR", "")))

    # --- Cascade theoretical reference uses the empirical finite q-grid ---
    q = np.linspace(-5, 5, 101)
    q = q[(q < -0.1) | (q > 0.1)]
    base = {
        "delta_alpha_robust": 1.0,
        "delta_alpha_raw": 1.2,
        "config": {
            "robust_q_width_max": 4,
            "robust_positive_q_only": False,
            "robust_f_floor": 0.0,
        },
    }
    enriched = rr.with_cascade_reference(base, 0.3, q)
    _, theory_alpha, theory_f = engine.cascade_theoretical_spectrum(0.3, q)
    theory_robust = engine.spectrum_width_robust(
        theory_alpha, theory_f, q, 4, False, 0.0
    )
    theory_raw = engine.spectrum_stats(theory_alpha, theory_f)
    reference = enriched["cascade_reference"]
    c.ok("cascade reference: finite-q widths match direct engine calls",
         np.isclose(reference["theoretical_delta_alpha_robust"],
                    theory_robust[2])
         and np.isclose(reference["theoretical_delta_alpha_raw"],
                        theory_raw[2]))
    c.ok("cascade reference: relative errors use empirical/theoretical widths",
         np.isclose(reference["relative_error_robust_finite_pct"],
                    abs(1.0 - theory_robust[2]) / theory_robust[2] * 100)
         and np.isclose(reference["relative_error_raw_finite_pct"],
                        abs(1.2 - theory_raw[2]) / theory_raw[2] * 100))

    # --- Upload: primary result and identity inputs ---
    at, seen = run_app()
    c.ok("AppTest upload: no uncaught exception", len(at.exception) == 0,
         str(at.exception))
    c.ok("AppTest upload: primary panel and metadata are visible",
         "Eredmények összefoglalója" in subheaders(at)
         and "Az elemzés azonosítói" in subheaders(at))
    rendered = seen["rendered"][-1]
    c.ok("AppTest upload: renderer receives the exact assembled object",
         rendered is seen["assembled"][-1]
         and rendered["analysis_status"] == "primary_prescribed"
         and rendered["signal_type"] == "upload"
         and rendered["identity"]["metadata_valid"])
    c.ok("AppTest upload: robust metric comes from the shared result",
         at.metric[0].value == f"{rendered['delta_alpha_robust']:.4f}",
         f"metric={at.metric[0].value}, result={rendered['delta_alpha_robust']}")
    c.ok("AppTest upload: shuffle panel starts in the not-run state",
         rendered["shuffle_status"] == "not_run"
         and any("még nem futott" in text for text in text_values(at)))

    # --- Manual band remains visibly exploratory ---
    at, seen = run_app(manual=True)
    rendered = seen["rendered"][-1]
    c.ok("AppTest manual: shared result is exploratory and not primary-eligible",
         rendered["analysis_status"] == "manual_exploratory"
         and not rendered["primary_analysis_eligible"]
         and not rendered["active_band_matches_primary"])
    c.ok("AppTest manual: exploratory warning is visible",
         any("Kézi (exploratory)" in element.value for element in at.warning))
    c.ok("AppTest manual: sensitivity is explained as manual-only, not primary-valid",
         any("Kézi módban nem készül érzékenységi elemzés" in element.value
             for element in at.info)
         and not any(
             "elsődleges eredmény ettől függetlenül érvényes marad"
             in element.value for element in at.info
         ))

    # --- Manual mode on unchanged primary indices must not claim another band ---
    at, seen = run_app(manual=True, manual_primary_equal=True)
    rendered = seen["rendered"][-1]
    c.ok("AppTest manual primary-equal: mode is exploratory but geometry is primary",
         rendered["analysis_status"] == "manual_exploratory"
         and rendered["active_band_matches_primary"]
         and rendered["primary_analysis_eligible"])
    c.ok("AppTest manual primary-equal: explanation matches primary geometry",
         any("geometriája megegyezik" in element.value
             for element in at.warning)
         and not any(
             "nem az előírt elsődleges sávon készült" in element.value
             for element in at.warning
         ))

    # --- Sensitivity unavailable does not suppress primary UI ---
    at, seen = run_app(sensitivity_unavailable=True)
    rendered = seen["rendered"][-1]
    c.ok("AppTest sensitivity unavailable: primary remains eligible and visible",
         rendered["sensitivity_status"] == "not_available"
         and rendered["primary_analysis_eligible"]
         and rendered["delta_alpha_robust"] is not None
         and "Eredmények összefoglalója" in subheaders(at))
    c.ok("AppTest sensitivity unavailable: status text is visible",
         any("érzékenységi sáv nem érhető el" in element.value
             for element in at.info))

    # --- Shuffle success, persistence, and stale invalidation ---
    at, seen = run_app(
        trigger_surrogate=True, n_surrogates=20,
        rerun_after_surrogate=True,
    )
    rendered = seen["rendered"][-1]
    c.ok("AppTest shuffle success: counts and status persist across a rerun",
         len(at.exception) == 0
         and rendered["shuffle_status"] == "success"
         and rendered["shuffle_n_requested"] == 20
         and rendered["shuffle_n_valid"] == 20
         and rendered["shuffle_k"] is not None
         and rendered["shuffle_p_value"] is not None
         and rendered["shuffle_band_matches_observed"] is True
         and rendered["shuffle_active_band"] == rendered["active_band"],
         f"status={rendered.get('shuffle_status')}")
    c.ok("AppTest shuffle success: null summary fields are finite and ordered",
         all(rendered.get(field) is not None for field in (
             "shuffle_mean", "shuffle_median", "shuffle_std",
             "shuffle_min", "shuffle_max",
             "shuffle_percentile_2_5", "shuffle_percentile_97_5",
         ))
         and rendered["shuffle_min"] <= rendered["shuffle_max"])
    c.ok("AppTest shuffle success: panel shows k/n and the reference interval",
         any("Keverés (shuffle)" in text for text in text_values(at))
         and any("2,5–97,5%" in text for text in text_values(at))
         and any("k / n" in text for text in text_values(at)))
    c.ok("AppTest shuffle success: legacy hardcoded 100-run text is absent",
         not any("100-szor" in text for text in text_values(at)))

    def change_seed(app):
        for element in app.number_input:
            if element.label == "surrogate_seed":
                element.set_value(1)
                return
        raise AssertionError("surrogate_seed widget not found")

    at, seen = run_app(
        trigger_surrogate=True, n_surrogates=20,
        change_after_surrogate=change_seed,
    )
    rendered = seen["rendered"][-1]
    c.ok("AppTest shuffle stale: changed seed invalidates the stored result",
         rendered["shuffle_status"] == "not_run"
         and rendered["shuffle_n_valid"] is None
         and any("érvénytelenítve" in text for text in text_values(at)),
         f"status={rendered.get('shuffle_status')}")

    at, seen = run_app(
        manual=True, trigger_surrogate=True, n_surrogates=20,
    )
    rendered = seen["rendered"][-1]
    c.ok("AppTest shuffle manual: success remains visibly exploratory",
         rendered["shuffle_status"] == "success"
         and rendered["analysis_status"] == "manual_exploratory"
         and any("kézi (exploratory) sávon" in text
                 for text in text_values(at)))

    at, seen = run_app(n=200, trigger_surrogate=True, n_surrogates=20)
    c.ok("AppTest shuffle invalid band: trigger stays not_run and warns",
         seen["rendered"] == []
         and any("nem fut ezen az illesztési sávon" in element.value
                 for element in at.warning)
         and at.session_state["mfdfa_shuffle_summary"] is None)

    # --- Invalid fit and failed prescribed band: no fitted result panel ---
    at, seen = run_app(damage=True)
    c.ok("AppTest invalid fit: no fitted result panel or spectrum summary",
         seen["assembled"][-1]["analysis_status"] == "invalid_fit"
         and seen["rendered"] == []
         and "Eredmények összefoglalója" not in subheaders(at)
         and "Spektrum statisztikák" not in subheaders(at))

    at, seen = run_app(n=200)
    c.ok("AppTest failed prescribed band: no fitted result panel or spectrum summary",
         seen["assembled"][-1]["analysis_status"] == "invalid_band"
         and seen["rendered"] == []
         and "Eredmények összefoglalója" not in subheaders(at)
         and "Spektrum statisztikák" not in subheaders(at))

    # --- Valid empty robust mask: safe rendering and surrogate warning ---
    at, seen = run_app(empty_robust=True)
    c.ok("AppTest empty robust mask: valid fit renders without TypeError",
         len(at.exception) == 0
         and seen["assembled"][-1]["robust_q_count"] == 0
         and seen["assembled"][-1]["delta_alpha_robust"] is None,
         str(at.exception))
    c.ok("AppTest empty robust mask: robust estimate stays empty",
         "Eredmények összefoglalója" in subheaders(at)
         and at.metric[0].value == "—",
         f"metric={at.metric[0].value}")
    at, seen = run_app(empty_robust=True, trigger_surrogate=True)
    rendered = seen["rendered"][-1]
    c.ok("AppTest empty robust mask: surrogate uses existing non-finite warning",
         len(at.exception) == 0
         and any(
             "robusztus spektrumszélesség nem véges" in element.value
             for element in at.warning
         ),
         str(at.exception))
    c.ok("AppTest empty robust mask: failed shuffle keeps counts/fields empty",
         rendered["shuffle_status"] == "failed"
         and rendered["shuffle_n_requested"] == 20
         and rendered["shuffle_n_valid"] is None
         and rendered["shuffle_failure_reason"] == "invalid_observed_width"
         and rendered["shuffle_mean"] is None
         and rendered["shuffle_p_value"] is None)
    c.ok("AppTest empty robust mask: failure reason is visible",
         any("sikertelen" in text for text in text_values(at)))

    # --- Cascade: primary panel and theoretical reference remain available ---
    at, seen = run_app(generated=True)
    rendered = seen["rendered"][-1]
    c.ok("AppTest cascade: primary result and cascade reference are rendered",
         rendered["analysis_status"] == "primary_prescribed"
         and rendered["signal_type"] == "cascade"
         and rendered["cascade_reference"] is not None
         and "Eredmények összefoglalója" in subheaders(at)
         and "Spektrum statisztikák" in subheaders(at))
    c.ok("AppTest cascade: theoretical reference section is visible",
         any("Binomiális kaszkád — elméleti referencia" in element.value
             for element in at.markdown))
    c.ok("AppTest cascade: upload-only shuffle panel is not rendered",
         rendered["shuffle_status"] == "not_run"
         and not any("Surrogate (shuffle) teszt" in text
                     for text in text_values(at)))

    c.finish()


if __name__ == "__main__":
    main()
