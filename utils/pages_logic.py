import streamlit as st
import numpy as np
import plotly.express as px
import mfdfa_engine


# The validated fit band starts at s >= 10 samples (engine review + README).
# The interactive fit widgets default to it; a lower start stays selectable.
VALIDATED_MIN_SCALE = 10

# Pre-specified MF-DFA band rule (feature.md). BAND_MARGIN_FACTOR=2 was
# selected by validation/band_rule.py's constant-run sweep (2026-12-02);
# the minimal factor 1 left h(-4) 0.607 above the clean matched band.
BAND_MARGIN_FACTOR = 2
MIN_DECADES = 1.0
MIN_BAND_POINTS = 6

# With the default lag_start=0.5 the smallest legal lag_end is 0.6
# (10**0.6 ~= 3.98), so N // 4 must be at least 4 for a legal widget value.
MIN_MFDFA_SIGNAL_LENGTH = 16


def default_fit_start(lag_mf, max_index):
    """First lag index whose scale is >= VALIDATED_MIN_SCALE, clamped to the
    slider maximum. Pure helper (no Streamlit calls) so the validation
    harness can test the default band without a Streamlit runtime. Falls
    back to index 0 when the grid never reaches the threshold (very short
    series / narrow grid).
    """
    lag_mf = np.asarray(lag_mf)
    if lag_mf.size == 0 or lag_mf[-1] < VALIDATED_MIN_SCALE:
        index = 0
    else:
        index = int(np.argmax(lag_mf >= VALIDATED_MIN_SCALE))
    return min(max(index, 0), int(max_index))


def band_min_scale(longest_run, min_scale=VALIDATED_MIN_SCALE,
                   margin_factor=BAND_MARGIN_FACTOR):
    """Smallest fitted scale allowed by the constant-run rule."""
    return max(float(min_scale), float(margin_factor) * int(longest_run) + 1.0)


def longest_const_run(series):
    """Longest run of consecutive exactly equal values (QC definition).

    Matches docs/references/data-processing.md: a lone row is a run of 1,
    an empty series gives 0, and zeros count like any other value.
    """
    arr = np.asarray(series)
    if arr.ndim != 1:
        raise ValueError(
            "A konstans szakasz hosszának meghatározásához 1-D sorozat szükséges."
        )
    if arr.size == 0:
        return 0
    if not np.isfinite(arr).all():
        raise ValueError(
            "A konstans szakasz hossza nem számítható nem véges értékekkel."
        )
    change = np.flatnonzero(arr[1:] != arr[:-1])
    if change.size == 0:
        return int(arr.size)
    starts = np.concatenate(([0], change + 1))
    ends = np.concatenate((change + 1, [arr.size]))
    return int(np.max(ends - starts))


def band_start_index(lag_mf, longest_run, max_index=None,
                     min_scale=VALIDATED_MIN_SCALE,
                     margin_factor=BAND_MARGIN_FACTOR):
    """First lag index whose scale reaches the constant-run threshold.

    Clamped to ``max_index``; when the grid never reaches the threshold the
    caller must check ``band_rule_satisfied`` and treat the run as exploratory.
    """
    lag_mf = np.asarray(lag_mf)
    if lag_mf.size == 0:
        return 0
    if max_index is None:
        max_index = lag_mf.size - 1
    max_index = int(max_index)
    if max_index < 0:
        return 0
    threshold = band_min_scale(longest_run, min_scale, margin_factor)
    if lag_mf[-1] < threshold:
        return min(max_index, int(lag_mf.size - 1))
    index = int(np.searchsorted(lag_mf, threshold, side="left"))
    return min(max(index, 0), max_index)


def band_rule_satisfied(lag_mf, longest_run, min_scale=VALIDATED_MIN_SCALE,
                        margin_factor=BAND_MARGIN_FACTOR):
    """Whether the lag grid reaches the constant-run threshold at all."""
    lag_mf = np.asarray(lag_mf)
    if lag_mf.size == 0:
        return False
    threshold = band_min_scale(longest_run, min_scale, margin_factor)
    return bool(lag_mf[-1] >= threshold)


