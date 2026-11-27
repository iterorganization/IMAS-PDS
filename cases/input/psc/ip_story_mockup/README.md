# Ip mockup story (single PDS story case of ITER 105073)

This folder is the only story case of the PDS Ip story (flat-top / ramp-down of ITER 105073 with PSC exceptions and MCLS mode
changes in one closed-loop `evolutive_controller` pulse). Its present content is the state reached as "Test 12" (2026-11-24..27):
on 2026-11-27 the files of `test12_story/` were copied here with the design name `ip_story_mockup` and every generated file was
regenerated from the renamed design yaml; the former folders `test11_story/`, `test12_story/` and `test13_story/` are superseded by
this one. The history below (Test 9 -> Test 11 -> Test 12) is kept as the record of what the case contains.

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

Segment 42 from the entry value (2026-11-26): `eof_termination` is now a FUNCTION reference `max(0.0, {Ipl_ref} - 400.0)` per 1 ms PSC tick (`from_entry: true`, 0.4 MA/s as before, watchdog 30.3 s = 29.8 s from the expected entry 11.92 MA + 0.5 s), like 41, instead of the relative hold plus offset segment 142. Reason: in run A of 2026-11-26 the 142 offset stayed active after the sudden 42 -> 41 move (a segment change resets only the PathHandler bookkeeping, `PSCSysObj.m:135-142`) and 41's FUNCTION read the offset-included previous output, so the offset was subtracted every tick (Ipl_ref 11.67 MA -> 0 in 40 ms). Regenerated `psc_config/` (BTree.xml: single RefGen action for 42, no Parallel/offset action; PS.xml: no segment 142), `ids/` and both JSONs (strict file byte-identical, extended file only the 42 action text; `parse-psps-file -v -f` Succes); RefGen file unchanged. Python replay (`predict_psc_waveform.predict`, end_of_flux at 122 s): 21 -> 42 by watchdog at 137.002 s and 42 to 0 at 0.4 MA/s, STOP at 167.303 s; 42 -> 41 by z_excursion at 140 s: 10.720 -> 10.718 MA, then 2 MA/s to 0 (the old files gave 1.2 MA per tick, down to -5.2 MA in the replay). Remaining jump: on 0 -> 22 (z_hold) -> 41 by the 22 watchdog the first 41 tick re-exposes the base value of segment 0 (the held 22 value is dropped): -9.25 kA at 127 s (hold 2 s on the nearly flat nominal), larger where the nominal falls faster.

No re-exposed segment-0 path (2026-11-27, converter `export_psc_config.build_btree`, BTree.xml only): the soft list (`ParSftEHList`) is now ticked before the nominal list (`ParSegNom` mainTask 2) and STOP is the last child of the hard list (`FallHrdEHList`), so every watchdog target is entered in the tick of the watchdog. Reason (pcssp-nightly ebf3ee0, `src/psc`): the z_hold overlay pushes the segment-0 path down the Ipl_ref stack (`SignalGenClass.m:205-214`), a hard `replace` overwrites only the top (l.189-200), a segment change resets only the PathHandler bookkeeping (`PSCSysObj.m:135-142`); a path removed by its watchdog (`PathHandler.m:144-151`) without a same-tick replacement let `RefGen.execute` emit the segment-0 value for one tick. Replay (`predict_psc_waveform`, scripts in `/scratch/users/schneim/claude_tmp/reexpose/replay/`): 0 -> 22 -> 41 by the 22 watchdog now 15.1003 -> 15.0983 MA at 127 s (before -9.25 kA; at 190 s before -445 kA, now -2 kA); z_hold active at a hard entry, 41 -> STOP by watchdog: 0 -> 0 (before one tick of +15.12 MA); all other paths unchanged. PS.xml, PSCIntConfig.xml, PSCGlobalMonConfig.xml, the RefGen file and both JSONs byte-identical (`parse-psps-file -v -f` Succes); `ids/` not regenerated (no BT content).

Renamed to `ip_story_mockup` (2026-11-27): every generated file of this folder was regenerated from
[ip_story_mockup.yaml](ip_story_mockup.yaml) (converter commands below, `--psps-dto` with and without the four `--coil-run`
arguments) and compared with the `test12_story/` files: `psc_config/`, the RefGen file, the IDS (`ids_properties/comment`)
and both JSON pairs differ only by the design name and, in the JSONs, by the deterministic UUIDs (`uuid5` of
`<name>/...`, so they follow the name).

## Files

| File | What | Source or generated |
|---|---|---|
| [ip_story_mockup.yaml](ip_story_mockup.yaml) | design file: Ip waveform, segments, events, exception handling, mode library (`forced_in` = forced MCLS modes, read by `make_mcls_psc_config.py --design` and by the psps-dto exporter) | source (edited by hand): PSC configuration |
| [psc_config/](psc_config/) | PS.xml, BTree.xml, PSCGlobalMonConfig.xml, PSCIntConfig.xml with the `force_control_mode` output | generated (converter + `make_mcls_psc_config.py`, below); differ from the files of the run of job 1341473 by the name, the escalation wording in comments (2026-11-24), the segment 42 FUNCTION reference (2026-11-26) and the BTree.xml tick order (2026-11-27), see above |
| [ip_story_mockup_refgen.xml](ip_story_mockup_refgen.xml) | RefGen schedule export of the same design | generated (converter `--refgen`) |
| [ids/](ids/) | `pulse_schedule` IDS of the design (HDF5, DD 4.0.0: nominal Ip reference 115.817598 -> 218.054424 s, segment events 0 and 99) | generated (converter `--ids`, 2026-11-27) |
| [mcls_table.yaml](mcls_table.yaml) | MCLS mode table (completed at run time by `controllers/CCS/mcls/mcls_load_table.m`) | source (edited by hand): executed MCLS table, the table the run read |
| [ip_story_mockup_psps_dto.json](ip_story_mockup_psps_dto.json), [ip_story_mockup_psps_dto_extended.json](ip_story_mockup_psps_dto_extended.json) | psps-dto export without coil currents (strict: only what the psps-dto/v1.0 format holds; extended: the strict content plus the PDS extensions); not read by the run | generated 2026-11-27 (converter `--psps-dto`); `parse-psps-file -v -f` Succes for both |
| [ip_story_mockup_psps_dto_coilff.json](ip_story_mockup_psps_dto_coilff.json), [ip_story_mockup_psps_dto_extended_coilff.json](ip_story_mockup_psps_dto_extended_coilff.json) | psps-dto export with coil-current feedforward; not read by the run | generated 2026-11-27 (converter `--psps-dto` plus the four `--coil-run` arguments of the script below; coil currents from the `--coil-run` inverse runs); `parse-psps-file -v -f` Succes for both |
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
`test12_story/` names; flattop_rampdown = design run, eof_rampdown / eof_termination = T1 run @119.55 / @134.55, ip_termination =
`inverse_convergence_105073_T3_z_exc_termination_psibtorax_20261124_011648@130.654`). Segment 41 in these files: Ip written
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
