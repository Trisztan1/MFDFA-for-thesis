"""Sub-feature 4: immutable result snapshots and provenance checks.

The snapshot builders are pure. This script exercises real app-grid results,
failed-band sanitization, cascade provenance, stale-surrogate rejection,
identity/hash requirements, idempotency, and the original-byte upload hash.
"""
import copy
import hashlib
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from validation._common import (  # noqa: E402
    Check,
    engine,
    print_header,
)
from validation.default_fit_band import app_mf, app_mf_band  # noqa: E402
from pages import upload as upload_page  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402
from utils import pages_logic as pl  # noqa: E402
from utils import results as rr  # noqa: E402
from utils import snapshots as rs  # noqa: E402
from MFDFA import fgn  # noqa: E402

FGN_SEED = 11
FGN_N = 2048
FILE_HASH = hashlib.sha256(b"original-file-bytes").hexdigest()
UPLOAD_PAGE = Path(__file__).resolve().parent.parent / "pages" / "upload.py"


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
    except ValueError:
        return True
    return False


def main() -> None:
    print_header("snapshots")
    c = Check("snapshots")

    np.random.seed(FGN_SEED)
    signal = fgn(FGN_N, 0.7)
    lag, dfa, q, rule = app_mf_band(signal)
    start = int(rule["fit_start"])
    end = int(rule["fit_end_primary"])
    result = assemble(signal, lag, dfa, q, rule, start=start, end=end)
    identity = {
        "participant_id": "v.sz._1",
        "puzzle_order": 1,
        "group_label": "amateur",
        "signal_type": "upload",
        "metadata_valid": True,
    }
    result["signal_type"] = "upload"
    result["identity"] = identity

    binding = rr.shuffle_binding(result, signal, 20, 5)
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
    result.update(rr.build_shuffle_summary(details, result, binding))

    snapshot = rs.build_snapshot(
        result,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=binding,
    )

    c.ok("snapshot: identity, source, hash, signal type, and schema are attached",
         snapshot["schema_version"] == rs.SNAPSHOT_SCHEMA_VERSION
         and snapshot["signal_type"] == "upload"
         and snapshot["source_file"] == "series.csv"
         and snapshot["input_file_sha256"] == FILE_HASH
         and snapshot["analysis_signal_sha256"]
         == rr.analysis_signal_sha256(signal)
         and snapshot["participant_id"] == "v.sz._1"
         and snapshot["puzzle_order"] == 1
         and snapshot["group_label"] == "amateur")
    c.ok("snapshot: result and shuffle configuration are copied",
         snapshot["analysis_result"]["config"]["config_hash"]
         == result["config"]["config_hash"]
         and snapshot["analysis_result"]["shuffle_status"]
         == rr.SHUFFLE_SUCCESS
         and snapshot["analysis_result"]["shuffle_binding"] == binding
         and snapshot["surrogate_binding"] == binding)
    c.ok("snapshot: display sampling rate is separate from MF-DFA config",
         snapshot["display_sampling_rate_hz"] == 150.0
         and "display_sampling_rate_hz"
         not in snapshot["analysis_result"]["config"])
    c.ok("snapshot: unique ID, UTC timestamp, and canonical key",
         snapshot["result_id"].startswith("res_")
         and "+00:00" in snapshot["created_at_utc"]
         and len(snapshot["snapshot_key"]) == 64)
    c.ok("snapshot: app revision and software versions are recorded",
         snapshot["app_revision"] == "unknown"
         or len(snapshot["app_revision"]) == 40,
         f"revision={snapshot['app_revision']}")
    c.ok("snapshot: software version keys are present",
         {"python", "mfdfa", "numpy", "pandas", "streamlit"}
         == set(snapshot["software_versions"]))
    c.ok("snapshot: derived puzzle hardness follows the fixed mapping",
         snapshot["puzzle_hardness"] == "easy"
         and rs.puzzle_hardness(1) == "easy"
         and rs.puzzle_hardness(2) == "medium"
         and rs.puzzle_hardness(3) == "hard"
         and rs.puzzle_hardness(4) == "hard"
         and rs.puzzle_hardness(5) == "easy"
         and rs.puzzle_hardness(6) == "medium"
         and rs.puzzle_hardness(7) == "hard"
         and rs.puzzle_hardness(8) == "medium"
         and rs.puzzle_hardness(9) == "easy"
         and rs.puzzle_hardness(10) is None
         and rs.puzzle_hardness(None) is None
         and rs.puzzle_hardness("3") is None
         and rs.puzzle_hardness(True) is None)

    snapshot_again = rs.build_snapshot(
        result,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=binding,
    )
    c.ok("snapshot: unchanged content has the same key but a new ID",
         snapshot_again["snapshot_key"] == snapshot["snapshot_key"]
         and snapshot_again["result_id"] != snapshot["result_id"])
    c.ok("snapshot: duplicate detection uses the canonical key",
         rs.is_duplicate_snapshot(snapshot_again, [snapshot]))

    explicit_snapshot = rs.build_snapshot(
        result,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=binding,
        puzzle_hardness="medium",
    )
    c.ok("snapshot: explicit hardness is used as-is",
         explicit_snapshot["puzzle_hardness"] == "medium")
    explicit_hard_snapshot = rs.build_snapshot(
        result,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=binding,
        puzzle_hardness="hard",
    )
    c.ok("snapshot: a different explicit hardness changes the key",
         explicit_hard_snapshot["puzzle_hardness"] == "hard"
         and explicit_hard_snapshot["snapshot_key"]
         != explicit_snapshot["snapshot_key"])
    c.ok("snapshot: invalid explicit hardness is rejected",
         raises(lambda: rs.build_snapshot(
             result,
             signal=signal,
             identity=identity,
             source_file="series.csv",
             input_file_sha256=FILE_HASH,
             display_sampling_rate_hz=150,
             cascade_generation=None,
             current_shuffle_binding=binding,
             puzzle_hardness="extreme",
         )))

    out_of_range_snapshot = rs.build_snapshot(
        result,
        signal=signal,
        identity={**identity, "puzzle_order": 10},
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=binding,
    )
    c.ok("snapshot: out-of-range order stores empty hardness",
         out_of_range_snapshot["puzzle_order"] == 10
         and out_of_range_snapshot["puzzle_hardness"] is None)

    not_run_result = copy.deepcopy(result)
    not_run_result.update(rr.empty_shuffle_summary())
    pre_run_binding = rr.shuffle_binding(not_run_result, signal, 37, 9)
    pre_run_snapshot = rs.build_snapshot(
        not_run_result,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=pre_run_binding,
    )
    c.ok("snapshot: pre-run surrogate count/seed are stored as provenance",
         pre_run_snapshot["surrogate_binding"] == pre_run_binding
         and pre_run_snapshot["surrogate_binding"]["n_surrogates"] == 37
         and pre_run_snapshot["surrogate_binding"]["seed"] == 9
         and pre_run_snapshot["analysis_result"]["shuffle_status"]
         == rr.SHUFFLE_NOT_RUN
         and pre_run_snapshot["analysis_result"]["shuffle_n_requested"] is None
         and pre_run_snapshot["analysis_result"]["shuffle_seed"] is None
         and pre_run_snapshot["analysis_result"]["shuffle_binding"] is None)
    pre_run_again = rs.build_snapshot(
        not_run_result,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=pre_run_binding,
    )
    c.ok("snapshot: pre-run provenance keeps re-saving idempotent",
         pre_run_again["snapshot_key"] == pre_run_snapshot["snapshot_key"]
         and pre_run_again["result_id"] != pre_run_snapshot["result_id"])
    c.ok("snapshot: upload snapshots require surrogate binding provenance",
         raises(lambda: rs.build_snapshot(
             not_run_result,
             signal=signal,
             identity=identity,
             source_file="series.csv",
             input_file_sha256=FILE_HASH,
             display_sampling_rate_hz=150,
             cascade_generation=None,
             current_shuffle_binding=None,
         )))

    changed = assemble(
        signal, lag, dfa, q, rule,
        mode=rr.MANUAL_BAND_MODE, start=start, end=end - 1,
    )
    changed["signal_type"] = "upload"
    changed["identity"] = identity
    changed_binding = rr.shuffle_binding(changed, signal, 20, 5)
    changed_snapshot = rs.build_snapshot(
        changed,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=changed_binding,
    )
    c.ok("snapshot: changed configuration produces a new result key",
         changed_snapshot["snapshot_key"] != snapshot["snapshot_key"]
         and changed_snapshot["result_id"] != snapshot["result_id"]
         and changed_snapshot["surrogate_binding"] == changed_binding)

    failed_rule = dict(rule)
    failed_rule["start_ok"] = False
    failed = assemble(signal, lag, dfa, q, failed_rule, start=start, end=end)
    failed["signal_type"] = "upload"
    failed["identity"] = identity
    failed["cascade_reference"] = {"theoretical_delta_alpha_robust": 1.0}
    failed_binding = rr.shuffle_binding(failed, signal, 23, 4)
    failed_snapshot = rs.build_snapshot(
        failed,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=failed_binding,
    )
    c.ok("snapshot: failed band keeps status/QC but empties estimates",
         failed_snapshot["analysis_status"] == "invalid_band"
         and failed_snapshot["input_file_sha256"] == FILE_HASH
         and failed_snapshot["participant_id"] == "v.sz._1"
         and failed_snapshot["surrogate_binding"] == failed_binding
         and failed_snapshot["surrogate_binding"]["n_surrogates"] == 23
         and failed_snapshot["surrogate_binding"]["seed"] == 4
         and failed_snapshot["analysis_result"]["q_rows"] == []
         and failed_snapshot["analysis_result"]["delta_alpha_robust"] is None
         and failed_snapshot["analysis_result"]["cascade_reference"] is None
         and failed_snapshot["analysis_result"]["shuffle_status"]
         == rr.SHUFFLE_NOT_RUN
         and failed_snapshot["analysis_result"]["shuffle_n_requested"] is None
         and failed_snapshot["analysis_result"]["shuffle_seed"] is None,
         f"status={failed_snapshot['analysis_status']}")

    cascade_result = copy.deepcopy(result)
    cascade_result["signal_type"] = "cascade"
    cascade_result.pop("identity", None)
    cascade_result.update(rr.empty_shuffle_summary())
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
    c.ok("snapshot: cascade provenance and empty identity fields",
         cascade_snapshot["signal_type"] == "cascade"
         and cascade_snapshot["source_file"] is None
         and cascade_snapshot["input_file_sha256"] is None
         and cascade_snapshot["participant_id"] is None
         and cascade_snapshot["puzzle_order"] is None
         and cascade_snapshot["puzzle_hardness"] is None
         and cascade_snapshot["group_label"] is None
         and cascade_snapshot["n_levels"] == 14
         and cascade_snapshot["split_p"] == 0.3
         and cascade_snapshot["generation_seed"] == 7
         and cascade_snapshot["surrogate_binding"] is None
         and "identity" not in cascade_snapshot["analysis_result"])

    stale_binding = rr.shuffle_binding(result, signal, 20, 6)
    c.ok("snapshot: stale surrogate binding is rejected",
         raises(lambda: rs.build_snapshot(
             result,
             signal=signal,
             identity=identity,
             source_file="series.csv",
             input_file_sha256=FILE_HASH,
             display_sampling_rate_hz=150,
             cascade_generation=None,
             current_shuffle_binding=stale_binding,
         )))
    c.ok("snapshot: invalid upload identity is rejected",
         raises(lambda: rs.build_snapshot(
             result,
             signal=signal,
             identity={**identity, "metadata_valid": False},
             source_file="series.csv",
             input_file_sha256=FILE_HASH,
             display_sampling_rate_hz=150,
             cascade_generation=None,
             current_shuffle_binding=binding,
         )))
    c.ok("snapshot: missing original-file hash is rejected",
         raises(lambda: rs.build_snapshot(
             result,
             signal=signal,
             identity=identity,
             source_file="series.csv",
             input_file_sha256=None,
             display_sampling_rate_hz=150,
             cascade_generation=None,
             current_shuffle_binding=binding,
         )))

    mismatched = copy.deepcopy(snapshot)
    mismatched["config_hash"] = "b" * 64
    fingerprint = rs.protocol_fingerprint(snapshot)
    c.ok("snapshot: protocol fingerprint ignores config_hash",
         rs.protocol_fingerprint(mismatched) == fingerprint)

    changed_protocol = copy.deepcopy(snapshot)
    changed_protocol["analysis_result"]["config"]["q_num_requested"] = 99
    c.ok("snapshot: protocol fingerprint changes with requested q_num",
         rs.protocol_fingerprint(changed_protocol) != fingerprint
         and len(rs.primary_protocol_fingerprints(
             [snapshot, changed_protocol]
         )) == 2)

    changed_lag_stop = copy.deepcopy(snapshot)
    changed_lag_stop["analysis_result"]["config"]["lag_stop_log10"] = 3.0
    c.ok("snapshot: protocol fingerprint changes with a non-default lag stop",
         rs.protocol_fingerprint(changed_lag_stop) != fingerprint)

    c.ok("snapshot: protocol fingerprint ignores shuffle state",
         rs.protocol_fingerprint(snapshot)
         == rs.protocol_fingerprint(pre_run_snapshot))

    immutable_snapshot = rs.build_snapshot(
        result,
        signal=signal,
        identity=identity,
        source_file="series.csv",
        input_file_sha256=FILE_HASH,
        display_sampling_rate_hz=150,
        cascade_generation=None,
        current_shuffle_binding=binding,
    )
    original_width = immutable_snapshot["analysis_result"]["delta_alpha_robust"]
    result["delta_alpha_robust"] = 999.0
    result["config"]["q_start"] = -99.0
    c.ok("snapshot: later result mutation cannot alter the saved copy",
         immutable_snapshot["analysis_result"]["delta_alpha_robust"]
         == original_width
         and immutable_snapshot["analysis_result"]["config"]["q_start"]
         != -99.0)

    raw = b"distance\n0.001\n0.002\n"

    class FakeUpload:
        name = "series.csv"

        def getvalue(self):
            return raw

    digest, frame = upload_page.hash_and_read_csv(FakeUpload())
    c.ok("upload: original bytes hash and DataFrame parse are consistent",
         digest == hashlib.sha256(raw).hexdigest()
         and list(frame.columns) == ["distance"]
         and frame["distance"].tolist() == [0.001, 0.002])

    upload_at = AppTest.from_file(str(UPLOAD_PAGE))
    upload_at.run()
    upload_at.file_uploader[0].set_value(
        ("series.csv", raw, "text/csv")
    ).run()
    c.ok("upload: uploader stores the original hash separately from the DataFrame",
         not upload_at.exception
         and upload_at.session_state[pl.UPLOAD_METADATA_KEY]["series.csv"]
         ["input_file_sha256"] == digest
         and list(upload_at.session_state.database) == ["series.csv"]
         and upload_at.session_state.database["series.csv"]["distance"].tolist()
         == [0.001, 0.002],
         str(upload_at.exception))
    delete_button = next(
        button for button in upload_at.button if button.label == "Delete files"
    )
    delete_button.click().run()
    c.ok("upload: deleting files clears the hash store",
         upload_at.session_state.database == {}
         and upload_at.session_state[pl.UPLOAD_METADATA_KEY] == {}
         and upload_at.session_state.selected_file is None)

    c.finish()


if __name__ == "__main__":
    main()
