"""Streamlit rendering and identity validation for MF-DFA result snapshots."""
from __future__ import annotations

import copy
import re
from typing import Any, Callable

import numpy as np
import pandas as pd
import streamlit as st

from utils import csv_export
from utils import snapshots as snapshots


GROUP_LABELS = ("amateur", "advanced", "master")
_PARTICIPANT_RE = re.compile(r"v\.sz\._[1-9][0-9]*$")
_PUZZLE_RE = re.compile(r"[1-9][0-9]*$")
_SIGNAL_TYPE_LABELS = {"upload": "feltöltés", "cascade": "kaszkád"}
_RESULT_STATUS_LABELS = {
    "primary_prescribed": "előírt elsődleges",
    "manual_exploratory": "kézi (exploratory)",
    "invalid_band": "érvénytelen sáv",
    "invalid_fit": "érvénytelen illesztés",
}

SHUFFLE_STATE_KEY = "mfdfa_shuffle_summary"
SHUFFLE_NOTICE_KEY = "mfdfa_shuffle_notice"
THESIS_RESULTS_KEY = "mfdfa_saved_results"
SAVED_RESULTS_KEY = THESIS_RESULTS_KEY  # backward-compatible alias
MANUAL_RESULTS_KEY = "mfdfa_manual_results"
MANUAL_HARDNESS_KEY = "mfdfa_manual_puzzle_hardness"
MANUAL_HARDNESS_FILE_KEY = "mfdfa_manual_hardness_file"
SHUFFLE_STALE_NOTICE = (
    "A korábbi surrogate eredmény a beállítások változása miatt "
    "érvénytelenítve lett."
)


def validate_participant_id(value: Any) -> str:
    text = str(value).strip()
    if not _PARTICIPANT_RE.fullmatch(text):
        raise ValueError(
            "A vizsgálati személy azonosítója v.sz._<pozitív egész> formátumú "
            "legyen, például v.sz._1."
        )
    return text


def validate_puzzle_order(value: Any) -> int:
    if isinstance(value, (bool, np.bool_)):
        raise ValueError("A feladvány sorozatszáma pozitív egész legyen.")
    if isinstance(value, (int, np.integer)):
        order = int(value)
        if order > 0:
            return order
    elif _PUZZLE_RE.fullmatch(str(value).strip()):
        return int(str(value).strip())
    raise ValueError("A feladvány sorozatszáma pozitív egész legyen.")


def validate_group_label(value: Any) -> str:
    text = str(value)
    if text not in GROUP_LABELS:
        raise ValueError(
            "A csoport értéke amateur, advanced vagy master lehet."
        )
    return text


def validate_identity_metadata(
    participant_id: Any, puzzle_order: Any, group_label: Any
) -> dict[str, Any]:
    return {
        "participant_id": validate_participant_id(participant_id),
        "puzzle_order": validate_puzzle_order(puzzle_order),
        "group_label": validate_group_label(group_label),
    }


