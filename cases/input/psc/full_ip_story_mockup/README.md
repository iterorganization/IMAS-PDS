# Full Ip story of ITER 105073 (2026-11-30)

The whole pulse of the plan of 2026-11-27 (iteration 3; pds repository
`docs/psps/work_notes/ip_story_plan/ip_story_plan.md`, Tables 1-3) as one PSC design: ramp-up from t = 0, flat top, nominal
ramp-down to Ip = 0, and the exception segments of [../ip_story_mockup](../ip_story_mockup/README.md) with its conventions of
2026-11-30 (end_of_flux = `cs_current_min < -42 kA` PCS frame, release -41.8 kA, latch, one global Session-Leader threshold;
`prem_term_slow` 42 at 0.2 MA/s and `prem_term_fast` 41 at 0.3 MA/s with MCM6 forced; references per segment from PS.xml;
psps-dto `_coilff` pair only). Export case: no run variant yet. Every threshold, rate, window and watchdog time is ours.

2026-12-03 (user decision (i)): end of flux at **130.4 s, PDS inverse-mode estimate (run
`inverse_convergence_105073_design_indep_ne_presc_bgb1p0_saw02_fix_ipp`, 2026-12-01; the direct mode will decide)**, replacing the
~119.5 s trip of the DINA-based plan (SUPERSEDED) and the 132.8 s of the run `_20261122_224152` (SUPERSEDED); every coil-run input
regenerated from the three converged `_saw02_fix_ipp` runs (design, T1, T2; "Regenerate" below). In the psps-dto files the exception
segments carry the interim name prefixes of 2026-12-02 (`exc_z_hold`, `term_eof_rampdown_a`, `term_eof_rampdown_b`, `term_prem_slow`,
`term_prem_fast`); the design, PS.xml, BTree.xml and this README keep the design names (PS.xml chains segments by name).

2026-12-03, second pass (user decisions on the first pass): the nominal Ip is the **designer waveform** (tendencies of
`cases/input/pulse_design/105073/waveforms.yaml` as used by the `_saw02_fix_ipp` runs, read from the run case's copy
`cases/inverse_convergence_105073_design_indep_ne_presc_bgb1p0_saw02_fix_ipp/config/inverse_convergence_105073_waveforms.yaml`);
segment boundaries from the design, no old-run slice; references in segments 1-6 from the converged design run; interface
initial values from its first slice 1.5176 s; the termination references from the new runs `_T1_eof` / `_T2_eof`, branched at the
end-of-flux tick 130.4176 s ("Regenerate"). Everything below this paragraph is the second pass; the first-pass values are kept
as SUPERSEDED.

2026-12-09 (third pass): inputs = the converged story runs of 2026-12-08 `inverse_convergence_105073_story_{design,T1,T2}_lp_20261208_210211`
(current designer Ip, plasma-shape library coil prior, NICE branch `fix/inverse_boundary_and_coarea_profiles`); design yaml aligned to
them: designer Ip of `cases/input/pulse_design/105073/waveforms.yaml` (no spike, flat-top knots 121.988 / 147.884 s, Ip = 0 at
217.206 s), flattop end 147.884 s, 21/23 at the T1 rate, interface initial values from the new design run. "Regenerate" and
"Run mapping" below are the third pass; the second-pass inputs are under "History" at the end.

2026-12-09 (fourth pass, user decision: library shapes only): inputs = `inverse_convergence_105073_story_{design,T1,T2}_lib`
runs `_design_lib_20261209_124119`, `_T1_lib_20261209_131735`, `_T2_lib_20261209_131839` (keyframes
`cases/input/shape_editor_105073/imas_13slices_lib`: designed plasma-shape library entries at 1.5176 / 2.7176 s instead of the
DINA outlines, otherwise as the `_lp` runs); T1/T2 branched at 128.8176 s, the TORAX tick at/before the new design run's
end-of-flux trip (realigned; the 0.25-0.49 s late branch is gone). "Regenerate (fourth pass)" and "Run mapping (fourth pass)"
below supersede the third-pass ones, which stay as SUPERSEDED.

## Files

| File | What | Source or generated |
|---|---|---|
| [full_ip_story_mockup.yaml](full_ip_story_mockup.yaml) | design file (Ip, segments with MCLS windows, mode library, PSC block, events, exceptions) | source |
| [mcls_table.yaml](mcls_table.yaml) | MCLS table MCM0-6 = `../ip_story_mockup/mcls_table.yaml` with `StartingMode: 0` | source |
| [psc_config/](psc_config/) | PS.xml, BTree.xml, PSCGlobalMonConfig.xml, PSCIntConfig.xml (PSC clock 0 = pulse time 0, no cut) | generated |
| [full_ip_story_mockup_refgen.xml](full_ip_story_mockup_refgen.xml), [ids/](ids/) | RefGen schedule, `pulse_schedule` IDS (DD 4.0.0) | generated |
| [full_ip_story_mockup_psps_dto_coilff.json](full_ip_story_mockup_psps_dto_coilff.json), [full_ip_story_mockup_psps_dto_extended_coilff.json](full_ip_story_mockup_psps_dto_extended_coilff.json) | psps-dto export with the PS.xml references; every mode carries `mcm` = its MCM number (row index in `mcls_table.yaml`, regenerated 2026-12-01); `parse-psps-file -v -f`: Succes for both | generated |
| [flattop_start/](flattop_start/) | flat-top start (cut at 114.917598 s) for the closed-loop run: PSC files, RefGen, IDS, psps-dto pair, mode table (start MCM5), NICE XML | generated (mode table and NICE XML: source); "Flat-top start (direct mode)" |

