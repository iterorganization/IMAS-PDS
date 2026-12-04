# Ip mockup story (single PDS story case of ITER 105073)

This folder is the only story case of the PDS Ip story (flat-top / ramp-down of ITER 105073 with PSC exceptions and MCLS mode
changes in one closed-loop `evolutive_controller` pulse). Its present content is the state reached as "Test 12" (2026-11-24..27):
on 2026-11-27 the files of `test12_story/` were copied here with the design name `ip_story_mockup` and every generated file was
regenerated from the renamed design yaml; the former folders `test11_story/`, `test12_story/` and `test13_story/` are superseded by
this one. Later the same day the nominal segment was split in two, the premature-termination rate of 42 halved and the MCLS windows set
in pulse time (section "2026-11-27 segment split, 0.2 MA/s, MCM windows" below), then ("option A", same day) the windows were tightened
to the nominal 13.5 MA crossing, the end-of-flux segment split into 21/23 with the MCLS forced to MCM2 in 23, and the names
`termination` / `eof_termination` / `ip_termination` replaced by `premature_termination` / `prem_term_slow` / `prem_term_fast`
("termination" alone is ambiguous: the foreseen nominal ramp-down is not a premature termination; in this README "premature
termination" = the PSC-forced path, "ramp-down" = the nominal one). After run 1 of that state (job 1347093) came "step A"
(section "2026-11-27 step A" below): warm start and constants from the design run, position and gap references per segment through
the PSC, z_excursion against the PSC's own Zpl_ref, the seven-MCM table MCM0-6 (MCM5 throughout the nominal and end-of-flux
segments, MCM6 forced in 41 at 0.3 MA/s), window to 203 s. The history below (Test 9 -> Test 11 -> Test 12) is kept as the
record of what the case contains, with the names of its time.

Test 12 = Test 11 (earlier result, job 1339553) plus the four fixes of 2026-11-23:

- `z_excursion` in the hard segments 21 or 42 moves suddenly to 41 (`exception_handling.hard_sudden` with `from`,
  [psc_config/BTree.xml](psc_config/BTree.xml) line 28); in 0 it still arms the soft `z_hold` 22.
- Segment 41: Ip reference from the entry value to exactly 0 at 2 MA/s (`from_entry: true`, PSC FUNCTION
  `max(0.0, {Ipl_ref} - 2000.0)`), replacing the relative offset segment 141.
- Workflow stop-on-loss guard in `controllers/CCS/muscle_nice2control.m` (settings `magnetic_controller.stop_on_loss` 1,
  `stop_rejected_steps` 3, `stop_frozen_time` 0.1 s, `stop_frozen_tol` 1e-6 m, `stop_z_error` 0.5 m; not in this folder).
- Extended psps-dto JSON: `pds_additional.event_transitions`, `pds_additional.escalation` (named `levels` until 2026-11-24), `exit.on_events`, an Ip window for every
  MCLS mode (exporter; not in the yaml).

Run: job 1341473 (2026-11-23 23:16 to 2026-11-24 01:11), notes in the pds repository
`docs/psps/work_notes/psc12_test12_run_2026-11-24.md`, report section `docs/psps/psc_mcls_use_cases_report.html#t12`.
The run used the PSC files of this folder (then still in `test11_story/`, design name `ip_105073_psc_test12`).
Note (2026-11-24): in `mcls_table.yaml` MCM3 termination equals MCM2 rampdown_position except SCIpScaling 1 -> 2, which scales only the ShapeIp
command (disabled in both modes); the forced MCM3 in 41/42 therefore changes no actuator command (derived). The effective change at the 41 entry
is the -2 MA/s Ip reference; the earlier vertical loss than in Test 11 is attributed to it (derived), not to MCM3.
VS ż gain KZ scaled ×1.5 per MCM for 105073 (`VSKzScaling: 1.5` in `mcls_table.yaml`, `vs_kz_scaling: 1.5` in the mode library of `ip_story_mockup.yaml`; read by `controllers/CCS/mcls/mcls_load_table.m` and the psps-dto exporter): FC016 as shipped (×1) gives a growing 1.7 Hz vertical oscillation with NICE, see the study in `/scratch/users/schneim/claude_tmp/slowgrow` (2026-11-25, runs `a` and `e_kz15`).

Segment 42 from the entry value (2026-11-26): `eof_termination` is now a FUNCTION reference `max(0.0, {Ipl_ref} - 400.0)` per 1 ms PSC tick (`from_entry: true`, 0.4 MA/s as before, watchdog 30.3 s = 29.8 s from the expected entry 11.92 MA + 0.5 s; since 2026-11-27 `- 200.0`, 0.2 MA/s, watchdog 60.1 s, see below), like 41, instead of the relative hold plus offset segment 142. Reason: in run A of 2026-11-26 the 142 offset stayed active after the sudden 42 -> 41 move (a segment change resets only the PathHandler bookkeeping, `PSCSysObj.m:135-142`) and 41's FUNCTION read the offset-included previous output, so the offset was subtracted every tick (Ipl_ref 11.67 MA -> 0 in 40 ms). Regenerated `psc_config/` (BTree.xml: single RefGen action for 42, no Parallel/offset action; PS.xml: no segment 142), `ids/` and both JSONs (strict file byte-identical, extended file only the 42 action text; `parse-psps-file -v -f` Succes); RefGen file unchanged. Python replay (`predict_psc_waveform.predict`, end_of_flux at 122 s): 21 -> 42 by watchdog at 137.002 s and 42 to 0 at 0.4 MA/s, STOP at 167.303 s; 42 -> 41 by z_excursion at 140 s: 10.720 -> 10.718 MA, then 2 MA/s to 0 (the old files gave 1.2 MA per tick, down to -5.2 MA in the replay). Remaining jump: on 0 -> 22 (z_hold) -> 41 by the 22 watchdog the first 41 tick re-exposes the base value of segment 0 (the held 22 value is dropped): -9.25 kA at 127 s (hold 2 s on the nearly flat nominal), larger where the nominal falls faster.

No re-exposed segment-0 path (2026-11-27, converter `export_psc_config.build_btree`, BTree.xml only): the soft list (`ParSftEHList`) is now ticked before the nominal list (`ParSegNom` mainTask 2) and STOP is the last child of the hard list (`FallHrdEHList`), so every watchdog target is entered in the tick of the watchdog. Reason (pcssp-nightly ebf3ee0, `src/psc`): the z_hold overlay pushes the segment-0 path down the Ipl_ref stack (`SignalGenClass.m:205-214`), a hard `replace` overwrites only the top (l.189-200), a segment change resets only the PathHandler bookkeeping (`PSCSysObj.m:135-142`); a path removed by its watchdog (`PathHandler.m:144-151`) without a same-tick replacement let `RefGen.execute` emit the segment-0 value for one tick. Replay (`predict_psc_waveform`, scripts in `/scratch/users/schneim/claude_tmp/reexpose/replay/`): 0 -> 22 -> 41 by the 22 watchdog now 15.1003 -> 15.0983 MA at 127 s (before -9.25 kA; at 190 s before -445 kA, now -2 kA); z_hold active at a hard entry, 41 -> STOP by watchdog: 0 -> 0 (before one tick of +15.12 MA); all other paths unchanged. PS.xml, PSCIntConfig.xml, PSCGlobalMonConfig.xml, the RefGen file and both JSONs byte-identical (`parse-psps-file -v -f` Succes); `ids/` not regenerated (no BT content).

Renamed to `ip_story_mockup` (2026-11-27): every generated file of this folder was regenerated from
[ip_story_mockup.yaml](ip_story_mockup.yaml) (converter commands below, `--psps-dto` with and without the four `--coil-run`
arguments) and compared with the `test12_story/` files: `psc_config/`, the RefGen file, the IDS (`ids_properties/comment`)
and both JSON pairs differ only by the design name and, in the JSONs, by the deterministic UUIDs (`uuid5` of
`<name>/...`, so they follow the name).

## 2026-11-27 segment split, 0.2 MA/s, MCM windows (option A, renames)

Decisions of 2026-11-27, implemented in [ip_story_mockup.yaml](ip_story_mockup.yaml) and [mcls_table.yaml](mcls_table.yaml), every
generated file regenerated (commands below) and copied here:

