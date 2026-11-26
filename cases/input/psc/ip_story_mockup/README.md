# ip_story_mockup: scenario story 105073, PSC events, segment changes and MCLS mode changes in one closed-loop pulse

One closed-loop `evolutive_controller` pulse of ITER 105073 (window 115.817598 s to 138.0 s) in which the PSC pulse
schedule exercises, at physical times, several events, segment changes and magnetic-control-mode changes: end of flux
on the CS1 headroom, a soft ramp-down overlay, an automatic MCLS mode change when |Ip| crosses 13.5 MA (gap control
off), a watchdog escalation to a hard termination segment that forces the MCLS termination mode, and STOP; a Z
excursion rule on the current centre is armed (z_hold, escalating to ip_termination) and ip_too_high is armed but
silent. Every threshold, rate, window and watchdog time is a study value, not an ITER operational value. Maturity:
PDS demonstration.

## Scenario (segments of the PSC schedule)

As defined by the user (`scenario.txt`, copied unchanged; the names in `psc_config/` are given in the last column):

| id | name | kind | Refgen outputs | name in `psc_config/` |
|---|---|---|---|---|
| 0 | ftop_rdwn | Nominal segment | Designer Ip ref ~15MA, then 0.2MA/s ramp-down | flattop_rampdown |
| 99 | STOP | Nominal end segment | Freezes last values | STOP |
| 21 | eof_rdwn | Soft overlay on Ipl_ref, triggered by end_of_flux while in 0 | Ip rampdown at 0.2MA/s for 15s, then 42 | eof_rampdown |
| 22 | z_hold | Soft overlay on Ipl_ref, triggered by z_excursion while in 0 | Hold Ip ref until flag drops, else 41 after 2s | z_hold |
| 41 | ip_term | Hard exception, triggered by ip_too_high or z_hold watchdog | Ip rampdown from 8MA at 2MA/s, MCM3, then 99 | ip_termination |
| 42 | eof_term | Hard exception, reached by watchdog 21 | Ip rampdown from 12MA at 0.4MA/s, MCM3, then 99 | eof_termination |

Exact values (from `ip_story_mockup.yaml`): end_of_flux when cs_margin < 4500 A per turn (release 4700 A, latched);
z_excursion when |z_meas - 0.5812 m| > 0.08 m (release 0.04 m), z_meas = NICE `global_quantities.current_centre.z`;
ip_too_high when |Ip| > 15.5 MA; 21: Ipl_ref 15.07 -> 11.92 MA over 15 s, watchdog 15 s -> 42; 22: hold, watchdog 2 s
-> 41; 41: 8.0 -> 0 MA over 4 s, hold 0.5 s, watchdog 4.5 s -> STOP; 42: 11.92 -> 0 MA over 29.8 s, hold 0.5 s,
watchdog 30.3 s -> STOP; segment 0 watchdog 60.6 s -> STOP.

## MCLS modes (`mcls_table.yaml`)

| MCM | Name | VS | Ip | ShapeIp | SCIpScaling | Ip window (A, PCS frame) | NextEnabledModes | reached by |
|---|---|---|---|---|---|---|---|---|
| 1 | flattop_gaps | 3 (VS1+VS3) | 1 (KCURR) | 4 (gaps) | 1 | [13.5e6, 20e6] | [1 2] | StartingMode |
| 2 | rampdown_position | 3 | 1 | 0 (off) | 1 | [0, 13.5e6] | [2] | automatic, \|Ip\| < 13.5 MA |
| 3 | termination | 3 | 1 | 0 | 2 | [0, 20e6] | [3] | PSC force field 3 in segments 41 and 42 |

