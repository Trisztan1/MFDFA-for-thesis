import numpy as np
import streamlit as st
import mfdfa_engine
from utils import pages_logic as pl
from utils import pipeline
from utils import results as rr
from utils import results_ui as rui
from utils import snapshots as rs


MANUAL_CLEAR_CONFIRM_KEY = "mfdfa_manual_clear_confirm"


def main():

    # width-reporting robustness knobs (used later, in spectrum_width)
    q_width_max = 4          # trim fragile extreme-q tips when reporting width
    positive_q_only = False  # True = width from q>0 only (strongest anti-spurious defense)

    st.set_page_config(
        page_title="MF-DFA",
        page_icon="📊",
        layout="wide"
    )

    rui.initialize_shuffle_state()
    rui.initialize_manual_results_state()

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
        mfdfa_parameters = (lag_start, lag_stop, lag_num, q_start, q_stop, q_num, order)
        prepared = pipeline.prepare_analysis(measure, mfdfa_parameters)
        lag_mf, dfa_mf, q_list = prepared.lag_mf, prepared.dfa_mf, prepared.q_list
        fit_start, fit_end, band_rule, band_mode = pl.sidebar_fitting_rane_mf(
            lag_mf, prepared.longest_run, N
        )
        result = pipeline.assemble_analysis(
            prepared,
            band_mode,
            fit_start=fit_start,
            fit_end=fit_end,
            q_width_max=q_width_max,
            positive_q_only=positive_q_only,
            f_floor=0.0,
        )
        result["signal_type"] = "cascade"
        result = rr.with_cascade_reference(result, p, q_list)
        result.update(rr.empty_shuffle_summary())
        display = pl.mf_band_display_state(
            band_rule, fit_start, fit_end, result["fit_valid"]
        )
        hq, r2, tau, alpha, f_alpha = rui.active_fit_arrays(result)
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
                pl.fluctuation_mfdfa_plot(q_list, lag_mf, dfa_mf, hq, r2, q_show, fit_start, fit_end)
            else:
                hq = r2 = None
                pl.exploratory_fluctuation_plot(q_list, lag_mf, dfa_mf, q_show)
        else:
            hq = r2 = None
            pl.valid_conditional_display(False)

        if display["can_show_full"]:
            rui.render_results_panel(result)
            pl.gen_hurst_plot(q_list, hq)
            pl.mass_exponent_plot(q_list, tau)
            pl.singularity_spectrum_plot(alpha, f_alpha)
            reference = result["cascade_reference"]
            pl.spectrum_statistics_plot(
                *rui.legacy_spectrum_args(result), r2, p,
                theor_width_robust=rui.nan_if_missing(
                    reference["theoretical_delta_alpha_robust"]
                ),
                theor_width_raw=rui.nan_if_missing(
                    reference["theoretical_delta_alpha_raw"]
                ),
                theor_width_asymptotic=rui.nan_if_missing(
                    reference["theoretical_delta_alpha_asymptotic"]
                ),
            )

        cascade_generation = {
            "n_levels": int(n_levels),
            "split_p": float(p),
            "generation_seed": int(seed),
        }

        def build_cascade_snapshot():
            return rs.build_snapshot(
                result,
                signal=measure,
                identity=None,
                source_file=None,
                input_file_sha256=None,
                display_sampling_rate_hz=None,
                cascade_generation=cascade_generation,
                current_shuffle_binding=None,
            )

        rui.render_save_action(
            build_cascade_snapshot,
            disabled=False,
            label=(
                "Eredmény mentése"
                if display["can_show_full"] else "Hibás sáv mentése"
            ),
            key="mfdfa_save_cascade",
            results_key=rui.MANUAL_RESULTS_KEY,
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
                prepared = pipeline.prepare_analysis(signal, mfdfa_parameters)
                lag_mf, dfa_mf, q_list = prepared.lag_mf, prepared.dfa_mf, prepared.q_list
                fit_start, fit_end, band_rule, band_mode = pl.sidebar_fitting_rane_mf(
                    lag_mf, prepared.longest_run, N
                )
                result = pipeline.assemble_analysis(
                    prepared,
                    band_mode,
                    fit_start=fit_start,
                    fit_end=fit_end,
                    q_width_max=q_width_max,
                    positive_q_only=positive_q_only,
                    f_floor=0.0,
                )
                result["signal_type"] = "upload"
                identity, hardness = rui.metadata_inputs()
                result["identity"] = identity
                display = pl.mf_band_display_state(
                    band_rule, fit_start, fit_end, result["fit_valid"]
                )
                hq, r2, tau, alpha, f_alpha = rui.active_fit_arrays(result)
                n_surrogates, seed_surrogate = pl.surrogate_parameters()
                binding = rr.shuffle_binding(
                    result, signal, n_surrogates, seed_surrogate
                )
                shuffle_summary = rui.get_shuffle_summary()
                if (
                    shuffle_summary is not None
                    and not rr.shuffle_summary_matches(shuffle_summary, binding)
                ):
                    rui.clear_shuffle_summary(rui.SHUFFLE_STALE_NOTICE)
                    shuffle_summary = None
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
                        pl.fluctuation_mfdfa_plot(q_list, lag_mf, dfa_mf, hq, r2, q_show, fit_start, fit_end)
                    else:
                        hq = r2 = None
                        pl.exploratory_fluctuation_plot(q_list, lag_mf, dfa_mf, q_show)
                else:
                    hq = r2 = None
                    pl.valid_conditional_display(False)

                if display["can_show_full"]:
                    if st.session_state.surrogate_test_run:
                        st.session_state.surrogate_test_run = False
                        with st.spinner("In progress..."):
                            try:
                                details = mfdfa_engine.shuffled_surrogate_test_details(
                                    signal,
                                    n_surrogates,
                                    rui.nan_if_missing(result["delta_alpha_robust"]),
                                    mfdfa_parameters,
                                    fit_start,
                                    fit_end,
                                    seed_surrogate,
                                )
                            except ValueError as e:
                                st.warning(str(e))
                                shuffle_summary = rr.failed_shuffle_summary(
                                    result, binding, e
                                )
                            else:
                                shuffle_summary = rr.build_shuffle_summary(
                                    details, result, binding
                                )
                            rui.set_shuffle_summary(shuffle_summary)

                    result.update(
                        shuffle_summary or rr.empty_shuffle_summary()
                    )
                    notice = rui.pop_shuffle_notice()
                    if notice:
                        st.info(notice)

                    rui.render_results_panel(result)
                    rui.render_shuffle_panel(result)
                    pl.gen_hurst_plot(q_list, hq)
                    pl.mass_exponent_plot(q_list, tau)
                    pl.singularity_spectrum_plot(alpha, f_alpha)
                    with st.spinner("In progress..."):
                        pl.spectrum_statistics_plot(
                            *rui.legacy_spectrum_args(result),
                            r2,
                        )
                else:
                    if st.session_state.surrogate_test_run:
                        st.session_state.surrogate_test_run = False
                        st.warning(
                            "A surrogate teszt nem fut ezen az illesztési sávon, "
                            "mert az nem érvényes előírt sáv."
                        )
                    rui.pop_shuffle_notice()

                source_file = st.session_state.get("selected_file")
                input_file_sha256 = pl.uploaded_file_sha256(source_file)
                metadata_valid = bool(
                    result.get("identity", {}).get("metadata_valid")
                )

                def build_upload_snapshot():
                    return rs.build_snapshot(
                        result,
                        signal=signal,
                        identity=result.get("identity", {}),
                        source_file=source_file,
                        input_file_sha256=input_file_sha256,
                        display_sampling_rate_hz=sampling_rate,
                        cascade_generation=None,
                        current_shuffle_binding=binding,
                        puzzle_hardness=hardness,
                    )

                disabled_reason = None
                if not metadata_valid:
                    disabled_reason = (
                        "A mentéshez érvényes vizsgálati személy-, feladvány- "
                        "és csoportadat szükséges."
                    )
                elif input_file_sha256 is None or not source_file:
                    disabled_reason = (
                        "A feltöltött fájl eredeti hash-e nem érhető el; "
                        "töltsd fel újra a fájlt."
                    )
                elif hardness is None:
                    disabled_reason = (
                        "A mentéshez válassz feladvány-nehézséget."
                    )

                rui.render_save_action(
                    build_upload_snapshot,
                    disabled=(
                        not metadata_valid
                        or input_file_sha256 is None
                        or not source_file
                        or hardness is None
                    ),
                    label=(
                        "Eredmény mentése"
                        if display["can_show_full"] else "Hibás sáv mentése"
                    ),
                    key="mfdfa_save_upload",
                    disabled_reason=disabled_reason,
                    results_key=rui.MANUAL_RESULTS_KEY,
                )

        else:
            st.warning("Még nem töltöttél fel semmit.")

    manual_saved = rui.get_results(rui.MANUAL_RESULTS_KEY)
    rui.render_saved_results(
        manual_saved,
        results_key=rui.MANUAL_RESULTS_KEY,
        show_mixed_config_warning=False,
    )
    rui.render_export_downloads(
        manual_saved,
        results_key=rui.MANUAL_RESULTS_KEY,
        filename_prefix="manual_",
    )
    render_manual_clear(manual_saved)


def clear_manual_collection():
    st.session_state[rui.MANUAL_RESULTS_KEY] = []
    st.session_state[MANUAL_CLEAR_CONFIRM_KEY] = False


def render_manual_clear(saved):
    st.markdown("**Kézi gyűjtemény törlése**")
    confirmed = st.checkbox(
        "Megerősítem a teljes kézi gyűjtemény törlését",
        key=MANUAL_CLEAR_CONFIRM_KEY,
        disabled=not saved,
    )
    st.button(
        "Kézi gyűjtemény törlése",
        key="mfdfa_manual_clear",
        disabled=not saved or not confirmed,
        on_click=clear_manual_collection,
    )


if __name__ == "__main__":
    main()