1. **Segment split.** The single nominal segment `flattop_rampdown` (0, 110.717598 -> 218.054424 s) is two contiguous nominal segments.
   The Ip reference waveform is unchanged (147.7 s was already a knot); the converter chains them (`FallNomSegList`: Precondition
   `current_segment == id`, watchdog = segment duration on the PSC clock, `wd_target` = next id; `PS.xml` `ENTRY_RULE Step` on the
   contiguous waveform), the first kept segment after the cut keeps id 0, `escalation` lists both at rank 0, so `end_of_flux` -> 21,
   `ip_too_high` -> 41 and the soft `z_hold` are armed in both. The end-of-flux hard chain is split too (option A): `eof_rampdown_a`
   (21) ramps to 13.5 MA with gap control kept, `eof_rampdown_b` (23) ramps on to 11.92 MA with the MCLS forced to MCM2
   (`force_control_mode` 2), so that the PSC forces MCM2 exactly at the Ip where the nominal plan switches (per 66D9M3 the PSC may force
   an MCM); with the tight nominal windows the exception path (13.5 MA crossed at ~127 s) would otherwise stay in gap control until 155.3 s.

   | Segment | id | Designer time (s) or trajectory | PSC clock (s) | Watchdog -> target | force_control_mode |
   |---|---|---|---|---|---|
   | `flattop` (nominal) | 0 | 110.717598 -> 147.7 (DINA ramp-down start); Ipl_ref 7 knots 15.078 -> 15.064 MA | 0 (cut at 115.817598) -> 31.882402 | 31.882402 s -> 1 | 0 |
   | `rampdown` (nominal) | 1 | 147.7 -> 218.054424 (Ip = 0); 13 knots 15.064 -> 0 MA | 31.882402 -> 102.236826 | 70.354424 s -> STOP | 0 |
   | `STOP` | 99 | 218.054424; Ipl_ref 0 | 102.236826 | self-loop 5 s | hold last |
   | `z_hold` (soft, z_excursion in 0/1) | 22 | hold Ipl_ref | | 2 s -> 41 | hold last (0) |
   | `eof_rampdown_a` (hard, end_of_flux from 0/1) | 21 | 15.07 -> 13.5 MA at 0.21 MA/s, Step entry | | 7.476 s -> 23 | 0 |
   | `eof_rampdown_b` (hard) | 23 | FUNCTION `max(11920000.0, {Ipl_ref} - 210.0)` per 1 ms tick (0.21 MA/s from the entry value, expected 13.5 MA) | | 7.523809524 s (ramp_s 7.5238095238) -> 42 | 2 (MCM2 rampdown_position) |
   | `prem_term_slow` (hard, was `eof_termination`) | 42 | FUNCTION `max(0.0, {Ipl_ref} - 200.0)` (0.2 MA/s from the entry value, expected 11.92 MA) | | 60.1 s -> STOP | 3 (MCM3 premature_termination) |
   | `prem_term_fast` (hard, was `ip_termination`; ip_too_high from 0/1/21/23/42, z_excursion from 21/23/42, z_hold watchdog) | 41 | FUNCTION `max(0.0, {Ipl_ref} - 2000.0)` (2 MA/s from the entry value) | | 8.05 s -> STOP | 3 |

2. **Premature-termination rate of `prem_term_slow` (42) 0.4 -> 0.2 MA/s**: `ramp_s` 29.8 -> 59.6 (= 11.92e6 / 0.2e6), FUNCTION
   `max(0.0, {Ipl_ref} - 200.0)` per 1 ms tick, `hold_s` 0.5 unchanged, watchdog 60.1 s. Reason (Test 12 v3 analysis, 2026-11-27):
   0.4 MA/s needs about 2 kV on the CS supplies, i.e. their 2.1 kV clip (only 0.31 MA/s was achieved); 0.2 MA/s is about 48 % of that
   limit. `prem_term_fast` (41, 2 MA/s, the emergency path) is NOT changed. The converter derives the FUNCTION step as
   |to - from| / ramp_s x 1 ms, hence `ramp_s` 7.5238095238 for 23 (1.58e6 / 210e3) so that its step prints exactly 210.0.

3. **MCLS Ip and time windows** (pulse time: the PDS MCLS clock is the absolute pulse time via `mcls_time_offset`), identical in the
   per-segment `modes:` of the yaml (`flattop` lists `flattop_gaps`; `rampdown` lists both nominal modes) and in `mcls_table.yaml`
   (`time0intervals/f`, `Ip0intervals/f`, `Ipmax`, `NextEnabledModes` = the mode library `next`):

   | Mode | MCM | t window (s) | Ip window (MA) | Ipmax (MA) | NextEnabledModes | Why |
   |---|---|---|---|---|---|---|
   | `flattop_gaps` | 1 | [115.817598, 155.4] | [13.5, 16.0] | 16.0 | [1, 2] | the nominal ramp-down crosses 13.5 MA at 155.29 s (knots 150.017598 s 14.581 MA, 155.417598 s 13.473 MA) |
   | `rampdown_position` | 2 | [155.3, 218.054424] | [0, 13.6] | 16.0 | [2] (final nominal mode) | consecutive modes overlap by 0.1 s and 0.1 MA; MCM1 (first in its own NextEnabledModes) stays while its own windows hold and hands over to MCM2 once one fails and MCM2's windows hold (MCLS.m l.141-153): nominal Ip < 13.5 MA at 155.29 s, MCM2 time window from 155.3 s, so MCM1 -> MCM2 at 155.3 s (slower ramp: t > 155.4 s or Ip < 13.5 MA, whichever later), no return; also forced by the PSC in 23 |
   | `premature_termination` | 3 | [115.817598, 218.054424] | [0, 16.0] | 16.0 | [3] | in NO other mode's NextEnabledModes: a nominal design never foresees a premature stop, the mode is entered only by PSC forcing (41, 42), never by the MCLS transition logic; windows informative |

   16 MA: ITER never above 15 MA, 16 MA = margin for numerical overshoot (the PSC `ip_too_high` event is at 15.5 MA). Expected nominal
   MCLS sequence from the table (not replayed by the PSC replay, which has no MCLS): MCM1 from 115.817598 s, MCM2 from 155.3 s to the end.
   `make_mcls_psc_config.py --mcls-table` now also checks the library `next` against the table's `NextEnabledModes` (a mismatch is an error).

   psps-dto exporter (changed 2026-11-27): the windows are clipped to the segment before being written segment-relative (`t0s`/`t0f`;
   a listed mode whose t window misses the segment is skipped and recorded in `properties.unfilled`); `overlapping_modes` = the other
   modes of the segment whose clipped t window AND Ip window both intersect (mode indices = `mcm`), `overlapping_modes_priority` = the
   mode's `next`; both empty without such a double overlap. Because the CODAC parser (psps-dto 1.4.0 `FinishList`: one sup-dto array
   type, length included, per list) rejects modes of one segment with arrays of different lengths, the shorter arrays are padded with 0
   (= no mode) and the padding is recorded in `properties.unfilled`. Result here: `rampdown` carries `flattop_gaps` (t0s/t0f 0 / 7.7 s,
   overlapping_modes [2], priority [1, 2]) and `rampdown_position` (7.6 / 70.354424 s, [1], [2, 0]); the exception segments inherit
   them whole-segment; 23 carries only MCM2, 41/42 only MCM3.
   Since 2026-12-01 every mode also carries an int32 `mcm` after `name` (pulse-wide MCM number = row index in `mcls_table.yaml`,
   the mode library's `mcm`, checked against that table by the exporter); padding is -1, not 0 (changed earlier, see the exporter
   README). Both `_coilff` JSONs regenerated (only `mcm` and the conventions text changed; `parse-psps-file -v -f` Succes for both).

Regenerated 2026-11-27 (converter + `make_mcls_psc_config.py`, `--ids` in the module `IMAS-MUSCLE3/1.0.0-intel-2025b-pds`; coilff pair
with six `--coil-run` arguments, below): `psc_config/` (BTree.xml: `SubTreeSegFlattop` wd 31.882402 -> 1, `SubTreeSegRampdown` wd
70.354424 -> 99, hard list order 21, 23, 42, 41, STOP; PS.xml: nominal Ipl_ref split over the two segments at the same knots,
`force_control_mode` per segment 0 / 0 / hold / hold / 0 / 2 / 3 / 3 as in the table above; PSCIntConfig.xml and PSCGlobalMonConfig.xml
unchanged in content), the RefGen file (3 segments), `ids/` (segment events `0:flattop` 115.817598 s, `1:rampdown` 147.7 s, `99:STOP`
218.054424 s; Ip reference 19 knots unchanged), the four JSONs (`python -I -m json.tool` and `parse-psps-file -v -f`: Succes for all four;
coil-run coverage warnings `rampdown` 60.06 of 70.35 s, `prem_term_slow` 26.87 of 60.1 s, `prem_term_fast` 5.86 of 8.05 s).