def metadata_inputs() -> tuple[dict[str, Any], str | None]:
    """Collect uploaded-result identity and the explicit manual hardness."""
    st.subheader("Az elemzés azonosítói")
    participant_col, puzzle_col, group_col = st.columns(3)
    with participant_col:
        participant_id = st.text_input(
            "Vizsgálati személy azonosítója",
            value="v.sz._1",
            key="mfdfa_participant_id",
            help="Formátum: v.sz._<pozitív egész>, például v.sz._1.",
        )
    with puzzle_col:
        puzzle_order = st.number_input(
            "Feladvány sorozatszáma",
            min_value=1,
            step=1,
            value=1,
            key="mfdfa_puzzle_order",
            help="A feladványok időrendi sorozatszáma, nem feltétlenül a külső feladvány-azonosító.",
        )
    with group_col:
        group_label = st.selectbox(
            "Csoport",
            options=GROUP_LABELS,
            key="mfdfa_group_label",
        )

    selected_file = st.session_state.get("selected_file")
    if st.session_state.get(MANUAL_HARDNESS_FILE_KEY) != selected_file:
        st.session_state[MANUAL_HARDNESS_FILE_KEY] = selected_file
        st.session_state[MANUAL_HARDNESS_KEY] = None

    hardness = st.selectbox(
        "Feladvány nehézsége",
        options=snapshots.PUZZLE_HARDNESS_LABELS,
        index=None,
        placeholder="Válassz nehézséget",
        key=MANUAL_HARDNESS_KEY,
        help=(
            "A kézi gyűjteményben a nehézséget kifejezetten ki kell "
            "választani; a feladványsorszám csak javaslatot ad."
        ),
    )
    implied = snapshots.puzzle_hardness(puzzle_order)
    if implied is not None:
        st.caption(
            f"A feladványsorszám alapján javasolt nehézség: {implied}. "
            "A kiválasztás ettől független."
        )

    try:
        identity = validate_identity_metadata(
            participant_id, puzzle_order, group_label
        )
    except ValueError as exc:
        st.error(str(exc))
        return (
            {"signal_type": "upload", "metadata_valid": False},
            hardness,
        )
    return (
        {
            **identity,
            "signal_type": "upload",
            "metadata_valid": True,
        },
        hardness,
    )


def initialize_shuffle_state() -> None:
    """Initialize persistent shuffle state without clearing existing results."""
    st.session_state.setdefault(SHUFFLE_STATE_KEY, None)
    st.session_state.setdefault(SHUFFLE_NOTICE_KEY, None)


def get_shuffle_summary() -> dict[str, Any] | None:
    value = st.session_state.get(SHUFFLE_STATE_KEY)
    return value if isinstance(value, dict) else None


def set_shuffle_summary(summary: dict[str, Any]) -> None:
    st.session_state[SHUFFLE_STATE_KEY] = summary
    st.session_state[SHUFFLE_NOTICE_KEY] = None


def clear_shuffle_summary(notice: str | None = None) -> None:
    st.session_state[SHUFFLE_STATE_KEY] = None
    st.session_state[SHUFFLE_NOTICE_KEY] = notice


def pop_shuffle_notice() -> str | None:
    notice = st.session_state.get(SHUFFLE_NOTICE_KEY)
    st.session_state[SHUFFLE_NOTICE_KEY] = None
    return notice if isinstance(notice, str) else None


def initialize_results_state(key: str = THESIS_RESULTS_KEY) -> None:
    saved = st.session_state.setdefault(key, [])
    if not isinstance(saved, list):
        st.session_state[key] = []


def initialize_saved_results_state() -> None:
    """Initialize the thesis collection (batch-owned)."""
    initialize_results_state(THESIS_RESULTS_KEY)


def initialize_manual_results_state() -> None:
    """Initialize the manual collection (MF-DFA page-owned)."""
    initialize_results_state(MANUAL_RESULTS_KEY)


def get_results(key: str = THESIS_RESULTS_KEY) -> list[dict[str, Any]]:
    saved = st.session_state.get(key)
    return saved if isinstance(saved, list) else []


def get_saved_results() -> list[dict[str, Any]]:
    """Return the thesis collection (backward-compatible name)."""
    return get_results(THESIS_RESULTS_KEY)


def append_result(
    snapshot: dict[str, Any], key: str = THESIS_RESULTS_KEY
) -> tuple[bool, str]:
    saved = st.session_state.setdefault(key, [])
    if not isinstance(saved, list):
        saved = []
        st.session_state[key] = saved

    if snapshots.is_duplicate_snapshot(snapshot, saved):
        existing = next(
            (
                item for item in saved
                if item.get("snapshot_key") == snapshot.get("snapshot_key")
            ),
            {},
        )
        return False, str(existing.get("result_id") or "")

    saved.append(copy.deepcopy(snapshot))
    return True, str(snapshot.get("result_id") or "")


def append_saved_result(snapshot: dict[str, Any]) -> tuple[bool, str]:
    """Append to the thesis collection (backward-compatible name)."""
    return append_result(snapshot, THESIS_RESULTS_KEY)


