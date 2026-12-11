# Code Review Report

## 1. Review Metadata

- **Review date:** 2026-12-11.
- **Scope:** Follow-up review of the revised `feature.md` against every finding in `docs/reviews/2026-12-11-batch-thesis-feature-spec.md`, plus new contradictions introduced by the staged-pipeline, execution-signature, and protocol-policy revisions.
- **Git state:** Branch `main`, HEAD `a675ec6c66b30f6dfa38457e3cc0324a1a91594c`, synchronized with `origin/main`. `feature.md` is modified; the initial review report is untracked. No implementation files have changed.
- **Files inspected:** revised `feature.md`, the initial review, `utils/results.py`, `utils/snapshots.py`, `utils/results_ui.py`, `pages/mf_dfa.py`, `pages/upload.py`, `validation/iaaft_protocol.json`, `validation/_protocol.py`, and `validation/protocol_check.py`.
- **Change control:** No source code, existing documentation, configuration, dependency, protocol, or data file was changed. Only this follow-up report was added. `git diff --check` passed.

## 2. Executive Summary

**The revision is substantially improved and has no remaining High-severity design blocker. It is acceptable after two focused contract clarifications and two minor documentation/guard edits; it should not be implemented literally without those clarifications.**

All major findings from the initial review have been addressed:

- the owner has selected the app pre-specified band as the thesis protocol;
- the pipeline is staged around the interactive widget boundary;
- changed content and cross-participant reuse are blocked;
- execution identity covers the previously omitted fields and short-circuits exact duplicates;
- schema-1 collections block the batch;
- confirmation is input-bound and clear actions use safe reset patterns;
- shuffle outcomes, clear-after, fingerprint paths, preflight, and typecheck expectations are now explicit.

Two implementation contracts still need precision:

1. R6's prepared value omits the original `signal` and `mfdfa_parameters`, although its consumer cannot call the existing assembler without them.
2. R24 requires `shuffle_enabled` in signatures reconstructed from existing snapshots, but invalid snapshots do not retain enough information to distinguish shuffle-on from shuffle-off.

These are small specification corrections, not reasons for another redesign. The protocol wording should also preserve manual analyses as exploratory, and same-batch duplicate-content handling should be made explicit. Once those edits are incorporated, implementation can begin with Sub-feature 0/1 in the approved incremental workflow.

## 3. Findings

### The prepared pipeline value omits inputs required by `assemble_analysis`

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `feature.md:94-102` (R6) and `utils/results.py:601-614`.
- **Evidence:** R6 defines `assemble_analysis(prepared, band_mode, ...)` and says it returns the result via `assemble_mfdfa_result`. The existing assembler requires both `signal` and `mfdfa_parameters` in addition to `lag_mf`, `dfa_mf`, `q_list`, and `band_rule`. R6's prepared value lists only the latter arrays plus `longest_run` and `band_rule`.
- **Problem:** The listed prepared fields are insufficient for the required downstream call. The consumer also needs the original signal for QC/signal hashing and the requested parameter tuple for configuration and `config_hash` construction.
- **Root cause:** The staged refactor correctly separated computation from assembly but did not carry both original assembler inputs through the prepared object.
- **Impact:** An implementer must either invent unstated prepared fields, change the specified `assemble_analysis` signature, or create a second configuration path. The latter options risk interface drift and incorrect provenance.
- **Recommended correction:** Add `signal` and `mfdfa_parameters` explicitly to the prepared value. State that they are retained unchanged from `prepare_analysis` and passed to the existing assembler. Also specify `analyze_signal`'s return value—preferably the prepared value plus assembled result, or the established `(lag_mf, dfa_mf, q_list, result)` tuple—so batch callers do not invent their own shape.
- **Regression test:** Prepare once, assemble prescribed and manual results from the same prepared object, and assert no additional `run_mfdfa` call. Compare all result/config/QC fields with the current direct sequence, including identical `config_hash` values.