Python replay (`predict_psc_waveform.predict` on the regenerated `psc_config/`, 1 ms ticks; Ipl_ref only, the replay has no MCLS):
(a) nominal 0 -> 1 at 147.702 s with a one-tick change of -208.3 A = the waveform slope (0.208 MA/s), no jump; largest one-tick
|dIp_ref| of the path 233.8 A (last knot slope); STOP at 218.058 s at 0. (b) `end_of_flux` at 119.55 s: 21 at 119.551 s (Step entry
15.109 -> 15.070 MA, -38.9 kA = the largest one-tick step of every exception path, unchanged design), 21 ends at exactly 13.5 MA, 23 by
watchdog at 127.029 s with a first tick of 13.49979 MA (-210 A, continuous), slope -0.21 MA/s, 42 at 134.554 s (11.92 -> 11.9198 MA),
slope exactly -0.2 MA/s, 0 at 194.153 s, STOP at 194.656 s. (c) `z_excursion` at 130 s inside 23: 41 at 130.001 s (12.876 -> 12.874 MA),
-2 MA/s, 0 at 136.438 s, STOP at 138.052 s; at 140 s inside 42: 41 at 140.001 s (10.831 -> 10.829 MA), 0 at 145.416 s, STOP at
148.052 s. Overlay [evolutive_controller_105073_ip_story_mockup.ymmsl](../../../overrides/evolutive_controller_105073_ip_story_mockup.ymmsl)
unchanged (window end 167.0 s): a full 0.2 MA/s premature termination entered at 134.5 s ends at about 195 s, beyond the window; the
window will be extended when the coil feedforward makes a full premature termination possible. No simulation was run for these changes.

Also updated: `docs/mcm_pds.txt` of the pds repository (PDS modes block: windows, NextEnabledModes, wording ramp-down vs premature termination).

## 2026-11-27 coil references from the PSC