def render_save_action(
    build_snapshot: Callable[[], dict[str, Any]],
    *,
    disabled: bool,
    label: str,
    key: str,
    disabled_reason: str | None = None,
    results_key: str = THESIS_RESULTS_KEY,
) -> None:
    if disabled and disabled_reason:
        st.caption(disabled_reason)
    if st.button(label, key=key, disabled=disabled):
        try:
            snapshot = build_snapshot()
        except ValueError as exc:
            st.error(str(exc))
            return
        added, result_id = append_result(snapshot, results_key)
        if added:
            st.success(f"Eredmény mentve: {result_id}")
        else:
            st.info(f"Ez az eredmény már mentve van: {result_id}")


def render_saved_results(
    saved: list[dict[str, Any]] | None = None,
    *,
    results_key: str = THESIS_RESULTS_KEY,
    title: str = "Mentett eredmények",
    show_participant_breakdown: bool = False,
    show_mixed_config_warning: bool = True,
) -> None:
    if saved is None:
        saved = get_results(results_key)
    if not saved:
        return

    st.subheader(title)
    rows = []
    for snapshot in saved:
        analysis = snapshot.get("analysis_result")
        if not isinstance(analysis, dict):
            analysis = {}
        puzzle = snapshot.get("puzzle_order")
        hardness = snapshot.get("puzzle_hardness")
        config_hash = str(snapshot.get("config_hash") or "")
        signal_type = str(snapshot.get("signal_type") or "")
        analysis_status = str(snapshot.get("analysis_status") or "")
        rows.append({
            "Azonosító": str(snapshot.get("result_id") or "")[:12],
            "Létrehozva (UTC)": snapshot.get("created_at_utc") or "",
            "Forrás": snapshot.get("source_file") or "—",
            "Típus": _SIGNAL_TYPE_LABELS.get(signal_type, signal_type or "—"),
            "Vizsgálati személy": snapshot.get("participant_id") or "—",
            "Feladvány": str(puzzle) if puzzle is not None else "—",
            "Nehézség": hardness if hardness else "—",
            "Csoport": snapshot.get("group_label") or "—",
            "Állapot": _RESULT_STATUS_LABELS.get(
                analysis_status, analysis_status or "—"
            ),
            "Elsődleges": (
                "igen" if snapshot.get("primary_analysis_eligible") else "nem"
            ),
            "Konfiguráció": config_hash[:12] if config_hash else "—",
            "Surrogate": _shuffle_status_label(
                str(analysis.get("shuffle_status") or "not_run")
            ),
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True)
    st.caption(f"Összes mentett eredmény: {len(saved)}")

    if show_participant_breakdown:
        participant_counts: dict[str, int] = {}
        for snapshot in saved:
            participant = str(snapshot.get("participant_id") or "—")
            participant_counts[participant] = (
                participant_counts.get(participant, 0) + 1
            )
        st.dataframe(
            pd.DataFrame([
                {
                    "Vizsgálati személy": participant,
                    "Mentett eredmények": count,
                }
                for participant, count in participant_counts.items()
            ]),
            hide_index=True,
        )

    if show_mixed_config_warning:
        legacy = [
            snapshot for snapshot in saved
            if str(snapshot.get("schema_version"))
            != snapshots.SNAPSHOT_SCHEMA_VERSION
        ]
        if legacy:
            st.warning(
                "A szakdolgozati gyűjtemény régi sémájú pillanatképet "
                "tartalmaz; a batch nem futtatható, amíg a gyűjteményt nem "
                "törlöd."
            )
        fingerprints = snapshots.primary_protocol_fingerprints(saved)
        if len(fingerprints) > 1:
            st.warning(
                "Figyelem: az elsődleges elemzésre alkalmas mentett "
                "eredmények eltérő protocol-ujjlenyomattal rendelkeznek. "
                "Ezeket nem szabad automatikusan összevonni."
            )


def render_export_downloads(
    saved: list[dict[str, Any]] | None = None,
    *,
    results_key: str = THESIS_RESULTS_KEY,
    download_key_prefix: str = "mfdfa",
    filename_prefix: str = "",
) -> None:
    """Render the client-side summary and q-level CSV downloads."""
    if saved is None:
        saved = get_results(results_key)
    if not saved:
        return

    try:
        bundle = csv_export.build_export_bundle(
            saved, filename_prefix=filename_prefix
        )
    except (ValueError, TypeError) as exc:
        st.error(f"Az export nem készíthető el: {exc}")
        return

    st.subheader("CSV letöltése")
    st.caption(
        f"Export azonosító: `{bundle.export_id}`. "
        f"Fájlok: `{bundle.summary_filename}`, "
        f"`{bundle.q_values_filename}`. "
        "A letöltés a mentett pillanatképekből készül, újraszámítás nélkül."
    )
    summary_col, q_values_col = st.columns(2)
    with summary_col:
        st.download_button(
            "Összefoglaló (CSV)",
            data=bundle.summary_csv,
            file_name=bundle.summary_filename,
            mime="text/csv",
            key=f"{download_key_prefix}_download_summary",
            help=(
                "Egy sor mentett eredményenként; a részletes q-értékek "
                "a másik fájlban vannak."
            ),
            on_click="ignore",
        )
    with q_values_col:
        st.download_button(
            "q-értékek (CSV)",
            data=bundle.q_values_csv,
            file_name=bundle.q_values_filename,
            mime="text/csv",
            key=f"{download_key_prefix}_download_q_values",
            help="Hosszú formátum: egy sor result_id × sáv × q.",
            on_click="ignore",
        )
    st.caption(
        f"Összefoglaló: {bundle.summary_row_count} sor; "
        f"q-értékek: {bundle.q_value_row_count} sor."
    )
    if bundle.q_value_row_count == 0:
        st.info(
            "A mentett eredményekhez nem tartozik exportálható q-érték sor."
        )


def nan_if_missing(value: Any) -> Any:
    """Adapt an unavailable result value for legacy numeric interfaces."""
    return np.nan if value is None else value


def legacy_spectrum_args(
    result: dict[str, Any],
) -> tuple[Any, Any, Any, Any, Any, Any, Any, Any, Any, Any]:
    """Positional raw/robust arguments for the legacy spectrum renderer."""
    return (
        nan_if_missing(result["delta_alpha_robust"]),
        nan_if_missing(result["delta_alpha_raw"]),
        nan_if_missing(result["alpha_min_robust"]),
        nan_if_missing(result["alpha_max_robust"]),
        nan_if_missing(result["alpha_min_raw"]),
        nan_if_missing(result["alpha_max_raw"]),
        nan_if_missing(result["alpha_peak_robust"]),
        nan_if_missing(result["alpha_peak_raw"]),
        nan_if_missing(result["asymmetry_robust"]),
        nan_if_missing(result["asymmetry_raw"]),
    )


def active_fit_arrays(result: dict[str, Any]) -> tuple[Any, Any, Any, Any, Any]:
    """Reconstruct plotting arrays from the shared active q-rows."""
    rows = [row for row in result["q_rows"] if row["band_type"] == "active"]
    if not rows:
        return (None, None, None, None, None)
    hq = np.asarray([row["hq"] for row in rows], dtype=float)
    r2 = np.asarray([row["fit_r2"] for row in rows], dtype=float)
    tau = np.asarray([row["tau"] for row in rows], dtype=float)
    alpha = np.asarray([row["alpha"] for row in rows], dtype=float)
    f_alpha = np.asarray([row["f_alpha"] for row in rows], dtype=float)
    return hq, r2, tau, alpha, f_alpha


def _fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}"


