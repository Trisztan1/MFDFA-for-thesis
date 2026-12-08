from MFDFA import MFDFA
from MFDFA import fgn
import numpy as np
from numpy.char import upper
import pandas as pd
import streamlit as st
# from streamlit.runtime.scriptrunner import get_script_run_ctx
import plotly.express as px


######### -----FUNCTIONS----- #########

###### ---COMPUTE LAYER--- ###### 
# fractional Ornstein-Uhlenbeck (fOU) this will generate the monofractal signal
# the signal has mean reversion and long term memory
def generate_fou(t_final=2000, delta_t=0.001, theta=0.3, sigma=0.1, H=0.7):
    time = np.arange(0, t_final, delta_t)
    dB = (t_final ** H) * fgn(N = time.size, H = H)
    y = np.zeros([time.size])
    # Integrate the process
    for i in range(1, time.size):
        y[i] = y[i-1] - theta * y[i-1] * delta_t + sigma * dB[i]

    return (time, y)

### Making a multifractal dummy signal for validation ###
def binomial_cascade(n_levels=10, p=0.4, seed=None):
    """
    Generate a 1D random binomial (multiplicative) cascade.
    Returns a multifractal measure of length 2**n_levels.
    """
    # this is for generating multifractal signal
    rng = np.random.default_rng(seed) # random number generator
    n = 2 ** n_levels
    measure = np.ones(n) # you will get an array containing 1 as much as your n

    for level in range(n_levels):
        block_size = 2 ** (n_levels - level)
        num_blocks = 2 ** level

        for i in range(num_blocks):
            start = i * block_size
            mid = start + block_size // 2
            end = start + block_size

            # random which half gets the larger share
            w1 = p if rng.random() > 0.5 else (1 - p)
            w2 = 1 - w1

            measure[start:mid] *= w1
            measure[mid:end] *= w2
    time = np.arange(len(measure))
    
    # here time is x and measure will be y which you feed into mfdfa 
    return (time, measure)

### Making a function to get the theoritical spectrum width for validation assuming an infinite q_list ###
def cascade_theoretical_width(p):
    a_min = -np.log2(max(p, 1 - p))
    a_max = -np.log2(min(p, 1 - p))

    return a_max - a_min

### Making a function to get the theoretical spectrum over the actual finite q-range used by the app ###
### Evaluates the binomial cascade partition function at each q, then applies the Legendre transform ###
### to get alpha and f(alpha) — same steps as the empirical pipeline
def cascade_theoretical_spectrum(p, q_list):
    tau = -np.log2(p**q_list + (1 - p)**q_list)
    alpha = np.gradient(tau, q_list)
    f_alpha = q_list * alpha - tau
    return tau, alpha, f_alpha


def run_mfdfa(y, lag_start=0.5, lag_stop=3, lag_num=100, q_start=-5, q_stop=5, q_num=101, order=1):
    # Select a band of lags, which usually ranges from
    # very small segments of data, to very long ones, as
    lag = np.unique(np.logspace(lag_start, lag_stop, lag_num).astype(int))
    # Notice these must be ints, since these will segment
    # the data into chucks of lag size

    # here we use a list of q values instead of a single q
    # for multifractal analysus the MF part of the DFA
    q_list = np.linspace(q_start, q_stop, q_num)
    # we make this q list values by omitting 0 or values near zero if we might have a very samll decimal value instead of zero
    q_list = q_list[(q_list < -0.1) | (q_list > 0.1)]

    # MFDFA part
    lag_mf, dfa_mf = MFDFA(y, lag=lag, q=q_list, order=order)

    return (lag_mf, dfa_mf, q_list)

def get_dfa(dfa_mf, q_list):
    # Dfa part
    # you get dfa which is created with a single q=2 instead of q_list
    # here i2 is the index number of q=2 so you can slice with it and get dfa with q=2
    i2 = int(np.argmin(np.abs(q_list - 2)))
    assert dfa_mf.shape[1] == len(q_list), f"{len(q_list)} q values but {dfa_mf.shape[1]} columns"
    dfa = dfa_mf[:, i2]

    return dfa

