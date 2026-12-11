"""Sub-features 2-4: result UI, shuffle lifecycle, and saved snapshots.

AppTest uses controlled positive F(q,s) arrays so the probes exercise UI/state
without re-running the MFDFA package or relying on participant data.
"""
import re
import sys
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from streamlit.testing.v1 import AppTest  # noqa: E402
from pages import mf_dfa as mf_dfa_page  # noqa: E402
from validation._common import Check, engine, print_header  # noqa: E402
from utils import csv_export as ce  # noqa: E402
from utils import results as rr  # noqa: E402
from utils import results_ui as rui  # noqa: E402
from utils import pages_logic as pl  # noqa: E402

PAGE = Path(__file__).resolve().parent.parent / "pages" / "mf_dfa.py"


def save_buttons(at):
    return [
        button for button in at.button
        if button.label in ("Eredmény mentése", "Hibás sáv mentése")
    ]


def click_save(at):
    buttons = save_buttons(at)
    if not buttons:
        raise AssertionError("save button not found")
    button = buttons[0]
    if button.disabled:
        raise AssertionError("save button is disabled")
    button.click().run()


def select_hardness(at, value="easy"):
    for element in at.selectbox:
        if element.label == "Feladvány nehézsége":
            element.set_value(value)
            return
    raise AssertionError("hardness selectbox not found")


def export_buttons(at):
    return list(at.get("download_button"))


def export_caption(at) -> str:
    for element in at.caption:
        text = str(element.value)
        if "Export azonosító" in text:
            return text
    return ""


