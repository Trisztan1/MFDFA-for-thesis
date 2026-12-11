"""Pure batch preflight, puzzle-order resolution, and per-file runner.

The module never imports Streamlit. The upload page owns widget state and
rendering; this module owns the deterministic eligibility, ordering, analysis,
snapshot construction, and outcome counting.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Callable, Sequence

import numpy as np

import mfdfa_engine
from utils import pages_logic as pl
from utils import pipeline
from utils import results as rr
from utils import snapshots as rs


# Fixed batch protocol (feature.md R12).
LAG_START = 0.5
LAG_NUM = 100
Q_START = -5.0
Q_STOP = 5.0
Q_NUM = 101
ORDER = 1
Q_WIDTH_MAX = 4
POSITIVE_Q_ONLY = False
F_FLOOR = 0.0

# Session-state keys owned by the upload page's batch panel.
BATCH_PARTICIPANT_KEY = "mfdfa_batch_participant_id"
BATCH_GROUP_KEY = "mfdfa_batch_group_label"
BATCH_SAMPLING_RATE_KEY = "mfdfa_batch_sampling_rate"
BATCH_SHUFFLE_KEY = "mfdfa_batch_shuffle_enabled"
BATCH_N_SURROGATES_KEY = "mfdfa_batch_n_surrogates"
BATCH_SEED_KEY = "mfdfa_batch_seed"
BATCH_CLEAR_AFTER_KEY = "mfdfa_batch_clear_after"
BATCH_OUTCOME_KEY = "mfdfa_batch_outcome"
BATCH_CONFIRM_KEY = "mfdfa_batch_confirm"
BATCH_CONFIRM_SIGNATURE_KEY = "mfdfa_batch_confirm_signature"
BATCH_GUARD_SIGNATURE_KEY = "mfdfa_batch_guard_signature"
BATCH_CONFIRM_RESET_KEY = "mfdfa_batch_confirm_reset"
BATCH_RESET_PARTICIPANT_KEY = "mfdfa_batch_reset_participant"

_PUZZLE_RE = re.compile(r"^puzzle_([0-9]+)\.csv$", re.IGNORECASE)
_SHA256_RE = re.compile(r"[0-9a-f]{64}$")


@dataclass(frozen=True)
class PreflightResult:
    """Eligibility of one uploaded frame before any MF-DFA computation."""

    eligible: bool
    n_observations: int
    reason: str | None
    signal: Any | None


@dataclass(frozen=True)
class BatchFile:
    """One uploaded file as seen by the batch panel."""

    filename: str
    frame: Any
    upload_hash: str | None
    preflight: PreflightResult


@dataclass(frozen=True)
class ResolvedFile:
    """One uploaded file after puzzle-order and hardness resolution."""

    file: BatchFile
    puzzle_order: int | None
    order_source: str | None
    hardness: str | None
    skip_reason: str | None


@dataclass
class BatchOutcome:
    """Counts, per-file rows, and new snapshots from one batch run."""

    saved: int
    duplicates: int
    skipped: int
    failed: int
    rows: list[dict[str, Any]]
    snapshots: list[dict[str, Any]]
    clear_after_requested: bool = False
    clear_after_applied: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "saved": self.saved,
            "duplicates": self.duplicates,
            "skipped": self.skipped,
            "failed": self.failed,
            "rows": [dict(row) for row in self.rows],
            "clear_after_requested": self.clear_after_requested,
            "clear_after_applied": self.clear_after_applied,
        }


@dataclass
class GuardResult:
    """Pre-run blocks, confirmations, exact duplicates, and guard hash."""

    block_messages: list[str]
    confirmation_messages: list[str]
    duplicates: dict[str, str]
    guard_signature: str
    legacy_schema: bool

    @property
    def blocked(self) -> bool:
        return bool(self.block_messages)


def _signature_payload(
    *,
    participant_id: str,
    puzzle_order: int,
    group_label: str,
    original_hash: str,
    source_file: str,
    sampling_rate: float,
    schema_version: str,
    protocol_fingerprint: str,
    shuffle_state: str,
    n_surrogates: int | None,
    seed: int | None,
    app_revision: str,
    software_versions: dict[str, str],
) -> dict[str, Any]:
    return {
        "participant_id": participant_id,
        "puzzle_order": int(puzzle_order),
        "group_label": group_label,
        "original_hash": original_hash,
        "source_file": source_file,
        "sampling_rate": float(sampling_rate),
        "schema_version": schema_version,
        "protocol_fingerprint": protocol_fingerprint,
        "shuffle_state": shuffle_state,
        "n_surrogates": (
            None if n_surrogates is None else int(n_surrogates)
        ),
        "seed": None if seed is None else int(seed),
        "app_revision": app_revision,
        "software_versions": {
            str(key): str(value)
            for key, value in software_versions.items()
        },
    }


def canonical_shuffle_state(snapshot: dict[str, Any]) -> str:
    """Return ``off``, ``on``, ``not_applicable``, or ``unknown``."""
    analysis = snapshot.get("analysis_result")
    if not isinstance(analysis, dict):
        return "unknown"
    status = str(
        snapshot.get("analysis_status")
        or analysis.get("analysis_status")
        or ""
    )
    if status in ("invalid_band", "invalid_fit"):
        return "not_applicable"
    if analysis.get("can_fit") is False:
        return "not_applicable"
    shuffle_status = str(analysis.get("shuffle_status") or "")
    if shuffle_status == rr.SHUFFLE_NOT_RUN:
        return "off"
    if shuffle_status in (rr.SHUFFLE_SUCCESS, rr.SHUFFLE_FAILED):
        return "on"
    return "unknown"


def snapshot_signature(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Build the canonical execution signature of one saved snapshot."""
    binding = snapshot.get("surrogate_binding")
    if not isinstance(binding, dict):
        binding = {}
    software_versions = snapshot.get("software_versions")
    if not isinstance(software_versions, dict):
        software_versions = {}
    return _signature_payload(
        participant_id=str(snapshot.get("participant_id") or ""),
        puzzle_order=int(snapshot.get("puzzle_order") or 0),
        group_label=str(snapshot.get("group_label") or ""),
        original_hash=str(snapshot.get("input_file_sha256") or ""),
        source_file=str(snapshot.get("source_file") or ""),
        sampling_rate=float(snapshot.get("display_sampling_rate_hz") or 0.0),
        schema_version=str(snapshot.get("schema_version") or ""),
        protocol_fingerprint=rs.protocol_fingerprint(snapshot),
        shuffle_state=canonical_shuffle_state(snapshot),
        n_surrogates=binding.get("n_surrogates"),
        seed=binding.get("seed"),
        app_revision=str(snapshot.get("app_revision") or ""),
        software_versions=software_versions,
    )


