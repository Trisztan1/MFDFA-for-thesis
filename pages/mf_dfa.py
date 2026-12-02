import numpy as np
import streamlit as st
import mfdfa_engine
from utils import pages_logic as pl


def main():

    # width-reporting robustness knobs (used later, in spectrum_width)
    q_width_max = 4          # trim fragile extreme-q tips when reporting width
    positive_q_only = False  # True = width from q>0 only (strongest anti-spurious defense)

    st.set_page_config(
        page_title="MF-DFA",
        page_icon="📊",
        layout="wide"
    )

    st.title("It tudod megnézni az adatod ***Multifraktál*** jellegét")

    with st.sidebar:
        signal_generation = st.toggle("Generálj jelet")

    if signal_generation:
        st.session_state.surrogate_test_run = False

        n_levels, p, seed = pl.sg_binomial_cascade_parameters()
        pl.p_validity_check(p)
        step = pl.sidebar_step()
        # making the multifractal signal
        time, measure = mfdfa_engine.binomial_cascade(n_levels=n_levels, p=p, seed=seed)
        N = len(measure)
        pl.mfdfa_input_guard(N)
        lag_start, lag_stop, lag_num, q_start, q_stop, q_num, order = pl.sidebar_mfdfa_parameters(N)
        # gettind lag_mf, dfa_mf and q_list
        lag_mf, dfa_mf, q_list = mfdfa_engine.run_mfdfa(measure, lag_start=lag_start, lag_stop=lag_stop, lag_num=lag_num, q_start=q_start, q_stop=q_stop, q_num=q_num, order=order)
        longest_run = pl.longest_const_run(measure)
        fit_start, fit_end, band_rule, band_mode = pl.sidebar_fitting_rane_mf(lag_mf, longest_run, N)
        fit_geometry_ok = bool(
            0 <= fit_start < fit_end <= len(lag_mf)
            and fit_end - fit_start >= 2
        )
        fit_valid = bool(
            fit_geometry_ok
            and pl.get_valid_fitting_range(dfa_mf, fit_start, fit_end)
        )
        display = pl.mf_band_display_state(
            band_rule, fit_start, fit_end, fit_valid
        )
        pl.sidebar_displaying_time_series_length(N)

        ### Plotting ####
        pl.raw_signal_plot(time, measure, step)
        pl.integrated_signal_plot(time, measure, step)
        if not display["rule_available"] and display["can_show_curves"]:
            st.warning(
                "Az előírt sáv nem érvényes; a fluktuációs görbe csak "
                "tájékozódó (exploratory) célra használható."
            )
        if display["can_show_curves"]:
            q_show = mfdfa_engine.get_q_show()
            if display["can_fit"]:
                hq, r2 = mfdfa_engine.compute_hq(lag_mf=lag_mf, dfa_mf=dfa_mf, q_list=q_list, fit_start=fit_start, fit_end=fit_end)
                pl.fluctuation_mfdfa_plot(q_list, lag_mf, dfa_mf, hq, r2, q_show, fit_start, fit_end)
            else:
                hq = r2 = None
                pl.exploratory_fluctuation_plot(q_list, lag_mf, dfa_mf, q_show)
        else:
            hq = r2 = None
            pl.valid_conditional_display(False)

        if display["can_show_full"]:
            tau, alpha, f_alpha = mfdfa_engine.spectrum(hq=hq, q_list=q_list)
            theo_tau, theo_alpha, theo_f_alpha = (mfdfa_engine.cascade_theoretical_spectrum(p, q_list))
            r_alpha_min, r_alpha_max, width_robust, r_alpha_peak, asymmetry_robust = mfdfa_engine.spectrum_width_robust(alpha=alpha, f_alpha=f_alpha, q_list=q_list, q_width_max=q_width_max, positive_q_only=positive_q_only, f_floor=0.0)
            _, _, theor_width_robust, _, _= mfdfa_engine.spectrum_width_robust(alpha=theo_alpha, f_alpha=theo_f_alpha, q_list=q_list, q_width_max=q_width_max, positive_q_only=positive_q_only, f_floor=0.0)
            alpha_min, alpha_max, width_raw, alpha_peak, asymmetry = mfdfa_engine.spectrum_stats(alpha=alpha, f_alpha=f_alpha)
            _, _, theor_width_raw, _, _ = (mfdfa_engine.spectrum_stats(theo_alpha, theo_f_alpha))
            theor_width_asymptotic = mfdfa_engine.cascade_theoretical_width(p=p)

            pl.gen_hurst_plot(q_list, hq)
            pl.mass_exponent_plot(q_list, tau)
            pl.singularity_spectrum_plot(alpha, f_alpha)
            pl.spectrum_statistics_plot(width_robust, width_raw, 
            r_alpha_min, r_alpha_max, 
            alpha_min, alpha_max, 
            r_alpha_peak, alpha_peak, 
            asymmetry_robust, asymmetry, 
            r2, p, theor_width_robust=theor_width_robust,
            theor_width_raw=theor_width_raw, theor_width_asymptotic=theor_width_asymptotic
            )

    else:
        pl.session_checks()
        data_df = pl.file_check()
        if data_df is not None:
            pl.sidebar_else()
            sampling_rate = pl.sidebar_sampling_rate()
            pl.analysis_button()
            pl.clear_analysis()

            if st.session_state.analysis_started:
                start_analysis = True
            else:
                start_analysis = False

            if start_analysis:
                if data_df.shape[1] != 1:
                    st.error("Pontosan 1 oszlopot kell tartalmazzon a feldolgozott jel.")
                    st.stop()

                try:
                    signal = data_df.to_numpy().astype(float).ravel()
                    if not np.isfinite(signal).all():
                        st.error("Az jeledben nem lehetnek hiányzott értékek/kihagyott mezők és NaN értékek.")
                        st.stop()
                except ValueError as e:
                        exception_name = type(e).__name__ # to get only the name if __name__ is not there you get the whole arror message
                        st.error(f"**{exception_name}: Az adatok feldolgozása nem sikerült. Győződj meg arról, hogy a CSV-fájl kizárólag numerikus értékeket tartalmaz, és nincsenek benne hiányzó mezők.")
                        st.stop()

                step = pl.sidebar_step()
                time_x, N = pl.getting_time(signal, sampling_rate)
                pl.mfdfa_input_guard(N)
                lag_start, lag_stop, lag_num, q_start, q_stop, q_num, order = pl.sidebar_mfdfa_parameters(N)
                # mfdfa_parameters will be used in the surrogate function from the engine modul
                mfdfa_parameters = (lag_start, lag_stop, lag_num, q_start, q_stop, q_num, order)
                lag_mf, dfa_mf, q_list = mfdfa_engine.run_mfdfa(signal, lag_start=lag_start, lag_stop=lag_stop, lag_num=lag_num, q_start=q_start, q_stop=q_stop, q_num=q_num, order=order)
                longest_run = pl.longest_const_run(signal)
                fit_start, fit_end, band_rule, band_mode = pl.sidebar_fitting_rane_mf(lag_mf, longest_run, N)
                fit_geometry_ok = bool(
                    0 <= fit_start < fit_end <= len(lag_mf)
                    and fit_end - fit_start >= 2
                )
                fit_valid = bool(
                    fit_geometry_ok
                    and pl.get_valid_fitting_range(dfa_mf, fit_start, fit_end)
                )
                display = pl.mf_band_display_state(
                    band_rule, fit_start, fit_end, fit_valid
                )
                n_surrogates, seed_surrogate = pl.surrogate_parameters()
                pl.run_surrogate_test()
                pl.sidebar_displaying_time_series_length(N)

                # Plotting
                pl.raw_signal_plot(time_x, signal, step)
                pl.integrated_signal_plot(time_x, signal, step)
                if not display["rule_available"] and display["can_show_curves"]:
                    st.warning(
                        "Az előírt sáv nem érvényes; a fluktuációs görbe csak "
                        "tájékozódó (exploratory) célra használható."
                    )
                if display["can_show_curves"]:
                    q_show = mfdfa_engine.get_q_show()
                    if display["can_fit"]:
                        hq, r2 = mfdfa_engine.compute_hq(lag_mf=lag_mf, dfa_mf=dfa_mf, q_list=q_list, fit_start=fit_start, fit_end=fit_end)
                        pl.fluctuation_mfdfa_plot(q_list, lag_mf, dfa_mf, hq, r2, q_show, fit_start, fit_end)
                    else:
                        hq = r2 = None
                        pl.exploratory_fluctuation_plot(q_list, lag_mf, dfa_mf, q_show)
                else:
                    hq = r2 = None
                    pl.valid_conditional_display(False)

                if display["can_show_full"]:
                    tau, alpha, f_alpha = mfdfa_engine.spectrum(hq=hq, q_list=q_list)
                    r_alpha_min, r_alpha_max, width_robust, r_alpha_peak, asymmetry_robust = mfdfa_engine.spectrum_width_robust(alpha=alpha, f_alpha=f_alpha, q_list=q_list, q_width_max=q_width_max, positive_q_only=positive_q_only, f_floor=0.0)
                    alpha_min, alpha_max, width_raw, alpha_peak, asymmetry = mfdfa_engine.spectrum_stats(alpha=alpha, f_alpha=f_alpha)

                    if st.session_state.surrogate_test_run:
                        st.session_state.surrogate_test_run = False
                        with st.spinner("In progress..."):
                            try:
                                surrogate_results = mfdfa_engine.shuffled_surrogate_test(
                                    signal, n_surrogates, width_robust, mfdfa_parameters, fit_start, fit_end, seed_surrogate
                                    )
                            except ValueError as e:
                                st.warning(str(e))
                                surrogate_results = None
                    else:
                        surrogate_results = None

                    pl.gen_hurst_plot(q_list, hq)
                    pl.mass_exponent_plot(q_list, tau)
                    pl.singularity_spectrum_plot(alpha, f_alpha)
                    with st.spinner("In progress..."):
                        pl.spectrum_statistics_plot(width_robust, width_raw, r_alpha_min, r_alpha_max, alpha_min, alpha_max, r_alpha_peak, alpha_peak, asymmetry_robust, asymmetry, r2, surrogate_results=surrogate_results)
                else:
                    if st.session_state.surrogate_test_run:
                        st.session_state.surrogate_test_run = False
                        st.warning(
                            "A surrogate teszt nem fut ezen az illesztési sávon, "
                            "mert az nem érvényes előírt sáv."
                        )

        else:
            st.warning("Még nem töltöttél fel semmit.")



if __name__ == "__main__":
    main()