def lag_stop_default(N):
    """Default log10 upper lag: no scale above N // 4."""
    n = int(N)
    if n < 4:
        return 0.0
    return float(np.log10(n // 4))


def mfdfa_input_status(N):
    """Preflight status for the MF-DFA page.

    ``empty``: no observations; ``too_short``: no legal lag-stop widget value
    with the default lag start; ``short``: the widget is legal but N // 4 is
    below the validated minimum scale; ``ok``: proceed normally.
    """
    n = int(N)
    if n <= 0:
        return "empty"
    if n < MIN_MFDFA_SIGNAL_LENGTH:
        return "too_short"
    if n // 4 < VALIDATED_MIN_SCALE:
        return "short"
    return "ok"


def mf_band_display_state(band_rule, fit_start, fit_end, fit_valid):
    """Separate confirmatory, exploratory and renderable band states.

    A pre-specified band is confirmatory only when the rule is available, the
    active band is exactly the primary band, and the fit slice is numerically
    valid. A manual band that differs from the primary band remains
    exploratory; a failed rule never permits a full width/spectrum result.
    """
    rule_available = bool(band_rule["start_ok"] and band_rule["span_ok"])
    active_is_primary = (
        int(fit_start) == int(band_rule["fit_start"])
        and int(fit_end) == int(band_rule["fit_end_primary"])
    )
    confirmatory = bool(rule_available and active_is_primary and fit_valid)
    exploratory = bool(fit_valid and not confirmatory)
    can_fit = bool(rule_available and fit_valid)
    return {
        "rule_available": rule_available,
        "active_is_primary": active_is_primary,
        "confirmatory": confirmatory,
        "exploratory": exploratory,
        "can_show_curves": bool(fit_valid),
        "can_fit": can_fit,
        # Kept as an alias for callers written before the no-fit split.
        "can_show_fluctuation": bool(fit_valid),
        "can_show_full": can_fit,
    }


def fit_end_max_index(lag_mf, N):
    """Exclusive fit end one past the largest lag <= N // 4."""
    lag_mf = np.asarray(lag_mf)
    if lag_mf.size == 0:
        return 0
    quarter = int(N) // 4
    if quarter < 1:
        return 0
    return int(np.searchsorted(lag_mf, quarter, side="right"))


def band_end_indices(lag_mf, fit_start, fit_end_max_index):
    """Primary and sensitivity exclusive fit ends (feature.md R4)."""
    lag_mf = np.asarray(lag_mf)
    fit_start = int(fit_start)
    fit_end_max_index = int(fit_end_max_index)
    if lag_mf.size == 0 or fit_end_max_index <= 0:
        return (0, 0)
    fit_end_max_index = min(fit_end_max_index, int(lag_mf.size))
    if fit_start < 0 or fit_start >= lag_mf.size:
        return (0, 0)
    min_end = fit_start + 3
    if fit_end_max_index < min_end:
        return (fit_end_max_index, fit_end_max_index)

    n_fit = fit_end_max_index
    trim = int(n_fit / 1.5)
    sensitivity = int(n_fit / 2)

    target = lag_mf[fit_start] * (10 ** MIN_DECADES)
    first_at_or_above = int(np.searchsorted(lag_mf, target, side="left"))
    floor = min(fit_end_max_index, first_at_or_above + 1)
    primary = max(trim, floor)
    primary = min(max(primary, min_end), fit_end_max_index)
    sensitivity = min(max(sensitivity, min_end), fit_end_max_index)
    return (primary, sensitivity)


def band_span_ok(lag_mf, fit_start, fit_end_primary, fit_end_max_index):
    """Whether the primary band reaches one decade and has enough points."""
    lag_mf = np.asarray(lag_mf)
    fit_start = int(fit_start)
    fit_end_primary = int(fit_end_primary)
    fit_end_max_index = int(fit_end_max_index)
    if lag_mf.size == 0 or fit_end_max_index <= 0:
        return False
    fit_end_max_index = min(fit_end_max_index, int(lag_mf.size))
    if (fit_start < 0 or fit_start >= lag_mf.size
            or fit_end_primary <= fit_start
            or fit_end_primary > fit_end_max_index):
        return False
    one_decade = float(lag_mf[fit_start]) * (10 ** MIN_DECADES)
    if float(lag_mf[fit_end_max_index - 1]) < one_decade:
        return False
    if float(lag_mf[fit_end_primary - 1]) < one_decade:
        return False
    if fit_end_primary - fit_start < MIN_BAND_POINTS:
        return False
    return True


def mf_band_rule(lag_mf, longest_run, N):
    """Pure summary of the pre-specified MF-DFA band rule."""
    lag_mf = np.asarray(lag_mf)
    fit_end_max = fit_end_max_index(lag_mf, N)
    max_start = max(0, min(int(lag_mf.size) - 1, fit_end_max - 3))
    fit_start = band_start_index(lag_mf, longest_run, max_index=max_start)
    primary, sensitivity = band_end_indices(lag_mf, fit_start, fit_end_max)
    return {
        "fit_start": int(fit_start),
        "fit_end_primary": int(primary),
        "fit_end_sensitivity": int(sensitivity),
        "fit_end_max_index": int(fit_end_max),
        "max_start": int(max_start),
        "s_min": float(band_min_scale(longest_run)),
        "start_ok": bool(band_rule_satisfied(lag_mf, longest_run)),
        "span_ok": bool(band_span_ok(lag_mf, fit_start, primary, fit_end_max)),
    }


def main():
    ...
########################################
##### ---Joint MF/DFA functions--- #####

##### Sidebar Functions
def sidebar_else():
    with st.sidebar:
        st.info(f"Kiválasztott fájl: {st.session_state.selected_file}")

def analysis_button():
    # implementing an analysis button if it is true the dfa analysis of the data will begin
    with st.sidebar:
        start_analysis = st.button("Analízis megkezdése")
    
    if start_analysis:
        st.session_state.analysis_started = True

def clear_analysis():
    with st.sidebar:
        clear_analysis = st.button("Analízis törlése")

    if clear_analysis:
        st.session_state.analysis_started = False
        st.session_state.surrogate_test_run = False
        st.rerun()

def sidebar_sampling_rate():
    with st.sidebar:
        sampling_rate = st.number_input(
            "Sampling rate",
            min_value=1,
            step=1,
            value=150,
            help="Ide azt írd be ahány Hz-el a szemövető eszközöd operál."

        )
    
    return sampling_rate

def sidebar_step():
    with st.sidebar:
        step = st.number_input(
            "step",
            min_value=1,
            max_value=10000,
            step=1,
            value=1,
            help="Az ábra ritkítása: minden N. pontot mutatja. Nagyobb N = kevésbé részletes, de gyorsabb ábra. A DFA számítás mindig a teljes jelet használja."
        )
    
    return step

def sidebar_displaying_time_series_length(N):
    with st.sidebar:
        st.info(f"Az idősoros adat hossza: {N}")

##### Other Functions
def file_check():
    if "selected_file" in st.session_state:
        if st.session_state.selected_file:
            data_df = st.session_state.database[st.session_state.selected_file]

            return data_df
    else:
        return None

def session_checks():
    if "analysis_started" not in st.session_state:
        st.session_state.analysis_started = False
    if "surrogate_test_run" not in st.session_state:
        st.session_state["surrogate_test_run"] = False


# Original uploaded-file hashes are kept separately from the DataFrames so
# file_check() and the analysis code keep their existing single-DataFrame
# contract. This store is cleared together with st.session_state.database.
UPLOAD_METADATA_KEY = "mfdfa_upload_metadata"


def initialize_upload_metadata():
    st.session_state.setdefault(UPLOAD_METADATA_KEY, {})


def uploaded_file_sha256(filename):
    metadata = st.session_state.get(UPLOAD_METADATA_KEY, {})
    if not isinstance(metadata, dict):
        return None
    entry = metadata.get(filename)
    if not isinstance(entry, dict):
        return None
    digest = entry.get("input_file_sha256")
    return digest if isinstance(digest, str) else None


def record_uploaded_file_sha256(filename, digest):
    metadata = st.session_state.get(UPLOAD_METADATA_KEY)
    if not isinstance(metadata, dict):
        metadata = {}
        st.session_state[UPLOAD_METADATA_KEY] = metadata
    metadata[filename] = {"input_file_sha256": digest}


def clear_upload_metadata():
    st.session_state[UPLOAD_METADATA_KEY] = {}

##################################

def getting_time(signal, sampling_rate):
    dt = 1.0 / sampling_rate
    N = len(signal)

    time_x = np.arange(N) * dt

    return time_x, N

def sg_length_of_the_signal(N):
    N = len(N)
    return np.array(N)

def get_valid_fitting_range(dfa_mf, fit_start, fit_end):
    selected = dfa_mf[fit_start:fit_end, :]
    valid = np.isfinite(selected).all() and (selected > 0).all()

    return valid

def valid_conditional_display(valid):
    if not valid:
        st.warning("A kiválasztott illesztési tartomány egyes q értékeknél nulla vagy nem véges fluktuációs értékeket tartalmaz. Válassz másik skálatartományt, különösen a negatív q-görbék alapján.")


### Plotting Functions

#### Plotting Functions ####

def raw_signal_plot(x, y, step):
    st.subheader("Nyers jel")
    st.caption("A generált nyers jel az idő függvényében.")
    mfdfa_engine.plot_signal_raw(x, y, step)


def integrated_signal_plot(x, y, step):
    st.subheader("Integrált jel")
    st.caption("A jel átlagközepezett kumulatív összege — ezen fut a DFA. Zaj-szerű jelből bolyongás-szerűt csinál.")
    mfdfa_engine.plot_signal_cum_sum(x, y, step)


##############################
##### ---DFA Functions--- #####

####### Generating signal part ####### 

# sg stands for signal generation part here
def sg_sidebar_signal_generation():
    with st.sidebar:
        signal_generation = st.toggle("Generálj jelet")

    return signal_generation

def sg_fou_parameters():
    with st.sidebar:
        st.subheader("fOU paraméterek")
        H = st.slider("Hurst H", 0.01, 0.99, 0.7,
        help="A jel perzisztenciája. 0.5 = fehér zaj, >0.5 = perzisztens. 0 és 1 között.")

        theta = st.number_input(
            "theta (mean reversion)", min_value=0.001, value=0.3,
            help="Minél nagyobb, annál erősebben húzza a folyamatot nulla felé, és annál kisebb skálán jelenik meg a törés. Bármilyen pozitív érték megadható.")

        sigma = st.sidebar.number_input("sigma (noise amplitude)", min_value=0.001, value=0.1,
        help="A véletlen lökések nagyságát szabályozza — nagyobb érték nagyobb amplitúdójú jelet ad. Bármilyen pozitív érték megadható.")

        with st.sidebar.expander("Advanced settings"):
            t_final = st.number_input("t_final", min_value=100, value=2000,
            help="A szimuláció teljes hossza (időegységben). Nagyobb érték hosszabb jelet ad.")

            delta_t = st.number_input("delta_t", min_value=0.0001, value=0.01, format="%.4f",
            help="A lépésköz (mintavételezés). Kisebb érték finomabb felbontást és pontosabb integrálást ad.")

            step = st.number_input(
                "step",
                min_value=1,
                max_value=10000,
                step=1,
                value=1,
                help="Az ábra ritkítása: minden N. pontot mutatja. Nagyobb N = kevésbé részletes, de gyorsabb ábra. A DFA számítás mindig a teljes jelet használja."
            )

    return H, theta, sigma, t_final, delta_t, step

####### Shared functions #######

def sidebar_dfa_parameters(N = None):
    with st.sidebar:
    # get the DFA and the Log
        st.markdown("___")
        st.subheader("DFA paraméterek")
        lag_start = st.number_input(
            "lag start (log10)", min_value=0.0, value=0.5, step=0.1, format="%.1f",
            help="A legkisebb skála, 10 hatványaként megadva (0.5 → 10^0.5 ≈ 3 minta). Ez a legkisebb ablakméret, amin a fluktuációt mérjük."
        )

        lag_stop = st.number_input(
            "lag end (log10)", min_value=lag_start+0.1, value=3.0, step=0.1, format="%.1f",
            help="A legnagyobb skála, 10 hatványaként megadva (3 → 10^3 = 1000 minta). Ne haladja meg a jel hosszának negyedét. Ha van törés a jelben, ezt érdemes bővíteni, hogy látszódjon."
        )
        st.info(f"Legnagyobb választott ablakméret: {round(10**lag_stop)}")

        if N:
            st.warning(f"Legnagyobb használható ablak: {N // 4}")

        lag_num = st.number_input(
            "number of lags", min_value=5, value=100, step=1,
            help="Hány skálát vizsgáljunk a start és stop között, logaritmikusan elosztva. Több pont = simább ábra, de a nagyon apró skálák egész számmá kerekítve összeolvadhatnak."
        )

    return lag_start, lag_stop, lag_num

def sidebar_fitting_range(lag_mf):
    with st.sidebar:
        st.markdown("___")
        st.subheader("Illesztési taromány")

        max_index = max(0, len(lag_mf) - 5)
        fit_start = st.slider(
            "fit start (index)", min_value=0, max_value=max_index,
            value=default_fit_start(lag_mf, max_index),
            help="Hol kezdődjön az illesztés. Hagyd ki az apró skálák zaját a bal oldalon. "
                 "Az érvényesített illesztési tartomány s ≥ 10 mintánál kezdődik."
        )

        fit_end = st.slider(
            "fit end (index)", min_value=fit_start+3, max_value=len(lag_mf) - 1, value=len(lag_mf) - 1,
            help="Hol végződjön az illesztés. A nagy skálák (jobb szél) is zajosak lehetnek."
        )

        if len(lag_mf) == 0 or lag_mf[-1] < VALIDATED_MIN_SCALE:
            st.warning(
                "A skálarács nem ér el a 10 mintás érvényesített alsó határig; "
                "az illesztés a legkisebb rendelkezésre álló skáláról indul."
            )

        st.caption(
            f"Fit tartomány: s = {lag_mf[fit_start]:,.0f} → {lag_mf[fit_end - 1]:,.0f} "
            "(érvényesített alsó határ: s ≥ 10)"
        )

    return fit_start, fit_end

#### Plotting Functions #####

def fluctuation_function_plot(dfa, lag_mf, slope, intercept, fit_start, fit_end, H, r2):
    st.subheader("Fluktuációs fügvény F(s)")
    st.caption("A fluktuáció nagysága a skála (s) függvényében, log-log skálán. Az egyenes meredeksége adja a skálázási kitevőt (a monofraktál Hurst-kitevőt).")

    mfdfa_engine.plot_fluctuation(lag=lag_mf, dfa=dfa, slope=slope, intercept=intercept, fit_start=fit_start, fit_end=fit_end)
    st.write(f"Hurst-kitevő (H) = {H:.3f}  |  R² = {r2:.4f}")
    st.write(f"DFA skálázási kitevő q = 2 esetén: α = {slope:.3f}")
    st.caption("Az R² azt mutatja, mennyire illeszkednek a pontok az egyenesre. 1-hez közeli érték jó illesztést jelent; ha alacsony, szűkítsd az illesztési tartományt.")



##############################
##### ---MF Functions--- #####

####### Generating signal part ####### 

# sg stands for signal generation part here

def sg_binomial_cascade_parameters():
    with st.sidebar:
        st.subheader("Binomial cascade Paraméterek")
        n_levels = st.number_input(
            "number of levels", min_value=10, max_value=20, value=14,
            help="A kaszkád szintjeinek száma. A jel hossza 2^n_levels lesz (pl. 14 → 16384 pont). Több szint = hosszabb, megbízhatóbb jel, de lassabb számítás."
        )

        p = st.slider(
            "p (split fraction)", min_value=0.01, max_value=0.99, value=0.25,
            help="A tömeg megosztási aránya minden osztásnál. p=0.5 → egyenletes (monofraktál). Minél távolabb 0.5-től, annál szélesebb a multifraktál spektrum."
        )

        seed = st.number_input(
            "seed (random)", min_value=0, value=0,
            help="A véletlengenerátor magja. Ugyanaz a mag ugyanazt a jelet adja — az ismételhetőséghez hasznos."
        )

    return n_levels, p, seed


def p_validity_check(p):
    if np.isclose(p, 0.5):
        st.error(
        "p = 0.5 esetén a binomiális kaszkád teljesen egyenletes, "
        "ezért nincs elemezhető fluktuáció. Válassz 0.5-től eltérő értéket."
        )

        st.stop()

####### Shared functions #######

def mfdfa_input_guard(N):
    """Stop invalid MF-DFA inputs before any parameter widget or computation."""
    status = mfdfa_input_status(N)
    if status in ("empty", "too_short"):
        st.session_state.surrogate_test_run = False
    if status == "empty":
        st.error("A kiválasztott jel üres; nincs MF-DFA-val elemezhető adat.")
        st.stop()
    if status == "too_short":
        st.warning(
            "A jel túl rövid az MF-DFA elemzéshez: ilyen hossz mellett nincs "
            "érvényes lagtartomány, ezért az elemzés nem indul."
        )
        st.stop()
    return status


def sidebar_mfdfa_parameters(N=None):
    with st.sidebar:
        st.markdown("___")
        st.subheader("MF-DFA Paraméterek")

        lag_start = st.number_input(
            "lag start (log10)", min_value=0.0, value=0.5, step=0.1, format="%.1f",
            help="A legkisebb skála, 10 hatványaként megadva (0.5 → 10^0.5 ≈ 3 minta). Ez a legkisebb ablakméret, amin a fluktuációt mérjük."
        )

        default_stop = lag_stop_default(N) if N else 3.6
        min_stop = float(lag_start) + 0.1
        if default_stop < min_stop:
            if min_stop > lag_stop_default(N):
                st.warning(
                    "A választott legkisebb skála nagyobb, mint a jel N/4 "
                    "határához tartozó alapértelmezett legnagyobb skála; "
                    "nincs érvényes lagtartomány."
                )
                st.stop()
            default_stop = min_stop
        lag_stop = st.number_input(
            "lag end (log10)", min_value=lag_start+0.1, value=default_stop, step=0.1, format="%.1f",
            help="A legnagyobb skála, 10 hatványaként megadva. Az illesztés felső határa a jel hosszának negyede (N/4); a rácsot megjelenítéshez bővítheted, de a fit sáv nem megy N/4 fölé."
        )

        st.info(f"Legnagyobb választott ablakméret: {round(10**lag_stop)}")
        if N:
            quarter = int(N) // 4
            if quarter < VALIDATED_MIN_SCALE:
                st.warning(
                    "A jel túl rövid a 10 mintás érvényesített alsó határhoz; "
                    "az MF-DFA illesztés nem értelmezhető."
                )
            else:
                st.caption(f"Legnagyobb illeszthető ablak: {quarter}")

        lag_num = st.number_input(
            "number of lags", min_value=5, value=100, step=1,
            help="Hány skálát vizsgáljunk a start és stop között, logaritmikusan elosztva. Több pont = simább ábra, de a nagyon apró skálák egész számmá kerekítve összeolvadhatnak."
        )

        q_start = st.number_input(
            "q_start", min_value=-10.0, max_value=-0.5, value=-5.0, step=0.5, format="%.1f",
            help="A legkisebb (legnegatívabb) q érték. A negatív q-k a kis fluktuációkat emelik ki. Nagyon negatív értékek instabilak lehetnek — a spektrum jobb széle innen származik."  
        )

        q_stop = st.number_input(
            "q_stop", min_value=0.5, max_value=10.0, value=5.0, step=0.5, format="%.1f",
            help="A legnagyobb (legpozitívabb) q érték. A pozitív q-k a nagy fluktuációkat emelik ki. A spektrum bal széle innen származik."
        )

        with st.sidebar.expander("Advanced settings"):
            q_num = st.number_input(
            "number of q values", min_value=11, max_value=201, value=101, step=2,
            help="Hány q értéket vizsgáljunk a tartományban. Több érték = simább h(q) görbe és spektrum, de nem ad több információt, csak részletesebb megjelenítést."
        )

            order = st.number_input(
                "order", min_value=1, max_value=3, value=1, step=1,
                help="A szegmensenként kivont polinom fokszáma. 1 = lineáris trend (DFA1), 2 = másodfokú, 3 = harmadfokú. Magasabb fokszám több lassú trendet távolít el, de a kis skálákon túlillesztheti a fluktuációkat. Kezdd 1-gyel."
            )

    return lag_start, lag_stop, lag_num, q_start, q_stop, q_num, order

def _band_range(lag_mf, start, end):
    """Hungarian label for an exclusive [start, end) fit band."""
    if end > start and start < len(lag_mf) and end <= len(lag_mf):
        return f"s = {lag_mf[start]:,.0f} → {lag_mf[end - 1]:,.0f}"
    return "nincs érvényes sáv"


def sidebar_fitting_rane_mf(lag_mf, longest_run, N):
    """Pre-specified MF-DFA fit band, with a manual (exploratory) mode.

    The default mode uses the rule from feature.md: start at
    max(10, BAND_MARGIN_FACTOR * L + 1), primary end at the protocol trim or
    the one-decade floor, sensitivity end at half the eligible grid. Manual
    changes are allowed for exploration and are labelled as such.
    """
    rule = mf_band_rule(lag_mf, longest_run, N)
    lag_mf = np.asarray(lag_mf)
    with st.sidebar:
        st.markdown("___")
        st.subheader("Illesztési tartomány")

        band_mode = st.radio(
            "Sáv választás",
            ["Előírt sáv", "Kézi sáv"],
            index=0,
            help="Az előírt sáv a rögzített szabály szerint készül; a kézi sáv "
                 "csak exploratory, és nem használható megerősítő p-értékhez."
        )

        st.caption(
            f"Leghosszabb állandó szakasz: L = {int(longest_run)}; "
            f"kezdő skála: s_min = {rule['s_min']:.0f}; N/4 = {int(N) // 4}"
        )
        st.caption(
            f"Előírt sáv: {_band_range(lag_mf, rule['fit_start'], rule['fit_end_primary'])}; "
            f"érzékenységi sáv: {_band_range(lag_mf, rule['fit_start'], rule['fit_end_sensitivity'])}"
        )

        if not rule["start_ok"]:
            st.warning(
                "A skálarács nem éri el a konstans szakaszhoz előírt kezdő skálát; "
                "az illesztés exploratory."
            )
        if not rule["span_ok"]:
            st.warning(
                "A jel túl rövid a legalább 1 évtizedes MF-DFA sávhoz; "
                "az eredmény nem értelmezhető."
            )

        fit_start = rule["fit_start"]
        fit_end = rule["fit_end_primary"]

        if band_mode == "Kézi sáv":
            max_start = rule["max_start"]
            max_end = rule["fit_end_max_index"]
            if max_start > 0:
                fit_start = st.slider(
                    "fit start (index)", min_value=0, max_value=max_start,
                    value=min(rule["fit_start"], max_start),
                    help="Hol kezdődjön az illesztés. Az előírt kezdés a "
                         f"max(10, {BAND_MARGIN_FACTOR} × L + 1) szabály szerint "
                         "a leghosszabb állandó szakaszból és s ≥ 10-ből adódik."
                )
            else:
                fit_start = 0

            min_end = fit_start + 3
            if max_end < min_end:
                st.warning("A választott kezdéshez nincs elég skálapont.")
                fit_end = max_end
            else:
                fit_end = st.slider(
                    "fit end (index)", min_value=min_end, max_value=max_end,
                    value=max(min(rule["fit_end_primary"], max_end), min_end),
                    help="Hol végződjön az illesztés. Az előírt sáv felső "
                         "határa a protokoll szerinti vágás vagy az egy "
                         "évtizedes alsó korlát; a nagy skálák zajosak lehetnek."
                )
            if (fit_start, fit_end) != (rule["fit_start"], rule["fit_end_primary"]):
                st.warning(
                    "Kézi (exploratory) sáv: az eredmény nem az előírt sávon készült."
                )

        st.caption(
            f"Fit tartomány: {_band_range(lag_mf, fit_start, fit_end)} "
            "(érvényesített alsó határ: s ≥ 10)"
        )

    return int(fit_start), int(fit_end), rule, band_mode


def sidebar_getting_p():
    with st.sidebar:
        p = st.slider(
            "p (split fraction)", min_value=0.01, max_value=0.99, value=0.25,
            help="A tömeg megosztási aránya minden osztásnál. p=0.5 → egyenletes (monofraktál). Minél távolabb 0.5-től, annál szélesebb a multifraktál spektrum."
        )

    return p

def run_surrogate_test():
    with st.sidebar:
        if st.button("Run surrogate test"):
            st.session_state.surrogate_test_run = True

def surrogate_parameters():
    with st.sidebar:
        st.write("___")
        st.subheader("Surrogate teszt Paraméterek")
        n_surrogates = st.number_input(
            "n_surrogates",
            min_value=20,
            value=100,
            help="Állítsd be, hogy hányszor szeretnéd, hogy jeled a teszt összekeverje. A defautl 100."
        )
        seed_surrogate = st.number_input(
            "surrogate_seed",
            value=0
        )
    
    return n_surrogates, seed_surrogate


def exploratory_fluctuation_plot(q_list, lag_mf, dfa_mf, q_show):
    """Plot raw F(s) curves without computing or drawing a fit."""
    st.subheader("Fluktuációs függvények (q szerint)")
    st.caption(
        "Csak a nyers F(s) görbék láthatók exploratory célra; "
        "az előírt sáv nem érvényes, ezért illesztést nem számítunk."
    )
    fig = px.scatter(
        log_x=True, log_y=True,
        labels={"x": "scale s", "y": "F(s)"},
    )
    colors = px.colors.qualitative.Plotly
    for j, qv in enumerate(q_show):
        i = int(np.argmin(np.abs(q_list - qv)))
        fig.add_scatter(
            x=lag_mf, y=dfa_mf[:, i], mode="markers",
            marker=dict(color=colors[j % len(colors)]),
            name=f"q = {q_list[i]:.1f}",
        )
    st.plotly_chart(fig, width="stretch")


def fluctuation_mfdfa_plot(q_list, lag_mf, dfa_mf, hq, r2, q_show, fit_start, fit_end):
    st.subheader("Fluktuációs függvények (q szerint)")
    st.caption("Minden q-hoz egy fluktuációs görbe tartozik, log-log skálán. Ha a görbék párhuzamosak → monofraktál; ha szétnyílnak (különböző meredekségek) → multifraktál. A negatív q-görbék a legzajosabbak — ezekről olvasd le az illesztési tartományt.")
    mfdfa_engine.plot_fluctuation_mf(
        q_list=q_list, lag_mf=lag_mf, dfa_mf=dfa_mf, hq=hq, r2=r2, q_show=q_show,
        fit_start=fit_start, fit_end=fit_end,
    )

def gen_hurst_plot(q_list, hq):
    st.subheader("Generalizált Hurst-kitevők h(q)")
    st.caption("A skálázási kitevő q függvényében. Vízszintes vonal → monofraktál (egyetlen kitevő); lejtő → multifraktál (q-tól függő kitevők). Minél meredekebb a lejtés, annál erősebb a multifraktalitás.")
    mfdfa_engine.plot_hq(q_list=q_list, hq=hq)


def mass_exponent_plot(q_list, tau):
    st.subheader("Tömegkitevő τ(q)")
    st.caption("A tömegkitevő q függvényében, a h(q) átalakítása. Egyenes vonal → monofraktál; görbült vonal → multifraktál. A görbület adja a spektrum szélességét a Legendre-transzformáció után.")
    mfdfa_engine.plot_tau(q_list=q_list, tau=tau)

def singularity_spectrum_plot(alpha, f_alpha):
    st.subheader("Szingularitási spektrum f(α)")
    st.caption("A multifraktál spektrum — a végeredmény. Egyetlen pont → monofraktál; széles ív → multifraktál. Az ív szélessége (Δα) a multifraktalitás mértéke; a csúcs a leggyakoribb lokális kitevő.")
    mfdfa_engine.plot_spectrum(alpha=alpha, f_alpha=f_alpha)

def spectrum_statistics_plot(
    width_robust, width_raw, 
    r_alpha_min, r_alpha_max, 
    alpha_min, alpha_max, 
    r_alpha_peak, alpha_peak, 
    asymmetry_robust, asymmetry, 
    r2, p = None, theor_width_robust = None,
    theor_width_raw = None, theor_width_asymptotic = None,
    surrogate_results=None
    ):
    st.subheader("Spektrum statisztikák")
    st.caption("A spektrum számszerű jellemzői. Δα a szélesség (a multifraktalitás mértéke) — a robust verzió a megbízhatatlan szélső pontok levágásával számol. Az asymmetry az ív ferdesége (>0 a sima oldal felé, <0 a durva felé), az α peak a leggyakoribb lokális kitevő. Kaszkád esetén a theoretical Δα az ismert elméleti érték, az error pedig a visszanyerés pontossága.")
    mfdfa_engine.plot_spectrum_stats(r_width=width_robust, width_raw=width_raw, 
    r_alpha_min=r_alpha_min, r_alpha_max=r_alpha_max, 
    alpha_min=alpha_min, alpha_max=alpha_max, 
    r_alpha_peak=r_alpha_peak, alpha_peak=alpha_peak, 
    r_asymmetry=asymmetry_robust, asymmetry=asymmetry, 
    r2=r2, p=p, theor_width_robust=theor_width_robust,
    theor_width_raw=theor_width_raw, theor_width_asymptotic=theor_width_asymptotic,
    surrogate_results=surrogate_results
    )



if __name__ == "__main__":
    main()