def batch_protocol_config(n_observations: int) -> dict[str, Any]:
    """Return the fixed batch config in the shared config shape."""
    return {
        "lag_start_log10": LAG_START,
        "lag_stop_log10": pl.lag_stop_default(n_observations),
        "lag_num_requested": LAG_NUM,
        "q_start": Q_START,
        "q_stop": Q_STOP,
        "q_num_requested": Q_NUM,
        "dfa_order": ORDER,
        "robust_q_width_max": float(Q_WIDTH_MAX),
        "robust_positive_q_only": POSITIVE_Q_ONLY,
        "robust_f_floor": float(F_FLOOR),
        "band_margin_factor": pl.BAND_MARGIN_FACTOR,
        "min_decades": pl.MIN_DECADES,
        "min_band_points": pl.MIN_BAND_POINTS,
        "band_rule_version": rr.BAND_RULE_VERSION,
    }


def incoming_protocol_fingerprint(n_observations: int) -> str:
    """Compute the protocol fingerprint without running MF-DFA."""
    return rs.protocol_fingerprint_from_config(
        batch_protocol_config(n_observations),
        n_observations,
    )


def incoming_signature(
    item: ResolvedFile,
    *,
    participant_id: str,
    group_label: str,
    sampling_rate: float,
    shuffle_enabled: bool,
    n_surrogates: int,
    seed: int,
    app_revision: str,
    software_versions: dict[str, str],
) -> dict[str, Any]:
    """Build the pre-run execution signature of one eligible file."""
    return _signature_payload(
        participant_id=participant_id,
        puzzle_order=int(item.puzzle_order or 0),
        group_label=group_label,
        original_hash=str(item.file.upload_hash or ""),
        source_file=item.file.filename,
        sampling_rate=float(sampling_rate),
        schema_version=rs.SNAPSHOT_SCHEMA_VERSION,
        protocol_fingerprint=incoming_protocol_fingerprint(
            item.file.preflight.n_observations
        ),
        shuffle_state="on" if shuffle_enabled else "off",
        n_surrogates=int(n_surrogates),
        seed=int(seed),
        app_revision=app_revision,
        software_versions=software_versions,
    )