def _band_text(band: dict[str, Any]) -> str:
    if band["scale_start"] is None or band["scale_end"] is None:
        return "nincs érvényes sáv"
    return (
        f"s = {band['scale_start']:.0f} → {band['scale_end']:.0f}; "
        f"index [{band['fit_start_index']}:{band['fit_end_index_exclusive']}); "
        f"{band['fit_point_count']} pont; "
        f"{_fmt(band['fit_decades'], 3)} évtized"
    )


def _spectrum_rows(metrics: dict[str, Any], include_raw: bool) -> list[dict[str, Any]]:
    rows = [
        ("Δα", metrics["delta_alpha_robust"], metrics["delta_alpha_raw"]),
        ("α minimum", metrics["alpha_min_robust"], metrics["alpha_min_raw"]),
        ("α maximum", metrics["alpha_max_robust"], metrics["alpha_max_raw"]),
        ("α csúcs", metrics["alpha_peak_robust"], metrics["alpha_peak_raw"]),
        ("Bal szélesség", metrics["left_width_robust"], metrics["left_width_raw"]),
        ("Jobb szélesség", metrics["right_width_robust"], metrics["right_width_raw"]),
        ("Aszimmetria", metrics["asymmetry_robust"], metrics["asymmetry_raw"]),
    ]
    if include_raw:
        return [
            {"Mérőszám": name, "Robusztus": _fmt(robust), "Nyers": _fmt(raw)}
            for name, robust, raw in rows
        ]
    return [
        {"Mérőszám": name, "Robusztus": _fmt(robust)}
        for name, robust, _ in rows
    ]


