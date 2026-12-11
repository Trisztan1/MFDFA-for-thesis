import hashlib
import io

import streamlit as st
import pandas as pd

from utils import batch
from utils import pages_logic as pl
from utils import results_ui as rui


THESIS_CLEAR_CONFIRM_KEY = "mfdfa_thesis_clear_confirm"


def main():

    session_checks()

    st.set_page_config(
        page_title="Upload",
        page_icon="⬆️",
        layout="wide"
    )

    st.title("It tudod feltölteni és megnézni az adataidat.")
    main_information()

    with st.sidebar:
        # uploader button
        st.subheader("Fájl Feltöltés")
        uploaded_files = st.file_uploader(
            "Upload files",
            type="csv",
            accept_multiple_files=True,
            # key with an uploader, so every time you delete files the session key will be updated
            # and you will get a new uploader
            key=f"csv_uploader_{st.session_state.uploader_key_version}",
        )
        st.button(
            "Delete files",
            # on_click calls the reset_page_delete_files function
            on_click=reset_page_delete_files,
            # if there is no
            disabled=not bool(st.session_state.database)
        )

    if uploaded_files:
        add_to_session_state(uploaded_files)

    if st.session_state.database:
        file_options = list(st.session_state.database.keys())

        selected_file_name = st.selectbox(
            label="Válaszd ki ez elemezni kívánt adatfájlt",
            options=file_options,
            index=0 if file_options else None,
            placeholder="Keres rá..."
        )

        if selected_file_name:
            selected_df = st.session_state.database[selected_file_name]
            st.dataframe(selected_df)
            st.success("Fájlok feltöltve.")

            load_selected_file(selected_file_name)


    else:
        st.warning("Nem töltöttél még fel semmit.")

    render_batch_panel()
    render_thesis_collection()




#### ---FUNCTIONS--- ####
def session_checks():
    if "database" not in st.session_state:
        st.session_state["database"] = {}

    pl.initialize_upload_metadata()
    rui.initialize_saved_results_state()
    initialize_batch_state()

    if "uploader_key_version" not in st.session_state:
        st.session_state["uploader_key_version"] = 0

    if "selected_file" not in st.session_state:
        st.session_state["selected_file"] = None


def initialize_batch_state():
    st.session_state.setdefault(batch.BATCH_PARTICIPANT_KEY, "")
    st.session_state.setdefault(batch.BATCH_SAMPLING_RATE_KEY, 150)
    st.session_state.setdefault(batch.BATCH_SHUFFLE_KEY, True)
    st.session_state.setdefault(batch.BATCH_N_SURROGATES_KEY, 100)
    st.session_state.setdefault(batch.BATCH_SEED_KEY, 0)
    st.session_state.setdefault(batch.BATCH_CLEAR_AFTER_KEY, False)
    st.session_state.setdefault(batch.BATCH_OUTCOME_KEY, None)
    st.session_state.setdefault(batch.BATCH_CONFIRM_KEY, False)
    st.session_state.setdefault(batch.BATCH_CONFIRM_SIGNATURE_KEY, None)
    st.session_state.setdefault(batch.BATCH_GUARD_SIGNATURE_KEY, None)
    st.session_state.setdefault(batch.BATCH_CONFIRM_RESET_KEY, False)
    st.session_state.setdefault(batch.BATCH_RESET_PARTICIPANT_KEY, False)


def hash_and_read_csv(uploaded_file):
    """Hash the original bytes and parse the same bytes into a DataFrame."""
    raw_bytes = uploaded_file.getvalue()
    digest = hashlib.sha256(raw_bytes).hexdigest()
    frame = pd.read_csv(io.BytesIO(raw_bytes))
    return digest, frame


def add_to_session_state(uploaded_files):
    for file in uploaded_files:
        if file.name not in st.session_state.database:
            digest, frame = hash_and_read_csv(file)
            st.session_state.database[file.name] = frame
            pl.record_uploaded_file_sha256(file.name, digest)
        else:
            incoming = hashlib.sha256(file.getvalue()).hexdigest()
            stored = pl.uploaded_file_sha256(file.name)
            if stored is not None and stored != incoming:
                st.warning(
                    f"A(z) `{file.name}` fájl már fel van töltve eltérő "
                    "tartalommal; az új változat figyelmen kívül maradt. "
                    "Töröld a fájlokat, ha le szeretnéd cserélni."
                )