def signature_hash(payload: dict[str, Any]) -> str:
    """Hash a deterministic signature payload."""
    serialized = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        default=str,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _frame_rows(frame: Any) -> int:
    """Return the frame's row count when available, otherwise zero."""
    try:
        return int(frame.shape[0])
    except (AttributeError, IndexError, TypeError, ValueError):
        return 0


def preflight(frame: Any, upload_hash: str | None) -> PreflightResult:
    """Apply the upload-page conversion rules and the MF-DFA length gate."""
    rows = _frame_rows(frame)
    if (
        not isinstance(upload_hash, str)
        or _SHA256_RE.fullmatch(upload_hash) is None
    ):
        return PreflightResult(
            False,
            rows,
            "A feltöltött fájl eredeti SHA-256 hash-e hiányzik vagy "
            "érvénytelen; töltsd fel újra a fájlt.",
            None,
        )

    try:
        if int(frame.shape[1]) != 1:
            return PreflightResult(
                False,
                rows,
                "A CSV-fájl pontosan egy oszlopot tartalmazhat.",
                None,
            )
    except (AttributeError, IndexError, TypeError, ValueError):
        return PreflightResult(
            False, rows, "A CSV-fájl formátuma érvénytelen.", None
        )

    try:
        signal = frame.to_numpy().astype(float).ravel()
    except (TypeError, ValueError):
        return PreflightResult(
            False,
            rows,
            "A CSV-fájl csak numerikus értékeket tartalmazhat.",
            None,
        )

    if not np.isfinite(signal).all():
        return PreflightResult(
            False,
            rows,
            "A jelben nem lehetnek hiányzó vagy nem véges értékek.",
            None,
        )

    n_observations = int(signal.size)
    status = pl.mfdfa_input_status(n_observations)
    if status == "empty":
        return PreflightResult(False, n_observations, "A jel üres.", None)
    if status == "too_short":
        return PreflightResult(
            False,
            n_observations,
            "A jel túl rövid az MF-DFA elemzéshez.",
            None,
        )
    if status == "short":
        return PreflightResult(
            False,
            n_observations,
            "A jel túl rövid az érvényes MF-DFA sávhoz (N/4 < 10).",
            None,
        )
    return PreflightResult(True, n_observations, None, signal)


