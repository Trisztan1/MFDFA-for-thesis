"""Pure CSV serialization for saved MF-DFA result snapshots.

The exporters read only the immutable snapshot dictionaries produced by
``utils.snapshots``. They never call the MF-DFA engine, the surrogate test,
Streamlit, or the uploaded-data store. Nested dictionaries are flattened into
stable, prefixed columns; list-valued fields (``q_rows``) are written to the
separate q-level CSV. Unavailable values become empty CSV fields and finite
floats are written with ``repr`` so the full precision round-trips.

Summary column groups, in order:

1. snapshot identity and provenance (schema, IDs, hashes, versions);
2. the selected surrogate binding (present for uploads even when not run);
3. analysis flags;
4. active-band metrics;
5. sensitivity status, delta, metrics, and band;
6. active, prescribed-primary, and prescribed-sensitivity bands;
7. input QC;
8. MF-DFA configuration;
9. cascade theoretical widths and relative errors;
10. the detailed shuffle summary, including its band and run binding.

Canonical choices: the snapshot-level ``analysis_status``,
``primary_analysis_eligible``, ``exclusion_reason``, ``config_hash``, and
``band_rule_version`` are exported once. ``analysis_result["sensitivity_band"]``
is not duplicated because it equals ``prescribed_sensitivity_band``. The
cascade parameter is already exported as top-level ``split_p``; theoretical
alpha minima/maxima are UI-only and are not part of this schema.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, Sequence, cast

import numpy as np


SUMMARY_FILENAME_TEMPLATE = "mfdfa_{prefix}summary_{export_id}.csv"
Q_VALUES_FILENAME_TEMPLATE = "mfdfa_{prefix}q_values_{export_id}.csv"

_EXPORT_ID_RE = re.compile(r"[0-9]{8}T[0-9]{6}Z")

METRIC_FIELDS = (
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

BAND_FIELDS = (
    "fit_start_index",
    "fit_end_index_exclusive",
    "scale_start",
    "scale_end",
    "fit_point_count",
    "fit_decades",
)

QC_FIELDS = (
    "n_observations",
    "zero_pct",
    "longest_zero_run",
    "longest_nonzero_const_run",
    "longest_const_run",
    "n_quarter",
    "s_min",
    "start_ok",
    "span_ok",
)

CONFIG_FIELDS = (
    "lag_start_log10",
    "lag_stop_log10",
    "lag_num_requested",
    "lag_count_effective",
    "q_start",
    "q_stop",
    "q_num_requested",
    "q_count_effective",
    "dfa_order",
    "robust_q_width_max",
    "robust_positive_q_only",
    "robust_f_floor",
    "band_margin_factor",
    "min_decades",
    "min_band_points",
)

SURROGATE_BINDING_FIELDS = (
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

SOFTWARE_VERSION_FIELDS = (
    "python",
    "mfdfa",
    "numpy",
    "pandas",
    "streamlit",
)

CASCADE_FIELDS = (
    "theoretical_delta_alpha_robust",
    "theoretical_delta_alpha_raw",
    "theoretical_delta_alpha_asymptotic",
    "relative_error_robust_finite_pct",
    "relative_error_raw_finite_pct",
    "relative_error_robust_asymptotic_pct",
    "relative_error_raw_asymptotic_pct",
)

SHUFFLE_FIELDS = (
    "shuffle_method",
    "shuffle_status",
    "shuffle_failure_reason",
    "shuffle_failure_message",
    "shuffle_observed_delta_alpha_robust",
    "shuffle_n_requested",
    "shuffle_n_valid",
    "shuffle_seed",
    "shuffle_mean",
    "shuffle_median",
    "shuffle_std",
    "shuffle_min",
    "shuffle_max",
    "shuffle_percentile_2_5",
    "shuffle_percentile_97_5",
    "shuffle_k",
    "shuffle_p_value",
    "shuffle_k_over_n",
    "shuffle_band_matches_observed",
)

SUMMARY_COLUMNS: tuple[str, ...] = (
    (
        "schema_version",
        "result_id",
        "snapshot_key",
        "created_at_utc",
        "source_file",
        "input_file_sha256",
        "analysis_signal_sha256",
        "signal_type",
        "participant_id",
        "puzzle_order",
        "puzzle_hardness",
        "group_label",
        "display_sampling_rate_hz",
        "app_revision",
    )
    + tuple(
        f"software_version_{field}" for field in SOFTWARE_VERSION_FIELDS
    )
    + (
        "config_hash",
        "band_rule_version",
        "analysis_status",
        "primary_analysis_eligible",
        "exclusion_reason",
        "n_levels",
        "split_p",
        "generation_seed",
    )
    + tuple(
        f"surrogate_binding_{field}"
        for field in SURROGATE_BINDING_FIELDS
    )
    + (
        "is_prespecified_band",
        "active_band_matches_primary",
        "rule_available",
        "fit_valid",
        "can_fit",
        "identity_metadata_valid",
    )
    + METRIC_FIELDS
    + (
        "sensitivity_status",
        "delta_alpha_sensitivity_minus_primary",
    )
    + tuple(f"sensitivity_{field}" for field in METRIC_FIELDS)
    + tuple(f"active_band_{field}" for field in BAND_FIELDS)
    + tuple(
        f"prescribed_primary_band_{field}" for field in BAND_FIELDS
    )
    + tuple(
        f"prescribed_sensitivity_band_{field}" for field in BAND_FIELDS
    )
    + tuple(f"qc_{field}" for field in QC_FIELDS)
    + tuple(f"config_{field}" for field in CONFIG_FIELDS)
    + tuple(f"cascade_{field}" for field in CASCADE_FIELDS)
    + SHUFFLE_FIELDS
    + tuple(f"shuffle_active_band_{field}" for field in BAND_FIELDS)
    + tuple(
        f"shuffle_binding_{field}"
        for field in SURROGATE_BINDING_FIELDS
    )
)

Q_VALUE_COLUMNS: tuple[str, ...] = (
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
)


@dataclass(frozen=True)
class ExportBundle:
    """The two client-side CSV files produced from one snapshot collection."""

    export_id: str
    summary_filename: str
    q_values_filename: str
    summary_csv: bytes
    q_values_csv: bytes
    summary_row_count: int
    q_value_row_count: int


def new_export_id(now: datetime | None = None) -> str:
    """Return a filesystem-safe UTC timestamp used to name both CSV files."""
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    else:
        moment = moment.astimezone(timezone.utc)
    return moment.strftime("%Y%m%dT%H%M%SZ")


def _validate_export_id(export_id: str) -> str:
    if _EXPORT_ID_RE.fullmatch(export_id) is None:
        raise ValueError("Az export azonosító formátuma érvénytelen.")
    return export_id


def _mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return cast(dict[str, Any], value)
    return {}


def _flatten(
    prefix: str, value: Any, fields: Sequence[str]
) -> dict[str, Any]:
    mapping = _mapping(value)
    return {f"{prefix}{field}": mapping.get(field) for field in fields}


def _require_snapshot(snapshot: Any) -> tuple[str, dict[str, Any]]:
    if not isinstance(snapshot, dict):
        raise ValueError("A mentett eredmény formátuma érvénytelen.")
    result_id = snapshot.get("result_id")
    if not isinstance(result_id, str) or not result_id:
        raise ValueError("A mentett eredmény azonosítója hiányzik.")
    analysis = snapshot.get("analysis_result")
    if not isinstance(analysis, dict):
        raise ValueError(
            f"A mentett eredmény ({result_id}) elemzési adatai hiányoznak."
        )
    return result_id, cast(dict[str, Any], analysis)


def summary_row(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Flatten one snapshot into the documented summary schema."""
    result_id, analysis = _require_snapshot(snapshot)
    row: dict[str, Any] = {
        "schema_version": snapshot.get("schema_version"),
        "result_id": result_id,
        "snapshot_key": snapshot.get("snapshot_key"),
        "created_at_utc": snapshot.get("created_at_utc"),
        "source_file": snapshot.get("source_file"),
        "input_file_sha256": snapshot.get("input_file_sha256"),
        "analysis_signal_sha256": snapshot.get("analysis_signal_sha256"),
        "signal_type": snapshot.get("signal_type"),
        "participant_id": snapshot.get("participant_id"),
        "puzzle_order": snapshot.get("puzzle_order"),
        "puzzle_hardness": snapshot.get("puzzle_hardness"),
        "group_label": snapshot.get("group_label"),
        "display_sampling_rate_hz": snapshot.get(
            "display_sampling_rate_hz"
        ),
        "app_revision": snapshot.get("app_revision"),
        "config_hash": snapshot.get("config_hash"),
        "band_rule_version": snapshot.get("band_rule_version"),
        "analysis_status": snapshot.get("analysis_status"),
        "primary_analysis_eligible": snapshot.get(
            "primary_analysis_eligible"
        ),
        "exclusion_reason": snapshot.get("exclusion_reason"),
        "n_levels": snapshot.get("n_levels"),
        "split_p": snapshot.get("split_p"),
        "generation_seed": snapshot.get("generation_seed"),
    }
    row.update(
        _flatten(
            "software_version_",
            snapshot.get("software_versions"),
            SOFTWARE_VERSION_FIELDS,
        )
    )
    row.update(
        _flatten(
            "surrogate_binding_",
            snapshot.get("surrogate_binding"),
            SURROGATE_BINDING_FIELDS,
        )
    )
    row.update({
        "is_prespecified_band": analysis.get("is_prespecified_band"),
        "active_band_matches_primary": analysis.get(
            "active_band_matches_primary"
        ),
        "rule_available": analysis.get("rule_available"),
        "fit_valid": analysis.get("fit_valid"),
        "can_fit": analysis.get("can_fit"),
        "identity_metadata_valid": _mapping(
            analysis.get("identity")
        ).get("metadata_valid"),
    })
    row.update(_flatten("", analysis, METRIC_FIELDS))
    row.update({
        "sensitivity_status": analysis.get("sensitivity_status"),
        "delta_alpha_sensitivity_minus_primary": analysis.get(
            "delta_alpha_sensitivity_minus_primary"
        ),
    })
    row.update(
        _flatten(
            "sensitivity_",
            analysis.get("sensitivity_metrics"),
            METRIC_FIELDS,
        )
    )
    row.update(
        _flatten(
            "active_band_", analysis.get("active_band"), BAND_FIELDS
        )
    )
    row.update(
        _flatten(
            "prescribed_primary_band_",
            analysis.get("prescribed_primary_band"),
            BAND_FIELDS,
        )
    )
    row.update(
        _flatten(
            "prescribed_sensitivity_band_",
            analysis.get("prescribed_sensitivity_band"),
            BAND_FIELDS,
        )
    )
    row.update(_flatten("qc_", analysis.get("qc"), QC_FIELDS))
    row.update(
        _flatten("config_", analysis.get("config"), CONFIG_FIELDS)
    )
    row.update(
        _flatten(
            "cascade_",
            analysis.get("cascade_reference"),
            CASCADE_FIELDS,
        )
    )
    row.update({field: analysis.get(field) for field in SHUFFLE_FIELDS})
    row.update(
        _flatten(
            "shuffle_active_band_",
            analysis.get("shuffle_active_band"),
            BAND_FIELDS,
        )
    )
    row.update(
        _flatten(
            "shuffle_binding_",
            analysis.get("shuffle_binding"),
            SURROGATE_BINDING_FIELDS,
        )
    )

    missing = set(SUMMARY_COLUMNS) - set(row)
    if missing:
        raise ValueError(
            "Az export sémája hiányos: " + ", ".join(sorted(missing))
        )
    return row