### `shuffle_enabled` is not reconstructible for invalid saved snapshots

- **Severity:** Medium
- **Confidence:** Confirmed
- **Location:** `feature.md:206-223` (R24), `feature.md:367-370` (acceptance criterion 7), `feature.md:161-177` (R16–R17), `utils/results.py:98-146`, and `utils/snapshots.py:178-190`.
- **Evidence:** Upload snapshots retain the selected surrogate count and seed in `surrogate_binding`, but not a separate enabled/disabled flag. Valid saved analyses allow inference: `not_run` means shuffle off, while `success`/`failed` means shuffle on. Invalid-band/invalid-fit snapshots are always sanitized to `not_run` regardless of the original toggle, so that inference is impossible for them.
- **Problem:** R24 requires an exact execution signature containing `shuffle enabled` and promises zero-computation duplicate detection from existing snapshots. For an invalid saved analysis, two different toggle states produce the same stored status and binding, so the specified signature cannot be reconstructed unambiguously. Acceptance criterion 7 also says every shuffle-toggle-only change requires confirmation, without an invalid-analysis exception.
- **Root cause:** Execution intent and execution outcome are interchangeable for valid analyses but not for invalid analyses, where the surrogate is deliberately never called.
- **Impact:** Depending on implementation, an invalid duplicate may be recomputed unnecessarily, a toggle change may trigger a confirmation even though the resulting snapshots are identical, or the signature may incorrectly treat two different execution inputs as proven equal.
- **Recommended correction:** Define canonical signature inference without adding a schema field:
  - for valid prescribed analyses, `not_run → False` and `success | failed → True`;
  - for invalid-band/invalid-fit analyses, encode shuffle state as `not_applicable`, because R16 prohibits surrogate execution and the toggle cannot affect the snapshot.
  For invalid analyses, canonicalize the incoming toggle to the same `not_applicable` token. Then identical invalid inputs are duplicates with zero calls, and toggle-only changes neither warn nor alter the snapshot. Restrict acceptance criterion 7's shuffle-toggle confirmation to analyses where the toggle is applicable. If the owner instead wants to preserve the literal toggle for invalid records, a new persisted field is required and the fixed 179-column/no-new-provenance scope must be revisited; that is unnecessary here.
- **Regression test:** Save the same invalid fixture with shuffle on and off. Assert canonical signatures match, the second run is a duplicate with zero analysis/surrogate calls, and the snapshot keys match. For a valid fixture, assert off→on still requires confirmation and produces the specified new result.

### Protocol reconciliation wording is too broad and leaves related protocol text behind

- **Severity:** Low
- **Confidence:** Confirmed
- **Location:** `feature.md:288-301`, `feature.md:280-284` (R33), `validation/_protocol.py:1-7`, `validation/iaaft_protocol.json:1-45`, and `validation/protocol_check.py:34-44`.
- **Evidence:** The policy says the protocol, README, and architecture must “no longer describe app results as exploratory.” R33 and the existing result model still correctly classify manual-band analyses as `manual_exploratory`. The JSON also retains frozen `lag_grid` and `fit_band` fields, which `validation/protocol_check.py` explicitly checks as the harness standard. Separately, `validation/_protocol.py:3-6` still says the old protocol is the source of truth for every thesis number and that app defaults differ, but it is not named in the reconciliation scope.
- **Problem:** Read literally, the documentation edit could erase the necessary manual/exploratory distinction or leave the JSON apparently claiming both the app band and the old harness band as thesis protocol. The related Python docstring would continue to contradict the new policy.
- **Root cause:** The policy statement does not distinguish **app pre-specified results** from **all app results**, or thesis policy from frozen validation/IAAFT harness configuration.
- **Impact:** Ambiguous methods documentation and conflicting developer guidance, rather than numerical drift. `protocol_check.py` can continue to pass while the prose disagrees with itself.
- **Recommended correction:** Narrow the wording to “no longer describe app **pre-specified** results as exploratory; manual bands remain exploratory.” In the JSON `role`, explicitly state that the app pre-specified band is the thesis protocol, while the unchanged top-level `lag_grid`/`fit_band`/IAAFT fields remain frozen validation-harness/calibration settings and are not the thesis batch grid. Update `validation/_protocol.py`'s docstring in the same scoped reconciliation. Record old/new protocol SHA-256 values in the dated decision record and confirm numerical/calibration field values are unchanged.
- **Regression test:** Assert `validation/protocol_check.py` still passes and the frozen numerical fields are byte/value-equivalent. Check the decision record and user/developer documentation consistently say “pre-specified = thesis” and “manual = exploratory.”