def resolve_orders(files: Sequence[BatchFile]) -> list[ResolvedFile]:
    """Resolve puzzle orders from filenames, then by eligible insertion order."""
    entries: list[dict[str, Any]] = []
    reserved: set[int] = set()

    for item in files:
        match = _PUZZLE_RE.fullmatch(item.filename)
        if match is not None:
            order = int(match.group(1))
            if order > 0:
                reserved.add(order)
                entries.append({
                    "file": item,
                    "puzzle_order": order,
                    "order_source": "filename",
                    "skip_reason": None,
                })
            else:
                entries.append({
                    "file": item,
                    "puzzle_order": None,
                    "order_source": None,
                    "skip_reason": (
                        "A puzzle_ előtagú fájlnévből nem olvasható pozitív "
                        "feladványsorszám."
                    ),
                })
        elif item.filename.lower().startswith("puzzle_"):
            entries.append({
                "file": item,
                "puzzle_order": None,
                "order_source": None,
                "skip_reason": (
                    "A puzzle_ előtagú fájlnévből nem olvasható pozitív "
                    "feladványsorszám."
                ),
            })
        else:
            entries.append({
                "file": item,
                "puzzle_order": None,
                "order_source": None,
                "skip_reason": None,
            })

    next_order = 1
    for entry in entries:
        if entry["puzzle_order"] is not None or entry["skip_reason"] is not None:
            continue
        if not entry["file"].preflight.eligible:
            continue
        while next_order in reserved:
            next_order += 1
        entry["puzzle_order"] = next_order
        entry["order_source"] = "position"
        reserved.add(next_order)
        next_order += 1

    resolved: list[ResolvedFile] = []
    for entry in entries:
        order = entry["puzzle_order"]
        resolved.append(ResolvedFile(
            file=entry["file"],
            puzzle_order=order,
            order_source=entry["order_source"],
            hardness=rs.puzzle_hardness(order) if order is not None else None,
            skip_reason=entry["skip_reason"],
        ))
    return resolved


def eligible_files(resolved: Sequence[ResolvedFile]) -> list[ResolvedFile]:
    """Return files that pass preflight, ordering, and the skip rules."""
    return [
        item for item in resolved
        if item.file.preflight.eligible
        and item.skip_reason is None
        and item.puzzle_order is not None
    ]


def duplicate_eligible_orders(
    resolved: Sequence[ResolvedFile],
) -> list[int]:
    """Return resolved orders that occur more than once among eligible files."""
    seen: set[int] = set()
    duplicates: set[int] = set()
    for item in eligible_files(resolved):
        assert item.puzzle_order is not None
        if item.puzzle_order in seen:
            duplicates.add(item.puzzle_order)
        else:
            seen.add(item.puzzle_order)
    return sorted(duplicates)