def fit_dfa_exponent(lag_mf, dfa, fit_start: int = None, fit_end: int = None, subtract_one=True):
    x = np.log(lag_mf)[fit_start:fit_end]
    yv = np.log(dfa)[fit_start:fit_end]

    coeffs= np.polyfit(x, yv, 1)
    slope = coeffs[0]
    intercept = coeffs[1]
    H = slope - 1 if subtract_one else slope

    resid = yv - np.polyval(coeffs, x)
    r2 = 1 - np.var(resid)/np.var(yv) if np.var(yv) > 0 else np.nan # 1.0 = perfect straight line

    return (slope, intercept, H, r2)

def get_q_show(values=(-5, -2, -1, 1, 2, 5)):
    return np.array(values)


def compute_hq(lag_mf, dfa_mf, q_list, fit_start: int = None, fit_end: int = None):
    hq, r2 = [], []
    for i in range(len(q_list)):
        x = np.log(lag_mf)[fit_start:fit_end]
        yv = np.log(dfa_mf[fit_start:fit_end, i])
        coeffs = np.polyfit(x, yv, 1)
        hq.append(coeffs[0])

        resid = yv - np.polyval(coeffs, x)
        r2.append(1 - np.var(resid) / np.var(yv) if np.var(yv) > 0 else np.nan) # 1.0 = perfect straight line
    
    hq, r2 = np.array(hq), np.array(r2)

    return (hq, r2)

def spectrum(hq, q_list):
    ### Legendre transform: h(q) -> alpha, f(alpha) ###
    # tau(q) = q*h(q) - 1  (the "total"; -1 is the box-counting convention) #
    tau = q_list * hq - 1

    # alpha = d(tau)/dq  — slope of the tau curve at each q (numerical derivative)
    alpha = np.gradient(tau, q_list)
    f_alpha = q_list * alpha - tau

    return (tau, alpha, f_alpha)


### Spectrum width, robustly ###
def spectrum_width_robust(alpha, f_alpha, q_list, q_width_max, positive_q_only, f_floor=0.0):
    # getting a more robust spectrum width
    keep = np.abs(q_list) <= q_width_max  # drop the fragile extreme-q tips
    if positive_q_only:
        keep &= (q_list > 0)
    
    keep &= (f_alpha >= f_floor)
    a = alpha[keep]
    f = f_alpha[keep]

    if a.size == 0:
        return (np.nan, np.nan, np.nan, np.nan, np.nan)
    
    r_alpha_min = a.min()
    r_alpha_max = a.max()
    width_robust = a.max() - a.min()

    # skewness values
    r_alpha_peak = a[np.argmax(f)] # the alpha at the top of the arch
    left_width = r_alpha_peak - r_alpha_min    
    right_width = r_alpha_max - r_alpha_peak
    asymmetry_robust = right_width - left_width

    return (r_alpha_min, r_alpha_max, width_robust, r_alpha_peak, asymmetry_robust) 
    

def spectrum_stats(alpha, f_alpha):
    ## getting spectrum values for statistics ##
    # spectrum width values
    alpha_min = alpha.min()
    alpha_max = alpha.max()
    width_raw = alpha_max - alpha_min

    # skewness values
    alpha_peak = alpha[np.argmax(f_alpha)] # the alpha at the top of the arch
    left_width = alpha_peak - alpha_min    
    right_width = alpha_max - alpha_peak
    asymmetry = right_width - left_width   # >0 smooth-skewed, <0 rough-skewed

    return (alpha_min, alpha_max, width_raw, alpha_peak, asymmetry)

