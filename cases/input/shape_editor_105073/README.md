# ITER 105073 design keyframes (Waveform-Editor shape editor, NICE inverse)

Eleven plasma shapes of DINA pulse 105073, the targets of the `inverse_convergence` design case
(`cases/overrides/inverse_convergence_105073_design.ymmsl`).

| File | Content |
|---|---|
| `imas_11slices/` | DD 4.1.1 entry: `equilibrium` (boundary outline, boundary scalars, global quantities, contour-tree nodes) and `pf_active` (14 coil currents) at the 11 times. Only this entry holds the outlines. |
| `shapes_105073_11slices.yaml` | the same results as Waveform-Editor piecewise waveforms (90 scalar quantities, no outline) |
| `times11.csv` | the 11 times [s] |
| `make_shapes_interp.sh` | interpolates the keyframes onto a case's export times (`<case>/shapes_interp_imas`) |

Times (s) and topology: 4.0176, 7.0176, 10.0176 limited; 18.0176, 65.1176, 100.0176, 148.0143, 170.0143, 190.0143,
203.0143, 207.7643 diverted.

## How they were made

Not with the GUI: a headless driver replayed the shape editor's NICE inverse path (Waveform-Editor be9939d,
`NiceIntegration` unchanged), with NICE 3.0.0-intel-2025b-DD-4.1.1 and the machine description `ITER_MD/4/666666/3`.
Per keyframe: Plasma Properties "Load from IDS" (Ip, r0, B0, p' and FF') and reference shape "Equilibrium IDS" from
the DINA entry `imas:hdf5?path=/work/projects/pds/imasdb/ITER/4/105073/6` at that time. The DINA `boundary.outline`
was used as it is. No shape parameter, gap, point or weight was edited; no coil was fixed or penalised to zero; all
group weights 1. Each run started from NICE memory of the previous run of its session, and every session began with
the GUI start-up run. The keyframes come from three sessions (times in s, in run order): 4-100 from
start-up, 4, 7, 10, 18, 100; 65.1 from start-up, 4, 7, 10, 18, 100, 65.1; 148-207.8 from start-up, 4, 7, 10, 18, 65.1,
100, 148, 170, 190, 203, 207.8. All 11 converged (relresidX < 1e-10 within 40 iterations, output_flag 0).
The outlines were exported with `WaveformStore.store_boundary_outline` and
`ConfigurationExporter` of the Waveform-Editor branch `feature/export-boundary-outline` (a95e3df).

The entry is committed because it cannot be regenerated exactly: NICE's result depends on the session history.
Repeating the same chain gives identical currents, but changing the order of the slices before a keyframe changes its
coil currents by up to 5 kA, and a cold start changes the VS coil currents by about 30 kA, with the same shapes
within a few mm.

User guide (how these shapes were made and how to make your own):
`/home/ITER/schneim/public/git/pds/docs/shape_editor_105073/user_guide_design_shapes.html`.

## Use

```
bin/pds-create-case inverse_convergence 105073_design
bash cases/input/shape_editor_105073/make_shapes_interp.sh cases/inverse_convergence_105073_design
sbatch --partition=all --time=00:40:00 bin/pds-run-case.sbatch cases/inverse_convergence_105073_design
```

`make_shapes_interp.sh` needs the PDS module (`imas`) and the case's `preprocess/in`. It writes 685 slices
(11.12-207.76 s): the 38 DINA input times within `loop.t_min`/`loop.t_max` and TORAX's 0.3 s grid, with outlines
interpolated in r(theta) about (6.2, 0.5) m on 512 rays plus one per X-point, and a limiter-to-diverted step at
10.918 s (see `preprocessing/inverse_convergence/interpolate_keyframe_shapes.py`).