The PSC now delivers the 11 CS/PF coil-current references per segment. `psc_config/PS.xml` carries a `CSPF_curr_ref`
SIGNAL_TRAJECTORY in every nominal and hard segment (11-dimensional POINTs `[CS3U, CS2U, CS1, CS2L, CS3L, PF1..PF6]` in the PCS
frame = -1 x the IMAS-sign conductor current per turn, ENTRY_RULE Step; the PSC parser `parsePSXML.m` `extractTraj` splits the value
on ',' and `trajGenClass.m:173-180` interpolates elementwise), written by the converter from the inverse runs given with
`--coil-run` (new in `export_psc_config.py`, same syntax and reader `circuit_currents` as the psps-dto exporter). The MCLS wrapper
`controllers/CCS/pcssp_controller_and_ps_mcls.slx` now reads KCURR's reference from the PSC bus field `psc_ref__CSPF_curr_ref`
through a Bus Selector `PSC_cspf_sel` (SID 2756) on `PSC/1`, feeding the Goto `CSPF_curr_ref` (logger Mux, `pcssp_VS` in:8) and
`Sum2` in:2 (-> `CSPF_curr_ref_compensated` -> KCURR `Model` in:2), in place of the From Workspace `CSPF_curr_FromWS1` (SID 2743,
the init's `timeseries(reference_current, t_ref)` of the nominal inverse run `cases/runs/inverse_convergence_105073`, 14 coils) and
`Selector2` (SID 2748, 14 -> 11), both deleted. Same decision as the force field: no Variant Source, the MCLS model requires
`psc_enabled = 1` (the init refuses `mcls_enabled = 1` otherwise); the wrapper without MCLS (`pcssp_controller_and_ps.slx`) keeps
the From Workspace reference, and the init still defines it. The builder
`controllers/CCS/mcls/model_build/build_mcls_controller_wrapper.m` was updated (same delta under `opts.force_from_psc`); the saved
model was edited by MATLAB job 1346814 (all_debug, scratch script `wire_cspf_from_psc.m`, pre-edit backup
`/scratch/users/schneim/claude_tmp/coilref_wire/pcssp_controller_and_ps_mcls.pre-edit.slx`, scratch purged after 60 days), verified
statically by unzipping and comparing the block and line lists before and after (exactly the three blocks and six lines above
change; the other changed members are metadata) and by `test_mcls_block_standalone` part 2 (diagram update OK in 38 s with this
folder's `psc_config/`, so the 11-dimensional trajectories parse in the real PSC).

Sign finding: the yaml constants `psc.references.CSPF_curr_ref` are in the IMAS sign (slice values of the case-E inverse run; the
psps-dto exporter reads them as IMAS-sign IDS waveforms and negates them on writing). Until today PS.xml wrote them unchanged, i.e.
opposite to the frame KCURR works in (`ip_sign` x IMAS = -IMAS for 105073: CS3U +18.3 kA at 115.8 s,
`muscle_controller_NICE_IMAS_iter_init.m:147-150`, `controller_input_preprocess.m:19-20`); harmless while the PSC output was not
wired. The converter now writes the constant x `IMAS_TO_PCS_CURRENT_SIGN` (= -1); the constant is only the fallback for a segment
without `--coil-run` (none in this case). Verified on the data: segment 0's first POINT is CS3U +18443 A = -1 x the design run's
-18443.2 A at 115.8176 s.

Mapping and coverage: `flattop` and `rampdown` from the design run `cases/runs/inverse_convergence_105073_design_20261122_224152` at
the design start (run time = designer time; 7 and 13 points, rampdown covered 60.06 of 70.35 s, the last value held after);
`eof_rampdown_a` (21) from the T1 run `cases/runs/inverse_convergence_105073_T1_eof_chain_psibtorax_20261123_110814` at 119.55 s (27
points); `eof_rampdown_b` (23) from T1 at 127.026 s (27 points); `prem_term_slow` (42) from T1 at 134.55 s (90 points, 26.87 of 60.1
s covered); `prem_term_fast` (41) from the T3 run
`cases/runs/inverse_convergence_105073_T3_z_exc_termination_psibtorax_20261124_011648` at 130.654 s (18 points, 5.86 of 8.05 s
covered). `z_hold` (22, soft, Ipl_ref only) and STOP carry no coil trajectory (hold last; STOP holds the last value of the segment
before it). Nothing is extrapolated.

Replay (the Python PSC replay `predict_psc_waveform` internals on this folder's `psc_config/`, 1 ms ticks, CSPF_curr_ref read per
tick; steps in A at a segment entry, order CS3U CS2U CS1 CS2L CS3L PF1 PF2 PF3 PF4 PF5 PF6): nominal 0 -> 1 at 147.702 s continuous
(0 A), largest one-tick change inside the segments 1.1 A. `end_of_flux` at 119.55 s: 21 entered at 119.551 s with +548 -33 -148 +78
+8 -169 -587 +414 -555 +736 -352 (largest 0.74 kA on PF5: design-run value vs T1-run value at 119.55 s); 21 -> 23 at 127.029 s and
23 -> 42 at 134.554 s within 1 A (same T1 trace, continuous); largest one-tick change 8.6 A; STOP at 194.656 s. `z_excursion` at 130
s inside 23 -> 41 at 130.001 s: +257 +381 +775 +269 +33 +491 +72 +393 +597 -250 -3 (largest 0.78 kA, CS1). `z_excursion` at 140 s
inside 42 -> 41 at 140.001 s: -1191 -4112 -9955 -998 -1221 -2336 -2494 -3914 -8759 +3597 +316 (largest 10 kA on CS1): the 41
trajectory is the T3 run re-timed at its design entry 130.654 s (12.74 MA), while 42 at 140 s is at 10.83 MA, so a 41 entered late
from 42 steps to the coil currents of a 12.7 MA plasma. Open point: the Ipl_ref of 41 ramps from the entry value (FUNCTION), the
coil vector cannot (no vector FUNCTION in the PSC), so either one T3-like run per expected entry or an entry-rule Linear blend (0.5
s, which would also blend force_control_mode) would be needed.

Regenerated on 2026-11-27 with the converter call of the "Regenerate" section plus the six `--coil-run` arguments and
`make_mcls_psc_config.py`: only `psc_config/PS.xml` changed (243 -> 449 lines, `xmllint --noout` OK); BTree.xml, PSCIntConfig.xml,
PSCGlobalMonConfig.xml, the RefGen file and the four JSONs are byte-identical to the previous files; the `pulse_schedule` IDS has
identical content (Ip reference, time, 3 events; the HDF5 bytes differ only internally, the files in `ids/` were kept). Converter
tests +5 (`tests/test_psc_config.py`), CI checks equal to the baseline. No simulation was run for these changes; the run is `sbatch
--chdir=<repo> --export=ALL,PDS_REPO=<repo>,VARIANT=ip_story_mockup workflows/evolutive_controller/run_psc_cases.sh` (after `mkdir
-p cases/runs/psc_logs`), to be launched on the user's go.

## 2026-11-27 step A: run to the end of the inverse data with consistent references

Decision of 2026-11-27 (after run 1, job 1347093, summary in the pds repository
`docs/psps/work_notes/ip_story_plan/results_run1/ipstory_run1_summary.txt`: the segment-0 PSC coil trajectory came from the
design run while the plant warm-started from `inverse_convergence_105073`, up to 3.7 kA apart at tick 0; the T1 coil trajectory
pulled the plasma down in MCM2 while `Zpl_ref` stayed the constant 0.5812 m; the 2 MA/s termination lost the plasma): make the
simulation able to run to the end of the available inverse data (203 s) with references that are consistent with each other and
with the plant's start state. Five items, no simulation run yet.

1. **Consistent warm start.** The overlay
   [evolutive_controller_105073_ip_story_mockup.ymmsl](../../../overrides/evolutive_controller_105073_ip_story_mockup.ymmsl) now
   sets `source.source_uri` to the design run `cases/runs/inverse_convergence_105073_design_20261122_224152/out_nice` (NICE
   inverse, 38 slices 11.118 -> 207.764 s, the same slice times as `inverse_convergence_105073` up to 202.5 s plus one; slice 20
   = 115.817598 s = the converter `--cut-at`, checked), the run that gives the segment-0 coil trajectory. The source sends the
   equilibrium only; `workflows/evolutive_controller/run_psc_cases.sh` now derives from that URI (as `run_isoflux_cases.sh`) the
   coil-current import (`nice:`) and the TORAX `core_profiles` (`torax:`, dedup'd with `dedup_core_profiles_grid.py` into
   `<case>/preprocess/trace_core_profiles`) of a per-run `config/waveforms_ff.yaml`, so equilibrium, pf_active and core_profiles
   all come from the design run; the machine description (wall, pf_passive, iron_core, pf_active geometry) stays the case's
   `preprocess/in`. The design run holds every IDS the old run provided (out_nice equilibrium + pf_active, out_torax core_profiles
   + equilibrium), so nothing is kept from `inverse_convergence_105073`. The yaml constants `psc.references` are now the design
   run's slice 20 (IMAS sign, read with `export_psps_dto.circuit_currents` and h5py): `CSPF_curr_ref` CS3U -18443.2, CS2U
   16944.5, CS1 40938.5, CS2L 12006.2, CS3L -33473.3, PF1 -17406.1, PF2 30321.6, PF3 19383.7, PF4 43677.0, PF5 5280.3, PF6
   -13646.8 A; `Rpl_ref` 6.1199 m, `Zpl_ref` 0.6144 m (current centre); new `Gaps_ref` [0.099442, 0.759239, 0.186846, 0.321582,
   0.148322, 0.196475] m (GAP03, GAP08, GAP15, GAP21, GAP25, GAP48). Window 115.817598 -> 203.0 s (`torax.t_final` /
   `nice_evo_rd.t_end` 203.0, `source.t_max` 208.0 so that the slices up to 207.764 s are received and the Simulink StopTime
   91.95 s stays beyond t_end - t_start = 87.18 s); `run_psc_cases.sh`: `RUN_TIMEOUT` 41000 s (87.2 s of plasma at ~6.5 min/s = 9.4 h
   plus the init), `#SBATCH --time=12:00:00`. Not changed: the 19 Ip knots of the yaml, which are the OLD run's NICE Ip (the
   design run's Ip at the same slices differs by up to 58 kA, 14 kA at 115.8 s; the tick-0 Ip error is 0.1 %, left as an open
   point).
2. **References per segment through the PSC.** The converter's `--coil-run` now also writes, from the same inverse run and
   slice times, the trajectories of `Rpl_ref` and `Zpl_ref` (`global_quantities.current_centre` r / z, the position the glue
   measures, `muscle_nice2control.m:91-101`) and `Gaps_ref` (6-dimensional POINTs = `boundary.gap[k].value` for the PDS gaps
   3 8 15 21 25 48 = `GAP_LIST` of the init, written by the diagnostics actor; a gap not found in a slice is interpolated from the
   found slices of that gap, warning: design run GAP25 5 slices and GAP48 2 slices, T1 GAP21/25/48, T3 GAP21/25/48), for every
   reference the design declares (`export_psc_config.run_signals`, `RUN_REFS`); segments without a run keep the constant (nominal)
   or hold (hard), z_hold and STOP hold. `PSCIntConfig.xml` declares `o:Gaps_ref` (dimension 6) and gives the scalar references
   their constant as initial value (needed by item 3). PS.xml (1087 lines): flattop 7 points, rampdown 13 (60.06 of 70.35 s),
   21 27, 23 27, 42 90 (26.87 of 60.1 s), 41 18 (5.86 of 50.83 s) for each of the four references. The MCLS wrapper
   `controllers/CCS/pcssp_controller_and_ps_mcls.slx` takes them from the PSC bus: Bus Selectors `PSC_rpl_sel` (SID 2757,
   `psc_ref__Rpl_ref`) -> Goto19 (tag Rpl_ref: From30 -> RZIp Model1 in:1, From45 -> logger Mux in:16), `PSC_zpl_sel` (2758,
   `psc_ref__Zpl_ref`) -> Goto7 (tag Zpl_ref: From9 -> Model1 in:2, From44 -> Mux in:15), `PSC_gaps_sel` (2759,
   `psc_ref__Gaps_ref`, 6) -> Assignment `PSC_gaps_asg` (2761, Y0 = Constant `PSC_gaps_zero` 2760 `zeros(N_GAPS, 1)`, indices
   `GAP_LIST`, one-based) -> Goto16 (tag Gaps_ref, 62 wide as before: From27 -> shapeIp Model2 in:10, From54 -> Selector1 ->
   logger); the From Workspace blocks R_FromWS (SID 2302), Z_FromWS (2151) and Gap_FromWS (2229) deleted. Builder
   `build_mcls_controller_wrapper.m` (`wire_refs_from_psc`, same delta under `opts.force_from_psc`); the saved model edited by
   MATLAB job 1347759 (all_debug, scratch script `wire_refs_from_psc.m`, pre-edit backup
   `/scratch/users/schneim/claude_tmp/stepA/pcssp_controller_and_ps_mcls.pre-edit.slx`), checked statically (block and line lists
   before/after) and by `test_mcls_block_standalone` (part 1 with the seven-mode table, part 2 diagram update with this folder's
   `psc_config/`). The init keeps the three From Workspace timeseries for the wrapper without MCLS. The gap references are only
   meaningful while the MCM has gap control (MCM5); in 41 (MCM6) they are logged only.
3. **z_excursion against the PSC reference.** The event is `abs({z_meas.value} - {Zpl_ref}) > 0.08 or ({glb_ps__z_excursion}
   == 1 and abs(...) > 0.04)` (yaml `events.z_excursion.reference: Zpl_ref`, the schedule output name; the constant 0.5812 is
   gone): the PSC global monitoring runs before the RefGen in a tick (`PSCClass.m:90-114`, pcssp-nightly ebf3ee0) and reads
   `{Zpl_ref}` on its blackboard (`EHGlobalMon.m:168-195`, `get_variable_pnt`), i.e. its own Zpl_ref output of the previous tick;
   at the first tick the interface initial value 0.6144 (`BBoard.m:104`, `str2double` of the `value` attribute). No Simulink and no
   glue change for the event: the PSC input bus is built by the model's MATLAB Function block `psc_input` (chart_62, inputs ip,
   Icspf, z), not by the glue, and the comparison lives in the PSC itself. The replay (events given, no monitoring) is unaffected.
   The workflow stop-on-loss guard (`muscle_nice2control.m`, `stop_z_error` 0.5 m) compared with the init's time-based design
   reference and would have stopped every exception path whose Zpl_ref leaves the design trace by > 0.5 m (the T1 current centre
   reaches -0.55 m): it now compares with the same PSC Zpl_ref of the previous tick, kept as the base variable `psc_zpl_ref` by
   `log_row.m` (column `zref_col` of the logger vector, set by the init), the init's timeseries before the first logged tick.