def _surrogate_widths(signal, n_surrogates, robust_width, mfdfa_parameters,
                      fit_start, fit_end, generate, seed=None):
    """Shared surrogate-test loop: generate candidates, run the MF-DFA
    pipeline, collect valid robust widths, and compute the (1 + k) / (n + 1)
    p-value.

    ``generate(signal, rng)`` must return ``(candidate, aux)``; ``aux`` is
    carried through for accepted candidates (None when unused) — this is how
    IAAFT convergence diagnostics travel without changing the loop itself.

    Returns the legacy statistics plus an additive details dict with ``k``,
    requested/valid counts, and the null-width minimum/maximum. The details
    are reporting-only; the random draws, widths, and p-value are unchanged.
    """
    q_width_max = 4
    positive_q_only = False

    # A non-finite observed width makes the comparison below meaningless:
    # `surrogate_widths >= nan` is all False, so k = 0 and the p-value would
    # collapse to its minimum 1/(n+1) — reporting maximum significance for a
    # signal that produced no valid width at all.
    if not np.isfinite(robust_width):
        raise ValueError(
            "A mért robusztus spektrumszélesség nem véges (NaN vagy inf), "
            "ezért a surrogate teszt nem értelmezhető. Ellenőrizd az illesztési "
            "tartományt és a q-tartományt."
        )

    lag_start, lag_stop, lag_num, q_start, q_stop, q_num, order = mfdfa_parameters
    rng = np.random.default_rng(seed)
    surrogate_widths = []
    accepted_aux = []
    attempts = 0
    max_attempts = n_surrogates * 5

    while (len(surrogate_widths) < n_surrogates and attempts < max_attempts):
        attempts += 1
        candidate, aux = generate(signal, rng)

        lag_mf, dfa_mf, q_list = run_mfdfa(
            candidate, lag_start,
            lag_stop, lag_num, q_start,
            q_stop, q_num, order
        )

        selected = dfa_mf[fit_start:fit_end, :]

        if not (np.isfinite(selected).all() and (selected > 0).all()):
            continue

        hq, _ = compute_hq(lag_mf, dfa_mf, q_list, fit_start, fit_end)
        tau, alpha, f_alpha = spectrum(hq, q_list)
        _, _, width_robust, _, _ = spectrum_width_robust(
            alpha, f_alpha, q_list, q_width_max, positive_q_only
        )

        if np.isfinite(width_robust):
            surrogate_widths.append(width_robust)
            accepted_aux.append(aux)

    if len(surrogate_widths) < n_surrogates:
        raise ValueError(
            "Nem sikerült elegendő érvényes surrogate mintát "
            "létrehozni. Módosítsd az illesztési vagy q-tartományt."
        )

    surrogate_widths = np.asarray(surrogate_widths)
    surrogate_mean = np.mean(surrogate_widths)
    surrogate_median = np.median(surrogate_widths)
    surrogate_std = np.std(surrogate_widths)
    lower, upper = np.percentile(surrogate_widths, [2.5, 97.5])
    extreme_count = np.sum(surrogate_widths >= robust_width)
    p_value = ((1 + extreme_count) / (len(surrogate_widths) + 1))
    details = {
        "k": int(extreme_count),
        "n_requested": int(n_surrogates),
        "n_valid": int(len(surrogate_widths)),
        "minimum": float(np.min(surrogate_widths)),
        "maximum": float(np.max(surrogate_widths)),
    }

    return (
        surrogate_mean, surrogate_median, surrogate_std,
        lower, upper, p_value, accepted_aux, details,
    )


def _shuffle_generate(sig, rng):
    return rng.permutation(sig), None


# this is to check whether you get a real multifractality or not
def shuffled_surrogate_test(signal, n_surrogates, robust_width, mfdfa_parameters, fit_start, fit_end, seed=None):
    result = _surrogate_widths(
        signal, n_surrogates, robust_width, mfdfa_parameters,
        fit_start, fit_end, _shuffle_generate, seed=seed,
    )
    return result[:6]


def shuffled_surrogate_test_details(signal, n_surrogates, robust_width, mfdfa_parameters, fit_start, fit_end, seed=None):
    """Shuffle test with the legacy statistics plus detailed null summaries.

    The permutation draw and MF-DFA loop are identical to
    ``shuffled_surrogate_test``. ``std`` is the population standard deviation
    (``np.std``, ddof=0); ``lower``/``upper`` are the 2.5/97.5 percentiles.
    """
    (
        mean, median, std, lower, upper, p_value, _accepted_aux, details,
    ) = _surrogate_widths(
        signal, n_surrogates, robust_width, mfdfa_parameters,
        fit_start, fit_end, _shuffle_generate, seed=seed,
    )
    return {
        "mean": mean,
        "median": median,
        "std": std,
        "lower": lower,
        "upper": upper,
        "p_value": p_value,
        **details,
    }