### Same-batch duplicate content needs explicit inclusion in the re-label guard

- **Severity:** Low
- **Confidence:** Confirmed
- **Location:** `feature.md:206-223` (R24) and `feature.md:362-366` (acceptance criterion 6).
- **Evidence:** R24 introduces the signature using the batch inputs **and the existing thesis collection**. Its same-hash/different-puzzle confirmation therefore clearly covers incoming files against saved rows, but does not explicitly compare two eligible files within the current batch. Two different basenames can contain identical bytes and resolve to different puzzle orders without triggering R14's duplicate-order block.
- **Problem:** A single batch can assign identical content to two puzzle orders without the confirmation that the same-hash/different-puzzle rule appears to require.
- **Root cause:** The guard's comparison domain is stated as saved snapshots, while the acceptance wording is not limited to saved snapshots.
- **Impact:** An unintended duplicate signal can enter two thesis puzzle rows in one run, bypassing the re-label confirmation.
- **Recommended correction:** State that hash/re-label guards are evaluated over existing thesis rows **and pairwise over eligible files in the current batch**. Identical content assigned to different current puzzle orders should require one confirmation covering the deterministic conflict set. Duplicate resolved orders remain a hard block under R14.
- **Regression test:** Upload two differently named eligible files with identical bytes and different resolved orders in an initially empty thesis collection. Assert no computation occurs until confirmation; after confirmation, both outcomes follow the specified policy. Repeat with identical resolved orders and assert a hard block instead.

## 4. Diagnostic Investigation

### Prior-review closure check

| Initial finding | Revised status |
|---|---|
| Interactive/frozen thesis protocol conflict | **Resolved by owner decision:** app pre-specified band selected; documentation scope remains to be narrowed as described above. |
| Circular one-shot pipeline | **Resolved architecturally:** prepare → widgets → assemble models the actual UI boundary; prepared inputs need one correction. |
| Changed bytes under existing participant/puzzle | **Resolved:** R24 hard block and acceptance criterion 6. |
| Missing signature fields / expensive duplicate reruns | **Resolved in principle:** complete field list and zero-call exact duplicate path; invalid-shuffle inference remains. |
| Schema-1 warning instead of block | **Resolved:** R26 hard block and acceptance criterion 8. |
| Confirmation not bound to current inputs | **Resolved:** R25 deterministic guard signature and click-time recomputation. |
| Clear checkbox reset exception | **Resolved:** R27/R31 explicitly require callback or pre-instantiation pending reset. |
| Ambiguous shuffle outcome matrix | **Resolved:** R16 distinguishes saved failed shuffle from unexpected per-file failure and invalid analyses. |
| R13/R22 `selected_file` contradiction | **Resolved:** R13 now states the clear-after exception explicitly. |
| Fingerprint QC path and incoming payload | **Resolved:** R28 uses `analysis_result["qc"]["n_observations"]`, shares the incoming payload, and preserves primary-eligible scope. |
| Fixed 19-error criterion / omitted utilities | **Resolved:** no-new-unexpected-errors policy, expected six removals, likely 13 reported rather than forced, and all modified utilities included. |
| Preflight contract | **Resolved:** R8 specifies module, result shape, conversion, exceptions, finiteness, length, full hash, signal reuse, and eligible-only guards. |