def _fit_quality_text(metrics: dict[str, Any]) -> str:
    return (
        f"h(2) = {_fmt(metrics['h2'])} (q = {_fmt(metrics['h2_q'], 2)}), "
        f"h(2) R² = {_fmt(metrics['h2_r2'])}; "
        f"minimum R² = {_fmt(metrics['min_fit_r2'])} "
        f"(q = {_fmt(metrics['min_fit_r2_q'], 2)}); "
        f"NaN R²: {metrics['fit_r2_nan_count']}/{metrics['fit_q_count']}"
    )


def _render_sensitivity(result: dict[str, Any]) -> None:
    st.markdown("**Érzékenységi sáv**")
    st.caption(_band_text(result["sensitivity_band"]))
    status = result["sensitivity_status"]
    if status == "ok":
        metrics = result["sensitivity_metrics"]
        if metrics is not None:
            st.table(_spectrum_rows(metrics, include_raw=False))
            st.caption(_fit_quality_text(metrics))
            st.write(
                "Δα (érzékenységi − elsődleges) = "
                f"{_fmt(result['delta_alpha_sensitivity_minus_primary'])}"
            )
    elif status == "invalid_fit":
        st.warning(
            "Az érzékenységi sáv illesztése érvénytelen; az elsődleges "
            "eredmény ettől függetlenül érvényes marad."
        )
    elif result["analysis_status"] == "manual_exploratory":
        st.info("Kézi módban nem készül érzékenységi elemzés.")
    else:
        st.info(
            "Az érzékenységi sáv nem érhető el ebben az elemzésben; az "
            "elsődleges eredmény ettől függetlenül érvényes marad."
        )


def _render_cascade_reference(result: dict[str, Any]) -> None:
    reference = result.get("cascade_reference")
    if reference is None:
        return
    st.markdown("**Binomiális kaszkád — elméleti referencia**")
    st.table([
        {
            "Referencia": "Véges q-tartomány",
            "Robusztus Δα": _fmt(reference["theoretical_delta_alpha_robust"]),
            "Nyers Δα": _fmt(reference["theoretical_delta_alpha_raw"]),
            "Robusztus hiba": f"{_fmt(reference['relative_error_robust_finite_pct'], 1)}%",
            "Nyers hiba": f"{_fmt(reference['relative_error_raw_finite_pct'], 1)}%",
        },
        {
            "Referencia": "Aszimptotikus (q → ±∞)",
            "Robusztus Δα": _fmt(reference["theoretical_delta_alpha_asymptotic"]),
            "Nyers Δα": "—",
            "Robusztus hiba": f"{_fmt(reference['relative_error_robust_asymptotic_pct'], 1)}%",
            "Nyers hiba": f"{_fmt(reference['relative_error_raw_asymptotic_pct'], 1)}%",
        },
    ])