_EXPORT_PAIR_RE = re.compile(
    r"mfdfa_manual_(summary|q_values)_([0-9]{8}T[0-9]{6}Z)\.csv"
)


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
            rerun_after_surrogate=False, change_after_surrogate=None,
            invalid_metadata=False, save_result=False, save_count=1,
            rerun_after_save=False, change_after_save=None,
            save_again=False, upload_sha256="a" * 64,
            surrogate_before_save=None):
    seen: dict[str, Any] = {"assembled": [], "rendered": [], "run_calls": 0}
    original_run = engine.run_mfdfa
    original_assemble = rr.assemble_mfdfa_result
    original_render = rui.render_results_panel
    original_ends = pl.band_end_indices

    def tracked_run(y, lag_start, lag_stop, lag_num, q_start, q_stop, q_num,
                    order):
        seen["run_calls"] += 1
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
            at.session_state[pl.UPLOAD_METADATA_KEY] = {
                "series.csv": {"input_file_sha256": upload_sha256}
            }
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
        if invalid_metadata and not generated:
            for element in at.text_input:
                if element.label == "Vizsgálati személy azonosítója":
                    element.set_value("érvénytelen")
                    break
            else:
                raise AssertionError("participant text input not found")
            at.run()
        if surrogate_before_save is not None and not generated:
            desired_n, desired_seed = surrogate_before_save
            found_n = False
            found_seed = False
            for element in at.number_input:
                if element.label == "n_surrogates":
                    element.set_value(desired_n)
                    found_n = True
                elif element.label == "surrogate_seed":
                    element.set_value(desired_seed)
                    found_seed = True
            if not (found_n and found_seed):
                raise AssertionError("surrogate parameter widgets not found")
            at.run()
        if save_result:
            if not generated:
                select_hardness(at)
                at.run()
            for _ in range(save_count):
                click_save(at)
            if rerun_after_save:
                at.run()
            if change_after_save is not None:
                change_after_save(at)
                at.run()
                if save_again:
                    if not generated:
                        select_hardness(at)
                        at.run()
                    click_save(at)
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
    c.ok("AppTest pipeline: one run_mfdfa call per upload rerun",
         seen["run_calls"] == 1)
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
    c.ok("AppTest export: no downloads before a save",
         not export_buttons(at)
         and "CSV letöltése" not in subheaders(at))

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
    c.ok("AppTest pipeline: one run_mfdfa call per cascade rerun",
         seen["run_calls"] == 1)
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

    # --- Sub-feature 4: explicit snapshots and saved-results table ---
    captured_downloads = []
    original_download_button = rui.st.download_button

    def capture_download(label, **kwargs):
        captured_downloads.append({
            "label": label,
            "data": kwargs.get("data"),
            "file_name": kwargs.get("file_name"),
            "mime": kwargs.get("mime"),
            "key": kwargs.get("key"),
            "on_click": kwargs.get("on_click"),
        })
        return original_download_button(label, **kwargs)

    setattr(rui.st, "download_button", capture_download)
    try:
        at, seen = run_app(save_result=True, rerun_after_save=True)
    finally:
        setattr(rui.st, "download_button", original_download_button)
    saved = at.session_state[rui.MANUAL_RESULTS_KEY]
    snapshot = saved[0]
    c.ok("AppTest snapshot: explicit save persists one upload record",
         len(saved) == 1
         and snapshot["schema_version"] == "2"
         and snapshot["puzzle_hardness"] == "easy"
         and snapshot["signal_type"] == "upload"
         and snapshot["source_file"] == "series.csv"
         and snapshot["input_file_sha256"] == "a" * 64
         and snapshot["analysis_result"]["analysis_status"]
         == "primary_prescribed",
         f"saved={len(saved)}")
    c.ok("AppTest snapshot: upload identity and result payload are retained",
         snapshot["participant_id"] == "v.sz._1"
         and snapshot["puzzle_order"] == 1
         and snapshot["group_label"] == "amateur"
         and snapshot["config_hash"]
         == snapshot["analysis_result"]["config"]["config_hash"]
         and bool(snapshot["analysis_result"]["q_rows"]))
    c.ok("AppTest snapshot: provenance is attached",
         (snapshot["app_revision"] == "unknown"
          or len(snapshot["app_revision"]) == 40)
         and {"python", "mfdfa", "numpy", "pandas", "streamlit"}
         == set(snapshot["software_versions"])
         and snapshot["display_sampling_rate_hz"] == 150.0)
    c.ok("AppTest snapshot: saved-results table is visible",
         "Mentett eredmények" in subheaders(at)
         and any("series.csv" in text for text in text_values(at)))
    c.ok("AppTest snapshot: pre-run surrogate selection is retained separately",
         snapshot["surrogate_binding"]["n_surrogates"] == 100
         and snapshot["surrogate_binding"]["seed"] == 0
         and snapshot["analysis_result"]["shuffle_status"] == "not_run"
         and snapshot["analysis_result"]["shuffle_n_requested"] is None
         and snapshot["analysis_result"]["shuffle_seed"] is None
         and snapshot["analysis_result"]["shuffle_binding"] is None)
    buttons = export_buttons(at)
    c.ok("AppTest export: save action exposes two CSV downloads",
         "CSV letöltése" in subheaders(at)
         and len(buttons) == 2
         and {button.proto.label for button in buttons}
         == {"Összefoglaló (CSV)", "q-értékek (CSV)"}
         and all(button.proto.ignore_rerun for button in buttons)
         and all(button.proto.url.endswith(".csv") for button in buttons),
         f"buttons={len(buttons)}")
    caption = export_caption(at)
    pairs = _EXPORT_PAIR_RE.findall(caption)
    c.ok("AppTest export: caption shows a shared summary/q filename pair",
         len(pairs) == 2
         and {kind for kind, _ in pairs} == {"summary", "q_values"}
         and len({stamp for _, stamp in pairs}) == 1,
         caption)
    expected_q_count = len(snapshot["analysis_result"]["q_rows"])
    c.ok("AppTest export: summary and q row counts are visible",
         any(
             f"Összefoglaló: 1 sor; q-értékek: {expected_q_count} sor."
             in text
             for text in text_values(at)
         ),
         f"q_rows={expected_q_count}")
    captured_by_key = {
        str(item["key"]): item for item in captured_downloads
    }
    summary_capture = captured_by_key.get("mfdfa_download_summary")
    q_capture = captured_by_key.get("mfdfa_download_q_values")
    export_id = ""
    if summary_capture is not None and isinstance(
        summary_capture["file_name"], str
    ):
        export_id = summary_capture["file_name"][
            len("mfdfa_manual_summary_"):-len(".csv")
        ]
    expected_bundle = (
        ce.build_export_bundle(
            saved, export_id=export_id, filename_prefix="manual_"
        )
        if export_id else None
    )
    c.ok("AppTest export: UI passes the exact bundle bytes and filenames",
         summary_capture is not None
         and q_capture is not None
         and expected_bundle is not None
         and summary_capture["data"] == expected_bundle.summary_csv
         and q_capture["data"] == expected_bundle.q_values_csv
         and summary_capture["file_name"]
         == expected_bundle.summary_filename
         and q_capture["file_name"] == expected_bundle.q_values_filename
         and summary_capture["mime"] == "text/csv"
         and q_capture["mime"] == "text/csv"
         and summary_capture["on_click"] == "ignore"
         and q_capture["on_click"] == "ignore"
         and summary_capture["label"] == "Összefoglaló (CSV)"
         and q_capture["label"] == "q-értékek (CSV)")

    at, seen = run_app(
        save_result=True,
        surrogate_before_save=(37, 9),
    )
    saved = at.session_state[rui.MANUAL_RESULTS_KEY]
    c.ok("AppTest snapshot: non-default pre-run surrogate parameters persist",
         len(saved) == 1
         and saved[0]["surrogate_binding"]["n_surrogates"] == 37
         and saved[0]["surrogate_binding"]["seed"] == 9
         and saved[0]["analysis_result"]["shuffle_status"] == "not_run"
         and saved[0]["analysis_result"]["shuffle_n_requested"] is None
         and saved[0]["analysis_result"]["shuffle_seed"] is None)

    at, seen = run_app(
        trigger_surrogate=True,
        n_surrogates=20,
        save_result=True,
    )
    saved = at.session_state[rui.MANUAL_RESULTS_KEY]
    c.ok("AppTest snapshot: successful shuffle provenance is retained",
         len(saved) == 1
         and saved[0]["analysis_result"]["shuffle_status"] == "success"
         and saved[0]["surrogate_binding"]["n_surrogates"] == 20
         and saved[0]["surrogate_binding"]["seed"] == 0
         and saved[0]["analysis_result"]["shuffle_binding"]
         == saved[0]["surrogate_binding"])

    at, seen = run_app(
        save_result=True,
        save_count=2,
        surrogate_before_save=(37, 9),
    )
    saved = at.session_state[rui.MANUAL_RESULTS_KEY]
    c.ok("AppTest snapshot: repeated save is idempotent",
         len(saved) == 1
         and saved[0]["surrogate_binding"]["n_surrogates"] == 37
         and any("már mentve van" in text for text in text_values(at)))

    def change_q_start(app):
        for element in app.number_input:
            if element.label == "q_start":
                element.set_value(-4.5)
                return
        raise AssertionError("q_start widget not found")

    at, seen = run_app(
        save_result=True,
        change_after_save=change_q_start,
        save_again=True,
    )
    saved = at.session_state[rui.MANUAL_RESULTS_KEY]
    c.ok("AppTest snapshot: changed configuration creates a new result",
         len(saved) == 2
         and saved[0]["config_hash"] != saved[1]["config_hash"])
    c.ok("AppTest snapshot: manual collection has no mixed-config warning",
         not any("config_hash" in element.value for element in at.warning))
    expected_q_count = sum(
        len(item["analysis_result"]["q_rows"]) for item in saved
    )
    c.ok("AppTest export: two saved results are counted",
         any(
             f"Összefoglaló: 2 sor; q-értékek: {expected_q_count} sor."
             in text
             for text in text_values(at)
         ),
         f"q_rows={expected_q_count}")

    at, seen = run_app(
        save_result=True,
        change_after_save=change_q_start,
    )
    saved = at.session_state[rui.MANUAL_RESULTS_KEY]
    c.ok("AppTest snapshot: later configuration change cannot alter saved row",
         len(saved) == 1
         and saved[0]["analysis_result"]["config"]["q_start"] == -5.0
         and seen["rendered"][-1]["config"]["q_start"] == -4.5)

    def change_file(app):
        app.session_state["database"]["series2.csv"] = pd.DataFrame({
            "distance": np.linspace(0.002, 0.03, 714)
        })
        app.session_state["selected_file"] = "series2.csv"
        app.session_state[pl.UPLOAD_METADATA_KEY]["series2.csv"] = {
            "input_file_sha256": "b" * 64
        }
        app.session_state["analysis_started"] = True

    at, seen = run_app(
        save_result=True,
        change_after_save=change_file,
        save_again=True,
    )
    saved = at.session_state[rui.MANUAL_RESULTS_KEY]
    c.ok("AppTest snapshot: changing files preserves old rows and saves new ones",
         len(saved) == 2
         and saved[0]["source_file"] == "series.csv"
         and saved[1]["source_file"] == "series2.csv")

    at, seen = run_app(invalid_metadata=True)
    buttons = save_buttons(at)
    c.ok("AppTest snapshot: invalid upload metadata disables saving",
         len(buttons) == 1
         and buttons[0].disabled
         and at.session_state[rui.MANUAL_RESULTS_KEY] == [])

    at, seen = run_app(
        n=200,
        save_result=True,
        surrogate_before_save=(31, 7),
    )
    saved = at.session_state[rui.MANUAL_RESULTS_KEY]
    c.ok("AppTest snapshot: failed-band save keeps empty estimates",
         len(saved) == 1
         and saved[0]["analysis_status"] == "invalid_band"
         and saved[0]["input_file_sha256"] == "a" * 64
         and saved[0]["participant_id"] == "v.sz._1"
         and saved[0]["surrogate_binding"]["n_surrogates"] == 31
         and saved[0]["surrogate_binding"]["seed"] == 7
         and saved[0]["analysis_result"]["q_rows"] == []
         and saved[0]["analysis_result"]["delta_alpha_robust"] is None
         and saved[0]["analysis_result"]["shuffle_status"] == "not_run"
         and saved[0]["analysis_result"]["shuffle_n_requested"] is None
         and saved[0]["analysis_result"]["shuffle_seed"] is None)
    buttons = export_buttons(at)
    c.ok("AppTest export: invalid-band save remains exportable",
         len(buttons) == 2
         and any("q-értékek: 0 sor" in text for text in text_values(at))
         and any("nem tartozik exportálható q-érték sor" in text
                 for text in text_values(at)),
         f"buttons={len(buttons)}")

    at, seen = run_app(generated=True, save_result=True)
    saved = at.session_state[rui.MANUAL_RESULTS_KEY]
    c.ok("AppTest snapshot: cascade save records generation provenance",
         len(saved) == 1
         and saved[0]["signal_type"] == "cascade"
         and saved[0]["source_file"] is None
         and saved[0]["input_file_sha256"] is None
         and saved[0]["n_levels"] == 14
         and saved[0]["split_p"] == 0.25
         and saved[0]["generation_seed"] == 0
         and saved[0]["participant_id"] is None
         and saved[0]["surrogate_binding"] is None)
    c.ok("AppTest export: cascade save remains exportable",
         len(export_buttons(at)) == 2
         and any("Összefoglaló: 1 sor" in text for text in text_values(at)))

    def change_seed_after_surrogate(app):
        for element in app.number_input:
            if element.label == "surrogate_seed":
                element.set_value(1)
                return
        raise AssertionError("surrogate_seed widget not found")

    at, seen = run_app(
        trigger_surrogate=True,
        n_surrogates=20,
        change_after_surrogate=change_seed_after_surrogate,
        save_result=True,
    )
    saved = at.session_state[rui.MANUAL_RESULTS_KEY]
    c.ok("AppTest snapshot: stale shuffle summary is not attached",
         len(saved) == 1
         and saved[0]["analysis_result"]["shuffle_status"] == "not_run"
         and saved[0]["surrogate_binding"]["n_surrogates"] == 20
         and saved[0]["surrogate_binding"]["seed"] == 1
         and saved[0]["analysis_result"]["shuffle_n_requested"] is None
         and saved[0]["analysis_result"]["shuffle_seed"] is None)

    at = AppTest.from_file(str(PAGE))
    at.session_state[rui.MANUAL_RESULTS_KEY] = [{"result_id": "res_bad"}]
    at.run()
    c.ok("AppTest export: malformed snapshot fails gracefully",
         len(at.exception) == 0
         and any("Az export nem készíthető el" in element.value
                 for element in at.error)
         and not export_buttons(at),
         str(at.exception))

    # --- manual hardness dropdown ---
    at, seen = run_app()
    hardness = next(
        element for element in at.selectbox
        if element.label == "Feladvány nehézsége"
    )
    buttons = save_buttons(at)
    c.ok("hardness: starts empty and disables saving",
         hardness.value is None
         and len(buttons) == 1 and buttons[0].disabled)
    c.ok("hardness: reference caption is non-binding",
         any("javasolt nehézség: easy" in str(element.value)
             for element in at.caption))
    select_hardness(at, "medium")
    at.run()
    buttons = save_buttons(at)
    hardness = next(
        element for element in at.selectbox
        if element.label == "Feladvány nehézsége"
    )
    c.ok("hardness: choosing a value enables saving",
         hardness.value == "medium"
         and len(buttons) == 1 and not buttons[0].disabled)

    at, seen = run_app(save_result=True)
    saved = at.session_state[rui.MANUAL_RESULTS_KEY]
    c.ok("hardness: manual snapshot stores the explicit value",
         len(saved) == 1 and saved[0]["puzzle_hardness"] == "easy")
    c.ok("AppTest manual table: hardness column is visible",
         any("Nehézség" in str(frame.value.columns.tolist())
             for frame in at.dataframe))
    change_file(at)
    at.run()
    hardness = next(
        element for element in at.selectbox
        if element.label == "Feladvány nehézsége"
    )
    buttons = save_buttons(at)
    c.ok("hardness: a new file resets the selection and disables saving",
         hardness.value is None
         and len(buttons) == 1 and buttons[0].disabled)

    # --- manual clear action ---
    at, seen = run_app(save_result=True)
    at.session_state[rui.THESIS_RESULTS_KEY] = [
        at.session_state[rui.MANUAL_RESULTS_KEY][0]
    ]
    at.run()
    clear_checkbox = next(
        checkbox for checkbox in at.checkbox
        if checkbox.label == "Megerősítem a teljes kézi gyűjtemény törlését"
    )
    clear_checkbox.check().run()
    clear_button = next(
        button for button in at.button
        if button.label == "Kézi gyűjtemény törlése"
    )
    c.ok("AppTest manual clear: button is enabled after confirmation",
         not clear_button.disabled)
    clear_button.click().run()
    c.ok("AppTest manual clear: removes only the manual collection",
         at.session_state[rui.MANUAL_RESULTS_KEY] == []
         and at.session_state[rui.THESIS_RESULTS_KEY] != []
         and at.session_state["database"] != {}
         and at.session_state[
             mf_dfa_page.MANUAL_CLEAR_CONFIRM_KEY
         ] is False)
    c.ok("AppTest manual clear: download section is hidden",
         "CSV letöltése" not in subheaders(at))

    c.finish()


if __name__ == "__main__":
    main()
