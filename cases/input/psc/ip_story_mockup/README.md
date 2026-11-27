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
termination" = the PSC-forced path, "ramp-down" = the nominal one). The history below (Test 9 -> Test 11 -> Test 12) is kept as the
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

## Files

| File | What | Source or generated |
|---|---|---|
| [ip_story_mockup.yaml](ip_story_mockup.yaml) | design file: Ip waveform, segments, events, exception handling, mode library (`forced_in` = forced MCLS modes, read by `make_mcls_psc_config.py --design` and by the psps-dto exporter) | source (edited by hand): PSC configuration |
| [psc_config/](psc_config/) | PS.xml, BTree.xml, PSCGlobalMonConfig.xml, PSCIntConfig.xml with the `force_control_mode` output | generated (converter + `make_mcls_psc_config.py`, below); differ from the files of the run of job 1341473 by the name, the escalation wording in comments (2026-11-24), the segment 42 FUNCTION reference (2026-11-26), the BTree.xml tick order, the segment splits 0/1 and 21/23, 0.2 MA/s and the renames (2026-11-27), see above |
| [ip_story_mockup_refgen.xml](ip_story_mockup_refgen.xml) | RefGen schedule export of the same design | generated (converter `--refgen`) |
| [ids/](ids/) | `pulse_schedule` IDS of the design (HDF5, DD 4.0.0: nominal Ip reference 115.817598 -> 218.054424 s, segment events 0, 1 and 99) | generated (converter `--ids`, 2026-11-27, after the split) |
| [mcls_table.yaml](mcls_table.yaml) | MCLS mode table (completed at run time by `controllers/CCS/mcls/mcls_load_table.m`) | source (edited by hand): executed MCLS table; option A windows in pulse time and MCM3 `premature_termination` since 2026-11-27 (the run of job 1341473 read the wide windows and the name `termination`) |
| [ip_story_mockup_psps_dto.json](ip_story_mockup_psps_dto.json), [ip_story_mockup_psps_dto_extended.json](ip_story_mockup_psps_dto_extended.json) | psps-dto export without coil currents (strict: only what the psps-dto/v1.0 format holds; extended: the strict content plus the PDS extensions); not read by the run | generated 2026-11-27 after the split (converter `--psps-dto`); `parse-psps-file -v -f` Succes for both |
| [ip_story_mockup_psps_dto_coilff.json](ip_story_mockup_psps_dto_coilff.json), [ip_story_mockup_psps_dto_extended_coilff.json](ip_story_mockup_psps_dto_extended_coilff.json) | psps-dto export with coil-current feedforward; not read by the run | generated 2026-11-27 after the splits (converter `--psps-dto` plus six `--coil-run` arguments, see below; coil currents from the `--coil-run` inverse runs); `parse-psps-file -v -f` Succes for both |
| [ip_story_mockup_nominal_ip.csv](ip_story_mockup_nominal_ip.csv) | nominal Ip | copy |
| [cases/overrides/evolutive_controller_105073_ip_story_mockup.ymmsl](../../../overrides/evolutive_controller_105073_ip_story_mockup.ymmsl) | case settings (window 115.817598 -> 167.0 s, PSC, MCLS, shape control, stop-on-loss guard) | source (edited by hand): run settings |
| `--cut-at 115.817598` (converter argument) | PSC clock 0 = designer time 115.817598 s | source (command line, below) |

## Regenerate (from the repository root)

```
python preprocessing/psps/ip_waveform_export/ip_waveform_export.py --yaml cases/input/psc/ip_story_mockup/ip_story_mockup.yaml \
    --out-dir <dir> --cut-at 115.817598 --psc-config --refgen --ids
python preprocessing/psps/make_mcls_psc_config.py <dir>/psc_config_ip_story_mockup <dir>/psc_config \
    --design cases/input/psc/ip_story_mockup/ip_story_mockup.yaml --mcls-table cases/input/psc/ip_story_mockup/mcls_table.yaml
```

then copy `<dir>/psc_config/`, `<dir>/ip_story_mockup_refgen.xml` and `<dir>/ids/` to `cases/input/psc/ip_story_mockup/`
(`--ids` needs imas-python, e.g. the module `IMAS-MUSCLE3/1.0.0-intel-2025b-pds`). The forced MCLS modes come from the design
yaml's mode library `forced_in` (value = the mode's `mcm`, checked against its position in `mcls_table.yaml` by `--mcls-table`),
the same field the psps-dto exporter writes into the JSON (changed 2026-11-24; regenerated PSC files byte-identical). Checked on
2026-11-27: psc_config/ and the RefGen file come out identical to the files here.