def summary_rows(
    saved: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return one flattened summary row per saved snapshot, in saved order."""
    return [summary_row(snapshot) for snapshot in saved]


def q_value_rows(
    saved: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return one row per ``result_id × band × q`` in stored order."""
    rows: list[dict[str, Any]] = []
    for snapshot in saved:
        result_id, analysis = _require_snapshot(snapshot)
        stored_rows = analysis.get("q_rows")
        if stored_rows is None:
            stored_rows = []
        if not isinstance(stored_rows, list):
            raise ValueError(
                f"A mentett eredmény ({result_id}) q-értékei érvénytelenek."
            )
        for stored_row in stored_rows:
            if not isinstance(stored_row, dict):
                raise ValueError(
                    f"A mentett eredmény ({result_id}) q-sora érvénytelen."
                )
            row: dict[str, Any] = {"result_id": result_id}
            for field in Q_VALUE_COLUMNS[1:]:
                row[field] = stored_row.get(field)
            rows.append(row)
    return rows


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "True" if bool(value) else "False"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not np.isfinite(number):
            return ""
        return repr(number)
    if isinstance(value, str):
        return value
    raise ValueError(
        "Nem exportálható cellatípus: " + type(value).__name__
    )


def _csv_bytes(
    rows: Sequence[dict[str, Any]], columns: Sequence[str]
) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        missing = set(columns) - set(row)
        if missing:
            raise ValueError(
                "Az export sora hiányos: " + ", ".join(sorted(missing))
            )
        writer.writerow([_cell(row[column]) for column in columns])
    return buffer.getvalue().encode("utf-8")


def build_export_bundle(
    saved: Iterable[dict[str, Any]],
    *,
    export_id: str | None = None,
    filename_prefix: str = "",
) -> ExportBundle:
    """Serialize the saved snapshots into the summary and q-level CSVs."""
    if filename_prefix not in ("", "manual_"):
        raise ValueError("Az export fájlnév-előtagja érvénytelen.")
    snapshots = list(saved)
    resolved_export_id = (
        new_export_id() if export_id is None else _validate_export_id(export_id)
    )
    summary_records = summary_rows(snapshots)
    q_records = q_value_rows(snapshots)
    return ExportBundle(
        export_id=resolved_export_id,
        summary_filename=SUMMARY_FILENAME_TEMPLATE.format(
            prefix=filename_prefix,
            export_id=resolved_export_id,
        ),
        q_values_filename=Q_VALUES_FILENAME_TEMPLATE.format(
            prefix=filename_prefix,
            export_id=resolved_export_id,
        ),
        summary_csv=_csv_bytes(summary_records, SUMMARY_COLUMNS),
        q_values_csv=_csv_bytes(q_records, Q_VALUE_COLUMNS),
        summary_row_count=len(summary_records),
        q_value_row_count=len(q_records),
    )