## Segments

Ids 0-6 in chain order: the plan's ids (10, 11, 12, 13, 0, 1, 2) are rejected by the converter (ids 0, 1, 2, ... required,
decision D8, `ip_waveform_export/model.py:205-220`). Ip (2026-12-03): the designer knots 0 -> 210.664 s (1.57 MA); the designer
then steps to 0, ours: Ip = 0 at the designer's last rate 0.214086 MA/s, at 217.998 s. The designer waveform holds a
0.19 MA spike at 120.118-120.188 s (15.063 -> 15.255 -> 15.069 MA, 6.4 MA/s), kept as the runs had it. SUPERSEDED: DINA
105073/6 before 11.117598 s, the 38 NICE slices of the run `inverse_convergence_105073_design_20261122_224152`, 147.7 s vertex,
0.2123 MA/s to 0 at 218.080156 s.

| Id | Segment | Pulse time (s) | Ip (MA) | MCM | References (PS.xml, psps-dto) |
|---|---|---|---|---|---|
| 0 | plasma_initiation | 0 -> 1.7 | 0.001 -> 0.49 | 0 | unfilled: before PDS can simulate (breakdown and burn-through, no model yet) |
| 1 | rampup_limiter | 1.7 -> 2.8 | 0.49 -> 1.50 | 0 -> 1 | design run |
| 2 | rampup_elongated | 2.8 -> 10.918 | 1.50 -> 3.19 | 1 -> 2 -> 3 | design run |
| 3 | rampup_diverted | 10.918 -> 65.238 | 3.19 -> 15.02 | 3 -> 4 -> 5 | design run |
| 4 | flattop | 65.238 -> 147.884 | 15.02 -> 15.14 -> 15.10 | 5 | design run |
| 5 | rampdown_early | 147.884 -> 197.739 | 15.10 -> 4.41 | 5 | design run |
| 6 | rampdown_late | 197.739 -> 217.206 | 4.41 -> 0 | 5 (held) | design run to 207.41 s, then held |
| 99 | STOP | 217.206 | 0 | - | - |

