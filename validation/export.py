"""Sub-feature 5: summary and q-level CSV export checks.

The exporter is pure. These checks build real app-grid snapshots with the
controlled upload/cascade variants and verify schema, joins, precision,
empty/status behavior, immutability, UTF-8 output, and the absence of any
MF-DFA or surrogate recomputation.
"""
import copy
import csv
import hashlib
import io
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from validation._common import Check, engine, print_header  # noqa: E402
from validation.default_fit_band import app_mf, app_mf_band  # noqa: E402
from utils import csv_export as ce  # noqa: E402
from utils import results as rr  # noqa: E402
from utils import snapshots as rs  # noqa: E402
from MFDFA import fgn  # noqa: E402

FGN_SEED = 13
FGN_N = 2048
FILE_HASH = hashlib.sha256(b"export-fixture-bytes").hexdigest()
SOURCE_FILE = "sorozat_ékezet,1.csv"
EXPORT_ID = "20261208T143501Z"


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


def raises(fn) -> bool:
    try:
        fn()
    except (ValueError, TypeError):
        return True
    return False


def cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "True" if bool(value) else "False"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        return repr(float(value))
    return str(value)


def main() -> None:
    print_header("export")
    c = Check("export")

    np.random.seed(FGN_SEED)
    signal = fgn(FGN_N, 0.7)
    lag, dfa, q, rule = app_mf_band(signal)
    start = int(rule["fit_start"])
    end = int(rule["fit_end_primary"])

    identity = {
        "participant_id": "v.sz._1",
        "puzzle_order": 1,
        "group_label": "amateur",
        "signal_type": "upload",
        "metadata_valid": True,
    }
    details = {
        "mean": 1.0,
        "median": 1.0,
        "std": 0.1,
        "lower": 0.8,
        "upper": 1.2,
        "p_value": 0.1,
        "k": 2,
        "n_requested": 20,
        "n_valid": 20,
        "minimum": 0.5,
        "maximum": 1.5,
    }

    success_result = assemble(signal, lag, dfa, q, rule, start=start, end=end)
    success_result["signal_type"] = "upload"
    success_result["identity"] = identity
    success_binding = rr.shuffle_binding(success_result, signal, 20, 5)
    success_result.update(
        rr.build_shuffle_summary(details, success_result, success_binding)
    )
    success_snapshot = rs.build_snapshot(
        success_result,
        signal=signal,
        identity=identity,
        source_file=SOURCE_FILE,
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=success_binding,
    )

    not_run_result = copy.deepcopy(success_result)
    not_run_result.update(rr.empty_shuffle_summary())
    not_run_binding = rr.shuffle_binding(not_run_result, signal, 37, 9)
    not_run_snapshot = rs.build_snapshot(
        not_run_result,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=not_run_binding,
    )

    failed_result = copy.deepcopy(success_result)
    failed_result.update(
        rr.failed_shuffle_summary(
            failed_result, success_binding, ValueError("nem véges")
        )
    )
    failed_snapshot = rs.build_snapshot(
        failed_result,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=success_binding,
    )

    manual_result = assemble(
        signal, lag, dfa, q, rule,
        mode=rr.MANUAL_BAND_MODE, start=start, end=end - 1,
    )
    manual_result["signal_type"] = "upload"
    manual_result["identity"] = identity
    manual_result.update(rr.empty_shuffle_summary())
    manual_binding = rr.shuffle_binding(manual_result, signal, 20, 5)
    manual_snapshot = rs.build_snapshot(
        manual_result,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=manual_binding,
    )

    invalid_rule = dict(rule)
    invalid_rule["start_ok"] = False
    invalid_result = assemble(
        signal, lag, dfa, q, invalid_rule, start=start, end=end
    )
    invalid_result["signal_type"] = "upload"
    invalid_result["identity"] = identity
    invalid_result["cascade_reference"] = {
        "theoretical_delta_alpha_robust": 1.0
    }
    invalid_binding = rr.shuffle_binding(invalid_result, signal, 23, 4)
    invalid_snapshot = rs.build_snapshot(
        invalid_result,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=invalid_binding,
    )

    no_sens_rule = dict(rule)
    no_sens_rule["fit_end_sensitivity"] = int(no_sens_rule["fit_start"])
    no_sens_result = assemble(
        signal, lag, dfa, q, no_sens_rule, start=start, end=end
    )
    no_sens_result["signal_type"] = "upload"
    no_sens_result["identity"] = identity
    no_sens_result.update(rr.empty_shuffle_summary())
    no_sens_binding = rr.shuffle_binding(no_sens_result, signal, 20, 5)
    no_sens_snapshot = rs.build_snapshot(
        no_sens_result,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=no_sens_binding,
    )

    cascade_result = copy.deepcopy(success_result)
    cascade_result["signal_type"] = "cascade"
    cascade_result.pop("identity", None)
    cascade_result.update(rr.empty_shuffle_summary())
    cascade_result = rr.with_cascade_reference(cascade_result, 0.3, q)
    cascade_snapshot = rs.build_snapshot(
        cascade_result,
        signal=signal,
        identity=None,
        source_file=None,
        input_file_sha256=None,
        display_sampling_rate_hz=None,
        cascade_generation={
            "n_levels": 14,
            "split_p": 0.3,
            "generation_seed": 7,
        },
        current_shuffle_binding=None,
    )

    saved = [
        success_snapshot,
        not_run_snapshot,
        failed_snapshot,
        manual_snapshot,
        invalid_snapshot,
        no_sens_snapshot,
        cascade_snapshot,
    ]

    # --- export id and filenames ---
    c.ok(
        "export id: fixed UTC timestamp is filesystem-safe",
        ce.new_export_id(
            datetime(2026, 12, 8, 14, 35, 1, tzinfo=timezone.utc)
        ) == EXPORT_ID,
    )
    c.ok(
        "export id: non-UTC timestamp is converted to UTC",
        ce.new_export_id(
            datetime(
                2026, 12, 8, 16, 35, 1,
                tzinfo=timezone(timedelta(hours=2)),
            )
        ) == EXPORT_ID,
    )
    c.ok(
        "export id: naive timestamp is treated as UTC",
        ce.new_export_id(datetime(2026, 12, 8, 14, 35, 1))
        == EXPORT_ID,
    )

    bundle = ce.build_export_bundle(saved, export_id=EXPORT_ID)
    c.ok(
        "bundle: pair shares the export id and expected filenames",
        bundle.export_id == EXPORT_ID
        and bundle.summary_filename
        == f"mfdfa_summary_{EXPORT_ID}.csv"
        and bundle.q_values_filename
        == f"mfdfa_q_values_{EXPORT_ID}.csv",
    )
    manual_bundle = ce.build_export_bundle(
        saved, export_id=EXPORT_ID, filename_prefix="manual_"
    )
    c.ok(
        "bundle: manual prefix produces the split filenames",
        manual_bundle.summary_filename
        == f"mfdfa_manual_summary_{EXPORT_ID}.csv"
        and manual_bundle.q_values_filename
        == f"mfdfa_manual_q_values_{EXPORT_ID}.csv"
        and manual_bundle.summary_csv == bundle.summary_csv
        and manual_bundle.q_values_csv == bundle.q_values_csv,
    )
    c.ok(
        "bundle: unknown filename prefix is rejected",
        raises(lambda: ce.build_export_bundle(
            saved, export_id=EXPORT_ID, filename_prefix="other_"
        )),
    )

    # --- parse outputs ---
    summary_text = bundle.summary_csv.decode("utf-8")
    q_text = bundle.q_values_csv.decode("utf-8")
    summary_reader = csv.DictReader(io.StringIO(summary_text))
    q_reader = csv.DictReader(io.StringIO(q_text))
    summary_records = list(summary_reader)
    q_records = list(q_reader)

    c.ok(
        "schema: summary header matches the documented order",
        tuple(summary_reader.fieldnames or ()) == ce.SUMMARY_COLUMNS,
    )
    c.ok(
        "schema: q header matches the documented order",
        tuple(q_reader.fieldnames or ()) == ce.Q_VALUE_COLUMNS,
    )
    c.ok(
        "schema: summary schema has 179 unique columns",
        len(ce.SUMMARY_COLUMNS) == 179
        and len(ce.SUMMARY_COLUMNS) == len(set(ce.SUMMARY_COLUMNS)),
        f"count={len(ce.SUMMARY_COLUMNS)}",
    )
    c.ok(
        "schema: puzzle_hardness immediately follows puzzle_order",
        ce.SUMMARY_COLUMNS.index("puzzle_hardness")
        == ce.SUMMARY_COLUMNS.index("puzzle_order") + 1,
    )
    c.ok(
        "schema: no hardness_source column is added",
        "hardness_source" not in ce.SUMMARY_COLUMNS,
    )
    c.ok(
        "schema: q schema is exactly the 11 documented columns",
        ce.Q_VALUE_COLUMNS == (
            "result_id",
            "band_type",
            "fit_start_index",
            "fit_end_index_exclusive",
            "q",
            "hq",
            "fit_r2",
            "tau",
            "alpha",
            "f_alpha",
            "included_in_robust_width",
        ),
    )
    c.ok(
        "schema: every summary row has exactly the documented columns",
        all(set(row) == set(ce.SUMMARY_COLUMNS) for row in summary_records),
    )
    c.ok(
        "schema: every q row has exactly the documented columns",
        all(set(row) == set(ce.Q_VALUE_COLUMNS) for row in q_records),
    )
    c.ok(
        "schema: no raw signal columns are exported",
        not any(
            name in ce.SUMMARY_COLUMNS or name in ce.Q_VALUE_COLUMNS
            for name in ("signal", "raw_signal", "series", "values")
        )
        and "analysis_signal_sha256" in ce.SUMMARY_COLUMNS,
    )

    # --- counts and joins ---
    expected_q_count = sum(
        len(snapshot["analysis_result"]["q_rows"]) for snapshot in saved
    )
    c.ok(
        "summary: one row per saved snapshot",
        bundle.summary_row_count == len(saved)
        and len(summary_records) == len(saved),
    )
    c.ok(
        "q csv: one row per stored q row",
        bundle.q_value_row_count == expected_q_count
        and len(q_records) == expected_q_count,
    )
    summary_ids = [row["result_id"] for row in summary_records]
    c.ok(
        "join: summary ids are unique and keep saved order",
        summary_ids == [snapshot["result_id"] for snapshot in saved]
        and len(summary_ids) == len(set(summary_ids)),
    )
    q_ids = {row["result_id"] for row in q_records}
    c.ok(
        "join: every q result_id exists in the summary",
        q_ids <= set(summary_ids),
    )
    c.ok(
        "q csv: each result keeps its stored q-row count",
        all(
            sum(
                row["result_id"] == snapshot["result_id"]
                for row in q_records
            )
            == len(snapshot["analysis_result"]["q_rows"])
            for snapshot in saved
        ),
    )
    c.ok(
        "join: invalid-band record has no q rows",
        invalid_snapshot["result_id"] not in q_ids,
    )

    summary_by_id = {row["result_id"]: row for row in summary_records}
    success_row = summary_by_id[success_snapshot["result_id"]]
    not_run_row = summary_by_id[not_run_snapshot["result_id"]]
    failed_row = summary_by_id[failed_snapshot["result_id"]]
    manual_row = summary_by_id[manual_snapshot["result_id"]]
    invalid_row = summary_by_id[invalid_snapshot["result_id"]]
    no_sens_row = summary_by_id[no_sens_snapshot["result_id"]]
    cascade_row = summary_by_id[cascade_snapshot["result_id"]]
    success_analysis = success_snapshot["analysis_result"]

    # --- provenance and values ---
    c.ok(
        "summary: provenance comes from the snapshot",
        success_row["schema_version"]
        == success_snapshot["schema_version"]
        and success_row["snapshot_key"] == success_snapshot["snapshot_key"]
        and success_row["source_file"] == SOURCE_FILE
        and success_row["input_file_sha256"] == FILE_HASH
        and success_row["analysis_signal_sha256"]
        == success_snapshot["analysis_signal_sha256"]
        and success_row["participant_id"] == "v.sz._1"
        and success_row["puzzle_order"] == "1"
        and success_row["puzzle_hardness"] == "easy"
        and success_row["group_label"] == "amateur"
        and success_row["display_sampling_rate_hz"] == "150.0"
        and success_row["software_version_python"]
        == success_snapshot["software_versions"]["python"],
    )
    c.ok(
        "summary: analysis flags and config match the snapshot",
        success_row["analysis_status"]
        == success_snapshot["analysis_status"]
        and success_row["primary_analysis_eligible"] == "True"
        and success_row["is_prespecified_band"] == "1"
        and success_row["active_band_matches_primary"] == "True"
        and success_row["rule_available"] == "True"
        and success_row["fit_valid"] == "True"
        and success_row["can_fit"] == "True"
        and success_row["identity_metadata_valid"] == "True"
        and success_row["config_hash"] == success_snapshot["config_hash"]
        and success_row["band_rule_version"]
        == success_snapshot["band_rule_version"]
        and success_row["config_q_count_effective"]
        == str(success_analysis["config"]["q_count_effective"]),
    )
    c.ok(
        "summary: active metrics match the result",
        success_row["delta_alpha_robust"]
        == cell(success_analysis["delta_alpha_robust"])
        and success_row["delta_alpha_raw"]
        == cell(success_analysis["delta_alpha_raw"])
        and success_row["h2"] == cell(success_analysis["h2"])
        and success_row["robust_q_count"]
        == cell(success_analysis["robust_q_count"])
        and success_row["fit_q_count"]
        == cell(success_analysis["fit_q_count"]),
    )
    c.ok(
        "summary: band and QC fields match the result",
        success_row["active_band_fit_start_index"]
        == cell(success_analysis["active_band"]["fit_start_index"])
        and success_row[
            "prescribed_primary_band_fit_end_index_exclusive"
        ]
        == cell(
            success_analysis["prescribed_primary_band"][
                "fit_end_index_exclusive"
            ]
        )
        and success_row["prescribed_sensitivity_band_scale_start"]
        == cell(
            success_analysis["prescribed_sensitivity_band"]["scale_start"]
        )
        and success_row["qc_n_observations"]
        == cell(success_analysis["qc"]["n_observations"])
        and success_row["qc_zero_pct"]
        == cell(success_analysis["qc"]["zero_pct"]),
    )
    c.ok(
        "summary: sensitivity metrics and delta match the result",
        success_row["sensitivity_status"] == "ok"
        and success_analysis["sensitivity_metrics"] is not None
        and success_row["delta_alpha_sensitivity_minus_primary"]
        == cell(
            success_analysis["delta_alpha_sensitivity_minus_primary"]
        )
        and success_row["sensitivity_delta_alpha_robust"]
        == cell(
            success_analysis["sensitivity_metrics"]["delta_alpha_robust"]
        ),
    )

    # --- shuffle states ---
    c.ok(
        "summary: successful shuffle copies null statistics",
        success_row["shuffle_status"] == "success"
        and success_row["shuffle_n_requested"] == "20"
        and success_row["shuffle_n_valid"] == "20"
        and success_row["shuffle_seed"] == "5"
        and success_row["shuffle_k"] == "2"
        and success_row["shuffle_p_value"] == cell(details["p_value"])
        and success_row["shuffle_k_over_n"] == cell(2 / 20)
        and success_row["shuffle_band_matches_observed"] == "True"
        and success_row["shuffle_active_band_fit_start_index"]
        == cell(success_analysis["active_band"]["fit_start_index"])
        and success_row["shuffle_mean"] == cell(details["mean"])
        and success_row["shuffle_percentile_97_5"]
        == cell(details["upper"])
        and success_row["surrogate_binding_n_surrogates"] == "20"
        and success_row["shuffle_binding_n_surrogates"] == "20",
    )
    c.ok(
        "summary: not_run keeps selected binding but empties test fields",
        not_run_row["shuffle_status"] == "not_run"
        and not_run_row["surrogate_binding_n_surrogates"] == "37"
        and not_run_row["surrogate_binding_seed"] == "9"
        and not_run_row["shuffle_n_requested"] == ""
        and not_run_row["shuffle_seed"] == ""
        and not_run_row["shuffle_binding_n_surrogates"] == ""
        and not_run_row["shuffle_mean"] == "",
    )
    c.ok(
        "summary: failed shuffle keeps status/binding but empties stats",
        failed_row["shuffle_status"] == "failed"
        and failed_row["shuffle_failure_reason"]
        == "invalid_observed_width"
        and failed_row["shuffle_failure_message"] == "nem véges"
        and failed_row["shuffle_band_matches_observed"] == "True"
        and failed_row["shuffle_n_requested"] == "20"
        and failed_row["shuffle_seed"] == "5"
        and failed_row["shuffle_n_valid"] == ""
        and failed_row["shuffle_mean"] == ""
        and failed_row["surrogate_binding_n_surrogates"] == "20"
        and failed_row["shuffle_binding_n_surrogates"] == "20",
    )
    c.ok(
        "statuses: success, not_run, and failed remain distinguishable",
        {
            success_row["shuffle_status"],
            not_run_row["shuffle_status"],
            failed_row["shuffle_status"],
        }
        == {"success", "not_run", "failed"},
    )

    # --- manual, invalid, unavailable sensitivity ---
    c.ok(
        "summary: manual result stays exploratory and sensitivity-free",
        manual_row["analysis_status"] == "manual_exploratory"
        and manual_row["is_prespecified_band"] == "0"
        and manual_row["primary_analysis_eligible"] == "False"
        and manual_row["puzzle_hardness"] == "easy"
        and manual_row["sensitivity_status"] == "not_available"
        and manual_row["sensitivity_delta_alpha_robust"] == ""
        and manual_row["delta_alpha_sensitivity_minus_primary"] == "",
    )
    c.ok(
        "summary: invalid band keeps status/QC but empties estimates",
        invalid_row["analysis_status"] == "invalid_band"
        and invalid_row["primary_analysis_eligible"] == "False"
        and invalid_row["exclusion_reason"]
        == "prescribed_band_rule_failed"
        and invalid_row["delta_alpha_robust"] == ""
        and invalid_row["qc_n_observations"] != ""
        and invalid_row["shuffle_status"] == "not_run"
        and invalid_row["surrogate_binding_n_surrogates"] == "23",
    )
    c.ok(
        "summary: unavailable sensitivity keeps a valid primary",
        no_sens_row["analysis_status"] == "primary_prescribed"
        and no_sens_row["primary_analysis_eligible"] == "True"
        and no_sens_row["sensitivity_status"] == "not_available"
        and no_sens_row["sensitivity_delta_alpha_robust"] == ""
        and no_sens_row["delta_alpha_sensitivity_minus_primary"] == "",
    )

    # --- cascade ---
    cascade_reference = cascade_snapshot["analysis_result"][
        "cascade_reference"
    ]
    c.ok(
        "summary: cascade theory is populated only for cascade rows",
        cascade_row["signal_type"] == "cascade"
        and cascade_row["n_levels"] == "14"
        and cascade_row["split_p"] == "0.3"
        and cascade_row["generation_seed"] == "7"
        and cascade_row["shuffle_status"] == "not_run"
        and cascade_reference["p"] == 0.3
        and cascade_row["cascade_theoretical_delta_alpha_robust"]
        == cell(cascade_reference["theoretical_delta_alpha_robust"])
        and cascade_row["cascade_relative_error_robust_finite_pct"]
        == cell(cascade_reference["relative_error_robust_finite_pct"])
        and success_row["cascade_theoretical_delta_alpha_robust"] == "",
    )
    c.ok(
        "summary: cascade rows leave upload-only fields empty",
        cascade_row["source_file"] == ""
        and cascade_row["input_file_sha256"] == ""
        and cascade_row["participant_id"] == ""
        and cascade_row["puzzle_hardness"] == ""
        and cascade_row["display_sampling_rate_hz"] == ""
        and cascade_row["identity_metadata_valid"] == ""
        and cascade_row["surrogate_binding_n_surrogates"] == ""
        and cascade_row["shuffle_binding_n_surrogates"] == "",
    )
    c.ok(
        "summary: upload rows leave cascade generation/theory empty",
        success_row["n_levels"] == ""
        and success_row["split_p"] == ""
        and success_row["generation_seed"] == ""
        and success_row["cascade_theoretical_delta_alpha_robust"] == "",
    )

    # --- q-level values ---
    expected_q = success_snapshot["analysis_result"]["q_rows"]
    actual_q = [
        row for row in q_records
        if row["result_id"] == success_snapshot["result_id"]
    ]
    c.ok(
        "q csv: rows match stored q, hq, R2, tau, alpha, f, and mask",
        len(actual_q) == len(expected_q)
        and all(
            actual["band_type"] == expected["band_type"]
            and actual["fit_start_index"]
            == cell(expected["fit_start_index"])
            and actual["fit_end_index_exclusive"]
            == cell(expected["fit_end_index_exclusive"])
            and actual["q"] == cell(expected["q"])
            and actual["hq"] == cell(expected["hq"])
            and actual["fit_r2"] == cell(expected["fit_r2"])
            and actual["tau"] == cell(expected["tau"])
            and actual["alpha"] == cell(expected["alpha"])
            and actual["f_alpha"] == cell(expected["f_alpha"])
            and actual["included_in_robust_width"]
            == cell(expected["included_in_robust_width"])
            for actual, expected in zip(actual_q, expected_q)
        ),
    )
    c.ok(
        "q csv: active and sensitivity bands are both present",
        {row["band_type"] for row in actual_q}
        == {"active", "sensitivity"},
    )
    precision_pair = next(
        (actual, expected)
        for actual, expected in zip(actual_q, expected_q)
        if expected["alpha"] is not None and expected["q"] is not None
    )
    c.ok(
        "precision: summary and q-level floats round-trip exactly",
        float(success_row["delta_alpha_robust"])
        == success_analysis["delta_alpha_robust"]
        and float(precision_pair[0]["q"]) == precision_pair[1]["q"]
        and float(precision_pair[0]["alpha"])
        == precision_pair[1]["alpha"],
    )

    # --- encoding, empty values, nested cells ---
    c.ok(
        "encoding: UTF-8 and comma-containing source filename round-trip",
        success_row["source_file"] == SOURCE_FILE
        and f'"{SOURCE_FILE}"' in summary_text
        and not bundle.summary_csv.startswith(b"\xef\xbb\xbf")
        and not bundle.q_values_csv.startswith(b"\xef\xbb\xbf"),
    )
    c.ok(
        "csv: unavailable values are empty, not None/nan/inf",
        all(
            value not in {"None", "nan", "inf", "-inf"}
            for row in summary_records
            for value in row.values()
        )
        and all(
            value not in {"None", "nan", "inf", "-inf"}
            for row in q_records
            for value in row.values()
        ),
    )
    c.ok(
        "csv: every exported cell is scalar text",
        all(
            isinstance(value, str)
            for row in summary_records
            for value in row.values()
        )
        and all(
            isinstance(value, str)
            for row in q_records
            for value in row.values()
        ),
    )
    nested_snapshot = copy.deepcopy(success_snapshot)
    nested_snapshot["analysis_result"]["delta_alpha_robust"] = {
        "bad": 1
    }
    c.ok(
        "csv: nested values are rejected",
        raises(
            lambda: ce.build_export_bundle(
                [nested_snapshot], export_id=EXPORT_ID
            )
        ),
    )

    # --- schema drift and edge cases ---
    c.ok(
        "schema: metric fields match the result model",
        set(ce.METRIC_FIELDS) == set(rr.empty_metrics()),
    )
    c.ok(
        "schema: shuffle flat fields match the result model",
        set(ce.SHUFFLE_FIELDS)
        | {"shuffle_active_band", "shuffle_binding"}
        == set(rr.empty_shuffle_summary()),
    )
    c.ok(
        "schema: band, QC, and binding fields match the result model",
        set(ce.BAND_FIELDS) == set(success_analysis["active_band"])
        and set(ce.QC_FIELDS) == set(success_analysis["qc"])
        and set(ce.SURROGATE_BINDING_FIELDS)
        == set(success_binding),
    )
    c.ok(
        "schema: config fields plus canonical top-level fields match",
        set(ce.CONFIG_FIELDS)
        | {"config_hash", "band_rule_version"}
        == set(success_analysis["config"]),
    )
    c.ok(
        "schema: q columns match the stored q-row interface",
        set(ce.Q_VALUE_COLUMNS)
        == {"result_id"} | set(success_analysis["q_rows"][0]),
    )
    c.ok(
        "schema: cascade fields are the required widths and errors",
        set(ce.CASCADE_FIELDS)
        == {
            "theoretical_delta_alpha_robust",
            "theoretical_delta_alpha_raw",
            "theoretical_delta_alpha_asymptotic",
            "relative_error_robust_finite_pct",
            "relative_error_raw_finite_pct",
            "relative_error_robust_asymptotic_pct",
            "relative_error_raw_asymptotic_pct",
        },
    )

    empty_bundle = ce.build_export_bundle([], export_id=EXPORT_ID)
    empty_summary = list(
        csv.DictReader(
            io.StringIO(empty_bundle.summary_csv.decode("utf-8"))
        )
    )
    empty_q = list(
        csv.DictReader(
            io.StringIO(empty_bundle.q_values_csv.decode("utf-8"))
        )
    )
    c.ok(
        "empty: header-only CSVs are valid",
        empty_bundle.summary_row_count == 0
        and empty_bundle.q_value_row_count == 0
        and empty_summary == []
        and empty_q == [],
    )
    c.ok(
        "validation: missing result_id is rejected",
        raises(
            lambda: ce.build_export_bundle(
                [{"analysis_result": {}}], export_id=EXPORT_ID
            )
        ),
    )
    c.ok(
        "validation: missing analysis_result is rejected",
        raises(
            lambda: ce.build_export_bundle(
                [{"result_id": "res_x"}], export_id=EXPORT_ID
            )
        ),
    )
    c.ok(
        "validation: invalid export id is rejected",
        raises(
            lambda: ce.build_export_bundle(saved, export_id="../bad")
        ),
    )
    broken_q_snapshot = copy.deepcopy(success_snapshot)
    broken_q_snapshot["analysis_result"]["q_rows"] = "bad"
    c.ok(
        "validation: non-list q_rows is rejected",
        raises(
            lambda: ce.build_export_bundle(
                [broken_q_snapshot], export_id=EXPORT_ID
            )
        ),
    )

    # --- no recomputation and no mutation ---
    before = copy.deepcopy(saved)
    calls: list[str] = []
    original_run = engine.run_mfdfa
    original_compute = engine.compute_hq
    original_spectrum = engine.spectrum
    original_robust = engine.spectrum_width_robust
    original_cascade = engine.cascade_theoretical_spectrum
    original_shuffle = engine.shuffled_surrogate_test_details

    def fail(*args, **kwargs):
        calls.append("called")
        raise AssertionError("az export nem számolhat újra")

    engine.run_mfdfa = fail
    engine.compute_hq = fail
    engine.spectrum = fail
    engine.spectrum_width_robust = fail
    engine.cascade_theoretical_spectrum = fail
    engine.shuffled_surrogate_test_details = fail
    try:
        repeated = ce.build_export_bundle(saved, export_id=EXPORT_ID)
    finally:
        engine.run_mfdfa = original_run
        engine.compute_hq = original_compute
        engine.spectrum = original_spectrum
        engine.spectrum_width_robust = original_robust
        engine.cascade_theoretical_spectrum = original_cascade
        engine.shuffled_surrogate_test_details = original_shuffle
    c.ok(
        "recomputation: export uses only saved snapshots",
        not calls,
    )
    c.ok(
        "immutability: export does not mutate saved snapshots",
        saved == before,
    )
    c.ok(
        "determinism: repeated exports are byte-identical",
        repeated.summary_csv == bundle.summary_csv
        and repeated.q_values_csv == bundle.q_values_csv,
    )

    c.finish()


if __name__ == "__main__":
    main()