def _iaaft_generate(signal, rng, max_iter, tol):
    """One IAAFT surrogate drawn from ``rng``.

    Returns ``(surrogate, iterations, rel_spectral_error, stop_reason)``.
    ``rel_spectral_error`` is the final spectrum mismatch relative to the
    signal's own power: ``mean((A - A_s)**2) / mean(A**2)`` over the rfft
    amplitude bins (A = target amplitudes), so it is scale invariant and
    comparable across signals. ``stop_reason`` is one of
    ``"rank_fixed_point"``, ``"tolerance"`` or ``"cap"``; when both stopping
    tests fire in the same iteration the rank fixed point wins (checked
    first). The result always ends on the distribution step, so the value
    multiset is exact and the power spectrum is only approximate.
    """
    signal = np.asarray(signal)
    if signal.ndim != 1 or not np.isfinite(signal).all():
        raise ValueError(
            "Az IAAFT surrogate generálásához 1-D, véges (nem NaN/inf) jel szükséges."
        )

    n = signal.shape[0]
    sorted_values = np.sort(signal)
    target_amp = np.abs(np.fft.rfft(signal))
    target_power = float(np.mean(target_amp ** 2))

    surrogate = rng.permutation(signal)
    prev_order = None
    prev_error = np.inf
    final_error = np.inf
    stop_reason = "cap"
    iterations = 0

    for iterations in range(1, max_iter + 1):
        # Spectrum step: impose the target amplitudes, keep the current
        # surrogate's phases. Bins with zero magnitude get the target
        # amplitude imposed directly (phase 0) — most notably rfft[0], which
        # equals the signal sum for every permutation.
        fft = np.fft.rfft(surrogate)
        magnitude = np.abs(fft)
        unit_phase = np.zeros_like(fft)
        np.divide(fft, magnitude, out=unit_phase, where=magnitude > 0)
        new_fft = target_amp * unit_phase
        zero_bins = magnitude == 0
        if np.any(zero_bins):
            new_fft[zero_bins] = target_amp[zero_bins]
        z = np.fft.irfft(new_fft, n=n)

        # Distribution step: rank-order back onto the original values, with a
        # stable sort so repeated values (cascade, quantized data) map
        # reproducibly.
        rank_order = np.argsort(np.argsort(z, kind="stable"), kind="stable")
        surrogate = sorted_values[rank_order]

        final_error = float(
            np.mean((target_amp - np.abs(np.fft.rfft(surrogate))) ** 2)
        )

        if prev_order is not None:
            if np.array_equal(rank_order, prev_order):
                stop_reason = "rank_fixed_point"
                break
            if abs(prev_error - final_error) <= tol * abs(prev_error):
                stop_reason = "tolerance"
                break
        prev_order = rank_order
        prev_error = final_error

    rel_spectral_error = final_error / target_power if target_power > 0 else 0.0
    return surrogate, iterations, rel_spectral_error, stop_reason


def iaaft_surrogate(signal, seed=None, max_iter=500, tol=1e-6):
    """Single IAAFT surrogate, seeded wrapper around ``_iaaft_generate``.

    Returns ``(surrogate, iterations, rel_spectral_error, stop_reason)``.
    """
    rng = np.random.default_rng(seed)
    return _iaaft_generate(signal, rng, max_iter, tol)


def iaaft_surrogate_test(signal, n_surrogates, robust_width, mfdfa_parameters, fit_start, fit_end, seed=None, max_iter=500, tol=1e-6):
    """IAAFT surrogate test: same contract as ``shuffled_surrogate_test``
    plus convergence diagnostics.

    Returns ``(mean, median, std, lower, upper, p_value, diagnostics)`` where
    ``diagnostics = (mean_iterations, max_iterations_used,
    mean_rel_spectral_error, max_rel_spectral_error, stop_counts)`` over the
    accepted surrogates, and ``stop_counts = (n_rank_fixed_point,
    n_tolerance, n_capped)``. ``n_capped`` counts only surrogates that
    reached ``max_iter`` without meeting a stopping rule (a surrogate that
    converges exactly on the last allowed iteration counts under its rule).
    """
    def generate(sig, rng):
        surrogate, iterations, rel_error, stop_reason = _iaaft_generate(sig, rng, max_iter, tol)
        return surrogate, (iterations, rel_error, stop_reason)

    result = _surrogate_widths(
        signal, n_surrogates, robust_width, mfdfa_parameters,
        fit_start, fit_end, generate, seed=seed,
    )
    mean, median, std, lower, upper, p_value, accepted, _details = result

    iterations = np.asarray([a[0] for a in accepted], dtype=float)
    rel_errors = np.asarray([a[1] for a in accepted], dtype=float)
    reasons = [a[2] for a in accepted]
    stop_counts = (
        int(sum(r == "rank_fixed_point" for r in reasons)),
        int(sum(r == "tolerance" for r in reasons)),
        int(sum(r == "cap" for r in reasons)),
    )
    diagnostics = (
        float(np.mean(iterations)),
        int(np.max(iterations)),
        float(np.mean(rel_errors)),
        float(np.max(rel_errors)),
        stop_counts,
    )

    return mean, median, std, lower, upper, p_value, diagnostics