def _shuffle_status_label(status: str) -> str:
    return {
        "success": "sikeres",
        "failed": "sikertelen",
        "not_run": "nem futott",
    }.get(status, status)


def _shuffle_band_text(result: dict[str, Any]) -> str:
    band = result.get("shuffle_active_band")
    if isinstance(band, dict):
        return _band_text(band)
    return "—"


def _shuffle_band_match_text(value: Any) -> str:
    if value is True:
        return "igen"
    if value is False:
        return "nem"
    return "—"


def render_shuffle_panel(result: dict[str, Any]) -> None:
    """Render the detailed shuffle summary for the current upload result."""
    status = result.get("shuffle_status")
    if status not in ("not_run", "success", "failed"):
        return

    st.markdown("**Surrogate (shuffle) teszt**")
    method_text = (
        "Keverés (shuffle)"
        if result.get("shuffle_method") == "shuffle"
        else str(result.get("shuffle_method") or "—")
    )
    status_text = _shuffle_status_label(status)

    if status == "success":
        n_valid = result.get("shuffle_n_valid")
        n_text = f"{n_valid}" if n_valid is not None else "—"
        st.caption(
            f"A teszt {n_text} érvényes surrogate mintával futott; "
            "a p-érték a (1 + k)/(n + 1) rangképletből számolódik."
        )
        metric_columns = st.columns(4)
        metric_columns[0].metric(
            "Megfigyelt robusztus Δα",
            _fmt(result.get("shuffle_observed_delta_alpha_robust")),
        )
        metric_columns[1].metric(
            "Null átlag",
            _fmt(result.get("shuffle_mean")),
        )
        metric_columns[2].metric(
            "Extrém esetek (k)",
            str(result.get("shuffle_k")) if result.get("shuffle_k") is not None else "—",
        )
        metric_columns[3].metric(
            "p-érték",
            _fmt(result.get("shuffle_p_value")),
        )
        st.table([
            {"Mennyiség": "Módszer", "Érték": method_text},
            {"Mennyiség": "Állapot", "Érték": status_text},
            {
                "Mennyiség": "Kért / érvényes surrogate",
                "Érték": (
                    f"{result.get('shuffle_n_requested')} / "
                    f"{result.get('shuffle_n_valid')}"
                ),
            },
            {
                "Mennyiség": "Seed",
                "Érték": (
                    str(result.get("shuffle_seed"))
                    if result.get("shuffle_seed") is not None else "—"
                ),
            },
            {"Mennyiség": "Null medián", "Érték": _fmt(result.get("shuffle_median"))},
            {
                "Mennyiség": "Null szórás (népesség, ddof=0)",
                "Érték": _fmt(result.get("shuffle_std")),
            },
            {"Mennyiség": "Null minimum", "Érték": _fmt(result.get("shuffle_min"))},
            {"Mennyiség": "Null maximum", "Érték": _fmt(result.get("shuffle_max"))},
            {
                "Mennyiség": "2,5. percentilis",
                "Érték": _fmt(result.get("shuffle_percentile_2_5")),
            },
            {
                "Mennyiség": "97,5. percentilis",
                "Érték": _fmt(result.get("shuffle_percentile_97_5")),
            },
            {
                "Mennyiség": "k / n",
                "Érték": (
                    f"{result.get('shuffle_k')} / {result.get('shuffle_n_valid')}"
                    if result.get("shuffle_k") is not None
                    and result.get("shuffle_n_valid") is not None else "—"
                ),
            },
            {"Mennyiség": "Aktív sáv", "Érték": _shuffle_band_text(result)},
            {
                "Mennyiség": "Sáv egyezése a megfigyelt eredménnyel",
                "Érték": _shuffle_band_match_text(
                    result.get("shuffle_band_matches_observed")
                ),
            },
        ])
        st.caption(
            "A 2,5–97,5%-os tartomány surrogate referencia intervallum, "
            "nem konfidenciaintervallum."
        )
        st.caption(
            "A teszt csak arra utal, hogy a spektrumszélesség nem "
            "magyarázható pusztán az értékek eloszlásával; nem bizonyít "
            "nemlineáris kaszkádot és nem csoportkülönbséget."
        )
        if result.get("analysis_status") == "manual_exploratory":
            st.info("A surrogate eredmény kézi (exploratory) sávon készült.")
        return

    if status == "failed":
        st.warning("A surrogate teszt sikertelen volt.")
        failure_message = result.get("shuffle_failure_message")
        if failure_message:
            st.write(f"Ok: {failure_message}")
        failure_reason = result.get("shuffle_failure_reason")
        if failure_reason:
            st.caption(f"Hibakód: {failure_reason}")
        st.table([
            {"Mennyiség": "Módszer", "Érték": method_text},
            {"Mennyiség": "Állapot", "Érték": status_text},
            {
                "Mennyiség": "Kért surrogate",
                "Érték": (
                    str(result.get("shuffle_n_requested"))
                    if result.get("shuffle_n_requested") is not None else "—"
                ),
            },
            {
                "Mennyiség": "Érvényes surrogate",
                "Érték": (
                    str(result.get("shuffle_n_valid"))
                    if result.get("shuffle_n_valid") is not None else "—"
                ),
            },
            {
                "Mennyiség": "Seed",
                "Érték": (
                    str(result.get("shuffle_seed"))
                    if result.get("shuffle_seed") is not None else "—"
                ),
            },
            {
                "Mennyiség": "Megfigyelt robusztus Δα",
                "Érték": _fmt(result.get("shuffle_observed_delta_alpha_robust")),
            },
            {"Mennyiség": "Aktív sáv", "Érték": _shuffle_band_text(result)},
            {
                "Mennyiség": "Sáv egyezése a megfigyelt eredménnyel",
                "Érték": _shuffle_band_match_text(
                    result.get("shuffle_band_matches_observed")
                ),
            },
        ])
        st.caption(
            "Sikertelen futás esetén a numerikus tesztmezők üresek."
        )
        return

    st.info("A surrogate teszt még nem futott ezen az elemzésen.")
    st.table([
        {"Mennyiség": "Módszer", "Érték": method_text},
        {"Mennyiség": "Állapot", "Érték": status_text},
        {"Mennyiség": "Megfigyelt robusztus Δα", "Érték": "—"},
        {"Mennyiség": "Kért surrogate", "Érték": "—"},
        {"Mennyiség": "Érvényes surrogate", "Érték": "—"},
        {"Mennyiség": "Seed", "Érték": "—"},
        {"Mennyiség": "Null átlag", "Érték": "—"},
        {"Mennyiség": "Null medián", "Érték": "—"},
        {"Mennyiség": "Null szórás (népesség, ddof=0)", "Érték": "—"},
        {"Mennyiség": "Null minimum", "Érték": "—"},
        {"Mennyiség": "Null maximum", "Érték": "—"},
        {"Mennyiség": "2,5. percentilis", "Érték": "—"},
        {"Mennyiség": "97,5. percentilis", "Érték": "—"},
        {"Mennyiség": "k / n", "Érték": "—"},
        {"Mennyiség": "Aktív sáv", "Érték": "—"},
        {
            "Mennyiség": "Sáv egyezése a megfigyelt eredménnyel",
            "Érték": "—",
        },
    ])