def evaluate_guards(
    resolved: Sequence[ResolvedFile],
    *,
    saved: Sequence[dict[str, Any]],
    participant_id: str,
    group_label: str,
    sampling_rate: float,
    shuffle_enabled: bool,
    n_surrogates: int,
    seed: int,
) -> GuardResult:
    """Evaluate thesis blocks, confirmations, and exact duplicates."""
    block_messages: list[str] = []
    confirmation_messages: list[str] = []
    duplicates: dict[str, str] = {}
    saved_list = list(saved)

    legacy_schema = any(
        str(snapshot.get("schema_version")) != rs.SNAPSHOT_SCHEMA_VERSION
        for snapshot in saved_list
    )
    if legacy_schema:
        block_messages.append(
            "A szakdolgozati gyűjtemény régi sémájú pillanatképet tartalmaz; "
            "a batch nem futtatható, amíg a gyűjteményt nem törlöd."
        )

    duplicate_orders = duplicate_eligible_orders(resolved)
    if duplicate_orders:
        block_messages.append(
            "Duplikált feladványsorszámok vannak a feldolgozható fájlok "
            "között: "
            + ", ".join(str(order) for order in duplicate_orders)
            + "."
        )

    if legacy_schema:
        block_messages = list(dict.fromkeys(block_messages))
        guard_payload = {
            "participant_id": participant_id,
            "group_label": group_label,
            "sampling_rate": float(sampling_rate),
            "shuffle_enabled": bool(shuffle_enabled),
            "n_surrogates": int(n_surrogates),
            "seed": int(seed),
            "blocks": block_messages,
            "confirmations": [],
            "duplicates": {},
            "files": [],
            "saved": [
                {
                    "result_id": snapshot.get("result_id"),
                    "snapshot_key": snapshot.get("snapshot_key"),
                    "schema_version": snapshot.get("schema_version"),
                }
                for snapshot in saved_list
            ],
        }
        return GuardResult(
            block_messages=block_messages,
            confirmation_messages=[],
            duplicates={},
            guard_signature=signature_hash(guard_payload),
            legacy_schema=True,
        )

    app_revision = rs.app_revision()
    software_versions = rs.software_versions()
    eligible = eligible_files(resolved)

    for item in eligible:
        assert item.puzzle_order is not None
        incoming = incoming_signature(
            item,
            participant_id=participant_id,
            group_label=group_label,
            sampling_rate=sampling_rate,
            shuffle_enabled=shuffle_enabled,
            n_surrogates=n_surrogates,
            seed=seed,
            app_revision=app_revision,
            software_versions=software_versions,
        )
        incoming_hash = str(item.file.upload_hash or "")

        same_hash_saved = [
            snapshot for snapshot in saved_list
            if str(snapshot.get("input_file_sha256") or "") == incoming_hash
        ]
        for prior in same_hash_saved:
            prior_participant = str(prior.get("participant_id") or "")
            if prior_participant != participant_id:
                block_messages.append(
                    f"A(z) `{item.file.filename}` fájl tartalma már mentve "
                    f"van `{prior_participant}` vizsgálati személyhez; más "
                    "személyhez nem tölthető fel."
                )
                continue
            prior_puzzle = prior.get("puzzle_order")
            if (
                prior_puzzle is not None
                and int(prior_puzzle) != item.puzzle_order
            ):
                confirmation_messages.append(
                    f"A(z) `{item.file.filename}` fájl tartalma már "
                    f"`{participant_id}` személyhez `{prior_puzzle}` "
                    f"feladványként mentve van; az új `{item.puzzle_order}` "
                    "feladványszám megerősítést igényel."
                )

        same_slot = [
            snapshot for snapshot in saved_list
            if str(snapshot.get("participant_id") or "") == participant_id
            and snapshot.get("puzzle_order") is not None
            and snapshot.get("puzzle_order") == item.puzzle_order
        ]

        different_hash = [
            snapshot for snapshot in same_slot
            if str(snapshot.get("input_file_sha256") or "") != incoming_hash
        ]
        if different_hash:
            prior = different_hash[0]
            block_messages.append(
                f"A(z) `{item.file.filename}` fájl eltér a korábban mentett "
                f"`{prior.get('source_file') or '—'}` fájltól "
                f"(`{participant_id}`, {item.puzzle_order}. feladvány); "
                "a megváltozott tartalom nem cserélhető le."
            )
            continue

        prior_signatures: list[tuple[dict[str, Any], dict[str, Any]]] = []
        signature_error = False
        exact = None
        for prior in same_slot:
            try:
                prior_signature = snapshot_signature(prior)
            except ValueError:
                signature_error = True
                block_messages.append(
                    f"A korábban mentett `{prior.get('result_id') or '—'}` "
                    "pillanatkép protocol-ujjlenyomata nem számítható."
                )
                break
            prior_signatures.append((prior, prior_signature))
            if prior_signature == incoming:
                exact = prior
                break
        if signature_error:
            continue
        if exact is not None:
            duplicates[item.file.filename] = str(
                exact.get("result_id") or ""
            )
            continue

        incoming_compare = {
            key: value for key, value in incoming.items()
            if key != "shuffle_state"
        }
        conflicting = []
        for prior, prior_signature in prior_signatures:
            if prior_signature.get("shuffle_state") == "not_applicable":
                prior_compare = {
                    key: value for key, value in prior_signature.items()
                    if key != "shuffle_state"
                }
                if prior_compare == incoming_compare:
                    continue
            conflicting.append(prior)
        if conflicting:
            prior = conflicting[0]
            confirmation_messages.append(
                f"A(z) `{item.file.filename}` fájl ugyanahhoz a személyhez "
                f"és feladványhoz tartozik, de a mentett beállítások "
                f"eltérnek (`{prior.get('result_id') or '—'}`); a felülírás "
                "helyett új pillanatkép készül, ezért megerősítés szükséges."
            )

    for index, first in enumerate(eligible):
        for second in eligible[index + 1:]:
            if (
                first.file.upload_hash
                and first.file.upload_hash == second.file.upload_hash
                and first.puzzle_order != second.puzzle_order
            ):
                confirmation_messages.append(
                    f"A(z) `{first.file.filename}` és "
                    f"`{second.file.filename}` fájl tartalma azonos, de "
                    "különböző feladványsorszámra oldódik fel; "
                    "megerősítés szükséges."
                )

    block_messages = list(dict.fromkeys(block_messages))
    confirmation_messages = list(dict.fromkeys(confirmation_messages))
    guard_payload = {
        "participant_id": participant_id,
        "group_label": group_label,
        "sampling_rate": float(sampling_rate),
        "shuffle_enabled": bool(shuffle_enabled),
        "n_surrogates": int(n_surrogates),
        "seed": int(seed),
        "blocks": block_messages,
        "confirmations": confirmation_messages,
        "duplicates": duplicates,
        "files": [
            {
                "filename": item.file.filename,
                "puzzle_order": item.puzzle_order,
                "upload_hash": item.file.upload_hash,
            }
            for item in eligible
        ],
        "saved": [
            {
                "result_id": snapshot.get("result_id"),
                "snapshot_key": snapshot.get("snapshot_key"),
                "schema_version": snapshot.get("schema_version"),
            }
            for snapshot in saved_list
        ],
    }
    return GuardResult(
        block_messages=block_messages,
        confirmation_messages=confirmation_messages,
        duplicates=duplicates,
        guard_signature=signature_hash(guard_payload),
        legacy_schema=legacy_schema,
    )