The force field is the PSC output `force_control_mode` added by `preprocessing/psps/make_mcls_psc_config.py`
(3 in segments 41 and 42, 0 in segment 0 and in the overlays, held in STOP). Gap shape control is dispatched by the
MCLS (`mcls_shape_enable: 1`). The transition rule of the block is summarised in the header of `mcls_table.yaml`.
VS ż gain KZ scaled ×1.5 per MCM for 105073 (`VSKzScaling: 1.5` in `mcls_table.yaml`, `vs_kz_scaling: 1.5` in the mode library of `ip_story_mockup.yaml`; read by `controllers/CCS/mcls/mcls_load_table.m` and the psps-dto exporter): FC016 as shipped (×1) gives a growing 1.7 Hz vertical oscillation with NICE, see the study in `/scratch/users/schneim/claude_tmp/slowgrow` (2026-11-25, runs `a` and `e_kz15`).

## Files

| File | Content |
|---|---|
| `ip_story_mockup.yaml` | designer Ip waveform, segments and events (converter input of `preprocessing/psps/ip_waveform_export`); its `name`/`comment` keep the names used at generation time |
| `psc_config/` | the four PSC files (PSCIntConfig, PSCGlobalMonConfig, BTree, PS) with the `force_control_mode` output, as run |
| `ip_story_mockup_refgen.xml` | RefGen schedule export of the same design |
| `ip_story_mockup_psps_dto.json`, `ip_story_mockup_psps_dto_extended.json` | PSPS dataset of the same design (JSON, see below) |
| `ids/` | `pulse_schedule` IDS of the design (HDF5, DD 4.0.0: nominal Ip reference and the segment events 0 / 99) |
| `mcls_table.yaml` | MCLS mode table (completed at run time by `controllers/CCS/mcls/mcls_load_table.m`) |
| `cases/overrides/evolutive_controller_105073_ip_story_mockup.ymmsl` | case settings (window, PSC, MCLS) |

How the PSC files were made: converter with `--cut-at 115.817598 --psc-config --refgen --ids` on the
designer file, then `python preprocessing/psps/make_mcls_psc_config.py <converter output>/psc_config_<design name>
<dir> --force eof_termination=3 --force ip_termination=3` (re-run on 2026-11-21 with the committed script: identical
files except three label words in XML comments and one description attribute). Since 2026-11-24 the forced modes come
from the mode library of the designer file (`forced_in`, value = `mcm`): `--design ip_story_mockup.yaml --mcls-table
mcls_table.yaml` replaces the `--force` arguments (same output on the same converter files).

The PSC files were generated by the converter of 2026-11-16 and are kept as run. Regenerating them with the
committed converter changes the behaviour: in BTree.xml the sudden `ip_too_high` exception fires only from the
nominal segment and the `PathSegStop` action gets `entryRule="Step"`; in PS.xml the STOP segment carries an explicit
Ipl_ref = 0 trajectory (the v1 files freeze the last values in STOP, as in the reference run).

### PSPS dataset (JSON)

`ip_story_mockup_psps_dto.json` and `ip_story_mockup_psps_dto_extended.json` hold the design in the psps-dto/v1.0 JSON
format of the ITER PSPS editor (DTO = Data Transfer Object): the strict file has only what that format holds, the
extended file is the strict content plus the PDS extensions. Generated on 2026-11-21 from `ip_story_mockup.yaml` with
`--cut-at 115.817598`, exported with the converter's PSPS DTO exporter (not yet committed). Both files pass the CODAC
parser `parse-psps-file` (psps-dto 1.4.0); the strict file is identical (839 values) to the export of 2026-11-16 made
for the reference run.
Regenerated on 2026-11-25 with the committed exporter (same command) for `vs_kz_scaling` (extended file, every mode):
the strict file is unchanged; the extended file also takes the exporter changes since 2026-11-21 (Ip windows of every
mode, `event_transitions`, `exit.on_events`); both pass `parse-psps-file -v -f`.

## How to run

The controller model with the MCLS (`controllers/CCS/pcssp_controller_and_ps_mcls.slx`) must exist (build:
`controllers/CCS/mcls/model_build/build_mcls_controller.sh`). From the repository root:

```bash
mkdir -p cases/runs/psc_logs
DRY_RUN=1 VARIANT=ip_story_mockup bash workflows/evolutive_controller/run_psc_cases.sh
sbatch --time=01:30:00 --chdir=$PWD --export=ALL,PDS_REPO=$PWD,VARIANT=ip_story_mockup,SHORT_WINDOW=1 workflows/evolutive_controller/run_psc_cases.sh
sbatch --time=03:30:00 --chdir=$PWD --export=ALL,PDS_REPO=$PWD,VARIANT=ip_story_mockup workflows/evolutive_controller/run_psc_cases.sh
```

The launcher builds `cases/evolutive_controller_105073_ip_story_mockup` (with `SHORT_WINDOW=1`:
`cases/evolutive_controller_105073_ip_story_mockup_smoke`, window 115.817598 -> 116.02 s, a smoke check of the
initialisation and of the exchange with NICE), expands the override, switches the controller to the standard program
`magnetic_controller_psc` and runs the case (about 2.5 h of wall time for the 22.2 s of plasma at ~6.5 min per plasma
second, plus ~10 min of MATLAB/PSC init; `RUN_TIMEOUT` default 3 h). Outputs: the run directory
`cases/runs/evolutive_controller_105073_ip_story_mockup_<stamp>/` with `mcls_log.csv`, `mcls_diary.txt` and
`simulink_log.csv`.

## End of the run (138.0 s)

`torax.t_final` and `nice_evo_rd.t_end` are 138.0 s, shortly after the PSC STOP of the reference run (137.88 s, below).
The plasma of that run was lost by an upward VDE at 131.45 s and the data are not physically valid from 131.46 s: **the
results after 131.46 s are not physical**; the remaining 6.5 s only show the PSC and MCLS sequence (z_hold, hard segment
41, forced MCM3, STOP) acting on that non-physical state. The reference run went on to 176.5 s, 45 s of plasma time
spent on that state.

The run cannot stop by itself at the PSC STOP today, so the end is a fixed time:

- the controller (`controllers/CCS/muscle_controller_NICE_IMAS_iter_init.m:48` `reuse_instance`, `:344` `sim(in)`) runs
  the Simulink model once and stops it on `stop_signal` from `controllers/CCS/muscle_nice2control.m:36-62`, i.e. when
  NICE sends its last message (no `next_timestamp`) or closes its port;
- NICE evo_rd (`local_installs/nice` at `3fc04ac9`, `src/main_imas_evo_rd_muscle3.cc`) bounds itself only by its
  `t_end` setting (`:110`, `:185`) and, while `t_next <= t_end`, receives `pf_active_s`, `core_profiles_s` and
  `equilibrium_s` every exchange step (`:174-203`) through `receive_imas_data` (`src/nice_imas_muscle3.h:144-157`),
  which has no closed-port handling;
- an early end of the controller at the PSC STOP would therefore close the port NICE still receives on, so NICE would
  fail and the manager would shut the whole run down, recorders included; TORAX and the temporal coupler would also
  need a coordinated end. Analysis of 2026-11-16 in the PDS main repository,
  `docs/psps/work_notes/psc10_F_story_v2_2026-11-16.md` section 2.5 (line numbers re-verified on 2026-11-21).

## Reference run (v1, 2026-11-16, Slurm job 1319834)

Run directory (not in the repository; the case was then called `psc_mcls_story`):
`cases/runs/evolutive_controller_105073_psc_mcls_story_20261116_131529`. This run used the window end 176.5 s.
Notes in the PDS main repository: `docs/psps/work_notes/psc8_F_story_design_2026-11-16.md` (design) and
`docs/psps/work_notes/psc10_F_story_v2_2026-11-16.md` (section 1: results of this run).

- end_of_flux at 119.55 s -> soft overlay 21 (eof_rampdown);
- MCLS MCM1 -> MCM2 at 127.23 s (|Ip| < 13.5 MA; `mcls_log.csv`, gap control off from then on); a vertical
  oscillation that had started growing at about 123.5-124 s, still in MCM1, grew faster after the switch;