4. **The MCM plan in the files.** [mcls_table.yaml](mcls_table.yaml) holds the seven PDS MCMs of `docs/mcm_pds.txt` (pds
   repository) in order, row = MCM + 1: MCM0 `initiation` (VS 0, IpControlMode 0, Shape 0, SNU 1; t 0-1.8 s, Ip 0-0.6 MA),
   MCM1 `limiter_plasma` (VS 1, IpControlMode 2, Shape 1; 1.7-2.9 s, 0.5-1.6 MA), MCM2 `elongated_no_vs3` (VS 1, Ip 1, Shape 2;
   2.8-8.1 s, 1.5-2.7 MA), MCM3 `elongated_vs1_vs3` (VS 3, Ip 1, Shape 2, SCIpScaling 2; 8.0-11.0 s, 2.6-3.3 MA), MCM4
   `isoflux_xp` (VS 3, Ip 1, Shape 3, SCIpScaling 2; 10.9-20.1 s, 3.2-5.1 MA), MCM5 `flattop_gaps` (VS 3, Ip 1, Shape 4,
   SCIpScaling 2, VSKzScaling 1.5; 20.0-218.1 s, 5-16 MA), MCM6 `no_shape` (VS 3, Ip 1, Shape 0, SCIpScaling 2 as MCM5,
   VSKzScaling 1.5; -1e6..1e6 s, 0-16 MA, forced only); NextEnabledModes [0,1] [1,2] [2,3] [3,4] [4,5] [5] [6] and
   StartingMode 5 in MCM numbers: `mcls_load_table.m` adds 1 to both (the block indexes rows and reads a 0 in NextEnabledModes
   as "none", so MCM0 could not be listed otherwise); Ipmax 16 MA, VSIpScaling 1 everywhere. Changes versus the previous table:
   MCM5 SCIpScaling 1 -> 2 (shape command scaled with the measured Ip, as XPT02). Design yaml: mode library with the seven modes
   (`mcm` 0-6, `next` in MCM numbers), both nominal segments list `flattop_gaps` only (window 20-218.1 s, 5-16 MA), `forced_in`:
   `no_shape` in `prem_term_fast`; 23 and 42 force nothing any more (MCM5 throughout the end-of-flux chain, the `mode:` keys
   removed); 41 ramps at 0.3 MA/s (`ramp_s` 50.3333333333 = 15.1e6 / 0.3e6 so that the FUNCTION step prints exactly 300.0,
   `max(0.0, {Ipl_ref} - 300.0)`, watchdog 50.8333333333 s, T3 coil/position/gap trajectory covering 5.86 s of it, held after).
   `make_mcls_psc_config.py`: `mcm` >= 0, force value = row = mcm + 1 (`force_control_mode` 7 in 41, 0 elsewhere), `--mcls-table`
   checks the Name at row mcm + 1 and `next` = NextEnabledModes (both MCM numbers); the psps-dto exporter keeps the JSON mode
   indices = `mcm` (0 honoured; the CODAC parser padding 0 = "no mode" would be ambiguous for MCM0, which appears in no overlapping
   list of this case). Everything regenerated (commands below, six `--coil-run` arguments; `--ids` in the module
   `IMAS-MUSCLE3/1.0.0-intel-2025b-pds`): `psc_config/` (BTree.xml: only the 41 watchdog 8.05 -> 50.833333333; PSCGlobalMonConfig
   .xml: the z_excursion script; PSCIntConfig.xml: `o:Gaps_ref` and the initial values; PS.xml: the four references per segment),
   the RefGen file (byte-identical), `ids/` (content identical but the comment), the four JSONs (`python -I -m json.tool` and
   `parse-psps-file -v -f` with `LD_LIBRARY_PATH=<psps install>/lib64:<...>/lib`: Succes for all four; mode `flattop_gaps` in
   both nominal segments, `no_shape` in 41, the other exception segments inherit `flattop_gaps`).
   Python replay (`predict_psc_waveform` internals, every output per 1 ms tick, scratch script
   `/scratch/users/schneim/claude_tmp/stepA/replay_stepA.py`): (a) nominal 0 -> 1 at 147.702 s: Ip -0.21 kA (the slope), coils 0 A,
   R / Z / gaps 0; STOP at 218.058 s; inside the segments the largest one-tick change is 0.234 kA, 0.03 mm (Z), 0.36 mm (gaps);
   Zpl_ref follows the design current centre down through the ramp-down (0.614 m at 115.8 s, 0.587 at 150, 0.223 at 170, -0.184 at
   190, -0.63 at 207.8). (b) `end_of_flux` at 119.55 s: 21 at 119.551 s with Ip 15.109 -> 15.070 MA (-38.9 kA, unchanged design),
   coils max 736 A (PF5), R -1.3 mm, Z +3.3 mm, gaps max 10.2 mm (design-run vs T1-run values at 119.55 s: the 21 entry is
   continuous to the centimetre); 21 -> 23 at 127.029 s and 23 -> 42 at 134.554 s within 1 A / 0.1 mm (same T1 trace); 42 to 0 at
   0.2 MA/s, STOP at 194.656 s; Zpl_ref -0.197 m at 150 s and -0.549 m held from 161.4 s (end of the T1 run). (c) `z_excursion` at
   130 s in 23 -> 41 at 130.001 s: coils max 775 A, R +6.4 mm, Z -21.4 mm, gaps max 50 mm, force 0 -> 7, 0 at 180.3 s, STOP at
   180.836 s; at 140 s in 42 -> 41: coils max 9955 A (CS1), Z +234 mm, gaps max 507 mm (the T3 trajectory re-timed at its design
   entry 130.654 s, 12.74 MA, as before: open point unchanged); z_hold at 125 s in 0 -> 41 by its watchdog at 127.001 s: coils
   7704 A, Z -211 mm. In 41 the shape is off (MCM6), so the gap steps are inert and the Z step only affects the logged reference
   and the (now inactive) z_excursion flag.
5. **This section**, the Files, Regenerate and How-to-run sections below. `docs/mcm_pds.txt` of the pds repository already
   states these field values (MCM6 SCIpScaling, not stated there, is 2 here).