2026-12-09: flattop end 147.884 s and Ip = 0 at 217.206 s (designer `end_to_zero`, 0.24 MA/s from 210.664 s); SUPERSEDED: 147.849 and
217.998 s (the table rows of 2026-12-03 differed only there). 21: 15.127 -> 13.5 MA in 7.609 s, 23: -> 11.92 MA in 7.391 s
(0.2138 MA/s, the T1 run's 15 s ramp from the designer Ip at the 129.2176 s branch); SUPERSEDED: 15.08 MA, 0.21 MA/s, 7.524 s each.

Boundary choices (2026-12-03): 1.7 / 2.8 s as the plan; 2 -> 3 at 10.918 s, the limiter -> diverted switch of the design
keyframes (`--switch-times 10.918`, plan 10.9 s); 3 -> 4 at the designer flat-top knot 65.238 s (plan 68.7 s); 4 -> 5 at the
designer ramp-down knot 147.849 s; 5 -> 6 at the designer 4.409 MA knot 197.739 s (plan "4.5 MA"). SUPERSEDED: 11.117598,
68.717598, 147.7, 197.417598, 218.080156 s. Exceptions as ip_story_mockup: z_hold 22 (soft, 2 s -> 41), eof_rampdown_a 21
(15.08 -> 13.5 MA at 0.21 MA/s, 7.524 s; 15.08 MA = designer Ip at the 130.44 s trip, was 15.07 MA / 7.476 s) -> eof_rampdown_b
23 (-> 11.92 MA) -> prem_term_slow 42 (0.2 MA/s) -> STOP, prem_term_fast 41 (0.3 MA/s, MCM6 forced, force 7). Event arming (plan
Table 2, BTree.xml Preconditions): end_of_flux -> 21 only from flattop; ip_too_high -> 41 from flattop, 21, 23, 42; z_excursion
-> z_hold from flattop and rampdown_early, -> 41 from 21, 23, 42; nothing armed in 0-3 and 6 (escalation 1 there, = z_hold).
Escalation rule: a soft overlay (z_hold) is entered only from a strictly lower rank, so rank 1 blocks z_hold from 0-3 and 6 (they
arm no z_excursion); for a segment with no armed event the rank has no other effect.

PS.xml of segment 0 carries only `Ipl_ref` and `force_control_mode`: the PSC holds the other outputs, i.e. the interface
initial values = `psc.references` = the first slice 1.5176 s of the converged design run (chosen because the PSC outputs them in
segment 0 and segment 1's trajectory continues from them; GAP08, GAP25, GAP48 are not found in that limited slice and are
filled from the nearest found slices). SUPERSEDED: segments 0-2 without references and the 115.817598 s constants of the run
`_20261122_224152`. Converter change for this (2026-11-30, the only committed file
touched): `psc.references_absent: {segment: reason}` in `export_psc_config.segment_references` and the psps-dto placeholders
with that reason (`export_psps_dto.py`), test `test_full_story_references_absent`.

## MCM switches (nominal Ip reference as Ipl_est, pulse time)

Python transcription of `controllers/CCS/mcls/third_party/MCLS.m:56-62,136,141-153` (scratch
`/scratch/users/schneim/claude_tmp/story_regen/mcls_replay.py`, not the block; designer Ip, 2026-12-03): the current mode is first in its own list, so a
switch happens when its own window closes and the next one's holds; with no candidate the mode is kept (l.141-142).

| t (s) | Ip (MA) | Switch | Governed by |
|---|---|---|---|
| 1.801 | 0.58 | MCM0 -> MCM1 | MCM0 time window end 1.8 s |
| 2.901 | 1.59 | MCM1 -> MCM2 | MCM1 time window end 2.9 s |
| 8.000 | 2.93 | MCM2 -> MCM3 (VS3 on) | MCM3 time window start 8.0 s; MCM2 kept 6.94-8.0 s (Ip > 2.7 MA, no candidate) |
| 11.001 | 3.20 | MCM3 -> MCM4 | MCM3 time window end 11.0 s (in rampup_diverted since 2026-12-03) |
| 21.486 | 5.00 | MCM4 -> MCM5 | MCM5 Ip window start 5 MA; MCM4 kept 20.1-21.49 s (was 21.994 s) |
| 194.98 -> end | < 5 | MCM5 kept | no start window holds (rampdown_late included; was 194.78 s) |
| entry of 41 | any | MCM6 forced | PS.xml force_control_mode 7 |

Window chain: consecutive time and Ip windows overlap by 0.1 s / 0.1 MA, but along Ip(t) the joint windows leave the holes above.

## Known limits (2026-12-09)

- CS3L peaks at 45.16 kA/turn (limit 45) at 2.12 s in the design, T1 and T2 runs, between the two designed ramp-up shapes
  (1.5176 s and 2.7176 s); fix pending (shape adjustment, slower early Ip ramp or an extra shape near 2.1 s).
- T2 (segment 41): PF1 peaks at 48.02 kA/turn (limit 48) at 168.8 s.
- T1: one slice flagged by NICE at 187.32 s (stagnation exit, currents within 0.15 kA of the previous iteration; a false failure).
- Remaining DINA ties: initial state at 1.5176 s (DINA coil currents as prior), psi_boundary target, EC power and density knots;
  the two library builds used DINA Ip and psi_boundary at their times.
- Runs: [story_design_lib_20261209_124119](../../../runs/inverse_convergence_105073_story_design_lib_20261209_124119),
  [story_T1_lib_20261209_131735](../../../runs/inverse_convergence_105073_story_T1_lib_20261209_131735),
  [story_T2_lib_20261209_131839](../../../runs/inverse_convergence_105073_story_T2_lib_20261209_131839) (under `cases/runs/`).

## Simulable today

Nothing of this folder has been run. NICE evo_rd cannot model initiation or burn-through and the evolutive controller warm-starts
from an inverse slice; the converged design run starts at 1.5176 s, so a closed-loop window can start at a design-run slice
only. From 11.0 s the MCLS is in MCM4 (isoflux + X-point), whose references do not exist in PDS (below); MCM5 (gaps, with
references) holds from 21.49 s, so the first meaningful window starts at a design-run slice after 21.5 s (24.9176 s, or
69.9176 s for the flat top). Such a run needs, besides a run variant: `--cut-at <slice>`, `--coil-run` only for the kept
segments, an escalation map without the dropped segments (the cut keeps the map, `export_psc_config.py:642-648` then rejects it;
checked with a scratch copy cut at 115.817598 s on 2026-11-30), and a mode table starting in the mode active at the cut.
SUPERSEDED (2026-11-30): design run from 11.117598 s, windows from 26.717598 or 68.717598 s.
RESOLVED 2026-12-09 for a flat-top window, see "Flat-top start (direct mode)": run variant `full_ip_story_flattop`, `--cut-at
114.917598`, `--coil-run` for the kept segments only, the cut now drops the escalation entries of the dropped segments
(`ip_waveform_export/cut.py`, test `test_cut_drops_escalation_of_dropped_segments`), mode table with `StartingMode: 5`.

## Flat-top start (direct mode)

2026-12-09: [flattop_start/](flattop_start/) replaces the former `../ip_story_mockup` case (removed from the repository) for the
closed-loop evolutive_controller run with the PSC: this story cut at 114.917598 s = PSC clock 0, the design-run slice 111 at
or before the former 115.817598 s start (not a slice of the fourth-pass design run, 5 s spacing; the source sends stored NICE
slices only). Kept: flattop 4 (from the cut, watchdog
32.966 s), rampdown_early 5, rampdown_late 6, STOP, and the exception segments z_hold 22, eof_rampdown_a 21, eof_rampdown_b 23,
prem_term_slow 42, prem_term_fast 41; dropped: plasma_initiation, rampup_limiter, rampup_elongated, rampup_diverted (and their
escalation entries). MCLS: MCM5 is active at the cut, [flattop_start/mcls_table.yaml](flattop_start/mcls_table.yaml) = the
modes of [mcls_table.yaml](mcls_table.yaml) with `StartingMode: 5`. No case NICE XML (merge of 2026-12-09): nice_evo_rd uses
the base `workflows/evolutive_controller/config_nice.xml` and starts with its own cold initial inverse of the first slice
(`algoStartFromScratch 1`, `algoStartPsiFromInData 0`, `abserrIg 3e4`, `workflows/evolutive_controller/README.md`, "Start of
nice_evo_rd"), which replaced the warm-start entry and the 2026-12-03 `nice_init` inverse on 2026-12-04; on the former
`ip_story_mockup` case it agreed with the `nice_init` runs to 2-4 A on the coils and 0.1 mm on the gaps (smoke jobs 1358221,
1358430).
Override `cases/overrides/evolutive_controller_105073_full_ip_story_flattop.ymmsl` (window 114.917598 -> 198.0 s, the end of the
T1 run), launcher `workflows/evolutive_controller/run_psc_cases.sh` with `VARIANT=full_ip_story_flattop`.

Regenerate (from the repository root, `D`, `T1`, `T2`, `C` as in "Regenerate (fourth pass)"):

```
F=$C/flattop_start
python preprocessing/psps/ip_waveform_export/ip_waveform_export.py --yaml $C/full_ip_story_mockup.yaml --out-dir <dir> \
    --cut-at 114.917598 --psc-config --refgen --ids --psps-dto \
    --coil-run flattop=$D --coil-run rampdown_early=$D --coil-run rampdown_late=$D \
    --coil-run eof_rampdown_a=$T1@128.8176 --coil-run eof_rampdown_b=$T1@136.4284 \
    --coil-run prem_term_slow=$T1@143.8176 --coil-run prem_term_fast=$T2@139.9216
python preprocessing/psps/make_mcls_psc_config.py <dir>/psc_config_full_ip_story_mockup <dir>/psc_config \
    --design $C/full_ip_story_mockup.yaml --mcls-table $F/mcls_table.yaml
```

Copy `<dir>/psc_config/`, `<dir>/ids/`, the RefGen file and the two psps-dto files (renamed `*_coilff.json`) to `flattop_start/`.

Validated 2026-12-09 (no closed-loop run): `parse-psps-file -v -f` (psps-dto 1.4.0) Succes for both psps-dto files; exporter
pytest suite 176 passed, 1 skipped; flattop CSPF_curr_ref at PSC t = 0 equal to the design run's pf_active at 114.9176 s (PCS
sign); Python PSC replay (`predict_psc_waveform.predict` on `flattop_start/psc_config`, 1 ms ticks, Ipl_ref only, no MCLS):
start in flattop at 15.124 MA; no event: rampdown_early at 147.886 s, rampdown_late at 197.742 s; end_of_flux at 128.82 s: 21
at 128.821 s, 23 at 136.433 s, 42 at 143.824 s, STOP at 203.925 s; ip_too_high at 130 s: 41 at 130.001 s, STOP at 180.836 s;
`DRY_RUN=1 VARIANT=full_ip_story_flattop` of the launcher: case folder built, warm-start input at 114.91759781205286 s. MCLS
part 1 of `controllers/CCS/mcls/tests/test_mcls_block_standalone.m` on the new table: OK. Run (not launched here):

```
mkdir -p cases/runs/psc_logs
sbatch --time=12:00:00 --chdir=$PWD --export=ALL,PDS_REPO=$PWD,VARIANT=full_ip_story_flattop workflows/evolutive_controller/run_psc_cases.sh
```

## Regenerate (fourth pass, 2026-12-09, from the repository root)

```
module use /work/projects/pds/modules/all; module load IMAS-MUSCLE3/1.0.0-intel-2025b-pds
R=cases/runs/inverse_convergence_105073_story
D=${R}_design_lib_20261209_124119
T1=${R}_T1_lib_20261209_131735
T2=${R}_T2_lib_20261209_131839
C=cases/input/psc/full_ip_story_mockup
python preprocessing/psps/ip_waveform_export/ip_waveform_export.py --yaml $C/full_ip_story_mockup.yaml --out-dir <dir> \
    --psc-config --refgen --ids --psps-dto --coil-run rampup_limiter=$D --coil-run rampup_elongated=$D \
    --coil-run rampup_diverted=$D --coil-run flattop=$D --coil-run rampdown_early=$D --coil-run rampdown_late=$D \
    --coil-run eof_rampdown_a=$T1@128.8176 --coil-run eof_rampdown_b=$T1@136.4284 \
    --coil-run prem_term_slow=$T1@143.8176 --coil-run prem_term_fast=$T2@139.9216
python preprocessing/psps/make_mcls_psc_config.py <dir>/psc_config_full_ip_story_mockup <dir>/psc_config \
    --design $C/full_ip_story_mockup.yaml --mcls-table $C/mcls_table.yaml
```

Copied here as for the third pass; `parse-psps-file -v -f` (psps-dto 1.4.0): Succes for both (2026-12-09, fourth pass). Changes
against the third-pass files: interface initial values (first design-run slice: Zpl 0.009 m, was -0.122 m; CSPF up to 0.2 kA;
gaps up to 0.09 m), BTree watchdogs 21/23 7.6108 / 7.3892 s (were 7.6092 / 7.3908 s), references of segments 1-6 (coil currents
within 1.53 kA of the third-pass run, the largest at 2.12 s) and of 21/23/42/41 (branch 0.4 s earlier).

Run mapping (fourth pass, 2026-12-09; all three converged: design and T1 at iteration 3, T2 at 4, tolerance 1 kA):

- design `_design_lib_20261209_124119` (1.5176 -> 207.414 s, no rejected slice) -> segments 1-6;
- T1 `_T1_lib_20261209_131735` (branch 128.8176 s, designer Ip 15.1274 MA -> 11.92 MA at 143.8176 s -> 0.2 MA/s, run to 1 MA at
  198.32 s; slice 187.3176 s rejected by NICE, dropped by the reader) -> 21 at 128.8176 s, 23 at 136.4284 s (Ip 13.5 MA),
  42 at 143.8176 s;
- T2 `_T2_lib_20261209_131839` (same branch, -> 12.7367 MA at 139.9216 s, then 0.3 MA/s, run to 178.82 s) -> 41 at 139.9216 s.

Branch vs end of flux: CS1U +42 kA (IMAS) at 128.82 s in the design run (5 s slices 124.92 / 129.92 s), at 128.89 s on the T1
grid (0.5 s slices); the branch 128.8176 s is the tick at/before both. Branch continuity at 128.8176 s: T1 / T2 vs the design run
(linear between 124.92 and 129.92 s) within 0.07 / 0.22 kA. Coverage as the third pass (rampdown_late 9.7 of 19.5 s, 42 54.5 of
60.1 s, 41 38.9 of 50.8 s).

Coil limits (pf_active per turn, max over all slices; limits CS 45, PF1/PF6 48, PF2-PF4 55, PF5 52 kA):

| Run | Largest currents (kA) |
|---|---|
| design | **CS3L 45.16 at 2.12 s (0.16 above the limit; ramp-up between the 1.5176 / 2.7176 s keyframes)**, CS1U/L 44.13 at 144.92 s |
| T1 | CS3L 45.16 (ramp-up, as design), PF1 46.75 at 182.82 s, segment 42 (1.25 margin), CS1 42.07 at 129.32 s |
| T2 | CS3L 45.16 (ramp-up), **PF1 48.02 at 168.82 s, segment 41 (0.02 above the limit)**, CS1 42.05 at 129.32 s |

## Regenerate (third pass, SUPERSEDED 2026-12-09 by the fourth pass, from the repository root)

```
module use /work/projects/pds/modules/all; module load IMAS-MUSCLE3/1.0.0-intel-2025b-pds
R=cases/runs/inverse_convergence_105073_story
D=${R}_design_lp_20261208_210211
T1=${R}_T1_lp_20261208_210211
T2=${R}_T2_lp_20261208_210211
C=cases/input/psc/full_ip_story_mockup
python preprocessing/psps/ip_waveform_export/ip_waveform_export.py --yaml $C/full_ip_story_mockup.yaml --out-dir <dir> \
    --psc-config --refgen --ids --psps-dto --coil-run rampup_limiter=$D --coil-run rampup_elongated=$D \
    --coil-run rampup_diverted=$D --coil-run flattop=$D --coil-run rampdown_early=$D --coil-run rampdown_late=$D \
    --coil-run eof_rampdown_a=$T1@129.2176 --coil-run eof_rampdown_b=$T1@136.8268 \
    --coil-run prem_term_slow=$T1@144.2176 --coil-run prem_term_fast=$T2@140.3216
python preprocessing/psps/make_mcls_psc_config.py <dir>/psc_config_full_ip_story_mockup <dir>/psc_config \
    --design $C/full_ip_story_mockup.yaml --mcls-table $C/mcls_table.yaml
```

Copy `<dir>/psc_config/`, `<dir>/ids/`, the RefGen file and the two psps-dto files (renamed `*_coilff.json`) here.
`parse-psps-file -v -f` (psps-dto 1.4.0, `LD_LIBRARY_PATH=<psps install>/lib64:<psps install>/lib`): Succes for both (2026-12-09).

Run mapping (2026-12-09, third pass, SUPERSEDED by the fourth pass above; all three converged: design and T1 at iteration 3, T2 at 4, tolerance 1 kA):

- design `_design_lp_20261208_210211` (1.5176 -> 207.414 s, no rejected slice) -> segments 1-6;
- T1 `_T1_lp_20261208_210211` (branch 129.2176 s, designer Ip 15.1267 MA -> 11.92 MA at 144.2176 s -> 0.2 MA/s, run to 1 MA at
  198.72 s; slices 187.72 and 194.22 s rejected by NICE, dropped by the reader) -> 21 at 129.2176 s, 23 at 136.8268 s (Ip 13.5 MA),
  42 at 144.2176 s;
- T2 `_T2_lp_20261208_210211` (same branch, -> 12.7367 MA at 140.3216 s, then 0.3 MA/s, run to 179.22 s) -> 41 at 140.3216 s.

Coverage: rampdown_late 9.7 of 19.5 s, 42 54.5 of 60.1 s, 41 38.9 of 50.8 s (then held). Branch continuity at 129.2176 s: T1 / T2
vs the design run (linear between its 124.92 and 129.92 s slices) within 0.11 kA.

**Branch time vs end of flux (not realigned; RESOLVED 2026-12-09 by the fourth pass, branch 128.8176 s)**: the T1/T2 branch 129.2176 s was set from the trip 129.197 s of the earlier run
`_story_design_20261203_152242`. In the new design run CS1 reaches +42 kA (IMAS) at 128.73 s (linear between 124.92 s, 41.48 kA, and
129.92 s, 42.16 kA); on the T1/T2 grid (same inputs before the branch) at 128.97 s; CS1 at the branch 42.03 kA. Nearest TORAX tick
to the trip: 128.7176 s (design-run estimate) or 128.9176-129.0176 s (T1 grid); the branch is 0.25-0.49 s late. No case changed.

Coil limits (pf_active per turn, max over all slices; limits CS 45, PF1/PF6 48, PF2-PF4 55, PF5 52 kA), all within:

| Run | Smallest margins (kA) |
|---|---|
| design | CS3L 44.21 at 2.12 s (0.79), CS1U/L 44.12 at 144.92 s (0.88), PF1 45.45 at 197.92 s (2.55), PF4 46.08 (8.92) |
| T1 | CS3L 0.79 (ramp-up, as design), PF1 46.70 at 183.22 s, segment 42 (1.30), CS1 42.12 at 129.72 s (2.88) |
| T2 | **PF1 47.98 at 169.22 s, segment 41 (0.02)**, CS3L 0.78 (ramp-up), CS1 42.10 at 129.72 s (2.90) |

Gaps not found by NICE (filled from the found slices, `fill_unset`), after the branch only: T1 GAP48 189.22-198.72 s and GAP21
196.72-198.72 s (segment 42, segment time 45-54.5 s, MCM5 gap control: yes); T2 GAP48 172.72-179.22 s and GAP21 173.72-179.22 s
(segment 41, MCM6 forced: no). Design run: GAP08 1.52-2.32 s, GAP21/GAP25 to 10.92 s (MCM0-3, no gap control), GAP48 204.42-207.41 s
(rampdown_late, MCM5: yes). Changes against the 2026-12-03 files (PS.xml): Ipl_ref flattop (spike removed, 15.139 MA knot) and
rampdown_late (Ip = 0 earlier), up to 0.17 MA; CSPF_curr_ref up to 2-11 kA in segments 1-6, 16-20 kA in 41/42; Gaps_ref up to
0.05 m in segments 1-6 and 23, 0.23 / 0.51 m in 41 / 42 (other coil prior and NICE fixes); Rpl/Zpl within 7 mm (1-6, 21, 23),
35 mm (41, 42).

## Decisions pending (user)

- Segment ids 0-6 instead of the plan's 10-13 / 0-2 (converter rule D8), or relax the rule.
- rampdown_late: MCM5 kept below its 5 MA start window by the MCLS hold rule (chosen, as DINA keeps gap control diverted to
  the last slice); alternatives: force MCM6 in segment 6, or a dedicated low-Ip mode (DINA KMC segment 6; no PCS counterpart).
- VS3 switch-on: the table puts it at 8.0 s / 2.93 MA, not "at about 2.6 MA" (plan text); move MCM3's time window if 2.6 MA
  (about 6.45 s) is meant.
- Ramp-up rates of the designer Ip exceed the 0.2 MA/s rule (0.85-1.0 MA/s at 1.1-3.1 s, 0.22-0.27 MA/s at 18-65 s): kept as
  designed; supply margins in the ramp-up not checked.
- RESOLVED 2026-12-09 (fourth pass, branch 128.8176 s at/before the 128.82 s trip): Branch time (2026-12-09): T1/T2 branch at 129.2176 s, the trip in the new design run is 128.73 s (128.97 s on the T1/T2 grid);
  realign (rebuild T1/T2 at the tick nearest the trip and rerun) or accept the 0.25-0.49 s offset ("Run mapping").
- **T2 PF1 47.98 kA at 169.22 s (segment 41), 0.02 kA below the 48 kA limit** (2026-12-09): no headroom for the 41 references.
  Fourth pass: PF1 48.02 kA at 168.82 s, 0.02 kA above the limit: the 41 references are not realisable at that slice.
- **CS3L 45.16 kA at 2.12 s, 0.16 kA above its 45 kA limit** (fourth pass, 2026-12-09; third pass 44.21 kA): every run, ramp-up
  between the designed 1.5176 / 2.7176 s keyframes at the designer 0.85-1.0 MA/s; options: redesign the two early shapes
  (position or size; the library maps cover only the keyframe times), slower early Ip, or a keyframe near 2.1 s.
- end_of_flux in the nominal design (2026-12-09, fourth pass): CS1 +42 kA (IMAS) at 128.82 s in `_story_design_lib_20261209_124119`;
  derived (no PSC replay run): 21 at 128.82 s, 23 at 136.43 s, 42 at 143.82 s, STOP at 203.92 s. SUPERSEDED (third pass): CS1 +42 kA (IMAS) at 128.73 s in the design run `_story_design_lp_20261208_210211`
  (PDS inverse-mode estimate, 5 s slice spacing), before the 147.884 s ramp-down knot. Derived from the crossing and the watchdogs
  (no PSC replay run): 21 at 128.73 s, 23 at 136.34 s, 42 at 143.73 s, STOP at 203.83 s. SUPERSEDED (2026-12-03): the design run's CS1 crosses -42 kA (PCS) at 130.44 s (PDS inverse-mode estimate, run
  `..._saw02_fix_ipp_20261201_083752`; the direct mode will decide), before the 147.849 s ramp-down knot, so the nominal flat top
  ends by end of flux. Derived from the crossing and the watchdogs (no PSC replay run): 21 at 130.44 s, 23 at 137.96 s, 42 at
  145.49 s, STOP at 205.59 s. SUPERSEDED: first pass 23 at 137.92, 42 at 145.44, STOP at 205.54 s (21 ramp 7.476 s); 132.8 s with
  the run `_20261122_224152` (Python PSC replay: 21 at 132.8 s, 23 at 140.278 s, 42 at 147.803 s, STOP at 207.905 s) and the
  ~119.5 s trip of the DINA-based plan.