def clear_upload_store():
    st.session_state.database.clear()
    pl.clear_upload_metadata()
    # here you update the session state of the uploader so when you delete files you get a new uploader
    st.session_state.uploader_key_version += 1
    st.session_state.selected_file = None


def reset_page_delete_files():
    clear_upload_store()
    # This callback runs before the rerun, so assigning widget keys is safe.
    st.session_state[batch.BATCH_PARTICIPANT_KEY] = ""
    st.session_state[batch.BATCH_CONFIRM_KEY] = False
    st.session_state[batch.BATCH_CONFIRM_SIGNATURE_KEY] = None


def load_selected_file(selected_file_name):
    with st.sidebar:
        if st.button("Load file"):
            st.session_state.selected_file = selected_file_name
            st.session_state.analysis_started = False
            st.session_state.surrogate_test_run = False
            st.success("Fájl betöltve!")

        if st.session_state.selected_file is None:
            st.warning("Fájl nincs betöltve")
        elif st.session_state.selected_file != selected_file_name:
            st.warning(f"Kiválasztott fájl megváltozott. Kattints a 'Load file' gombra a betöltéshez!")

        if st.session_state.selected_file:
            st.info(f"Betöltött fájl: {st.session_state.selected_file}")

        st.info(f"Kiválasztott fájl: {selected_file_name}")


def confirm_batch():
    st.session_state[batch.BATCH_CONFIRM_SIGNATURE_KEY] = st.session_state.get(
        batch.BATCH_GUARD_SIGNATURE_KEY
    )


