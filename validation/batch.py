"""Batch thesis workflow: preflight, ordering, runner, and upload page.

The engine is replaced with controlled positive arrays so the checks exercise
the batch orchestration without running the MFDFA package or the surrogate.
"""
import hashlib
import copy
import io
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from streamlit.testing.v1 import AppTest  # noqa: E402
from MFDFA import fgn  # noqa: E402
from pages import upload as upload_page  # noqa: E402
from validation._common import Check, engine, print_header  # noqa: E402
from validation.default_fit_band import app_mf  # noqa: E402
from utils import batch  # noqa: E402
from utils import csv_export as ce  # noqa: E402
from utils import pages_logic as pl  # noqa: E402
from utils import pipeline  # noqa: E402
from utils import results as rr  # noqa: E402
from utils import results_ui as rui  # noqa: E402
from utils import snapshots as rs  # noqa: E402

UPLOAD_PAGE = Path(__file__).resolve().parent.parent / "pages" / "upload.py"


def fake_run_mfdfa(y, lag_start, lag_stop, lag_num, q_start, q_stop,
                   q_num, order):
    lag = np.unique(np.logspace(lag_start, lag_stop, lag_num).astype(int))
    q = np.linspace(q_start, q_stop, q_num)
    q = q[(q < -0.1) | (q > 0.1)]
    dfa = np.column_stack([lag ** (0.65 + 0.02 * qv) for qv in q])
    return lag, dfa, q


def fake_surrogate_details(signal, n_surrogates, robust_width,
                           mfdfa_parameters, fit_start, fit_end, seed=None):
    return {
        "mean": 1.0,
        "median": 1.0,
        "std": 0.1,
        "lower": 0.8,
        "upper": 1.2,
        "p_value": 0.1,
        "k": 2,
        "n_requested": n_surrogates,
        "n_valid": n_surrogates,
        "minimum": 0.5,
        "maximum": 1.5,
    }


class FakeEngine:
    """Monkeypatch the engine's compute entry points and record calls."""

    def __init__(self, run=None, surrogate=None):
        self.run = run or fake_run_mfdfa
        self.surrogate = surrogate or fake_surrogate_details
        self.run_calls = []
        self.surrogate_calls = []
        self.original_run = engine.run_mfdfa
        self.original_surrogate = engine.shuffled_surrogate_test_details

    def __enter__(self):
        self.original_run = engine.run_mfdfa
        self.original_surrogate = engine.shuffled_surrogate_test_details

        def tracked_run(y, lag_start, lag_stop, lag_num, q_start, q_stop,
                        q_num, order):
            self.run_calls.append({
                "n": len(y),
                "lag_start": lag_start,
                "lag_stop": lag_stop,
                "lag_num": lag_num,
                "q_start": q_start,
                "q_stop": q_stop,
                "q_num": q_num,
                "order": order,
            })
            return self.run(
                y, lag_start, lag_stop, lag_num, q_start, q_stop, q_num,
                order,
            )

        def tracked_surrogate(signal, n_surrogates, robust_width,
                              mfdfa_parameters, fit_start, fit_end, seed=None):
            self.surrogate_calls.append({
                "n_surrogates": n_surrogates,
                "robust_width": robust_width,
                "seed": seed,
            })
            return self.surrogate(
                signal, n_surrogates, robust_width, mfdfa_parameters,
                fit_start, fit_end, seed,
            )

        engine.run_mfdfa = tracked_run
        engine.shuffled_surrogate_test_details = tracked_surrogate
        return self

    def __exit__(self, *exc):
        engine.run_mfdfa = self.original_run
        engine.shuffled_surrogate_test_details = self.original_surrogate


def frame(n, column="distance"):
    return pd.DataFrame({column: np.linspace(0.001, 0.02, n)})


def digest(name):
    return hashlib.sha256(name.encode("utf-8")).hexdigest()


def raises(fn) -> bool:
    try:
        fn()
    except ValueError:
        return True
    return False


def make_files(names, lengths, hash_prefix=""):
    files = []
    for name, n in zip(names, lengths):
        data = frame(n)
        file_hash = digest(hash_prefix + name)
        files.append(batch.BatchFile(
            filename=name,
            frame=data,
            upload_hash=file_hash,
            preflight=batch.preflight(data, file_hash),
        ))
    return files


def make_resolved(names, lengths, hash_prefix=""):
    return batch.resolve_orders(make_files(names, lengths, hash_prefix))


def batch_kwargs(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "participant_id": "v.sz._1",
        "group_label": "amateur",
        "sampling_rate": 150,
        "shuffle_enabled": False,
        "n_surrogates": 20,
        "seed": 0,
        "saved": [],
    }
    values.update(overrides)
    return values


def guard_for(resolved, saved, **overrides: Any) -> batch.GuardResult:
    values: dict[str, Any] = {
        "saved": saved,
        "participant_id": "v.sz._1",
        "group_label": "amateur",
        "sampling_rate": 150.0,
        "shuffle_enabled": False,
        "n_surrogates": 20,
        "seed": 0,
    }
    values.update(overrides)
    return batch.evaluate_guards(resolved, **values)