def batch_parameters(n_observations: int) -> tuple[Any, ...]:
    """Return the fixed protocol tuple for one file length."""
    return (
        LAG_START,
        pl.lag_stop_default(n_observations),
        LAG_NUM,
        Q_START,
        Q_STOP,
        Q_NUM,
        ORDER,
    )


def _row(
    item: ResolvedFile,
    status: str,
    *,
    result_id: str = "",
    reason: str = "",
) -> dict[str, Any]:
    return {
        "file": item.file.filename,
        "puzzle_order": item.puzzle_order,
        "hardness": item.hardness,
        "status": status,
        "result_id": result_id,
        "reason": reason,
    }


def _analyze_file(
    item: ResolvedFile,
    *,
    participant_id: str,
    group_label: str,
    sampling_rate: int,
    shuffle_enabled: bool,
    n_surrogates: int,
    seed: int,
) -> dict[str, Any]:
    signal = item.file.preflight.signal
    if signal is None:
        raise ValueError("A feldolgozható jel hiányzik.")
    parameters = batch_parameters(int(np.asarray(signal).size))
    lag_mf, dfa_mf, q_list, result = pipeline.analyze_signal(
        signal,
        parameters,
        q_width_max=Q_WIDTH_MAX,
        positive_q_only=POSITIVE_Q_ONLY,
        f_floor=F_FLOOR,
    )
    result["signal_type"] = "upload"
    identity = {
        "participant_id": participant_id,
        "puzzle_order": item.puzzle_order,
        "group_label": group_label,
        "signal_type": "upload",
        "metadata_valid": True,
    }
    result["identity"] = identity
    binding = rr.shuffle_binding(result, signal, n_surrogates, seed)

    if shuffle_enabled and bool(result.get("can_fit")):
        active_band = result["active_band"]
        fit_start = int(active_band["fit_start_index"])
        fit_end = int(active_band["fit_end_index_exclusive"])
        robust_width = result["delta_alpha_robust"]
        try:
            details = mfdfa_engine.shuffled_surrogate_test_details(
                signal,
                n_surrogates,
                np.nan if robust_width is None else robust_width,
                parameters,
                fit_start,
                fit_end,
                seed,
            )
        except ValueError as exc:
            summary = rr.failed_shuffle_summary(result, binding, exc)
        else:
            summary = rr.build_shuffle_summary(details, result, binding)
    else:
        summary = rr.empty_shuffle_summary()
    result.update(summary)

    return rs.build_snapshot(
        result,
        signal=signal,
        identity=identity,
        source_file=item.file.filename,
        input_file_sha256=item.file.upload_hash,
        display_sampling_rate_hz=sampling_rate,
        cascade_generation=None,
        current_shuffle_binding=binding,
        puzzle_hardness=item.hardness,
    )