**Run 2 (job 1347762) failed:** run dir `cases/runs/evolutive_controller_105073_ip_story_mockup_20261127_192639`, dead 1.5 min
after start, `nice_evo_rd` exit -11 at its first EvolRDOneTimeStep ("FindA valid=0, psiA=-1e+38"). Cause: the actor's init is a
from-scratch static inverse on the warm-start slice (`algoStartFromScratch 1` in the base `config_nice.xml`;
`niceConstructAndDirP1afterP1InvForRD`, `local_installs/nice/src/nice_imas.cc`), not a warm start from the stored psi (`out_nice`
carries `ggd` psi but no `grids_ggd`, which NICE's `InitDirectAndInverseFrom2DPsi` needs). With the design run's slice 20 the
2-iteration direct warm-up (`iterMaxDirInitInv 2`) sent the SQP into the divertor basin: axis at (5.56, -4.53) m, lambda 1.2e5,
cost 3.2, no strike points; the "second inverse with psib desired" stayed there (psib 47.7 vs 1.26 desired), the direct P1 returned
NaN and the first evolutive step segfaulted. Both data sets (design run and `inverse_convergence_105073`) have the same structure at
slice 20 (no profiles_2d, ggd psi on 7340 nodes, 62 gaps, 14 coils, DD 4.1.1); the old run's slice merely landed in the plasma
basin (job 1347093: lambda 1.0, cost 1.7e-3). Fix: the case's own NICE XML `config_nice.xml` (removed 2026-12-03) = the base file with
`iterMaxDirInitInv 2 -> 20`, selected by `nice_evo_rd.xml_path` in the overlay; nothing else changed (warm start, references,
constants and the generated files stay the design run's, no regeneration). Smoke test job 1347831 (all_debug, `SHORT_WINDOW=1`, run
dir `cases/runs/evolutive_controller_105073_ip_story_mockup_smoke_20261127_232543`): init inverse converged in the plasma basin
(lambda 1.00001, cost 1.5e-3, strike points found, relresidpsib 3.6e-3, no second inverse) and the evolution started. Run 3: job
1347832 (submitted 2026-11-27 after the smoke test).

**Warm start from the stored psi (2026-11-29, replaces the run 2 fix).** SUPERSEDED 2026-12-03 by the workflow's own init
inverse (next paragraph); the case XML `config_nice.xml`, `warm_start_inverse.ymmsl`, `warm_start_entry.py` and
`make_psc_workflow.py --warm-start` named here were removed then. `config_nice.xml` now has
`algoStartFromScratch 0`, `algoStartPsiFromInData 1` and `iterMaxDirInitInv 2`: the init inverse of `nice_evo_rd`
(`niceConstructAndDirP1afterP1InvForRD` calls `InitDirectAndInverseFrom2DPsi`, `local_installs/nice/src/nice_imas.cc`) starts from
the warm-start slice's psi. That psi has to come with `grids_ggd` on the evolutive mesh: the inverse run's `out_nice` has none
(NICE writes `grids_ggd` only in the first output of a process, `save_grids_ggd_is_done`), and its mesh is coarser (7340 vs 10776
nodes), which `Solver::UpdatePsiWithMeshInterpolation` does not interpolate ("Psi does not have the correct size", psi = 0, smoke
job 1348941). So [run_psc_cases.sh](../../../../workflows/evolutive_controller/run_psc_cases.sh) (variant `ip_story_mockup`)
first solves the slice `source.t_min` (115.817598 s) once more with a single-slice NICE inverse,
`warm_start_inverse.ymmsl` (~30 s in the job): the design run's
forward pass (its TORAX equilibrium and core_profiles, boundary outline of its source, its waveforms, psi_anchor, NICE, diagnostics),
with the design run's NICE XML in which
`warm_start_entry.py` `prepare` copies the mesh keys
(`*Zone*`, `*TriangleArea`) of this case's XML and sets `always_save_grids_ggd 1`, so the meshes cannot drift apart.
`warm_start_entry.py entry` then writes `<case>/preprocess/warm_start/entry`: the single slice with its `grids_ggd` (no Delaunay
meshes, no `add_grids_ggd.py`) and the design run's pf_active with the coil currents at that time replaced by the inverse's (at most
59 A per turn apart, PF5). Only `nice_evo_rd.equilibrium_f_init` reads that entry, through a second source component
`warm_start` ([make_psc_workflow.py](../../../../workflows/evolutive_controller/make_psc_workflow.py) `--warm-start`); the
waveform_editor, TORAX and the controller still get the design run's trace from `source.source_uri`, because they use its later
slices: the waveform_editor exports every IDS on the received equilibrium's time base, TORAX sizes its window from it, and the
controller init builds its reference time series (Ip, R/Z, gaps, X-point, coil currents) and StopTime from all slices. The
waveform_editor's import `nice` (coil currents) points at the entry. Check: the repository step reproduces the scratch single-slice inverse of the
same day bit for bit (equilibrium and pf_active). Smoke test job 1349288 (all_debug, 0.2 s window, scratch run dir
`/scratch/users/schneim/claude_tmp/warm1/run_20261129_220230`): psi loaded by `InitDirectAndInverseFrom2DPsi`, no size error,
initial lambda 0.99993, first SQP valid, relresidpsib 5.8e-4, 202 NICE outputs (init + 201 steps), controller "Start closed
loop", rc 0. First output against the design slice: Ip -15.0640 vs -15.0639 MA, psi_b -7.928 vs -7.916 Wb, coils within 65 A
(PF5), gaps GAP03/08/15/21/25/48 within 1.8 mm.

**Init inverse inside the run (2026-12-03, replaces the warm start).** SUPERSEDED 2026-12-04 (next paragraph). Every evolutive_controller run now starts
`nice_evo_rd` from a single-slice NICE inverse of its first slice, solved inside the same simulation on the mesh of
`nice_evo_rd` (`init_slice` -> `nice_init` -> `nice_evo_rd` f_init, `workflows/evolutive_controller/README.md`, "Start
of nice_evo_rd"); `run_psc_cases.sh` no longer prepares anything for it and this case uses the base `config_nice.xml`
(`algoStartFromScratch 0`, `algoStartPsiFromInData 1`, `iterMaxDirInitInv 2`). Differences from the warm start: the init
inverse solves the design run's NICE slice 115.818 s as the waveform_editor passes it (not the design run's TORAX forward
pass with psi_anchor), and only `nice_evo_rd` gets its coil currents; the controller's coil-current references stay the
design run's. With 2 direct warm-up iterations this cold inverse landed in the divertor basin again (job 1356944:
lambda 1.2e5, psib 47.7 vs 1.26, evo_rd direct NaN, exit -11), so the workflow sets `nice_init.iterMaxDirInitInv: 20`.
Smoke test job 1356949 (all_debug, `SHORT_WINDOW=1`, run dir
`cases/runs/evolutive_controller_105073_ip_story_mockup_smoke_20261203_162523` of the branch worktree): init inverse in the
plasma basin (lambda 1.00001, psib 1.2605 vs 1.2598 desired), psi loaded by `InitDirectAndInverseFrom2DPsi` (no size
error), first SQP valid (relresidpsib 1.6e-8), 202 NICE outputs, "Start closed loop", every instance exit 0. First output
against the design slice: Ip -15.0640 vs -15.0639 MA, psi_b -7.935 vs -7.916 Wb, axis 1.1 / 1.5 cm, CS/PF coils within
208 A (CS3L), VS3 257 A, controlled gaps GAP03/08/15/21/25/48 within 2.7 mm.

**Cold initial inverse of nice_evo_rd with abserrIg 3e4 (2026-12-04, replaces the init inverse).** `nice_init`,
`init_slice` and the 2026-12-03 XML switches were removed: `nice_evo_rd` starts with its own cold initial inverse on the
first slice (base `config_nice.xml`: `algoStartFromScratch 1`, `algoStartPsiFromInData 0`, `iterMaxDirInitInv 2`) with
`abserrIg 3e4` (was 3e5), the coil-current error bar of that static inverse; 3e5 let the cold init fall into the divertor
basin. Smoke tests without `nice_init` (jobs 1358221 for this case, 1358222 for `evolutive_controller_105073`) agree with
the runs with it to 2-4 A on the coils and 0.1 mm on the gaps; the rebuilt cases (jobs 1358430, 1358431) reproduce them
exactly (evo_rd axis after the init inverse (6.291, 0.627) m, plasma basin).

## 2026-11-29 realistic end of flux

SUPERSEDED on 2026-11-30 (next section). `events.end_of_flux` fired on `cs_margin = min(45e3 - abs(Icspf(1:5)))` < 900 A,
release 1100 A, latch (was 4.5 / 4.7 kA, early on purpose); the 45 kA limit was a literal inside the MATLAB Function `psc_input`.
Regenerated then: PSCGlobalMonConfig.xml (script and comment) and the `glb_ps__end_of_flux` description changed, PS.xml, BTree.xml,
the RefGen file, the strict JSONs and the IDS content identical, the extended JSONs only in threshold / release.

`cs_margin` of the design run (`inverse_convergence_105073_design_20261122_224152` out_nice pf_active, per turn, 0 rejected
slices; CS1U = CS1L): 4.06 kA at 115.8 s, 3.92 at 121.2, 3.18 at 126.3, 3.04 at 131.7, 2.84 at 136.8, 2.54 kA at 142.2 s
(minimum, always CS1), 3.23 kA at 150.0 s, then rising with the ramp-down. It never reaches 0.9 kA: in the nominal plan
end_of_flux does not fire before the ramp-down start at 147.7 s (Python replay with this trace: flattop -> rampdown at
147.702 s, STOP at 218.058 s, no end-of-flux chain). Extrapolated at the 115.8-142.2 s mean rate (58 A/s, derived) a flat top
held at 15 MA would reach 0.9 kA near 170 s. In the closed loop the margin follows the plant, not the design run (run E started
from 5.27 kA). Scratch script `/scratch/users/schneim/claude_tmp/flattop_tests/csmargin_replay.py`.

## 2026-11-30 signed CS current, one global 42 kA end-of-flux threshold

