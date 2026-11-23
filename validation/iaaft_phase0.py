"""Phase 0: IAAFT instrument verification (feature.md R2-R8, 2026-11-23).

Six pre-registered experiments on the frozen protocol pipeline
(v0.2-engine-frozen), plus the reporting-only NoLiTSA oracle column
(R1b: surrogates precomputed in ~/tmp/iaaft_oracle, loaded here and
measured through the same frozen pipeline).

Pre-registered assertions (a failure exits 1 and stops the feature for
review): (1) the reviewer's lognormal over-rejection reproduces (>= 50%);
(2) the Gaussian sanity rate stays below the 25 % gross gate; (3) no draw
returns "bug indicated" and the R2/R4 consistency rule holds; (4) our fGn
surrogates' ACF matches the data ACF within +/-0.02 at lags 1/5/50; (5)
the stopping-rule stress keeps the surrogate width mean within 0.5 sd of
the default run. Everything else is reporting-only.

The engine's private _iaaft_generate is used deliberately (pure compute
layer, no Streamlit): with one shared RNG stream it mirrors
iaaft_surrogate_test's generation exactly, so the surrogate arrays used
for the mechanism statistics are the same population the engine test
reports on.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # repo root
from validation._common import (  # noqa: E402
    Check,
    engine,
    hq_and_spectrum,
    print_header,
    standard_run,
)
from validation import _iaaft_ref, _protocol  # noqa: E402
from MFDFA import fgn  # noqa: E402

ORACLE_DIR = Path.home() / "tmp" / "iaaft_oracle" / "surrogates"
LAGS = (1, 5, 50)


# --- pinned signals (feature.md Scope + seed blocks) ---
def fgn_draw(seed: int):
    np.random.seed(seed)
    return fgn(4096, 0.7)


def lognormal_draw(seed: int):
    np.random.seed(seed)
    g = fgn(4096, 0.8)
    z = (g - g.mean()) / g.std()
    return np.exp(1.5 * z)


def cascade_signal():
    _, m = engine.binomial_cascade(n_levels=14, p=0.3, seed=7)
    return m


# --- frozen-pipeline helpers ---
def run_and_width(signal):
    run = standard_run(signal)
    return run, hq_and_spectrum(run)["width_robust"]


def test_params(run):
    pp = run["params"]
    return (pp["lag_start"], pp["lag_stop"], pp["lag_num"],
            pp["q_start"], pp["q_stop"], pp["q_num"], pp["order"])


def our_surrogates(signal, n=39, seed=5, max_iter=500, tol=1e-6):
    """Engine surrogate set as arrays (one shared RNG stream, like the test)."""
    rng = np.random.default_rng(seed)
    return [engine._iaaft_generate(signal, rng, max_iter, tol) for _ in range(n)]


def ref_surrogates(signal, n=39, seed=5, max_iter=500, tol=1e-6):
    rng = np.random.default_rng(seed)
    return [_iaaft_ref.iaaft_ref_generate(signal, rng, max_iter, tol)
            for _ in range(n)]


def oracle_surrogates(name):
    """Load the NoLiTSA oracle surrogates; NaN rows are recorded skips."""
    arr = np.load(ORACLE_DIR / f"{name}.npy")
    ok = [row for row in arr if np.isfinite(row).all()]
    return ok, arr.shape[0] - len(ok)


def widths_of(arrays):
    ws = []
    for a in arrays:
        _, w = run_and_width(a)
        ws.append(w)
    return np.asarray(ws)


def rel_spectral_error(signal, surrogate):
    target = np.abs(np.fft.rfft(signal))
    amps = np.abs(np.fft.rfft(surrogate))
    power = float(np.mean(target ** 2))
    err = float(np.mean((target - amps) ** 2))
    return err / power if power > 0 else 0.0


def set_stats(signal, surrogates_with_meta):
    """(width mean/sd, mean/max rel error, stop counts) for (surr, it, rel, reason) tuples."""
    arrays = [s[0] for s in surrogates_with_meta]
    widths = widths_of(arrays)
    rels = [s[2] for s in surrogates_with_meta]
    reasons = [s[3] for s in surrogates_with_meta]
    counts = (int(sum(r == "rank_fixed_point" for r in reasons)),
              int(sum(r == "tolerance" for r in reasons)),
              int(sum(r == "cap" for r in reasons)))
    return (float(np.mean(widths)), float(np.std(widths)),
            float(np.mean(rels)), float(np.max(rels)), counts)


def oracle_stats(signal, arrays):
    widths = widths_of(arrays)
    rels = [rel_spectral_error(signal, a) for a in arrays]
    return (float(np.mean(widths)), float(np.std(widths)),
            float(np.mean(rels)), float(np.max(rels)))


def rejection_count(builder, seeds, n):
    k = 0
    for s in seeds:
        y = builder(s)
        run, w = run_and_width(y)
        res = engine.iaaft_surrogate_test(
            y, n, w, test_params(run), run["fit_start"], run["fit_end"], seed=5)
        if res[5] <= 0.05:
            k += 1
    return k


def wilson_interval(k, n, z=1.96):
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return float(center - half), float(center + half)


def verdict_of(mean_a, mean_b, mean_true, sd_true):
    """Pre-registered rule (feature.md R4.3), evaluated in order."""
    if (abs(mean_a - mean_true) <= 0.5 * sd_true
            and abs(mean_b - mean_true) <= 0.5 * sd_true):
        return "no bias found"
    if (abs(mean_b - mean_true) <= 0.5 * sd_true
            and mean_a <= mean_true - 1.0 * sd_true):
        return "bug indicated"
    if (mean_a <= mean_true - 1.0 * sd_true
            and mean_b <= mean_true - 1.0 * sd_true
            and abs(mean_a - mean_b) <= 0.5 * sd_true):
        return "limitation confirmed"
    return "inconclusive"


def acf_at(x):
    x0 = x - x.mean()
    v = x0.var()
    return np.asarray([np.mean(x0[:-k] * x0[k:]) / v for k in LAGS])


def analytic_acf(H=0.7):
    return np.asarray([0.5 * ((k + 1) ** (2 * H) - 2 * k ** (2 * H)
                              + (k - 1) ** (2 * H)) for k in LAGS])


def mean_acf_of(surrogates_with_meta):
    return np.mean([acf_at(s[0]) for s in surrogates_with_meta], axis=0)


def gap_stats(x, short_threshold=20):
    """(median gap between consecutive top-1% positions, fraction of gaps
    <= short_threshold) -- local clustering of the extreme values.

    Replaced 2026-11-23: the earlier mean-gap statistic telescopes to the
    span, (last - first) / (count - 1), and since IAAFT preserves the value
    multiset exactly (same count of extremes), it measured nothing about
    clustering.
    """
    idx = np.where(x >= np.quantile(x, 0.99))[0]
    if len(idx) < 2:
        return float("nan"), float("nan")
    gaps = np.diff(idx)
    return float(np.median(gaps)), float(np.mean(gaps <= short_threshold))


def gap_stats_of_set(arrays, short_threshold=20):
    stats = [gap_stats(a, short_threshold) for a in arrays]
    return (float(np.mean([s[0] for s in stats])),
            float(np.mean([s[1] for s in stats])))


def band_errors(signal, surrogates_with_meta, frac=0.05):
    target = np.abs(np.fft.rfft(signal))
    m = max(1, int(frac * target.size))
    power_low = float(np.mean(target[:m] ** 2))
    power_all = float(np.mean(target ** 2))
    lows, alls = [], []
    for s in surrogates_with_meta:
        amps = np.abs(np.fft.rfft(s[0]))
        lows.append(np.mean((target[:m] - amps[:m]) ** 2) / power_low)
        alls.append(np.mean((target - amps) ** 2) / power_all)
    return float(np.mean(lows)), float(np.mean(alls))


def main() -> None:
    print_header("iaaft_phase0")
    c = Check("iaaft_phase0")

    hashes = _protocol.protocol_hashes()
    print(f"protocol sha256: {hashes['protocol_sha256']}")
    print(f"engine commit  : {hashes['engine_commit']}")

    # ============ experiment 1: reproduce the reviewer's probe (R2) ============
    print("\n== experiment 1: reproduce the reviewer's probe ==")
    seeds_rev = [1000 + i for i in range(40)]
    k_ln = rejection_count(lognormal_draw, seeds_rev, 19)
    lo, hi = wilson_interval(k_ln, 40)
    print(f"lognormal, reviewer setup (n=19, 40 draws): reject {k_ln}/40 "
          f"= {k_ln / 40:.3f}  (95% CI [{lo:.3f}, {hi:.3f}]; reviewer: 0.825)")
    c.ok("lognormal over-rejection reproduces (>= 50%)",
         bool(k_ln / 40 >= 0.50),
         f"rate {k_ln / 40:.3f}, CI [{lo:.3f}, {hi:.3f}]")

    k_fg = rejection_count(fgn_draw, seeds_rev, 19)
    lo, hi = wilson_interval(k_fg, 40)
    print(f"fGn control, reviewer setup  (n=19, 40 draws): reject {k_fg}/40 "
          f"= {k_fg / 40:.3f}  (CI [{lo:.3f}, {hi:.3f}]; reviewer: 0.125) "
          "-- reported, not asserted")

    seeds_slice = [3000 + i for i in range(40)]
    for name, builder in (("lognormal", lognormal_draw), ("fGn", fgn_draw)):
        k = rejection_count(builder, seeds_slice, 39)
        lo, hi = wilson_interval(k, 40)
        print(f"{name}, protocol slice (n=39, 40 draws): reject {k}/40 "
              f"= {k / 40:.3f}  (CI [{lo:.3f}, {hi:.3f}]) -- reported")
    lognormal_reproduced = bool(k_ln / 40 >= 0.50)

    # ============ experiment 2: Gaussian sanity size run (R3) ============
    print("\n== experiment 2: Gaussian sanity size run ==")
    seeds_g = [4000 + i for i in range(200)]
    k_g = rejection_count(fgn_draw, seeds_g, 39)
    lo, hi = wilson_interval(k_g, 200)
    print(f"fGn H=0.7, R=200, n=39: reject {k_g}/200 = {k_g / 200:.3f}  "
          f"(95% CI [{lo:.3f}, {hi:.3f}]; nominal 0.05)")
    c.ok("Gaussian sanity stays below the 25% gross-miscalibration gate",
         bool(k_g / 200 < 0.25),
         f"rate {k_g / 200:.3f}, CI [{lo:.3f}, {hi:.3f}] -- gross gate only, "
         "not a calibration claim")

    # ============ experiment 3: three-way comparison + oracle (R4) ============
    print("\n== experiment 3: three-way comparison (discriminator) ==")
    clouds = {}
    for name, builder in (("fGn", fgn_draw), ("lognormal", lognormal_draw)):
        ws = []
        for j in range(100):
            _, w = run_and_width(builder(2000 + j))
            ws.append(w)
        ws = np.asarray(ws)
        clouds[name] = (float(np.mean(ws)), float(np.std(ws)))
        print(f"{name} true-null cloud (100 draws): mean={ws.mean():.4f} "
              f"sd={ws.std():.4f} 5-95%=[{np.percentile(ws, 5):.4f}, "
              f"{np.percentile(ws, 95):.4f}]")

    verdicts = {}
    for name, builder, cloud_key in (("fGn", fgn_draw, "fGn"),
                                      ("lognormal", lognormal_draw, "lognormal")):
        mean_true, sd_true = clouds[cloud_key]
        draws = []
        for d in range(3):
            y = builder(2100 + d)
            run, w_obs = run_and_width(y)
            res = engine.iaaft_surrogate_test(
                y, 39, w_obs, test_params(run), run["fit_start"],
                run["fit_end"], seed=5)
            mean_ours, sd_ours = res[0], res[2]
            diag = res[6]
            ref_set = ref_surrogates(y)
            mean_ref, sd_ref, mean_rel_ref, max_rel_ref, counts_ref = \
                set_stats(y, ref_set)
            orc, skips = oracle_surrogates(f"{cloud_key}_d{d}")
            mean_orc, sd_orc, mean_rel_orc, max_rel_orc = oracle_stats(y, orc)
            v = verdict_of(mean_ours, mean_ref, mean_true, sd_true)
            v_orc = verdict_of(mean_orc, mean_ref, mean_true, sd_true)
            draws.append(v)
            print(f"\n{name} draw {d} (seed {2100 + d}): observed width "
                  f"{w_obs:.4f} | cloud mean {mean_true:.4f} sd {sd_true:.4f}")
            print(f"  ours   : mean {mean_ours:.4f} sd {sd_ours:.4f} | "
                  f"rel err {diag[2]:.4f}/{diag[3]:.4f} (mean/max) | "
                  f"stops {diag[4]} | verdict: {v}")
            print(f"  ref    : mean {mean_ref:.4f} sd {sd_ref:.4f} | "
                  f"rel err {mean_rel_ref:.4f}/{max_rel_ref:.4f} | "
                  f"stops {counts_ref}")
            print(f"  oracle : mean {mean_orc:.4f} sd {sd_orc:.4f} "
                  f"(skips {skips}/39) | rel err {mean_rel_orc:.4f}/"
                  f"{max_rel_orc:.4f} | same-criteria outcome: {v_orc} "
                  "-- reporting only")
        shared = draws[0] if draws[0] == draws[1] == draws[2] else \
            "inconclusive (mixed draws)"
        verdicts[name] = (shared, draws)
        print(f"\n{name} signal verdict: {shared}  (draws: {draws})")
        if "bug indicated" in draws:
            c.ok(f"{name}: no 'bug indicated' draw", False,
                 f"draw verdicts {draws} -- feature stops for review")

    all_no_bias = bool(verdicts["lognormal"][0] == "no bias found")
    consistent = not (lognormal_reproduced and all_no_bias)
    c.ok("R2/R4 consistency (reproduced over-rejection vs no-bias draws)",
         consistent,
         f"reproduced={lognormal_reproduced}, lognormal verdict="
         f"{verdicts['lognormal'][0]} -- an incompatible combination stops "
         "the feature")

    print("\ncascade (reporting only, no verdict):")
    m = cascade_signal()
    run, w_obs = run_and_width(m)
    res = engine.iaaft_surrogate_test(
        m, 39, w_obs, test_params(run), run["fit_start"], run["fit_end"],
        seed=5)
    diag = res[6]
    print(f"  observed width {w_obs:.4f}")
    print(f"  ours   : mean {res[0]:.4f} sd {res[2]:.4f} | rel err "
          f"{diag[2]:.4f}/{diag[3]:.4f} | stops {diag[4]}")
    ref_set = ref_surrogates(m)
    mean_ref, sd_ref, mean_rel_ref, max_rel_ref, counts_ref = set_stats(m, ref_set)
    print(f"  ref    : mean {mean_ref:.4f} sd {sd_ref:.4f} | rel err "
          f"{mean_rel_ref:.4f}/{max_rel_ref:.4f} | stops {counts_ref}")
    orc, skips = oracle_surrogates("cascade_d3")
    mean_orc, sd_orc, mean_rel_orc, max_rel_orc = oracle_stats(m, orc)
    print(f"  oracle : mean {mean_orc:.4f} sd {sd_orc:.4f} (skips {skips}/39) "
          f"| rel err {mean_rel_orc:.4f}/{max_rel_orc:.4f}")

    # ============ experiment 4: mechanism statistics (R5) ============
    print("\n== experiment 4: mechanism statistics ==")
    for name, builder, oracle_name in (("fGn", fgn_draw, "fgn_d0"),
                                       ("lognormal", lognormal_draw,
                                        "lognormal_d0")):
        y = builder(2100)
        ours = our_surrogates(y)
        ref = ref_surrogates(y)
        orc, skips = oracle_surrogates(oracle_name)
        data_acf = acf_at(y)
        ours_acf = mean_acf_of(ours)
        ref_acf = mean_acf_of(ref)
        orc_acf = np.mean([acf_at(a) for a in orc], axis=0)
        print(f"{name} draw 2100 ACF at lags {LAGS}:")
        print(f"  data    {np.round(data_acf, 4)}")
        print(f"  ours    {np.round(ours_acf, 4)} (mean of 39)")
        print(f"  ref     {np.round(ref_acf, 4)}")
        print(f"  oracle  {np.round(orc_acf, 4)}")
        if name == "fGn":
            diff = float(np.max(np.abs(ours_acf - data_acf)))
            c.ok("fGn: our surrogates' ACF matches the data ACF (+/-0.02)",
                 bool(diff <= 0.02), f"max |diff| {diff:.4f} at lags {LAGS}")
            print(f"  data vs analytic: {np.round(data_acf - analytic_acf(), 4)} "
                  "(reporting only -- single-draw wiggle ~0.02)")

        mg_data, fs_data = gap_stats(y)
        mg_ours, fs_ours = gap_stats_of_set([s[0] for s in ours])
        mg_ref, fs_ref = gap_stats_of_set([s[0] for s in ref])
        mg_orc, fs_orc = gap_stats_of_set(orc)
        print(f"  top-1% gaps (median / frac<=20): data "
              f"{mg_data:.1f}/{fs_data:.3f} | ours {mg_ours:.1f}/"
              f"{fs_ours:.3f} | ref {mg_ref:.1f}/{fs_ref:.3f} | oracle "
              f"{mg_orc:.1f}/{fs_orc:.3f}")

        low_o, all_o = band_errors(y, ours)
        low_r, all_r = band_errors(y, ref)
        orc_meta = [(a, 0, rel_spectral_error(y, a), "") for a in orc]
        low_c, all_c = band_errors(y, orc_meta)
        print(f"  spectral rel err lowest-5% bins / total: ours "
              f"{low_o:.4f}/{all_o:.4f} | ref {low_r:.4f}/{all_r:.4f} | "
              f"oracle {low_c:.4f}/{all_c:.4f}")

    m = cascade_signal()
    ours = our_surrogates(m)
    print(f"cascade ACF data {np.round(acf_at(m), 4)} | ours mean "
          f"{np.round(mean_acf_of(ours), 4)}")

    # ============ experiment 5: surrogate-of-surrogate chain (R6) ============
    print("\n== experiment 5: chain (reporting only) ==")
    y = lognormal_draw(2100)
    _, w0 = run_and_width(y)
    gen_widths = {1: [], 2: [], 3: []}
    for ch in range(10):
        current = y
        for g in range(1, 4):
            rng = np.random.default_rng(500 + 10 * ch + g)
            surr, it, rel, reason = engine._iaaft_generate(current, rng, 500, 1e-6)
            current = surr
            _, w = run_and_width(current)
            gen_widths[g].append(w)
    print(f"generation 0 (the data): width {w0:.4f}")
    for g in (1, 2, 3):
        a = np.asarray(gen_widths[g])
        se = a.std(ddof=1) / np.sqrt(len(a))
        print(f"generation {g}: mean {a.mean():.4f} sd {a.std():.4f} "
              f"SE {se:.4f} (n={len(a)})")

    # ============ experiment 6: stopping-rule stress (R7) ============
    print("\n== experiment 6: stopping-rule stress ==")
    for name, builder in (("lognormal", lognormal_draw), ("cascade", None)):
        y = lognormal_draw(2100) if builder else cascade_signal()
        run, w_obs = run_and_width(y)
        params = test_params(run)
        res_d = engine.iaaft_surrogate_test(
            y, 39, w_obs, params, run["fit_start"], run["fit_end"], seed=5)
        res_s = engine.iaaft_surrogate_test(
            y, 39, w_obs, params, run["fit_start"], run["fit_end"],
            seed=5, max_iter=5000, tol=0)
        mean_d, sd_d, diag_d = res_d[0], res_d[2], res_d[6]
        mean_s, diag_s = res_s[0], res_s[6]
        shift = abs(mean_s - mean_d)
        print(f"{name}: default mean {mean_d:.4f} sd {sd_d:.4f} | stress "
              f"(tol=0, max_iter=5000) mean {mean_s:.4f} | shift {shift:.4f} "
              f"(gate {0.5 * sd_d:.4f})")
        print(f"  default: rel err {diag_d[2]:.4f}/{diag_d[3]:.4f}, stops "
              f"{diag_d[4]} | stress: rel err {diag_s[2]:.4f}/{diag_s[3]:.4f}, "
              f"stops {diag_s[4]}")
        if name == "lognormal":
            c.ok("lognormal stress: width mean shift <= 0.5 sd of default",
                 bool(shift <= 0.5 * sd_d),
                 f"shift {shift:.4f} vs gate {0.5 * sd_d:.4f}")
        else:
            print(f"  cascade shift {shift:.4f} vs gate {0.5 * sd_d:.4f} "
                  "-- reported")

    c.finish()


if __name__ == "__main__":
    main()