psps-dto without coil currents: the same converter call with `--psps-dto` (files `ip_story_mockup_psps_dto.json` and
`ip_story_mockup_psps_dto_extended.json` in `<dir>`). psps-dto with coil currents (strict + extended, copied here as
`*_psps_dto_coilff.json` / `*_psps_dto_extended_coilff.json`): the same call plus four `--coil-run` arguments, as in the pds
repository script `docs/psps/work_notes/test11_story_results/json_make_test12_dto_coilff.sh [<out dir>]` (written for the
`test12_story/` names and the single segments; since 2026-11-27 the six arguments are `--coil-run flattop=<design run>`,
`--coil-run rampdown=<design run>` (`<design run>` = `cases/runs/inverse_convergence_105073_design_20261122_224152`, was
`flattop_rampdown=`), `--coil-run eof_rampdown_a=<T1 run>@119.55`, `--coil-run eof_rampdown_b=<T1 run>@127.026` (= 119.55 + 7.476, was
`eof_rampdown=<T1 run>@119.55`), `--coil-run prem_term_slow=<T1 run>@134.55` (was `eof_termination=`) with `<T1 run>` =
`cases/runs/inverse_convergence_105073_T1_eof_chain_psibtorax_20261123_110814`, and `--coil-run prem_term_fast=cases/runs/inverse_convergence_105073_T3_z_exc_termination_psibtorax_20261124_011648@130.654`
(was `ip_termination=`)). Segment 41 in these files: Ip written
from the T3 entry value 12.7367 MA (prescribed Ip knot of T3 at 130.654 s, from_entry; an earlier 12.6035 MA, interpolated from the NICE slices across the Ip kink, is SUPERSEDED) to 0 at 2 MA/s (6.37 s), held to 8.05 s, coil currents of T3 only up to 5.86 of 8.05 s; details in
`README_json.md` of that folder.

Renamed 2026-11-24: the PDS "priority levels" (`exception_handling.levels`) are now `exception_handling.escalation`
(PDS design rank 0 nominal ... 4 STOP; an event only moves to a higher escalation), to keep them apart from the PSC
priority = branch order of the reactive Fallback in BTree.xml. The converter still accepts `levels` as a deprecated alias.
Regenerated: PS.xml, PSCIntConfig.xml, PSCGlobalMonConfig.xml, the RefGen file and the strict JSON identical; BTree.xml
and the IDS comment differ only in text; the extended JSON only in the key `pds_additional.escalation` (members
`{segment, escalation}`) and the conventions text (parse-psps-file -v: Succes for both JSONs).

Every threshold, rate, window and watchdog time is ours (PDS study values), not an ITER operational value.

## How to run (from the pds-student root)

The controller model with the MCLS (`controllers/CCS/pcssp_controller_and_ps_mcls.slx`, build:
`controllers/CCS/mcls/model_build/build_mcls_controller.sh`) and `cases/runs/inverse_convergence_105073/out_nice` must exist.

```bash
mkdir -p cases/runs/psc_logs
DRY_RUN=1 VARIANT=ip_story_mockup bash workflows/evolutive_controller/run_psc_cases.sh
sbatch --partition=all --time=10:00:00 --nodes=1 --ntasks=1 --cpus-per-task=24 --mem=96G --chdir=$PWD \
    --export=ALL,PDS_REPO=$PWD,VARIANT=ip_story_mockup,PSC_INIT_LOCK=$PWD/cases/runs/psc5_init.lockdir \
    workflows/evolutive_controller/run_psc_cases.sh
```

`RUN_TIMEOUT` defaults to 30000 s for this variant. The run of job 1341473 was launched from a scratch copy of the
repository with the same settings, but with `controllers/CCS/controller_input_preprocess.m` and
`controllers/CCS/muscle_controller_NICE_IMAS_iter_init.m` at 093bf3d (old VS3 current reading). This repository has the
VS3 polarity change of 3203a01, so a run from here does not reproduce job 1341473 exactly. The stop-on-loss settings are
explicit in the overlay with the values the run took from the code defaults (`controllers/CCS/muscle_nice2control.m:71-72`).