def run_batch(
    resolved: Sequence[ResolvedFile],
    *,
    participant_id: str,
    group_label: str,
    sampling_rate: int,
    shuffle_enabled: bool,
    n_surrogates: int,
    seed: int,
    saved: Sequence[dict[str, Any]],
    duplicates: dict[str, str] | None = None,
    progress: Callable[[int, int, str], None] | None = None,
    clear_after_requested: bool = False,
) -> BatchOutcome:
    """Run the per-file loop and return new snapshots plus outcome rows."""
    saved_list = list(saved)
    produced: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    counts = {"saved": 0, "duplicates": 0, "skipped": 0, "failed": 0}
    total = len(eligible_files(resolved))
    processed = 0

    for item in resolved:
        if not (
            item.file.preflight.eligible
            and item.skip_reason is None
            and item.puzzle_order is not None
        ):
            counts["skipped"] += 1
            rows.append(_row(
                item,
                "skipped",
                reason=(
                    item.skip_reason
                    or item.file.preflight.reason
                    or "A fájl nem dolgozható fel."
                ),
            ))
            continue

        processed += 1
        if progress is not None:
            progress(processed - 1, total, item.file.filename)

        if duplicates and item.file.filename in duplicates:
            counts["duplicates"] += 1
            rows.append(_row(
                item,
                "duplicate",
                result_id=duplicates[item.file.filename],
            ))
            if progress is not None:
                progress(processed, total, item.file.filename)
            continue

        try:
            snapshot = _analyze_file(
                item,
                participant_id=participant_id,
                group_label=group_label,
                sampling_rate=sampling_rate,
                shuffle_enabled=shuffle_enabled,
                n_surrogates=n_surrogates,
                seed=seed,
            )
        except Exception as exc:  # one file must not stop the batch
            counts["failed"] += 1
            rows.append(_row(item, "failed", reason=str(exc)))
            if progress is not None:
                progress(processed, total, item.file.filename)
            continue

        existing = next(
            (
                candidate for candidate in saved_list + produced
                if candidate.get("snapshot_key") == snapshot.get("snapshot_key")
            ),
            None,
        )
        if existing is not None:
            counts["duplicates"] += 1
            rows.append(_row(
                item,
                "duplicate",
                result_id=str(existing.get("result_id") or ""),
            ))
        else:
            produced.append(snapshot)
            counts["saved"] += 1
            rows.append(_row(
                item,
                "saved",
                result_id=str(snapshot.get("result_id") or ""),
            ))

        if progress is not None:
            progress(processed, total, item.file.filename)

    clear_after_applied = bool(
        clear_after_requested
        and counts["failed"] == 0
        and counts["skipped"] == 0
    )
    return BatchOutcome(
        saved=counts["saved"],
        duplicates=counts["duplicates"],
        skipped=counts["skipped"],
        failed=counts["failed"],
        rows=rows,
        snapshots=produced,
        clear_after_requested=clear_after_requested,
        clear_after_applied=clear_after_applied,
    )