### Why the invalid-shuffle issue is specific rather than hypothetical

The existing snapshot builder clears invalid-analysis shuffle output to `empty_shuffle_summary()` while retaining `surrogate_binding`. That is correct for research provenance and is required by R16. It also means two invalid snapshots built with different toggle intentions have the same persisted `shuffle_status="not_run"` and can have identical selected count/seed. No existing field distinguishes them. Treating the toggle as not applicable only for invalid analyses preserves both the current schema and the intended no-surrogate behavior.

### Implementation-readiness assessment

No numerical algorithm, export-schema, collection-architecture, or Streamlit API uncertainty remains that requires a redesign. The remaining Medium findings are local data-contract definitions. They should be fixed in `feature.md` because it is the source of truth, but they do not invalidate the overall approach or the staged implementation plan.

## 5. Architectural Observations

- The staged pipeline is the correct boundary: one expensive preparation, zero or more cheap assemblies from that prepared value, and a composed one-shot path for batch files.
- Returning prepared inputs and results from the pure batch layer while keeping session commits in pages remains the appropriate separation of responsibilities.
- Canonicalizing shuffle state as `not_applicable` for invalid analyses avoids unnecessary schema growth and is semantically honest: the toggle has no execution effect in that state.
- Exact-duplicate short-circuiting is now well specified and is the main efficiency improvement; no caching framework or parallel execution is needed.
- Keeping old harness numerical fields frozen while changing only protocol policy/documentation is compatible with `validation/protocol_check.py`, provided the JSON `role` clearly separates harness configuration from thesis batch configuration.
- The acceptance suite now covers the previous adversarial cases, including modified bytes, group/toggle changes, stale confirmations, legacy schemas, clear resets, and zero-call duplicates.

## 6. Testing and Verification

- `git diff --check` — **PASS**, no output.
- Source inspection confirmed the assembler's required `signal` and `mfdfa_parameters` arguments, invalid-snapshot shuffle sanitization, the retained surrogate binding, and the protocol harness checks.
- No validation scripts or typecheck were rerun for this follow-up because no implementation file changed since the initial review. The initial review's executed results remain: 22 snapshot checks, 53 export checks, and 61 results-UI checks passed; the full typecheck had 19 errors; the three existing utility modules had zero errors.
- No new pipeline or batch implementation exists to execute, and no claim is made that the revised acceptance criteria already pass.

## 7. Recommended Action Order

1. **Amend R6 before starting Sub-feature 1:** include `signal` and `mfdfa_parameters` in the prepared value and define `analyze_signal`'s return shape.
2. **Amend R24 and acceptance criterion 7 before Sub-feature 3:** define valid/invalid shuffle-state inference and `not_applicable` handling; include same-batch pairwise duplicate-content guards.
3. **Narrow the protocol-policy wording:** preserve manual exploratory status, label old numerical fields as frozen harness/calibration settings, and include `validation/_protocol.py` plus old/new hashes in reconciliation.
4. **Then start implementation incrementally:** staged pipeline and behavior-preservation tests; hardness/schema/export; manual collection split; pure batch and safety guards; thesis/manual UI; full feasible validation.
5. Optionally, while editing R11, reuse the existing interactive widget bounds (`sampling_rate >= 1`, integer `n_surrogates >= 20`, integer seed) so invalid batch inputs are excluded by construction rather than becoming per-file failures.

## 8. Remaining Uncertainties

- No owner decision is still needed for the thesis band; the revised document records it explicitly. The only protocol uncertainty is wording/scoping of the documentation update.
- The recommended invalid-shuffle canonicalization assumes the owner does not need to remember a toggle that had no effect. If preserving that intent is desired, the schema scope must change; there is no numerical reason to do so.
- `plan.md:96-99` still says no feature is active and `feature.md` is empty. This is stale project status, not an implementation-design blocker.