def render_batch_panel():
    st.markdown("___")
    st.subheader("Szakdolgozati batch feldolgozás")
    st.caption(
        "Egy batch egy vizsgálati személy feladványait dolgozza fel. "
        "A batch paraméterei rögzítettek."
    )

    if st.session_state.get(batch.BATCH_RESET_PARTICIPANT_KEY):
        st.session_state[batch.BATCH_RESET_PARTICIPANT_KEY] = False
        st.session_state[batch.BATCH_PARTICIPANT_KEY] = ""

    if st.session_state.get(batch.BATCH_CONFIRM_RESET_KEY):
        st.session_state[batch.BATCH_CONFIRM_RESET_KEY] = False
        st.session_state[batch.BATCH_CONFIRM_KEY] = False
        st.session_state[batch.BATCH_CONFIRM_SIGNATURE_KEY] = None

    participant_col, group_col = st.columns(2)
    with participant_col:
        participant_id = st.text_input(
            "Vizsgálati személy azonosítója",
            key=batch.BATCH_PARTICIPANT_KEY,
            placeholder="v.sz._1",
            help="Formátum: v.sz._<pozitív egész>, például v.sz._1.",
        )
    with group_col:
        group_label = st.selectbox(
            "Csoport",
            options=rui.GROUP_LABELS,
            key=batch.BATCH_GROUP_KEY,
        )

    parameter_col, surrogate_col = st.columns(2)
    with parameter_col:
        sampling_rate = st.number_input(
            "Sampling rate",
            min_value=1,
            step=1,
            key=batch.BATCH_SAMPLING_RATE_KEY,
        )
        shuffle_enabled = st.toggle(
            "Surrogate teszt futtatása",
            key=batch.BATCH_SHUFFLE_KEY,
        )
    with surrogate_col:
        n_surrogates = st.number_input(
            "n_surrogates",
            min_value=20,
            step=1,
            key=batch.BATCH_N_SURROGATES_KEY,
        )
        seed = st.number_input(
            "surrogate_seed",
            step=1,
            key=batch.BATCH_SEED_KEY,
        )

    clear_after = st.toggle(
        "Feltöltött fájlok törlése sikeres futás után",
        key=batch.BATCH_CLEAR_AFTER_KEY,
    )

    st.caption(
        "Rögzített paraméterek: lag start 0.5, 100 lag, q −5…5 (101 érték), "
        "DFA1, q_width_max 4, positive_q_only = False, f_floor = 0.0, "
        "előírt sáv; lag stop = log10(N//4) fájlonként."
    )

    database = st.session_state.database
    if not database:
        st.info("Tölts fel fájlokat a batch futtatásához.")
        render_batch_outcome()
        return

    batch_files = []
    for filename, frame in database.items():
        upload_hash = pl.uploaded_file_sha256(filename)
        batch_files.append(batch.BatchFile(
            filename=filename,
            frame=frame,
            upload_hash=upload_hash,
            preflight=batch.preflight(frame, upload_hash),
        ))
    resolved = batch.resolve_orders(batch_files)
    duplicates = batch.duplicate_eligible_orders(resolved)

    guard = batch.evaluate_guards(
        resolved,
        saved=rui.get_saved_results(),
        participant_id=participant_id,
        group_label=group_label,
        sampling_rate=float(sampling_rate),
        shuffle_enabled=bool(shuffle_enabled),
        n_surrogates=int(n_surrogates),
        seed=int(seed),
    )
    st.session_state[batch.BATCH_GUARD_SIGNATURE_KEY] = guard.guard_signature

    st.markdown("**Batch előnézet**")
    preview_rows = []
    for item in resolved:
        preview_rows.append({
            "Fájl": item.file.filename,
            "N": item.file.preflight.n_observations,
            "Feladvány": (
                str(item.puzzle_order)
                if item.puzzle_order is not None else "—"
            ),
            "Forrás": item.order_source or "—",
            "Nehézség": item.hardness or "—",
            "Állapot": (
                item.skip_reason
                or item.file.preflight.reason
                or "feldolgozható"
            ),
        })
    st.dataframe(pd.DataFrame(preview_rows), hide_index=True)

    if duplicates:
        st.error(
            "Két vagy több feldolgozható fájl ugyanarra a feladványsorszámra "
            "oldódik fel: "
            + ", ".join(str(order) for order in duplicates)
            + "."
        )

    out_of_range = [
        item for item in batch.eligible_files(resolved)
        if item.puzzle_order is not None and item.puzzle_order > 9
    ]
    if out_of_range:
        st.warning(
            "A következő feladványsorszámok kívül esnek az 1–9-es "
            "nehézségtérképen; nehézségük üresen kerül mentésre: "
            + ", ".join(str(item.puzzle_order) for item in out_of_range)
            + "."
        )

    for message in guard.block_messages:
        st.error(message)
    for message in guard.confirmation_messages:
        st.warning(message)

    try:
        rui.validate_participant_id(participant_id)
        identity_valid = True
    except ValueError as exc:
        identity_valid = False
        st.caption(str(exc))

    confirmed = False
    if guard.confirmation_messages:
        st.checkbox(
            "Megerősítem a fenti eltéréseket",
            key=batch.BATCH_CONFIRM_KEY,
            on_change=confirm_batch,
        )
        confirmed = (
            bool(st.session_state.get(batch.BATCH_CONFIRM_KEY))
            and st.session_state.get(batch.BATCH_CONFIRM_SIGNATURE_KEY)
            == guard.guard_signature
        )
        if st.session_state.get(batch.BATCH_CONFIRM_KEY) and not confirmed:
            st.caption(
                "A beállítások megváltoztak; erősítsd meg újra a fenti "
                "eltéréseket."
            )

    eligible = batch.eligible_files(resolved)
    disabled_reason = None
    if guard.block_messages:
        disabled_reason = "A batch előfeltételei nem teljesülnek."
    elif not identity_valid:
        disabled_reason = "Adj meg érvényes vizsgálati személy azonosítót."
    elif not eligible:
        disabled_reason = "Nincs feldolgozható fájl."
    elif duplicates:
        disabled_reason = (
            "Duplikált feladványsorszámok vannak a feldolgozható fájlok "
            "között."
        )
    elif guard.confirmation_messages and not confirmed:
        disabled_reason = "Erősítsd meg a fenti eltéréseket a futtatáshoz."

    if disabled_reason:
        st.caption(disabled_reason)

    if st.button(
        "Batch futtatása",
        key="mfdfa_batch_run",
        disabled=disabled_reason is not None,
    ):
        guard = batch.evaluate_guards(
            resolved,
            saved=rui.get_saved_results(),
            participant_id=participant_id,
            group_label=group_label,
            sampling_rate=float(sampling_rate),
            shuffle_enabled=bool(shuffle_enabled),
            n_surrogates=int(n_surrogates),
            seed=int(seed),
        )
        if guard.block_messages:
            for message in guard.block_messages:
                st.error(message)
            return
        confirmed_at_click = (
            bool(st.session_state.get(batch.BATCH_CONFIRM_KEY))
            and st.session_state.get(batch.BATCH_CONFIRM_SIGNATURE_KEY)
            == guard.guard_signature
        )
        if guard.confirmation_messages and not confirmed_at_click:
            st.warning(
                "A megerősítés nem érvényes a jelenlegi beállításokra; "
                "erősítsd meg újra."
            )
            return

        progress_bar = st.progress(0.0, text="Batch feldolgozása...")

        def update_progress(index, total, filename):
            progress_bar.progress(
                index / total if total else 1.0,
                text=filename,
            )

        outcome = batch.run_batch(
            resolved,
            participant_id=participant_id,
            group_label=group_label,
            sampling_rate=int(sampling_rate),
            shuffle_enabled=bool(shuffle_enabled),
            n_surrogates=int(n_surrogates),
            seed=int(seed),
            saved=rui.get_saved_results(),
            duplicates=guard.duplicates,
            progress=update_progress,
            clear_after_requested=bool(clear_after),
        )
        for snapshot in outcome.snapshots:
            rui.append_result(snapshot, rui.THESIS_RESULTS_KEY)
        st.session_state[batch.BATCH_OUTCOME_KEY] = outcome.to_dict()
        st.session_state[batch.BATCH_CONFIRM_RESET_KEY] = True
        if outcome.clear_after_applied:
            clear_upload_store()
            st.session_state[batch.BATCH_RESET_PARTICIPANT_KEY] = True
        st.rerun()

    render_batch_outcome()