- plasma lost by an upward VDE at 131.45 s; the data are not physically valid from 131.46 s (|Zcc - Zref| > 0.5 m);
- z_hold 22 -> watchdog -> hard segment 41 (ip_termination) at 133.38 s; MCM3 forced at 133.79 s (the Linear entry
  of the hard segment blends the force field over about 0.4 s, so the forced mode passes through 1 and 2 first);
- STOP at 137.88 s with Ipl_ref held at 15.08 MA (`simulink_log.csv`: psc_segment 41 at t = 137.876598 s, 99 at
  137.877598 s); segment 42 never entered;
- the simulation continued on the non-physical state to the end of the window (176.5 s) and the MUSCLE3 manager
  reported "The simulation finished without error" (21:08); the launcher's post-processing was then stopped by the
  9.5 h timeout (`pds-run-case rc=124`, `cases/runs/mcls1_logs/mcls1_evo_mcls1_evo_1319834.log`).

Rerun with the 138.0 s end on 2026-11-21 (Slurm job 1335811, module `PDS/1.0` pinned in the launcher):
`cases/runs/evolutive_controller_105073_ip_story_mockup_20261121_211620`. The simulation finished without error at
137.998598 s; the PSC and MCLS logs (`simulink_log.csv`, `mcls_log.csv`) are bit-identical to the v1 run up to
137.999 s, with the same transitions (41 at 133.376598 s, STOP at 137.877598 s, MCM2 at 127.228598 s, MCM3 at
133.793598 s). `pds-run-case rc=124` is again the post-processing timeout only, as in v1.

Code that produced it: worktree commit `95785e6` (branch `torax-evolutive` of the fork, with the PSC inside the
controller model) plus the untracked files of 2026-11-16: the controller init copy with the MCLS
(`muscle_controller_NICE_IMAS_iter_init_mcls.m`, now the `mcls_enabled` branch of the standard init), the program
`magnetic_controller_mcls` (= `magnetic_controller_psc` with `PCS_PATH` dereferenced; `local_installs/pcs-nightly` was a
real directory, the run resolved to the same path; renamed `local_installs/pcs-with-pcssp-nightly` on 2026-11-21), the model `controllers/CCS/pcssp_controller_and_ps_mcls.slx` built
2026-11-16 12:41 by build job 1319743 (the committed file, unchanged since), the MCLS table as a `.mat` (same values
as `mcls_table.yaml`), PSC framework `local_installs/pcs-nightly` (now `local_installs/pcs-with-pcssp-nightly`), module `PCS/2026.08-pds`. Copies of the run inputs
and scripts of that day are archived outside the repository in `cases/input/psc/F_story/_v1_2026-11-16/`.

## Differences of the committed set-up from the reference run

- controller program `magnetic_controller_psc` with `mcls_enabled: 1` instead of the separate program and init copy
  (same model, same PSC handling, same VS gain update path; the model is fixed by `mcls_enabled`, the former setting
  `controller_model` is gone);
- MCLS table read from `mcls_table.yaml` with `mcls_load_table.m` instead of a `.mat` (same completion code; the
  settings report is now written at run time to `RUN_DIR/mcls_diary.txt`);
- run end 138.0 s instead of 176.5 s (`torax.t_final`, `nice_evo_rd.t_end`; section "End of the run");
- PSC files and table in this folder (PSC files byte-identical to those run); the designer YAML and the RefGen export
  renamed `ip_story_mockup.yaml` / `ip_story_mockup_refgen.xml` (content unchanged, names inside unchanged);
- launcher `workflows/evolutive_controller/run_psc_cases.sh` (`VARIANT=ip_story_mockup`): case and run directory names
  `..._ip_story_mockup` (the reference run: `..._psc_mcls_story`), logs in `cases/runs/psc_logs`, and the init-lock wait
  only accepts a run directory of the current submission (fix of 2026-11-16 evening; it changes when the lock is
  released, not the simulation);
- `controllers/CCS/mcls/third_party/MCLS.m`: one comment line reworded (the script embedded in the model is the one
  of 2026-11-16).