def main() -> None:
    print_header("batch")
    c = Check("batch")

    # --- preflight ---
    good = frame(400)
    good_hash = digest("good")
    result = batch.preflight(good, good_hash)
    c.ok("preflight: a single numeric column is eligible",
         result.eligible
         and result.n_observations == 400
         and result.reason is None
         and result.signal is not None
         and result.signal.shape == (400,))
    c.ok("preflight: missing or malformed hash is rejected",
         not batch.preflight(good, None).eligible
         and not batch.preflight(good, "A" * 64).eligible
         and not batch.preflight(good, "a" * 63).eligible)
    c.ok("preflight: multiple columns are rejected",
         not batch.preflight(
             pd.DataFrame({"a": [1.0, 2.0], "b": [3.0, 4.0]}),
             good_hash,
         ).eligible)
    c.ok("preflight: non-numeric cells are rejected",
         not batch.preflight(
             pd.DataFrame({"a": ["x", "y"]}), good_hash
         ).eligible)
    c.ok("preflight: non-finite values are rejected",
         not batch.preflight(
             pd.DataFrame({"a": [1.0, np.nan, 3.0]}), good_hash
         ).eligible)
    c.ok("preflight: empty and too-short signals are rejected",
         not batch.preflight(frame(0), good_hash).eligible
         and not batch.preflight(frame(8), good_hash).eligible
         and not batch.preflight(frame(39), good_hash).eligible)
    c.ok("preflight: N//4 below the validated scale is rejected",
         not batch.preflight(frame(39), good_hash).eligible
         and "N/4" in (batch.preflight(frame(39), good_hash).reason or ""))

    multi = pd.DataFrame({"a": [1.0, 2.0, 3.0], "b": [4.0, 5.0, 6.0]})
    nonnumeric = pd.DataFrame({"a": ["x", "y", "z"]})
    nonfinite = pd.DataFrame({"a": [1.0, np.nan, 3.0]})
    c.ok("preflight: rejected nonempty frames preserve their row count",
         batch.preflight(multi, good_hash).n_observations == 3
         and batch.preflight(nonnumeric, good_hash).n_observations == 3
         and batch.preflight(nonfinite, good_hash).n_observations == 3
         and batch.preflight(good, None).n_observations == 400
         and batch.preflight(frame(0), good_hash).n_observations == 0
         and batch.preflight(frame(39), good_hash).n_observations == 39)

    # --- staged pipeline: direct equivalence and single computation ---
    np.random.seed(11)
    staged_signal = fgn(2048, 0.7)
    app = app_mf(2048)
    staged_parameters = (
        app["lag_start"], app["lag_stop"], app["lag_num"],
        app["q_start"], app["q_stop"], app["q_num"], app["order"],
    )
    direct_lag, direct_dfa, direct_q = engine.run_mfdfa(
        staged_signal, *staged_parameters
    )
    direct_rule = pl.mf_band_rule(
        direct_lag, pl.longest_const_run(staged_signal), len(staged_signal)
    )
    direct_result = rr.assemble_mfdfa_result(
        signal=staged_signal,
        lag_mf=direct_lag,
        dfa_mf=direct_dfa,
        q_list=direct_q,
        band_rule=direct_rule,
        band_mode=rr.PRESCRIBED_BAND_MODE,
        mfdfa_parameters=staged_parameters,
        q_width_max=4,
        positive_q_only=False,
        f_floor=0.0,
    )
    prepared = pipeline.prepare_analysis(staged_signal, staged_parameters)
    staged_result = pipeline.assemble_analysis(
        prepared, rr.PRESCRIBED_BAND_MODE
    )
    c.ok("pipeline: staged path matches the direct sequence",
         np.array_equal(direct_lag, prepared.lag_mf)
         and np.array_equal(direct_dfa, prepared.dfa_mf)
         and np.array_equal(direct_q, prepared.q_list)
         and direct_result == staged_result
         and direct_result["config"] == staged_result["config"]
         and staged_result["analysis_status"] == "primary_prescribed")

    original_run = engine.run_mfdfa
    call_count = {"n": 0}

    def counted_run(*args: Any, **kwargs: Any) -> Any:
        call_count["n"] += 1
        return original_run(*args, **kwargs)

    engine.run_mfdfa = counted_run
    try:
        counted_prepared = pipeline.prepare_analysis(
            staged_signal, staged_parameters
        )
        pipeline.assemble_analysis(
            counted_prepared, rr.PRESCRIBED_BAND_MODE
        )
        pipeline.assemble_analysis(
            counted_prepared,
            rr.MANUAL_BAND_MODE,
            fit_start=counted_prepared.band_rule["fit_start"],
            fit_end=counted_prepared.band_rule["fit_end_primary"] - 1,
        )
    finally:
        engine.run_mfdfa = original_run
    c.ok("pipeline: one run_mfdfa across one prepare and two assemblies",
         call_count["n"] == 1)
    c.ok("pipeline: invalid parameter tuples raise Hungarian ValueError",
         raises(lambda: pipeline.prepare_analysis(
             staged_signal, (0.5, 3.0)
         ))
         and raises(lambda: pipeline.prepare_analysis(
             staged_signal, None
         ))
         and raises(lambda: pipeline.prepare_analysis(
             staged_signal, "bad"
         )))

    # --- puzzle order resolution ---
    names = [f"puzzle_{index:02d}.csv" for index in range(1, 10)]
    resolved = make_resolved(names, [300 + 20 * index for index in range(9)])
    c.ok("orders: zero-padded puzzle filenames resolve to 1-9",
         [item.puzzle_order for item in resolved] == list(range(1, 10))
         and all(item.order_source == "filename" for item in resolved))
    c.ok("orders: hardness follows the fixed mapping",
         [item.hardness for item in resolved]
         == ["easy", "medium", "hard", "hard", "easy", "medium", "hard",
             "medium", "easy"])
    c.ok("orders: all nine files are eligible",
         len(batch.eligible_files(resolved)) == 9
         and batch.duplicate_eligible_orders(resolved) == [])

    mixed = make_resolved(
        ["alpha.csv", "puzzle_03.csv", "beta.csv", "puzzle_00.csv",
         "puzzle_abc.csv"],
        [400, 420, 440, 460, 480],
    )
    c.ok("orders: filename numbers reserve their slot for fallbacks",
         [item.puzzle_order for item in mixed] == [1, 3, 2, None, None])
    c.ok("orders: puzzle_00 and non-numeric puzzle names are skipped",
         mixed[3].skip_reason is not None
         and mixed[4].skip_reason is not None
         and mixed[3].file.preflight.eligible
         and mixed[4].file.preflight.eligible)
    c.ok("orders: fallback source is position",
         mixed[0].order_source == "position"
         and mixed[2].order_source == "position")

    duplicate = make_resolved(
        ["puzzle_03.csv", "puzzle_3.csv"], [400, 420]
    )
    c.ok("orders: duplicate eligible orders are detected",
         batch.duplicate_eligible_orders(duplicate) == [3])

    skipped_numbered = make_resolved(
        ["puzzle_03.csv", "alpha.csv"], [8, 400]
    )
    c.ok("orders: a skipped numbered file still reserves its order",
         skipped_numbered[0].puzzle_order == 3
         and skipped_numbered[1].puzzle_order == 1
         and not skipped_numbered[0].file.preflight.eligible)

    # --- nine-file happy path ---
    resolved = make_resolved(
        names, [1000 + 100 * index for index in range(9)]
    )
    with FakeEngine() as fake:
        outcome = batch.run_batch(resolved, **batch_kwargs())

    c.ok("batch: nine eligible files produce nine saved snapshots",
         outcome.saved == 9
         and outcome.duplicates == 0
         and outcome.skipped == 0
         and outcome.failed == 0
         and len(outcome.snapshots) == 9,
         f"outcome={outcome.to_dict()}")
    c.ok("batch: one run_mfdfa call per eligible file",
         len(fake.run_calls) == 9
         and len(fake.surrogate_calls) == 0)
    c.ok("batch: fixed protocol parameters are used per file",
         all(call["lag_start"] == 0.5
             and call["lag_num"] == 100
             and call["q_start"] == -5.0
             and call["q_stop"] == 5.0
             and call["q_num"] == 101
             and call["order"] == 1
             for call in fake.run_calls)
         and all(
             abs(call["lag_stop"] - np.log10(call["n"] // 4)) < 1e-12
             for call in fake.run_calls
         ))
    c.ok("batch: snapshots carry participant, order, group, source, and hash",
         all(
             snapshot["participant_id"] == "v.sz._1"
             and snapshot["group_label"] == "amateur"
             and snapshot["signal_type"] == "upload"
             and snapshot["source_file"] == name
             and snapshot["input_file_sha256"] == digest(name)
             and snapshot["schema_version"] == "2"
             and snapshot["puzzle_order"] == index
             for index, (snapshot, name) in enumerate(
                 zip(outcome.snapshots, names), start=1
             )
         ))
    c.ok("batch: snapshots use the prescribed band and derived hardness",
         all(
             snapshot["analysis_status"] == "primary_prescribed"
             and snapshot["primary_analysis_eligible"]
             and snapshot["puzzle_hardness"] == rs.puzzle_hardness(
                 snapshot["puzzle_order"]
             )
             for snapshot in outcome.snapshots
         ))
    c.ok("batch: shuffle off keeps the selected binding and not_run",
         all(
             snapshot["analysis_result"]["shuffle_status"] == "not_run"
             and snapshot["surrogate_binding"]["n_surrogates"] == 20
             and snapshot["surrogate_binding"]["seed"] == 0
             and snapshot["analysis_result"]["shuffle_n_requested"] is None
             for snapshot in outcome.snapshots
         ))
    c.ok("batch: one protocol fingerprint across different lengths",
         len({rs.protocol_fingerprint(snapshot)
              for snapshot in outcome.snapshots}) == 1)

    changed_protocol_snapshot = copy.deepcopy(outcome.snapshots[1])
    changed_protocol_snapshot["analysis_result"]["config"]["q_num_requested"] = 99
    c.ok("fingerprint: requested-parameter change creates a second fingerprint",
         len(rs.primary_protocol_fingerprints(
             [outcome.snapshots[0], changed_protocol_snapshot]
         )) == 2)
    with FakeEngine():
        fp_at = AppTest.from_file(str(UPLOAD_PAGE))
        fp_at.session_state["database"] = {}
        fp_at.session_state[batch.BATCH_PARTICIPANT_KEY] = "v.sz._1"
        fp_at.session_state[rui.THESIS_RESULTS_KEY] = [
            outcome.snapshots[0], changed_protocol_snapshot
        ]
        fp_at.run()
    c.ok("upload page: differing protocol fingerprints warn in the thesis table",
         any("protocol-ujjlenyomattal" in str(element.value)
             for element in fp_at.warning))

    # --- two-participant thesis export ---
    second_resolved = make_resolved(
        names, [1000 + 100 * index for index in range(9)], "p2:"
    )
    with FakeEngine():
        second = batch.run_batch(
            second_resolved,
            **batch_kwargs(participant_id="v.sz._2", group_label="advanced"),
        )
    combined = list(outcome.snapshots) + list(second.snapshots)
    thesis_bundle = ce.build_export_bundle(
        combined, export_id="20261211T120000Z"
    )
    manual_bundle = ce.build_export_bundle(
        combined,
        export_id="20261211T120000Z",
        filename_prefix="manual_",
    )
    c.ok("export: two participants produce 18 summary rows",
         thesis_bundle.summary_row_count == 18
         and thesis_bundle.summary_filename
         == "mfdfa_summary_20261211T120000Z.csv"
         and manual_bundle.summary_filename
         == "mfdfa_manual_summary_20261211T120000Z.csv"
         and len(ce.SUMMARY_COLUMNS) == 179
         and len(ce.Q_VALUE_COLUMNS) == 11)

    # --- duplicate rerun ---
    with FakeEngine() as fake:
        rerun = batch.run_batch(
            resolved,
            **batch_kwargs(saved=outcome.snapshots),
        )
    c.ok("batch: identical rerun reports nine duplicates and adds nothing",
         rerun.saved == 0
         and rerun.duplicates == 9
         and rerun.skipped == 0
         and rerun.failed == 0
         and rerun.snapshots == []
         and len(fake.surrogate_calls) == 0)

    # --- shuffle success and expected failure ---
    with FakeEngine() as fake:
        shuffled = batch.run_batch(
            resolved[:1],
            **batch_kwargs(shuffle_enabled=True, n_surrogates=20),
        )
    c.ok("batch: shuffle success is saved",
         shuffled.saved == 1
         and shuffled.snapshots[0]["analysis_result"]["shuffle_status"]
         == "success"
         and shuffled.snapshots[0]["surrogate_binding"]["n_surrogates"] == 20
         and len(fake.surrogate_calls) == 1)

    def raise_value_error(*args, **kwargs):
        raise ValueError("nem véges")

    with FakeEngine(surrogate=raise_value_error):
        failed_shuffle = batch.run_batch(
            resolved[:1],
            **batch_kwargs(shuffle_enabled=True, n_surrogates=20),
        )
    c.ok("batch: expected shuffle ValueError is saved as failed",
         failed_shuffle.saved == 1
         and failed_shuffle.failed == 0
         and failed_shuffle.snapshots[0]["analysis_result"]["shuffle_status"]
         == "failed"
         and failed_shuffle.snapshots[0]["analysis_result"][
             "shuffle_failure_reason"
         ] == "invalid_observed_width")

    # --- invalid band: no surrogate, saved as an invalid record ---
    def short_grid(y, lag_start, lag_stop, lag_num, q_start, q_stop,
                   q_num, order):
        lag = np.array([2, 3, 4])
        q = np.linspace(q_start, q_stop, q_num)
        q = q[(q < -0.1) | (q > 0.1)]
        dfa = np.column_stack([lag ** (0.65 + 0.02 * qv) for qv in q])
        return lag, dfa, q

    with FakeEngine(run=short_grid) as fake:
        invalid = batch.run_batch(
            resolved[:1],
            **batch_kwargs(shuffle_enabled=True, n_surrogates=20),
        )
    c.ok("batch: invalid band is saved without a surrogate call",
         invalid.saved == 1
         and invalid.failed == 0
         and invalid.snapshots[0]["analysis_status"] == "invalid_band"
         and invalid.snapshots[0]["analysis_result"]["shuffle_status"]
         == "not_run"
         and len(fake.surrogate_calls) == 0)

    # --- unexpected exception: one failed file, later files still run ---
    calls = {"count": 0}

    def flaky(y, lag_start, lag_stop, lag_num, q_start, q_stop, q_num, order):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("boom")
        return fake_run_mfdfa(
            y, lag_start, lag_stop, lag_num, q_start, q_stop, q_num, order
        )

    with FakeEngine(run=flaky):
        partial = batch.run_batch(resolved[:2], **batch_kwargs())
    c.ok("batch: unexpected exception is per-file and later files run",
         partial.saved == 1
         and partial.failed == 1
         and len(partial.snapshots) == 1
         and partial.rows[0]["status"] == "failed"
         and partial.rows[1]["status"] == "saved")

    # --- progress sequence: saved, duplicate, skipped, failed ---
    progress_files = make_resolved(
        ["puzzle_00.csv", "puzzle_01.csv", "puzzle_02.csv", "puzzle_03.csv"],
        [1000, 1100, 1200, 1300],
    )
    progress_events = []
    progress_calls = {"n": 0}

    def flaky_progress_run(y, lag_start, lag_stop, lag_num, q_start, q_stop,
                           q_num, order):
        progress_calls["n"] += 1
        if progress_calls["n"] == 2:
            raise RuntimeError("forced failure")
        return fake_run_mfdfa(
            y, lag_start, lag_stop, lag_num, q_start, q_stop, q_num, order
        )

    with FakeEngine(run=flaky_progress_run):
        progress_outcome = batch.run_batch(
            progress_files,
            **batch_kwargs(
                duplicates={"puzzle_02.csv": "res_existing"},
            ),
            progress=lambda index, total, name: progress_events.append(
                (index, total, name)
            ),
        )
    c.ok("batch: progress completes for saved, duplicate, skipped, and failed",
         progress_outcome.saved == 1
         and progress_outcome.duplicates == 1
         and progress_outcome.skipped == 1
         and progress_outcome.failed == 1
         and progress_events == [
             (0, 3, "puzzle_01.csv"),
             (1, 3, "puzzle_01.csv"),
             (1, 3, "puzzle_02.csv"),
             (2, 3, "puzzle_02.csv"),
             (2, 3, "puzzle_03.csv"),
             (3, 3, "puzzle_03.csv"),
         ],
         f"events={progress_events}")

    # --- None robust width is passed as NaN ---
    def empty_robust(y, lag_start, lag_stop, lag_num, q_start, q_stop,
                     q_num, order):
        lag = np.unique(np.logspace(lag_start, lag_stop, lag_num).astype(int))
        q = np.array([0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
        dfa = np.column_stack([lag ** (-5 * qv) for qv in q])
        return lag, dfa, q

    seen_widths = []

    def capture_surrogate(signal, n_surrogates, robust_width,
                          mfdfa_parameters, fit_start, fit_end, seed=None):
        seen_widths.append(robust_width)
        raise ValueError("A robusztus spektrumszélesség nem véges.")

    with FakeEngine(run=empty_robust, surrogate=capture_surrogate):
        empty = batch.run_batch(
            resolved[:1],
            **batch_kwargs(shuffle_enabled=True, n_surrogates=20),
        )
    c.ok("batch: None robust width becomes NaN and a failed summary",
         empty.saved == 1
         and empty.snapshots[0]["analysis_result"]["shuffle_status"] == "failed"
         and len(seen_widths) == 1
         and np.isnan(seen_widths[0]))

    # --- execution guards ---
    saved_snapshot = outcome.snapshots[0]
    exact_guard = guard_for(resolved[:1], [saved_snapshot])
    c.ok("guards: exact duplicate is detected pre-run",
         exact_guard.duplicates == {
             "puzzle_01.csv": saved_snapshot["result_id"]
         }
         and not exact_guard.block_messages
         and not exact_guard.confirmation_messages)
    c.ok("guards: group-only change requires confirmation",
         len(guard_for(
             resolved[:1], [saved_snapshot], group_label="advanced"
         ).confirmation_messages) == 1)
    c.ok("guards: sampling-rate-only change requires confirmation",
         len(guard_for(
             resolved[:1], [saved_snapshot], sampling_rate=300.0
         ).confirmation_messages) == 1)
    c.ok("guards: seed-only change requires confirmation",
         len(guard_for(
             resolved[:1], [saved_snapshot], seed=1
         ).confirmation_messages) == 1)
    c.ok("guards: valid shuffle-toggle change requires confirmation",
         len(guard_for(
             resolved[:1], [saved_snapshot], shuffle_enabled=True
         ).confirmation_messages) == 1)

    renamed = [batch.ResolvedFile(
        file=batch.BatchFile(
            filename="renamed.csv",
            frame=resolved[0].file.frame,
            upload_hash=resolved[0].file.upload_hash,
            preflight=resolved[0].file.preflight,
        ),
        puzzle_order=1,
        order_source="position",
        hardness="easy",
        skip_reason=None,
    )]
    c.ok("guards: source-filename-only change requires confirmation",
         len(guard_for(
             renamed, [saved_snapshot]
         ).confirmation_messages) == 1)

    cross = guard_for(
        resolved[:1], [saved_snapshot], participant_id="v.sz._2"
    )
    c.ok("guards: same bytes under a different participant are blocked",
         cross.blocked and not cross.confirmation_messages)

    changed_resolved = [batch.ResolvedFile(
        file=batch.BatchFile(
            filename="puzzle_01.csv",
            frame=resolved[0].file.frame,
            upload_hash="c" * 64,
            preflight=resolved[0].file.preflight,
        ),
        puzzle_order=1,
        order_source="filename",
        hardness="easy",
        skip_reason=None,
    )]
    changed_guard = guard_for(changed_resolved, [saved_snapshot])
    c.ok("guards: changed bytes under the same slot are blocked",
         changed_guard.blocked
         and not changed_guard.confirmation_messages)

    relabel_resolved = [batch.ResolvedFile(
        file=batch.BatchFile(
            filename="puzzle_02.csv",
            frame=resolved[0].file.frame,
            upload_hash=resolved[0].file.upload_hash,
            preflight=resolved[0].file.preflight,
        ),
        puzzle_order=2,
        order_source="filename",
        hardness="medium",
        skip_reason=None,
    )]
    c.ok("guards: same bytes under another puzzle need confirmation",
         len(guard_for(
             relabel_resolved, [saved_snapshot]
         ).confirmation_messages) == 1)

    pair = [
        batch.ResolvedFile(
            file=batch.BatchFile(
                filename="puzzle_01.csv",
                frame=resolved[0].file.frame,
                upload_hash="d" * 64,
                preflight=resolved[0].file.preflight,
            ),
            puzzle_order=1,
            order_source="filename",
            hardness="easy",
            skip_reason=None,
        ),
        batch.ResolvedFile(
            file=batch.BatchFile(
                filename="puzzle_02.csv",
                frame=resolved[0].file.frame,
                upload_hash="d" * 64,
                preflight=resolved[0].file.preflight,
            ),
            puzzle_order=2,
            order_source="filename",
            hardness="medium",
            skip_reason=None,
        ),
    ]
    pair_guard = guard_for(pair, [])
    c.ok("guards: same-batch identical bytes with different orders need confirmation",
         len(pair_guard.confirmation_messages) == 1
         and not pair_guard.block_messages)

    legacy_snapshot = copy.deepcopy(saved_snapshot)
    legacy_snapshot["schema_version"] = "1"
    legacy_guard = guard_for(resolved[:1], [legacy_snapshot])
    c.ok("guards: schema-1 thesis snapshot blocks the run",
         legacy_guard.blocked
         and legacy_guard.legacy_schema
         and not legacy_guard.confirmation_messages)

    invalid_snapshot = invalid.snapshots[0]
    c.ok("guards: invalid toggle-only change needs no confirmation",
         not guard_for(
             resolved[:1], [invalid_snapshot], shuffle_enabled=True
         ).confirmation_messages
         and not guard_for(
             resolved[:1], [invalid_snapshot], shuffle_enabled=False
         ).confirmation_messages)

    c.ok("guards: guard signature changes with batch inputs",
         guard_for(
             resolved[:1], [saved_snapshot]
         ).guard_signature
         != guard_for(
             resolved[:1], [saved_snapshot], group_label="advanced"
         ).guard_signature)

    with FakeEngine() as fake:
        exact_rerun = batch.run_batch(
            resolved[:1],
            **batch_kwargs(
                saved=[saved_snapshot],
                duplicates=exact_guard.duplicates,
            ),
        )
    c.ok("guards: valid exact duplicate performs zero analyze_signal calls",
         len(fake.run_calls) == 0
         and len(fake.surrogate_calls) == 0
         and exact_rerun.duplicates == 1
         and exact_rerun.saved == 0
         and exact_rerun.snapshots == [])

    invalid_guard = guard_for(
        resolved[:1], [invalid_snapshot], shuffle_enabled=True
    )
    with FakeEngine(run=short_grid) as fake:
        invalid_rerun = batch.run_batch(
            resolved[:1],
            **batch_kwargs(
                saved=[invalid_snapshot],
                duplicates=invalid_guard.duplicates,
                shuffle_enabled=True,
            ),
        )
    c.ok("guards: invalid exact duplicate runs once, no surrogate, no append",
         len(fake.run_calls) == 1
         and len(fake.surrogate_calls) == 0
         and invalid_rerun.duplicates == 1
         and invalid_rerun.saved == 0
         and invalid_rerun.snapshots == [])

    # --- clear-after rules ---
    with FakeEngine():
        clear_ok = batch.run_batch(
            resolved[:1],
            **batch_kwargs(clear_after_requested=True),
        )
        clear_skipped = batch.run_batch(
            make_resolved(["alpha.csv", "puzzle_00.csv"], [400, 420]),
            **batch_kwargs(clear_after_requested=True),
        )
    c.ok("batch: clear-after applies only with no skipped/failed files",
         clear_ok.clear_after_applied
         and not clear_skipped.clear_after_applied
         and not partial.clear_after_applied)

    with FakeEngine(surrogate=raise_value_error):
        failed_clear = batch.run_batch(
            resolved[:1],
            **batch_kwargs(
                shuffle_enabled=True,
                n_surrogates=20,
                clear_after_requested=True,
            ),
        )
    c.ok("batch: a saved failed shuffle still permits clear-after",
         failed_clear.saved == 1
         and failed_clear.failed == 0
         and failed_clear.clear_after_applied)

    # --- upload page: batch panel, run, thesis table, participant reset ---
    names9 = [f"puzzle_{index:02d}.csv" for index in range(1, 10)]
    database = {
        name: frame(1000 + 100 * index)
        for index, name in enumerate(names9)
    }
    metadata = {
        name: {"input_file_sha256": digest(name)} for name in names9
    }
    with FakeEngine():
        at = AppTest.from_file(str(UPLOAD_PAGE))
        at.session_state["database"] = database
        at.session_state[pl.UPLOAD_METADATA_KEY] = metadata
        at.session_state[batch.BATCH_PARTICIPANT_KEY] = "v.sz._1"
        at.session_state[batch.BATCH_SHUFFLE_KEY] = False
        at.run()
        run_button = next(
            button for button in at.button
            if button.label == "Batch futtatása"
        )
        c.ok("upload page: batch button is enabled with valid inputs",
             not run_button.disabled, str(at.exception))
        run_button.click().run()

    saved = at.session_state[rui.THESIS_RESULTS_KEY]
    outcome_state = at.session_state[batch.BATCH_OUTCOME_KEY]
    c.ok("upload page: batch run fills the thesis collection",
         len(at.exception) == 0
         and len(saved) == 9
         and outcome_state["saved"] == 9
         and outcome_state["failed"] == 0,
         str(at.exception))
    c.ok("upload page: thesis table and total count are visible",
         any(element.value == "Szakdolgozati eredmények"
             for element in at.subheader)
         and any("Összes mentett eredmény: 9" in str(element.value)
                 for element in at.caption))
    c.ok("upload page: per-participant breakdown is visible",
         any("Vizsgálati személy" in str(frame.value.columns.tolist())
             for frame in at.dataframe))
    c.ok("upload page: thesis downloads are exposed",
         {button.proto.label for button in at.get("download_button")}
         == {"Összefoglaló (CSV)", "q-értékek (CSV)"})

    delete_button = next(
        button for button in at.button if button.label == "Delete files"
    )
    delete_button.click().run()
    c.ok("upload page: Delete files resets the batch participant",
         at.session_state[batch.BATCH_PARTICIPANT_KEY] == ""
         and at.session_state["database"] == {}
         and len(at.session_state[rui.THESIS_RESULTS_KEY]) == 9)

    # --- clear-after UI: applied and not applied ---
    clear_names = ["puzzle_01.csv", "puzzle_02.csv"]
    clear_database = {
        name: frame(1000 + 100 * index)
        for index, name in enumerate(clear_names)
    }
    clear_metadata = {
        name: {"input_file_sha256": digest(name)} for name in clear_names
    }
    with FakeEngine():
        clear_at = AppTest.from_file(str(UPLOAD_PAGE))
        clear_at.session_state["database"] = clear_database
        clear_at.session_state[pl.UPLOAD_METADATA_KEY] = clear_metadata
        clear_at.session_state[batch.BATCH_PARTICIPANT_KEY] = "v.sz._1"
        clear_at.session_state[batch.BATCH_SHUFFLE_KEY] = False
        clear_at.session_state[batch.BATCH_CLEAR_AFTER_KEY] = True
        clear_at.run()
        next(
            button for button in clear_at.button
            if button.label == "Batch futtatása"
        ).click().run()
    clear_outcome = clear_at.session_state[batch.BATCH_OUTCOME_KEY]
    c.ok("upload page: clear-after empties the store and resets the participant",
         clear_at.session_state["database"] == {}
         and clear_at.session_state[batch.BATCH_PARTICIPANT_KEY] == ""
         and clear_outcome["clear_after_applied"] is True
         and len(clear_at.session_state[rui.THESIS_RESULTS_KEY]) == 2)
    c.ok("upload page: clear-after outcome is re-rendered after the store clears",
         any("A feltöltött fájlok törlése megtörtént." in str(element.value)
             for element in clear_at.info)
         and any("Utolsó batch eredménye" in str(element.value)
                 for element in clear_at.markdown))

    blocked_names = ["puzzle_01.csv", "puzzle_00.csv"]
    blocked_database = {
        name: frame(1000 + 100 * index)
        for index, name in enumerate(blocked_names)
    }
    blocked_metadata = {
        name: {"input_file_sha256": digest(name)} for name in blocked_names
    }
    with FakeEngine():
        blocked_at = AppTest.from_file(str(UPLOAD_PAGE))
        blocked_at.session_state["database"] = blocked_database
        blocked_at.session_state[pl.UPLOAD_METADATA_KEY] = blocked_metadata
        blocked_at.session_state[batch.BATCH_PARTICIPANT_KEY] = "v.sz._1"
        blocked_at.session_state[batch.BATCH_SHUFFLE_KEY] = False
        blocked_at.session_state[batch.BATCH_CLEAR_AFTER_KEY] = True
        blocked_at.run()
        next(
            button for button in blocked_at.button
            if button.label == "Batch futtatása"
        ).click().run()
    blocked_outcome = blocked_at.session_state[batch.BATCH_OUTCOME_KEY]
    c.ok("upload page: clear-after is not applied after a skipped file",
         blocked_at.session_state["database"] != {}
         and blocked_at.session_state[batch.BATCH_PARTICIPANT_KEY] == "v.sz._1"
         and blocked_outcome["clear_after_applied"] is False
         and blocked_outcome["skipped"] == 1)
    c.ok("upload page: skipped-file clear-after warning is visible",
         any("nem történt meg" in str(element.value)
             for element in blocked_at.warning))

    # --- duplicate basename: identical bytes silent, different bytes warned ---
    original_bytes = b"distance\n0.001\n0.002\n0.003\n"
    original_hash = hashlib.sha256(original_bytes).hexdigest()
    dup_at = AppTest.from_file(str(UPLOAD_PAGE))
    dup_at.session_state["database"] = {
        "series.csv": pd.read_csv(io.BytesIO(original_bytes))
    }
    dup_at.session_state[pl.UPLOAD_METADATA_KEY] = {
        "series.csv": {"input_file_sha256": original_hash}
    }
    dup_at.run()
    dup_at.file_uploader[0].set_value(
        ("series.csv", original_bytes, "text/csv")
    ).run()
    c.ok("upload: identical bytes under an existing basename are silent",
         not any("már fel van töltve eltérő" in str(element.value)
                 for element in dup_at.warning))
    dup_at.file_uploader[0].set_value(
        ("series.csv", b"distance\n9\n8\n7\n", "text/csv")
    ).run()
    c.ok("upload: different bytes under an existing basename warn",
         any("már fel van töltve eltérő" in str(element.value)
             for element in dup_at.warning)
         and dup_at.session_state["database"]["series.csv"][
             "distance"
         ].tolist() == [0.001, 0.002, 0.003])

    # --- guard UI: changed bytes, confirmation binding, legacy schema ---
    with FakeEngine():
        guard_at = AppTest.from_file(str(UPLOAD_PAGE))
        guard_at.session_state["database"] = {"puzzle_01.csv": frame(1000)}
        guard_at.session_state[pl.UPLOAD_METADATA_KEY] = {
            "puzzle_01.csv": {"input_file_sha256": "c" * 64}
        }
        guard_at.session_state[batch.BATCH_PARTICIPANT_KEY] = "v.sz._1"
        guard_at.session_state[batch.BATCH_SHUFFLE_KEY] = False
        guard_at.session_state[rui.THESIS_RESULTS_KEY] = [saved_snapshot]
        guard_at.run()
    guard_button = next(
        button for button in guard_at.button
        if button.label == "Batch futtatása"
    )
    c.ok("upload page: changed bytes disable the run button",
         guard_button.disabled
         and any("megváltozott tartalom" in str(element.value)
                 for element in guard_at.error))

    with FakeEngine():
        confirm_at = AppTest.from_file(str(UPLOAD_PAGE))
        confirm_at.session_state["database"] = {"puzzle_01.csv": frame(1000)}
        confirm_at.session_state[pl.UPLOAD_METADATA_KEY] = {
            "puzzle_01.csv": {
                "input_file_sha256": digest("puzzle_01.csv")
            }
        }
        confirm_at.session_state[batch.BATCH_PARTICIPANT_KEY] = "v.sz._1"
        confirm_at.session_state[batch.BATCH_GROUP_KEY] = "advanced"
        confirm_at.session_state[batch.BATCH_SHUFFLE_KEY] = False
        confirm_at.session_state[rui.THESIS_RESULTS_KEY] = [saved_snapshot]
        confirm_at.run()
    confirm_button = next(
        button for button in confirm_at.button
        if button.label == "Batch futtatása"
    )
    c.ok("upload page: a signature-only change requires confirmation",
         confirm_button.disabled
         and any("megerősítés szükséges" in str(element.value)
                 for element in confirm_at.warning))
    confirm_checkbox = next(
        checkbox for checkbox in confirm_at.checkbox
        if checkbox.label == "Megerősítem a fenti eltéréseket"
    )
    confirm_checkbox.check().run()
    confirm_button = next(
        button for button in confirm_at.button
        if button.label == "Batch futtatása"
    )
    c.ok("upload page: confirmation enables the run button",
         not confirm_button.disabled)
    for element in confirm_at.selectbox:
        if element.label == "Csoport":
            element.set_value("master")
            break
    confirm_at.run()
    confirm_button = next(
        button for button in confirm_at.button
        if button.label == "Batch futtatása"
    )
    c.ok("upload page: changing inputs invalidates the confirmation",
         confirm_button.disabled
         and any("változtak" in str(element.value)
                 for element in confirm_at.caption))
    confirm_checkbox = next(
        checkbox for checkbox in confirm_at.checkbox
        if checkbox.label == "Megerősítem a fenti eltéréseket"
    )
    confirm_checkbox.uncheck().run()
    confirm_checkbox = next(
        checkbox for checkbox in confirm_at.checkbox
        if checkbox.label == "Megerősítem a fenti eltéréseket"
    )
    confirm_checkbox.check().run()
    confirm_button = next(
        button for button in confirm_at.button
        if button.label == "Batch futtatása"
    )
    confirm_button.click().run()
    c.ok("upload page: confirmed change saves a new snapshot",
         len(confirm_at.session_state[rui.THESIS_RESULTS_KEY]) == 2
         and confirm_at.session_state[batch.BATCH_CONFIRM_KEY] is False)

    with FakeEngine():
        legacy_at = AppTest.from_file(str(UPLOAD_PAGE))
        legacy_at.session_state["database"] = {"puzzle_01.csv": frame(1000)}
        legacy_at.session_state[pl.UPLOAD_METADATA_KEY] = {
            "puzzle_01.csv": {
                "input_file_sha256": digest("puzzle_01.csv")
            }
        }
        legacy_at.session_state[batch.BATCH_PARTICIPANT_KEY] = "v.sz._1"
        legacy_at.session_state[batch.BATCH_SHUFFLE_KEY] = False
        legacy_at.session_state[rui.THESIS_RESULTS_KEY] = [legacy_snapshot]
        legacy_at.run()
    legacy_button = next(
        button for button in legacy_at.button
        if button.label == "Batch futtatása"
    )
    c.ok("upload page: schema-1 collection disables the run button",
         legacy_button.disabled
         and any("régi sémájú" in str(element.value)
                 for element in legacy_at.warning))

    # --- thesis clear action ---
    clear_thesis_at = AppTest.from_file(str(UPLOAD_PAGE))
    clear_thesis_at.session_state["database"] = {"puzzle_01.csv": frame(1000)}
    clear_thesis_at.session_state[pl.UPLOAD_METADATA_KEY] = {
        "puzzle_01.csv": {"input_file_sha256": digest("puzzle_01.csv")}
    }
    clear_thesis_at.session_state[batch.BATCH_PARTICIPANT_KEY] = "v.sz._1"
    clear_thesis_at.session_state[batch.BATCH_SHUFFLE_KEY] = False
    clear_thesis_at.session_state[rui.THESIS_RESULTS_KEY] = [saved_snapshot]
    clear_thesis_at.session_state[rui.MANUAL_RESULTS_KEY] = [saved_snapshot]
    clear_thesis_at.session_state[batch.BATCH_OUTCOME_KEY] = {"saved": 1}
    clear_thesis_at.run()
    thesis_checkbox = next(
        checkbox for checkbox in clear_thesis_at.checkbox
        if checkbox.label
        == "Megerősítem a teljes szakdolgozati gyűjtemény törlését"
    )
    thesis_checkbox.check().run()
    clear_button = next(
        button for button in clear_thesis_at.button
        if button.label == "Szakdolgozati gyűjtemény törlése"
    )
    c.ok("upload page: thesis clear button is enabled after confirmation",
         not clear_button.disabled)
    clear_button.click().run()
    c.ok("upload page: thesis clear removes only the thesis collection",
         clear_thesis_at.session_state[rui.THESIS_RESULTS_KEY] == []
         and clear_thesis_at.session_state[rui.MANUAL_RESULTS_KEY]
         == [saved_snapshot]
         and clear_thesis_at.session_state["database"] != {}
         and clear_thesis_at.session_state[batch.BATCH_OUTCOME_KEY] is None
         and clear_thesis_at.session_state[
             upload_page.THESIS_CLEAR_CONFIRM_KEY
         ] is False)
    c.ok("upload page: thesis clear hides the download section",
         not any("CSV letöltése" in str(element.value)
                 for element in clear_thesis_at.subheader)
         and any("A szakdolgozati gyűjtemény még üres." in str(element.value)
                 for element in clear_thesis_at.info))

    # --- mixed resolved/skipped rows keep display columns string-typed ---
    mixed_names = ["puzzle_01.csv", "puzzle_00.csv"]
    mixed_database = {
        name: frame(1000 + 100 * index)
        for index, name in enumerate(mixed_names)
    }
    mixed_metadata = {
        name: {"input_file_sha256": digest(name)} for name in mixed_names
    }
    with FakeEngine():
        mixed_at = AppTest.from_file(str(UPLOAD_PAGE))
        mixed_at.session_state["database"] = mixed_database
        mixed_at.session_state[pl.UPLOAD_METADATA_KEY] = mixed_metadata
        mixed_at.session_state[batch.BATCH_PARTICIPANT_KEY] = "v.sz._1"
        mixed_at.session_state[batch.BATCH_SHUFFLE_KEY] = False
        mixed_at.run()
        next(
            button for button in mixed_at.button
            if button.label == "Batch futtatása"
        ).click().run()
    puzzle_frames = [
        element.value for element in mixed_at.dataframe
        if "Feladvány" in element.value.columns
    ]
    c.ok("upload page: mixed preview/outcome puzzle cells are strings",
         len(puzzle_frames) >= 3
         and all(
             all(isinstance(value, str)
                 for value in frame["Feladvány"].tolist())
             for frame in puzzle_frames
         )
         and any("—" in frame["Feladvány"].tolist()
                 for frame in puzzle_frames)
         and any("1" in frame["Feladvány"].tolist()
                 for frame in puzzle_frames))

    # --- order 10: warning, empty hardness, and dashes in all tables ---
    order10_name = "puzzle_10.csv"
    with FakeEngine():
        order10_at = AppTest.from_file(str(UPLOAD_PAGE))
        order10_at.session_state["database"] = {
            order10_name: frame(1000)
        }
        order10_at.session_state[pl.UPLOAD_METADATA_KEY] = {
            order10_name: {"input_file_sha256": digest(order10_name)}
        }
        order10_at.session_state[batch.BATCH_PARTICIPANT_KEY] = "v.sz._1"
        order10_at.session_state[batch.BATCH_SHUFFLE_KEY] = False
        order10_at.run()
        next(
            button for button in order10_at.button
            if button.label == "Batch futtatása"
        ).click().run()
    order10_saved = order10_at.session_state[rui.THESIS_RESULTS_KEY]
    order10_outcome = order10_at.session_state[batch.BATCH_OUTCOME_KEY]
    hardness_frames = [
        element.value for element in order10_at.dataframe
        if "Nehézség" in element.value.columns
    ]
    c.ok("upload page: order 10 warns but saves with empty hardness",
         len(order10_at.exception) == 0
         and any("kívül esnek" in str(element.value)
                 and "10" in str(element.value)
                 for element in order10_at.warning)
         and len(order10_saved) == 1
         and order10_saved[0]["puzzle_hardness"] is None
         and order10_outcome["rows"][0]["status"] == "saved")
    c.ok("upload page: order 10 shows a dash in all hardness tables",
         len(hardness_frames) >= 3
         and all(
             set(frame["Nehézség"].tolist()) == {"—"}
             for frame in hardness_frames
         ))

    c.finish()


if __name__ == "__main__":
    main()