Decision: the end-of-flux test reads the signed CS current in the direction of the flux swing against one global threshold
of 42 kA, a Session-Leader parameter of the pulse schedule (global only: monitoring is global in the PSC design, IDM 9C442J);
no limit or threshold remains in a Simulink block.

- Frame: the PSC input is in the PCS frame, I_PCS = -I_IMAS (`controllers/CCS/controller_input_preprocess.m:19-20`,
  `Icspf = ip_sign * [...]`, `ip_sign = sign(Ip_IMAS)` = -1 for 105073, `muscle_controller_NICE_IMAS_iter_init.m:144`; CS1 = mean
  of CS1U and CS1L). The CS premagnetisation (-20/-30/-40 kA IMAS depending on the initiation scenario; DINA 105073 CS1
  -39.97 kA at t = 0) is +20/+30/+40 kA in the PCS frame; the flux swing drives CS1 toward +45 kA IMAS = -45 kA PCS. An |I| test
  would mix the two sides, hence a signed test. Checked in the flat-top run
  `cases/runs/evolutive_controller_105073_flattop_mcm5_20261129_184544`: at 130 s NICE pf_active CS1U = CS1L = +43.738 kA (IMAS)
  and the KCURR measurement in `simulink_log.csv` (`KCURR_actual_ref_3 - KCURR_CSPF_ctrl_e_3`) = -43.738 kA.
- Model (Simulink edit, unavoidable: the PSC input bus is assembled in this block): MATLAB Function `psc_input` (chart 62 of
  `controllers/CCS/pcssp_controller_and_ps_mcls.slx`, chart 44 of `controllers/CCS/pcssp_controller_and_ps.slx`, input `Icspf` =
  From `CSPF_current` = output 1 of the preprocessing block) now writes two physical signals, `cs_current_min = min(Icspf(1:5))`
  and `cs_current_max = max(Icspf(1:5))` (A per turn, PCS frame, quality kGood, activity kRunning) instead of `cs_margin`; the
  rest of both .slx files is byte-identical. The bus `PSC_In_Bus` is built at init from `PSCIntConfig.xml`
  (`controllers/CCS/psc_setup_block.m`), so every PSC configuration used with these models must declare both inputs.
- Story: `end_of_flux` = `cs_current_min < -42000` A (PCS frame), release -41800 A (0.2 kA hysteresis), latch, no debounce.
  The extreme is CS1 in the story (design run and flat-top run). Generated script (PSCGlobalMonConfig.xml):
  `{cs_current_min.value} < -42000.0 or ({glb_ps__end_of_flux} == 1 and {cs_current_min.value} < -41800.0) or {glb_ps__end_of_flux} == 1`;
  extended psps-dto JSONs: event `end_of_flux`, signal `cs_current_min`, test `<`, threshold -42000.0 A, release_threshold
  -41800.0 A. PS.xml has no threshold. `cs_current_max` is declared for symmetry (a coil swinging the other way, e.g. CS3L,
  positive in the PCS frame) and used by no event.
- 42 kA: the design inverse run's CS1 peaks at 42.46 kA (142.2 s) and decreases in the ramp-down; on the flat top the closed loop
  runs 2-2.8 kA above the CS references, so 42 kA keeps the measured current below the 45 kA limit. Consequences (offline, NICE
  pf_active, signed test): the design-run trace crosses -42 kA PCS between the slices 131.7 s (41.96 kA) and 136.8 s (42.16 kA),
  about 132.8 s (linear), and comes back above -41.8 kA at 150.0 s; in the closed-loop flat-top run above, the new test fires at
  120.94 s (CS1), the old `cs_margin < 900` at 132.565 s.
- Regenerated as in "Regenerate" (scratch copy of `regen_story.sh` with the six `--coil-run`): PSCIntConfig.xml (inputs and the
  `glb_ps__end_of_flux` description), PSCGlobalMonConfig.xml (script and comment) and the two extended JSONs (signal, threshold,
  release, description) changed; PS.xml, BTree.xml, the RefGen file, the two strict JSONs identical; the IDS identical in content
  (h5diff 0 differences, files not replaced); `parse-psps-file -v -f` Succes for the four JSONs.
- Not updated and incompatible with the new block (they declare `cs_margin`): the untracked `../test11_story`, `../test12_story`,
  `../test13_story`, `../mytest12`. `../flattop_tests` was regenerated with the same signal and threshold (monitored only).
- Smoke (Slurm all_debug job 1350497, 2026-11-30, scratch copy of the SHORT_WINDOW=1 warm-start case, run dir
  `/scratch/users/schneim/claude_tmp/cs_eof/run_20261130_095314`): the modified model initialised with this psc_config ("PSC
  configured", no "Invalid structure field"), "Start closed loop", 202 controller ticks 115.818-116.019 s, segment 0, no event
  (CS1 -41.02 kA PCS at the end), muscle_manager rc 0.

## Files

| File | What | Source or generated |
|---|---|---|
| [ip_story_mockup.yaml](ip_story_mockup.yaml) | design file: Ip waveform, segments, events, exception handling, mode library (`forced_in` = forced MCLS modes, read by `make_mcls_psc_config.py --design` and by the psps-dto exporter) | source (edited by hand): PSC configuration |
| [psc_config/](psc_config/) | PS.xml, BTree.xml, PSCGlobalMonConfig.xml, PSCIntConfig.xml with the `force_control_mode` output; since 2026-11-27 PS.xml carries the per-segment `CSPF_curr_ref` (PCS frame) and, since step A, `Rpl_ref`, `Zpl_ref`, `Gaps_ref` trajectories of the `--coil-run` inverse runs; the z_excursion script reads `{Zpl_ref}` | generated (converter + `make_mcls_psc_config.py`, below); differ from the files of the run of job 1347093 by the z_excursion script, the Gaps_ref output and the initial values (PSCIntConfig), the position/gap trajectories, the 41 rate/watchdog and force 7, the force 0 in 23/42 (step A) |
| [ip_story_mockup_refgen.xml](ip_story_mockup_refgen.xml) | RefGen schedule export of the same design | generated (converter `--refgen`) |
| [ids/](ids/) | `pulse_schedule` IDS of the design (HDF5, DD 4.0.0: nominal Ip reference 115.817598 -> 218.054424 s, segment events 0, 1 and 99) | generated (converter `--ids`, 2026-11-27, after the split) |
| [mcls_table.yaml](mcls_table.yaml) | MCLS mode table (completed at run time by `controllers/CCS/mcls/mcls_load_table.m`): the seven PDS MCMs 0-6, row = MCM + 1, StartingMode / NextEnabledModes in MCM numbers (loader adds 1) | source (edited by hand): executed MCLS table; step A (2026-11-27) seven modes, start MCM5 (the run of job 1347093 read the three-mode table flattop_gaps / rampdown_position / premature_termination) |
| [ip_story_mockup_psps_dto_coilff.json](ip_story_mockup_psps_dto_coilff.json), [ip_story_mockup_psps_dto_extended_coilff.json](ip_story_mockup_psps_dto_extended_coilff.json) | psps-dto export with coil-current feedforward; not read by the run | generated 2026-11-27 after the splits (converter `--psps-dto` plus six `--coil-run` arguments, see below; coil currents from the `--coil-run` inverse runs); `parse-psps-file -v -f` Succes for both; regenerated 2026-11-30 (Rpl/Zpl and gaps from PS.xml); the psps-dto exports without coil currents were removed on 2026-11-30 (user decision) |
| [ip_story_mockup_nominal_ip.csv](ip_story_mockup_nominal_ip.csv) | nominal Ip | copy |
| [cases/overrides/evolutive_controller_105073_ip_story_mockup.ymmsl](../../../overrides/evolutive_controller_105073_ip_story_mockup.ymmsl) | case settings (warm start from the design run, window 115.817598 -> 203.0 s, PSC, MCLS, shape control, stop-on-loss guard, nice_evo_rd.xml_path) | source (edited by hand): run settings |
| `--cut-at 115.817598` (converter argument) | PSC clock 0 = designer time 115.817598 s | source (command line, below) |

## Regenerate (from the repository root)

```
python preprocessing/psps/ip_waveform_export/ip_waveform_export.py --yaml cases/input/psc/ip_story_mockup/ip_story_mockup.yaml \
    --out-dir <dir> --cut-at 115.817598 --psc-config --refgen --ids
python preprocessing/psps/make_mcls_psc_config.py <dir>/psc_config_ip_story_mockup <dir>/psc_config \
    --design cases/input/psc/ip_story_mockup/ip_story_mockup.yaml --mcls-table cases/input/psc/ip_story_mockup/mcls_table.yaml
```

Since 2026-11-27 the first command also takes the six `--coil-run` arguments listed below (they feed `--psc-config` as well as
`--psps-dto`; without them PS.xml falls back to the constants `CSPF_curr_ref`, `Rpl_ref`, `Zpl_ref`, `Gaps_ref`; `--psc-config` with
them needs imas-python too, reader `run_signals`). The `parse-psps-file` check needs `LD_LIBRARY_PATH=<psps install>/lib64:<psps
install>/lib` (the psps-dto shared library).

then copy `<dir>/psc_config/`, `<dir>/ip_story_mockup_refgen.xml` and `<dir>/ids/` to `cases/input/psc/ip_story_mockup/`
(`--ids` needs imas-python, e.g. the module `IMAS-MUSCLE3/1.0.0-intel-2025b-pds`). The forced MCLS modes come from the design
yaml's mode library `forced_in` (value = the mode's `mcm`, checked against its position in `mcls_table.yaml` by `--mcls-table`),
the same field the psps-dto exporter writes into the JSON (changed 2026-11-24; regenerated PSC files byte-identical). Checked on
2026-11-27: psc_config/ and the RefGen file come out identical to the files here.