- RESOLVED 2026-12-09 (T1 `_story_T1_lp_20261208_210211`: PF1 max 46.70 kA): **T1_eof PF1 above its 48 kA limit in the last 8.5 s of the run (segment 42, |Ip| < 2.7 MA)**: the story's 42 references are
  not realisable there; options: a ramp-down shape with less PF1 at low Ip, end 42 earlier (higher ip-stop), or accept MCM6.
- RESOLVED 2026-12-09 (the story runs converged): T1_eof and T2_eof stopped at `max_iterations` 5 above the 1 kA tolerance (1.47 and 1.07 kA): rerun with more iterations, or
  accept.
- RESOLVED 2026-12-09 (current designer waveform, no spike): Designer Ip spike 15.063 -> 15.255 -> 15.069 MA at 120.118-120.188 s (6.4 MA/s, beyond any supply capability) is in the
  nominal Ip reference and in every run; to be removed in the designer waveform.
- SUPERSEDED 2026-12-09 (designer end rule `end_to_zero`, Ip = 0 at 217.206 s): The designer waveform ends at 1.57 MA (210.664 s) with a step to 0; Ip = 0 at 217.998 s is ours (designer's last rate).
- RESOLVED 2026-12-09 (the story runs and this story use the current file): The current `cases/input/pulse_design/105073/waveforms.yaml` differs from the copy the `_saw02_fix_ipp` runs used (flat-top
  knots 121.988 s 15.139 MA and 147.884 s 15.095 MA instead of 117.378-147.849 s; first knots 1.102 / 1.202 / 1.308 s): this story
  follows the runs' copy.
- RESOLVED 2026-12-03 (second pass): T1/T2 branch (now at 130.4176 s), segments 1-2 references (design run), interface initial
  values (1.5176 s slice of the design run), ip_knots at the branch (designer Ip). First-pass statements: the T1/T2 runs branched
  at 100.0176 s gave a `CSPF_curr_ref` step of up to 5.0 kA at the 21 entry; segments 1-2 had no references; the
  `psc.references` were the 115.817598 s slice of the run `_20261122_224152`; GAP25 was not found in the first-pass T1 run from
  134.9 to 165.9 s and in T2 from 128.9 to 148.4 s (all SUPERSEDED).
- ip_too_high and z_excursion in the ramp-up: not armed (plan "to be defined").
- Isoflux references (MCM2-4) cannot be carried today: the converter's run references are `Rpl_ref`, `Zpl_ref`, `Gaps_ref`
  and `CSPF_curr_ref` only (`export_psc_config.py` `RUN_REFS`), the controller wrapper reads no isoflux or X-point PSC output
  (`controllers/CCS/mcls/model_build/build_mcls_controller_wrapper.m`: force, CSPF, Rpl, Zpl, Gaps; FluxContrErr and RXP/ZXP
  constant 0), and the psps-dto isoflux point / X-point slots stay placeholders. Needed: isoflux control points and X-point per
  run slice (reader), PS.xml outputs, wrapper wiring into shapeIp's isoflux inputs, psps-dto mapping.
- Initiation: the PSC starts its plasma scenario only above `run_plasma_ip_min` 0.1 MA (`{ip_ip__meas} > 1e5`, reached at
  about 1.2 s), so segment 0 cannot run on the PSC clock as designed; coil references for 0-11.1 s need an inverse extension of
  the design run to the early ramp-up (the converged design run `_saw02_fix_ipp` starts at 1.5176 s, see above).

## History: second-pass inputs (2026-12-03, SUPERSEDED 2026-12-09)

Regenerate (2026-12-03):

```
R=cases/runs/inverse_convergence_105073_design_indep_ne_presc_bgb1p0_saw02_fix_ipp
D=${R}_20261201_083752
T1=${R}_T1_eof_20261203_103907
T2=${R}_T2_eof_20261203_103910
C=cases/input/psc/full_ip_story_mockup
python preprocessing/psps/ip_waveform_export/ip_waveform_export.py --yaml $C/full_ip_story_mockup.yaml --out-dir <dir> \
    --psc-config --refgen --ids --psps-dto --coil-run rampup_limiter=$D --coil-run rampup_elongated=$D \
    --coil-run rampup_diverted=$D --coil-run flattop=$D --coil-run rampdown_early=$D --coil-run rampdown_late=$D \
    --coil-run eof_rampdown_a=$T1@130.4176 --coil-run eof_rampdown_b=$T1@137.9196 \
    --coil-run prem_term_slow=$T1@145.4176 --coil-run prem_term_fast=$T2@141.5216
python preprocessing/psps/make_mcls_psc_config.py <dir>/psc_config_full_ip_story_mockup <dir>/psc_config \
    --design $C/full_ip_story_mockup.yaml --mcls-table $C/mcls_table.yaml
```

Copy `<dir>/psc_config/`, `<dir>/ids/`, the RefGen file and the two psps-dto files (renamed `*_coilff.json`) here. Needs
imas-python (module `IMAS-MUSCLE3/1.0.0-intel-2025b-pds`). `parse-psps-file -v -f`: Succes for both psps-dto files (2026-12-03,
second pass).

Run mapping (2026-12-03, second pass; inverse runs with TORAX BgB 1.0 + sawtooth s_crit 0.2 and the prescribed designer Ip):

- design run `_20261201_083752` (converged at iteration 3, starts at 1.5176 s) -> segments 1-6;
- T1_eof `_T1_eof_20261203_103907` (case `..._saw02_fix_ipp_T1_eof`, Slurm job 1355520): branch at the TORAX grid tick
  130.4176 s nearest the 130.44 s trip (the grid is 1.5176 + 0.1 k s; the case solve grid has a slice there), knots from the
  designer Ip at the branch 15.0808 MA (`remap_shapes_on_ip.py --ip-branch`, new option) to 11.92 MA at 145.4176 s, then 0.2 MA/s
  to 0 at 205.0176 s (run to |Ip| = 1 MA at 199.92 s) -> 21 at 130.4176 s, 23 at 137.9196 s (Ip 13.5 MA), 42 at 145.4176 s;
- T2_eof `_T2_eof_20261203_103910` (job 1355521): same branch, 0.211 MA/s to 12.7367 MA at 141.5216 s, then 0.3 MA/s to 0 at
  183.977 s (run to 180.42 s) -> 41 at 141.5216 s.

Coverage: rampdown_late 9.7 of 20.3 s, 42 54.5 of 60.1 s, 41 38.4 of 50.8 s (then held). Both termination runs end at
`max_iterations` 5 without meeting the 1 kA tolerance (max|dI| T1_eof 7.6 / 1.55 / 1.17 / 1.47 kA, T2_eof 7.9 / 4.15 / 2.09 / 1.07
kA at iterations 1-4); 2 NICE-rejected slices each (T1_eof 104.92, 145.92 s; T2_eof 104.92, 180.42 s), dropped by the reader.
Branch continuity: design run vs T1_eof at 130.4176 s within 0.46 kA, 0.03 mm in Z (first pass: 5.0 kA, 10.8 mm). SUPERSEDED
inputs: T1 `_T1_20261202_222849` at 100.0176 / 107.4936 / 115.0176 s and T2 `_T2_20261202_222852` at 111.1216 s (first pass,
branch 100.0176 s); D, T1, T3 of 2026-11-30 (`_design_20261122_224152`, `_T1_eof_chain_psibtorax_20261123_110814` at
119.55 / 127.026 / 134.55 s, `_T3_z_exc_termination_psibtorax_20261124_011648` at 130.654 s).

Coil limits (pf_active, A per turn, limits CS 45 kA, PF1/PF6 48 kA, PF2-PF5 55 kA): design run within (CS3L 44.1 kA in the
ramp-up, PF1 46.1 kA at 198.9 s); T2_eof within (CS1 42.0, PF4 46.3 kA); **T1_eof exceeds the PF1 limit: 48.1-50.5 kA from
191.4 to 199.9 s run time (|Ip| 2.7 -> 1.0 MA), i.e. the last part of segment 42** (segment time 46-54.5 s). No CS coil reaches
42 kA after the branch in either run (CS1 41.97 kA at 130.92 s, then lower). Supply voltages not checked (inverse mode).

Gaps not found by NICE (PS.xml / psps-dto carry values interpolated from the found slices, `fill_unset`), and whether gap
control (MCLS ShapeIpControlMode 4 = MCM5) uses them:

| Run | Gap | Run time (s) | Story segment | Gap control |
|---|---|---|---|---|
| design | GAP08, GAP21, GAP25, GAP48 | 1.52-10.92 (GAP48 also 204.42-207.41) | 1, 2 (rampdown_late) | no (MCM0-3); **yes** in rampdown_late (MCM5 kept) |
| T1_eof | GAP48 | 190.42-199.92 | 42, segment time 45-54.5 s | **yes** (MCM5) |
| T1_eof | GAP25 | found everywhere after the branch | - | - |
| T2_eof | GAP25 166.42-172.42, GAP21 168.42-179.42, GAP48 174.42-179.92 | | 41, segment time 25-38 s | no (MCM6 forced, ShapeIpControlMode 0) |