def render_batch_outcome():
    outcome = st.session_state.get(batch.BATCH_OUTCOME_KEY)
    if not isinstance(outcome, dict):
        return
    st.markdown("**Utolsó batch eredménye**")
    st.success(
        f"Mentve: {outcome.get('saved', 0)}; "
        f"duplikátum: {outcome.get('duplicates', 0)}; "
        f"kihagyva: {outcome.get('skipped', 0)}; "
        f"hiba: {outcome.get('failed', 0)}."
    )
    rows = outcome.get("rows") or []
    if rows:
        display_rows = []
        for row in rows:
            display_rows.append({
                "Fájl": row.get("file") or "—",
                "Feladvány": (
                    str(row.get("puzzle_order"))
                    if row.get("puzzle_order") is not None else "—"
                ),
                "Nehézség": row.get("hardness") or "—",
                "Állapot": row.get("status") or "—",
                "Eredmény": (
                    row.get("result_id")
                    or row.get("reason")
                    or "—"
                ),
            })
        st.dataframe(pd.DataFrame(display_rows), hide_index=True)
    if outcome.get("clear_after_applied"):
        st.info("A feltöltött fájlok törlése megtörtént.")
    elif outcome.get("clear_after_requested"):
        st.warning(
            "A feltöltött fájlok törlése nem történt meg, mert volt "
            "kihagyott vagy hibás fájl."
        )


def clear_thesis_collection():
    st.session_state[rui.THESIS_RESULTS_KEY] = []
    st.session_state[batch.BATCH_OUTCOME_KEY] = None
    st.session_state[THESIS_CLEAR_CONFIRM_KEY] = False


def render_thesis_collection():
    st.markdown("___")
    saved = rui.get_saved_results()
    if not saved:
        st.subheader("Szakdolgozati eredmények")
        st.info("A szakdolgozati gyűjtemény még üres.")
        render_thesis_clear(saved)
        return
    rui.render_saved_results(
        saved,
        results_key=rui.THESIS_RESULTS_KEY,
        title="Szakdolgozati eredmények",
        show_participant_breakdown=True,
        show_mixed_config_warning=True,
    )
    rui.render_export_downloads(
        saved,
        results_key=rui.THESIS_RESULTS_KEY,
        download_key_prefix="mfdfa_thesis",
    )
    render_thesis_clear(saved)


def render_thesis_clear(saved):
    st.markdown("**Szakdolgozati gyűjtemény törlése**")
    confirmed = st.checkbox(
        "Megerősítem a teljes szakdolgozati gyűjtemény törlését",
        key=THESIS_CLEAR_CONFIRM_KEY,
        disabled=not saved,
    )
    st.button(
        "Szakdolgozati gyűjtemény törlése",
        key="mfdfa_thesis_clear",
        disabled=not saved or not confirmed,
        on_click=clear_thesis_collection,
    )


## MESSEGES ##

def main_information():
    st.info(
        """
        Ide csak azokat a fájlokat töltsd fel amelyeket már előre feldolgoztál. 
        Az ide feltöltött fájlok csakis **.csv** formátumban legyenek.
        A .csv fájlok csak egy oszlopot tartalmazhatnak,
        amely lényegében a jeled amelyen futtatod az analízist.
        """
    )


if __name__ == "__main__":
    main()