psps-dto (only with coil currents since 2026-11-30): the same call plus `--psps-dto` and the six `--coil-run` arguments; it
writes `<dir>/ip_story_mockup_psps_dto.json` and `<dir>/ip_story_mockup_psps_dto_extended.json`, copied here as
`ip_story_mockup_psps_dto_coilff.json` / `ip_story_mockup_psps_dto_extended_coilff.json` (formerly four `--coil-run` arguments, as in the pds
repository script `docs/psps/work_notes/test11_story_results/json_make_test12_dto_coilff.sh [<out dir>]` (written for the
`test12_story/` names and the single segments; since 2026-11-27 the six arguments are `--coil-run flattop=<design run>`,
`--coil-run rampdown=<design run>` (`<design run>` = `cases/runs/inverse_convergence_105073_design_20261122_224152`, was
`flattop_rampdown=`), `--coil-run eof_rampdown_a=<T1 run>@119.55`, `--coil-run eof_rampdown_b=<T1 run>@127.026` (= 119.55 + 7.476, was
`eof_rampdown=<T1 run>@119.55`), `--coil-run prem_term_slow=<T1 run>@134.55` (was `eof_termination=`) with `<T1 run>` =
`cases/runs/inverse_convergence_105073_T1_eof_chain_psibtorax_20261123_110814`, and `--coil-run prem_term_fast=cases/runs/inverse_convergence_105073_T3_z_exc_termination_psibtorax_20261124_011648@130.654`
(was `ip_termination=`)). Segment 41 in these files: Ip written
from the T3 entry value 12.7367 MA (prescribed Ip knot of T3 at 130.654 s, from_entry; an earlier 12.6035 MA, interpolated from the NICE slices across the Ip kink, is SUPERSEDED) to 0 at 0.3 MA/s in 42.46 s, held to the watchdog, segment length 50.83 s (values of the extended JSON, 2026-11-30), coil currents of T3 only up to 5.86 s of the segment; details in
`README_json.md` of that folder.
Gaps (2026-11-30): `shape_control.4.gaps` gap01..gap06 of the four JSONs = the PS.xml `Gaps_ref` of each segment (the
`--coil-run` trajectories in the `_coilff` files, equal to PS.xml at float32 precision in all six run segments; the constant
`psc.references.Gaps_ref` in the files without `--coil-run`; z_hold and STOP placeholders, PS.xml holds there), no longer the
pulse_schedule gaps; the six `shape_control.4.gaps[i]` unfilled entries are gone (`parse-psps-file -v -f`: Succes for all four).
Rpl/Zpl and coilff only (2026-11-30): `shape_control.1` rcentroid / zcentroid = the PS.xml `Rpl_ref` / `Zpl_ref` of each segment
(m, current centre of the inverse run's equilibrium, machine R/Z as IMAS writes it, no sign change; equal to PS.xml at float32 in
the six run segments; z_hold placeholders), no longer the constant `psc.references`; their unfilled entries are gone. The two
psps-dto files without coil currents were deleted; the `_coilff` pair was regenerated (`parse-psps-file -v -f` Succes for both,
psc_config/ and the RefGen file identical). Known difference (SUPERSEDED the same day, next paragraph): `waveforms_by_circuit`
held the run currents reduced by `reduce_pwl` (up to 0.23 kA from the PS.xml `CSPF_curr_ref` POINTs, which keep every run slice).
Coil currents aligned with PS.xml (2026-11-30, user decision): `waveforms_by_circuit` (cs3u ... pf4; extended file also pf5/pf6)
= per segment the PS.xml `CSPF_curr_ref` POINTs (PCS frame, conductor current in A, every run slice; the constant
`psc.references.CSPF_curr_ref` in a nominal segment without run; z_hold and STOP placeholders, PS.xml holds there); `reduce_pwl`
removed. Knots per segment now PS.xml = JSON: flattop 7, rampdown 13, eof_rampdown_a 27, eof_rampdown_b 27, prem_term_slow 90,
prem_term_fast 18 (before: 6, 9, 10, 5, 5, 8 for cs1). Regenerated with the six `--coil-run`: equal to PS.xml at float32 for every
circuit, Rpl/Zpl and gap in all six run segments; `parse-psps-file -v -f` Succes for both; psc_config/ and the RefGen file
byte-identical; `pds_additional.coil_current_runs` lost its `max_error_rule` and per-circuit `circuits` statistics.

Renamed 2026-11-24: the PDS "priority levels" (`exception_handling.levels`) are now `exception_handling.escalation`
(PDS design rank 0 nominal ... 4 STOP; an event only moves to a higher escalation), to keep them apart from the PSC
priority = branch order of the reactive Fallback in BTree.xml. The converter still accepts `levels` as a deprecated alias.
Regenerated: PS.xml, PSCIntConfig.xml, PSCGlobalMonConfig.xml, the RefGen file and the strict JSON identical; BTree.xml
and the IDS comment differ only in text; the extended JSON only in the key `pds_additional.escalation` (members
`{segment, escalation}`) and the conventions text (parse-psps-file -v: Succes for both JSONs).
Escalation rule (`export_psc_config.event_moves`): a soft overlay (z_hold, rank 1) is entered only from a segment of strictly
lower rank, so a nominal segment given rank 1 (= z_hold's rank) blocks z_hold there; for a segment with no armed event the rank
has no other effect (full_ip_story_mockup uses this for its nominal segments without z_excursion).

Every threshold, rate, window and watchdog time is ours (PDS study values), not an ITER operational value.

## How to run (from the pds-student root)

The controller model with the MCLS (`controllers/CCS/pcssp_controller_and_ps_mcls.slx`, build:
`controllers/CCS/mcls/model_build/build_mcls_controller.sh`) and the design run named by the overlay's `source.source_uri`
(`cases/runs/inverse_convergence_105073_design_20261122_224152`, out_nice and out_torax) must exist.

```bash
mkdir -p cases/runs/psc_logs
DRY_RUN=1 VARIANT=ip_story_mockup bash workflows/evolutive_controller/run_psc_cases.sh
sbatch --partition=all --time=12:00:00 --nodes=1 --ntasks=1 --cpus-per-task=24 --mem=96G --chdir=$PWD \
    --export=ALL,PDS_REPO=$PWD,VARIANT=ip_story_mockup,PSC_INIT_LOCK=$PWD/cases/runs/psc5_init.lockdir \
    workflows/evolutive_controller/run_psc_cases.sh
```

`RUN_TIMEOUT` defaults to 41000 s for this variant (step A window of 87.2 s of plasma). The run of job 1341473 was launched from a scratch copy of the
repository with the same settings, but with `controllers/CCS/controller_input_preprocess.m` and
`controllers/CCS/muscle_controller_NICE_IMAS_iter_init.m` at 093bf3d (old VS3 current reading). This repository has the
VS3 polarity change of 3203a01, so a run from here does not reproduce job 1341473 exactly. The stop-on-loss settings are
explicit in the overlay with the values the run took from the code defaults (`controllers/CCS/muscle_nice2control.m:71-72`).
