"""Immutable result snapshots and provenance for the MF-DFA session collection.

This module is pure: it does not read Streamlit state or write downloads. The
page supplies the current shared result, signal, identity, and upload/source
metadata; snapshot builders deep-copy the result and attach provenance.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.metadata
import json
import platform
import re
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from utils import results as rr


SNAPSHOT_SCHEMA_VERSION = "2"
PROJECT_ROOT = Path(__file__).resolve().parent.parent

_PARTICIPANT_RE = re.compile(r"v\.sz\._[1-9][0-9]*$")
_SHA256_RE = re.compile(r"[0-9a-f]{64}$")
_GROUP_LABELS = ("amateur", "advanced", "master")
_SIGNAL_TYPES = ("upload", "cascade")

# Fixed presentation order for every participant (feature.md R1).
PUZZLE_HARDNESS_BY_ORDER: dict[int, str] = {
    1: "easy",
    2: "medium",
    3: "hard",
    4: "hard",
    5: "easy",
    6: "medium",
    7: "hard",
    8: "medium",
    9: "easy",
}
PUZZLE_HARDNESS_LABELS = ("easy", "medium", "hard")


def _hardness_for_order(order: Any) -> str | None:
    if isinstance(order, (bool, np.bool_)) or not isinstance(
        order, (int, np.integer)
    ):
        return None
    return PUZZLE_HARDNESS_BY_ORDER.get(int(order))


def puzzle_hardness(order: Any) -> str | None:
    """Return the fixed hardness label for a puzzle order, or ``None``."""
    return _hardness_for_order(order)


def app_revision() -> str:
    """Return the current git commit, or ``unknown`` outside a git checkout."""
    try:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=str(PROJECT_ROOT),
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return revision or "unknown"


def software_versions() -> dict[str, str]:
    """Record the software versions required by the snapshot provenance."""
    def version(distribution: str) -> str:
        try:
            return importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            return "unknown"

    return {
        "python": platform.python_version(),
        "mfdfa": version("MFDFA"),
        "numpy": version("numpy"),
        "pandas": version("pandas"),
        "streamlit": version("streamlit"),
    }


def _json_native(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_native(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_native(item) for item in value]
    if isinstance(value, np.ndarray):
        return [_json_native(item) for item in value.tolist()]
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value)
    return value


def snapshot_key(snapshot: dict[str, Any]) -> str:
    """Canonical hash of snapshot content, excluding identity/time fields."""
    payload = {
        key: value for key, value in snapshot.items()
        if key not in ("result_id", "created_at_utc", "snapshot_key")
    }
    serialized = json.dumps(
        _json_native(payload),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def is_duplicate_snapshot(
    candidate: dict[str, Any], saved: list[dict[str, Any]]
) -> bool:
    key = candidate.get("snapshot_key")
    return any(item.get("snapshot_key") == key for item in saved)


def primary_config_hashes(saved: list[dict[str, Any]]) -> list[str]:
    """Return sorted config hashes from primary-eligible saved snapshots."""
    hashes = {
        str(item.get("config_hash"))
        for item in saved
        if item.get("primary_analysis_eligible") and item.get("config_hash")
    }
    return sorted(hashes)


_PROTOCOL_CONFIG_FIELDS = (
    "lag_start_log10",
    "lag_num_requested",
    "q_start",
    "q_stop",
    "q_num_requested",
    "dfa_order",
    "robust_q_width_max",
    "robust_positive_q_only",
    "robust_f_floor",
    "band_margin_factor",
    "min_decades",
    "min_band_points",
    "band_rule_version",
)


def protocol_payload(
    config: dict[str, Any], n_observations: int
) -> dict[str, Any]:
    """Return the canonical requested-protocol payload for a config."""
    payload = {
        field: config.get(field) for field in _PROTOCOL_CONFIG_FIELDS
    }
    lag_stop = config.get("lag_stop_log10")
    n = int(n_observations)
    if (
        isinstance(lag_stop, (int, float))
        and n >= 4
        and abs(float(lag_stop) - np.log10(n // 4)) <= 1e-12
    ):
        payload["lag_stop_token"] = "N//4"
    else:
        payload["lag_stop_token"] = lag_stop
    return payload


def protocol_fingerprint_from_config(
    config: dict[str, Any], n_observations: int
) -> str:
    """Hash the canonical requested-protocol payload of a config dict."""
    payload = protocol_payload(config, n_observations)
    serialized = json.dumps(
        _json_native(payload),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def protocol_fingerprint(snapshot: dict[str, Any]) -> str:
    """Hash the requested protocol fields of one saved snapshot."""
    analysis = snapshot.get("analysis_result")
    if not isinstance(analysis, dict):
        raise ValueError(
            "A mentett eredmény elemzési adatai hiányoznak; a "
            "protocol-ujjlenyomat nem számítható."
        )
    config = analysis.get("config")
    if not isinstance(config, dict):
        raise ValueError(
            "A konfiguráció hiányzik; a protocol-ujjlenyomat nem számítható."
        )
    qc = analysis.get("qc")
    n_value = qc.get("n_observations") if isinstance(qc, dict) else None
    n_observations = (
        int(n_value)
        if isinstance(n_value, (int, float, str))
        else 0
    )
    return protocol_fingerprint_from_config(config, n_observations)


def primary_protocol_fingerprints(
    saved: list[dict[str, Any]],
) -> list[str]:
    """Return sorted fingerprints from primary-eligible saved snapshots."""
    fingerprints = set()
    for item in saved:
        if not item.get("primary_analysis_eligible"):
            continue
        try:
            fingerprints.add(protocol_fingerprint(item))
        except ValueError:
            continue
    return sorted(fingerprints)


def _require_upload_identity(identity: dict[str, Any]) -> tuple[str, int, str]:
    if not identity.get("metadata_valid"):
        raise ValueError(
            "A feltöltött eredmény mentéséhez érvényes vizsgálati személy-, "
            "feladvány- és csoportadat szükséges."
        )

    participant_id = str(identity.get("participant_id") or "").strip()
    if not _PARTICIPANT_RE.fullmatch(participant_id):
        raise ValueError("A vizsgálati személy azonosítója érvénytelen.")

    puzzle_value = identity.get("puzzle_order")
    if isinstance(puzzle_value, bool) or puzzle_value is None:
        raise ValueError("A feladvány sorozatszáma pozitív egész legyen.")
    try:
        puzzle_order = int(str(puzzle_value))
    except (TypeError, ValueError):
        raise ValueError(
            "A feladvány sorozatszáma pozitív egész legyen."
        ) from None
    if puzzle_order <= 0:
        raise ValueError("A feladvány sorozatszáma pozitív egész legyen.")

    group_label = str(identity.get("group_label") or "")
    if group_label not in _GROUP_LABELS:
        raise ValueError("A csoport értéke amateur, advanced vagy master lehet.")
    return participant_id, puzzle_order, group_label


def build_snapshot(
    result: dict[str, Any],
    *,
    signal: Any,
    identity: dict[str, Any] | None,
    source_file: str | None,
    input_file_sha256: str | None,
    display_sampling_rate_hz: int | float | None,
    cascade_generation: dict[str, Any] | None,
    current_shuffle_binding: dict[str, Any] | None,
    puzzle_hardness: str | None = None,
) -> dict[str, Any]:
    """Build one immutable, provenance-stamped result snapshot.

    ``result`` is the shared result object after the optional shuffle summary
    has been attached. Upload snapshots require valid identity and original-file
    hash; cascade snapshots require their generation parameters.
    """
    analysis_result = copy.deepcopy(result)
    signal_type = analysis_result.get("signal_type")
    if signal_type not in _SIGNAL_TYPES:
        raise ValueError("Ismeretlen jeltípus; a mentés nem lehetséges.")

    if (
        puzzle_hardness is not None
        and puzzle_hardness not in PUZZLE_HARDNESS_LABELS
    ):
        raise ValueError(
            "A feladvány nehézsége easy, medium vagy hard lehet."
        )

    if analysis_result.get("shuffle_status") not in (
        rr.SHUFFLE_NOT_RUN,
        rr.SHUFFLE_SUCCESS,
        rr.SHUFFLE_FAILED,
    ):
        analysis_result.update(rr.empty_shuffle_summary())

    analysis_status = analysis_result.get("analysis_status")
    if not isinstance(analysis_status, str):
        raise ValueError("Az eredmény állapota hiányzik; a mentés nem lehetséges.")

    invalid_analysis = (
        analysis_status in ("invalid_band", "invalid_fit")
        or not bool(analysis_result.get("can_fit"))
    )
    if invalid_analysis:
        analysis_result.update(rr.empty_metrics())
        analysis_result["q_rows"] = []
        analysis_result["cascade_reference"] = None
        analysis_result["sensitivity_metrics"] = None
        analysis_result["delta_alpha_sensitivity_minus_primary"] = None
        analysis_result["sensitivity_status"] = "not_available"
        analysis_result.update(rr.empty_shuffle_summary())

    shuffle_status = analysis_result.get("shuffle_status")
    if shuffle_status in (rr.SHUFFLE_SUCCESS, rr.SHUFFLE_FAILED):
        if current_shuffle_binding is None:
            raise ValueError(
                "A surrogate eredmény konfigurációkötése hiányzik; a mentés "
                "nem lehetséges."
            )
        if not rr.shuffle_summary_matches(
            analysis_result, current_shuffle_binding
        ):
            raise ValueError(
                "A surrogate eredmény elavult; a mentés előtt futtasd újra "
                "a tesztet az aktuális beállításokkal."
            )
        if (
            analysis_result.get("shuffle_active_band")
            != analysis_result.get("active_band")
        ):
            raise ValueError(
                "A surrogate eredmény nem az aktív sávon készült; a mentés "
                "nem lehetséges."
            )

    config = analysis_result.get("config")
    if not isinstance(config, dict):
        raise ValueError("A konfiguráció hiányzik; a mentés nem lehetséges.")
    config_hash = config.get("config_hash")
    band_rule_version = config.get("band_rule_version")
    if not isinstance(config_hash, str) or not config_hash:
        raise ValueError("A konfiguráció-hash hiányzik; a mentés nem lehetséges.")
    if not isinstance(band_rule_version, str) or not band_rule_version:
        raise ValueError("A sávszabály-verzió hiányzik; a mentés nem lehetséges.")

    participant_id: str | None = None
    puzzle_order: int | None = None
    group_label: str | None = None
    sampling_rate: float | None = None
    n_levels: int | None = None
    split_p: float | None = None
    generation_seed: int | None = None
    surrogate_binding: dict[str, Any] | None = None

    if signal_type == "upload":
        if identity is None:
            raise ValueError(
                "A feltöltött eredmény mentéséhez azonosítóadatok szükségesek."
            )
        if not isinstance(current_shuffle_binding, dict):
            raise ValueError(
                "A feltöltött eredmény mentéséhez a surrogate "
                "konfigurációkötés szükséges."
            )
        surrogate_binding = copy.deepcopy(current_shuffle_binding)
        participant_id, puzzle_order, group_label = _require_upload_identity(identity)
        if not isinstance(source_file, str) or not source_file:
            raise ValueError("A forrásfájl neve hiányzik; a mentés nem lehetséges.")
        if (
            not isinstance(input_file_sha256, str)
            or _SHA256_RE.fullmatch(input_file_sha256) is None
        ):
            raise ValueError(
                "A feltöltött fájl eredeti SHA-256 hash-e hiányzik vagy "
                "érvénytelen; töltsd fel újra a fájlt."
            )
        analysis_result["identity"] = copy.deepcopy(identity)
        if display_sampling_rate_hz is not None:
            sampling_rate = float(display_sampling_rate_hz)
    else:
        analysis_result.pop("identity", None)
        if not isinstance(cascade_generation, dict):
            raise ValueError(
                "A kaszkád-generálási paraméterek hiányoznak; a mentés nem "
                "lehetséges."
            )
        try:
            n_levels = int(cascade_generation["n_levels"])
            split_p = float(cascade_generation["split_p"])
            generation_seed = int(cascade_generation["generation_seed"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(
                "A kaszkád-generálási paraméterek hiányosak; a mentés nem "
                "lehetséges."
            ) from None

    if signal_type == "cascade":
        resolved_hardness = None
    elif puzzle_hardness is not None:
        resolved_hardness = puzzle_hardness
    else:
        resolved_hardness = _hardness_for_order(puzzle_order)

    snapshot: dict[str, Any] = {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "result_id": f"res_{uuid.uuid4().hex}",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_file": source_file if signal_type == "upload" else None,
        "input_file_sha256": (
            input_file_sha256 if signal_type == "upload" else None
        ),
        "analysis_signal_sha256": rr.analysis_signal_sha256(signal),
        "signal_type": signal_type,
        "participant_id": participant_id,
        "puzzle_order": puzzle_order,
        "puzzle_hardness": resolved_hardness,
        "group_label": group_label,
        "display_sampling_rate_hz": sampling_rate,
        "app_revision": app_revision(),
        "software_versions": software_versions(),
        "config_hash": config_hash,
        "band_rule_version": band_rule_version,
        "analysis_status": analysis_status,
        "primary_analysis_eligible": bool(
            analysis_result.get("primary_analysis_eligible")
        ),
        "exclusion_reason": analysis_result.get("exclusion_reason"),
        "n_levels": n_levels,
        "split_p": split_p,
        "generation_seed": generation_seed,
        "surrogate_binding": surrogate_binding,
        "analysis_result": analysis_result,
    }
    snapshot["snapshot_key"] = snapshot_key(snapshot)
    return snapshot