###### ---PRESENTATION LAYER--- ######

### ---Monofractal Part--- ###
def plot_signal_raw(time, y, step=500):
    # First step getting the raw data
    df = pd.DataFrame({"time": time[::step], "y": y[::step]})
    fig = px.line(df, x="time", y="y")
    st.plotly_chart(fig, use_container_width=True)

def plot_signal_cum_sum(time, y, step=500):
    # Plot the cumsum of the raw signal
    y_cumsum = np.cumsum(y-y.mean())
    df = pd.DataFrame({"time": time[::step], "y": y_cumsum[::step]})
    fig = px.line(df, x="time", y="y")
    st.plotly_chart(fig, use_container_width=True)

def plot_fluctuation(lag, dfa, slope, intercept, fit_start: int = None, fit_end: int = None):
    # Plot the F(s) over s to get the slope dfa or h(2)
    # the data points
    df = pd.DataFrame({"lag": lag, "dfa": dfa})
    fig = px.scatter(df, x="lag", y="dfa", log_x=True, log_y=True, labels={"lag": "scale s", "dfa": "F(s)"})

    # overlay the fitted line over the fitted band
    fit_x = lag[fit_start:fit_end]
    fit_y = np.exp(slope * np.log(fit_x) + intercept)
    fig.add_scatter(x=fit_x, y=fit_y, mode="lines", name=f"slope = {slope:.3f}")

    st.plotly_chart(fig, use_container_width=True)

### ---Multifractal Part--- ###

def plot_fluctuation_mf(q_list, lag_mf, dfa_mf, hq, r2, q_show, fit_start: int = None, fit_end: int = None):

    # Plot multiple fluctuation functions weighted differently by q over s

    fig_mf = px.scatter(log_x=True, log_y=True, labels={"x": "scale s", "y": f"F(s)"})
    colors = px.colors.qualitative.Plotly

    for j, qv in enumerate(q_show):
        i = int(np.argmin(np.abs(q_list - qv)))
        color = colors[j % len(colors)]
        fig_mf.add_scatter(
            x=lag_mf, y=dfa_mf[:, i], mode="markers",
            marker=dict(color=color), name=f"q = {q_list[i]:.1f}  (h = {hq[i]:.3f})",
        )

        if fit_start is not None and fit_end is not None:
            fit_x = lag_mf[fit_start:fit_end]
            x = np.log(fit_x)
            yv = np.log(dfa_mf[fit_start:fit_end, i])
            intercept = np.polyfit(x, yv, 1)[1]
            fit_y = np.exp(hq[i] * np.log(fit_x) + intercept)
            fig_mf.add_scatter(
                x=fit_x, y=fit_y, mode="lines",
                line=dict(color=color), showlegend=False,
            )

    if fit_start is not None and fit_end is not None:
        fig_mf.add_vrect(
            x0=lag_mf[fit_start], x1=lag_mf[fit_end - 1],
            fillcolor="gray", opacity=0.15, line_width=0,
        )

    st.plotly_chart(fig_mf, use_container_width=True)

    n_nan = int(np.isnan(r2).sum())
    st.write(f"min fit R² across q: {np.nanmin(r2):.4f}"
             + (f" (NaN in {n_nan}/{len(r2)} fits)" if n_nan else ""))

def plot_hq(q_list, hq):
    # Plot the hq values over q
    df_hq = pd.DataFrame({"q": q_list, "hq": hq})
    fig_hq = px.scatter(df_hq, x="q", y="hq", labels={"q": "q", "hq": "h(q)"})
    fig_hq.update_yaxes(range=[0, 2])
    st.plotly_chart(fig_hq, use_container_width=True)

def plot_tau(q_list, tau):
    # Plotting tau over q
    df_tau = pd.DataFrame({"tau": tau, "q": q_list})
    fig_tau = px.scatter(df_tau, x="q", y="tau", labels={"q": "q", "tau": "tau"})
    st.plotly_chart(fig_tau, use_container_width=True)

def plot_spectrum(alpha, f_alpha):
    # Plotting the spectrum finally
    df_spec = pd.DataFrame({"alpha": alpha, "f_alpha": f_alpha})
    fig_spec = px.scatter(df_spec, x="alpha", y="f_alpha", labels={"alpha": "⍺", "f_alpha": "f(⍺)"})
    st.plotly_chart(fig_spec, use_container_width=True)