def render_results_panel(result: dict[str, Any]) -> None:
    """Render all applicable values from the shared result representation."""
    st.subheader("Eredmények összefoglalója")
    status = result["analysis_status"]
    if status == "primary_prescribed":
        st.success("Előírt elsődleges sáv — a robusztus Δα az elsődleges eredmény.")
    elif status == "manual_exploratory":
        if result["active_band_matches_primary"]:
            st.warning(
                "Kézi (exploratory) mód — az aktív sáv geometriája "
                "megegyezik az előírt elsődleges sávval."
            )
        else:
            st.warning(
                "Kézi (exploratory) sáv — az eredmény nem az előírt "
                "elsődleges sávon készült."
            )
    else:
        st.error("Az elemzés eredménye nem használható elsődleges eredményként.")

    width = result["delta_alpha_robust"]
    h2 = result["h2"]
    sensitivity_width = (
        result["sensitivity_metrics"]["delta_alpha_robust"]
        if result["sensitivity_metrics"] is not None
        else None
    )
    metric_columns = st.columns(4)
    metric_columns[0].metric("Robusztus Δα", _fmt(width))
    metric_columns[1].metric("h(2)", _fmt(h2))
    metric_columns[2].metric("Érzékenységi Δα", _fmt(sensitivity_width))
    metric_columns[3].metric("N", str(result["qc"]["n_observations"]))

    st.caption(
        f"Elsődleges elemzésre alkalmas: "
        f"{'igen' if result['primary_analysis_eligible'] else 'nem'}; "
        f"aktív sáv: {_band_text(result['active_band'])}"
    )

    st.markdown("**Spektrumstatisztikák**")
    st.table(_spectrum_rows(result, include_raw=True))
    st.caption(
        f"Robusztus q-pontok: {result['robust_q_count']} "
        f"(q = {_fmt(result['robust_q_min'], 2)} … "
        f"{_fmt(result['robust_q_max'], 2)}); "
        + _fit_quality_text(result)
    )

    _render_sensitivity(result)
    _render_cascade_reference(result)

    with st.expander("Sáv, bemeneti QC és konfiguráció"):
        qc = result["qc"]
        config = result["config"]
        st.table([
            {"Sáv": "Aktív", "Tartomány": _band_text(result["active_band"])},
            {
                "Sáv": "Előírt elsődleges",
                "Tartomány": _band_text(result["prescribed_primary_band"]),
            },
            {
                "Sáv": "Előírt érzékenységi",
                "Tartomány": _band_text(result["prescribed_sensitivity_band"]),
            },
        ])
        st.write(
            f"N = {qc['n_observations']}; zérus arány = {_fmt(qc['zero_pct'], 2)}%; "
            f"N/4 = {qc['n_quarter']}; s_min = {_fmt(qc['s_min'], 0)}"
        )
        st.write(
            f"Leghosszabb zérus szakasz = {qc['longest_zero_run']}; "
            f"leghosszabb nem zérus konstans szakasz = "
            f"{qc['longest_nonzero_const_run']}; "
            f"leghosszabb konstans szakasz = {qc['longest_const_run']}"
        )
        st.write(
            f"Lag rács: kért {config['lag_num_requested']}, "
            f"effektív {config['lag_count_effective']}; "
            f"q rács: kért {config['q_num_requested']}, "
            f"effektív {config['q_count_effective']}; "
            f"DFA{config['dfa_order']}"
        )
        st.caption(
            f"Robusztus szélesség: |q| ≤ {config['robust_q_width_max']:g}, "
            f"f(α) ≥ {config['robust_f_floor']:g}, "
            f"positive_q_only = {config['robust_positive_q_only']}; "
            f"start_ok = {qc['start_ok']}, span_ok = {qc['span_ok']}; "
            f"config hash = {config['config_hash'][:12]}…"
        )

    with st.expander("Részletes q-eredmények"):
        rows = result["q_rows"]
        if rows:
            frame = pd.DataFrame(rows).rename(columns={
                "band_type": "Sáv",
                "fit_start_index": "Fit start",
                "fit_end_index_exclusive": "Fit end (exkluzív)",
                "hq": "h(q)",
                "fit_r2": "R²",
                "f_alpha": "f(α)",
                "included_in_robust_width": "Robusztus szélességben",
            })
            st.dataframe(frame, hide_index=True)
        else:
            st.info("Nincsenek kiszámított q-eredmények.")