def plot_spectrum_stats(r_width, width_raw, 
r_alpha_min, r_alpha_max, 
alpha_min, alpha_max, 
r_alpha_peak, alpha_peak, 
r_asymmetry, asymmetry, 
r2, p=None, theor_width_robust=None,
theor_width_raw=None, theor_width_asymptotic=None, 
surrogate_results=None
):

    if (np.isfinite(r_width) and np.isfinite(width_raw) and width_raw > 0):
        relative_difference = (abs((r_width - width_raw) / width_raw) * 100)
    else:
        relative_difference = None
    
    col1, col2 = st.columns(2)

    with col1:
        st.write("**raw**")
        st.write(f"Δα = {width_raw:.4f}")
        st.write(f"spec_range: {alpha_min:.4f}-{alpha_max:.4f}")
        st.write(f"α peak = {alpha_peak:.4f}   |   asymmetry = {asymmetry:.4f}")
    
    with col2:
        st.write("**robust**")
        st.write(f"Δα = {r_width:.4f}")
        st.write(f"spec_range: {r_alpha_min:.4f}-{r_alpha_max:.4f}")
        st.write(f"α peak = {r_alpha_peak:.4f}   |   asymmetry = {r_asymmetry:.4f}")
    
    st.write("___")
    if relative_difference is not None:
        st.write(f"Δα (robust) és Δα (raw) relatív eltérése = {relative_difference:.1f}%")
    n_nan = int(np.isnan(r2).sum())
    st.write(f"min fit R² across q: {np.nanmin(r2):.4f}"
             + (f" (NaN in {n_nan}/{len(r2)} fits)" if n_nan else ""))
    st.write("___")

    if surrogate_results is not None:
        surrogate_mean, surrogate_median, surrogate_std, lower, upper, p_value = surrogate_results
        st.write(
            """
            A surrogate teszt azt vizsgálja, hogy a multifraktalitás valódi időbeli struktúrából származik-e. 
            A jelet 100-szor véletlenszerűen összekeverjük — ez megtartja az értékek eloszlását, 
            viszont megsemmisíti az időbeli sorrendet. Ha az eredeti Δα magasabb a kevert jelek 97.5%-ánál, 
            a spektrum szélessége nem magyarázható pusztán az eloszlással: valódi időbeli kaszkádstruktúra van jelen.
            """
        )
        col1, col2 = st.columns(2)
        with col1:
            st.write("robust Δα:")
            st.write("surrogate mean:")
            st.write("surrogate median:")
            st.write("surrogate std:")
            st.write("95% surrogate interval:")
            st.write("p-value:")
        
        with col2:
            st.write(f"{r_width:.4f}")
            st.write(f"{surrogate_mean:.4f}")
            st.write(f"{surrogate_median:.4f}")
            st.write(f"{surrogate_std:.4f}")
            st.write(f"{lower:.4f} - {upper:.4f}")
            st.write(f"{p_value:.4f}")


    if p is not None:
        asymptotic = (
            theor_width_asymptotic
            if theor_width_asymptotic is not None
            else cascade_theoretical_width(p)
        )

        old_err_robust = abs(r_width - asymptotic) / asymptotic * 100
        old_err_raw = abs(width_raw - asymptotic) / asymptotic * 100

        finite_err_robust = (
            abs(r_width - theor_width_robust)
            / theor_width_robust * 100
        )
        finite_err_raw = (
            abs(width_raw - theor_width_raw)
            / theor_width_raw * 100
        )

        col_asymptotic, col_finite = st.columns(2)

        with col_asymptotic:
            st.markdown("**Aszimptotikus referencia**")
            st.write(f"Elméleti Δα (q → ±∞): {asymptotic:.4f}")
            st.write(
                f"Robusztus relatív eltérés: {old_err_robust:.1f}%"
            )
            st.write(
                f"Nyers relatív eltérés: {old_err_raw:.1f}%"
            )

        with col_finite:
            st.markdown("**A használt véges q-tartomány**")
            st.write(
                f"Elméleti robusztus Δα: "
                f"{theor_width_robust:.4f}"
            )
            st.write(
                f"Robusztus relatív eltérés: {finite_err_robust:.1f}%"
            )
            st.write(
                f"Elméleti nyers Δα: {theor_width_raw:.4f}"
            )
            st.write(
                f"Nyers relatív eltérés: {finite_err_raw:.1f}%"
            )

