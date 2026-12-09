# Pulse-design preparation from a reference run

`prepare_waveforms_from_ref.py` turns a reference run (a DINA entry) into the inputs of an
inverse_convergence design case that hold only designed waveforms, no computed quantity of
the reference. It is driven by a config like `prepare_waveforms_from_ref.yaml` (105073):

| Key | Meaning |
|---|---|
| `reference` | IMAS URI of the reference run |
| `output` | output folder, relative to the repository |
| `waveforms[]` | `name`, `path` (IDS path of a scalar trace, e.g. `summary/global_quantities/ip/value`, or `derived/n_e_bar_outer_midplane`: TORAX's n_e_bar computed from the reference's psi(R, Z) and n_e(rho)) or `value` (a designer constant over the pulse), `optional` (skipped when the path is empty), `targets` (Waveform-Editor paths, each written with the same tendencies), `tolerance` (`relative`, `absolute`: the fit stays within max(relative·\|y\|, absolute) of every sample), optional `window: [t0, t1]`, optional `steps` (default true), optional `median_window` (s: the fit follows the reference's running median over that width, so excursions shorter than half of it are not drawn), optional `end_to_zero` (designer end rule: trailing zero tendencies dropped, a nonzero last value extended to 0 at the rate of the last ramp lasting at least 1 s, no step to 0) |
| `shapes` | `times` (keyframes), `base_case` (an inverse_convergence case whose input holds every reference time), `case` (the NICE keyframe case written from it) |
| `machine_description` | `static` (official MD-only entry), `coil_currents` and `vs3_currents` (`zero`, `from_reference`, or an inverse solution's URI for `coil_currents`; `vs3_currents` also per keyframe), optional `supply_voltages: [t0, t1]`, optional `times` |

Steps (PDS module loaded for imas; heavy work on Slurm):

```bash
CFG=preprocessing/pulse_design/prepare_waveforms_from_ref.yaml
python preprocessing/pulse_design/prepare_waveforms_from_ref.py waveforms $CFG   # <output>/waveforms.yaml
python preprocessing/pulse_design/prepare_waveforms_from_ref.py report $CFG      # <output>/fit_<name>.png
python preprocessing/pulse_design/prepare_waveforms_from_ref.py md $CFG          # <output>/md (also run by shapes)
python preprocessing/pulse_design/prepare_waveforms_from_ref.py shapes $CFG      # prints the sbatch line
sbatch --partition=all_debug --time=00:30:00 bin/pds-run-case.sbatch <case> <case>/overlay_keyframes.ymmsl
python preprocessing/pulse_design/prepare_waveforms_from_ref.py keyframes $CFG [run-dir]   # <output>/keyframes
```

- **Waveforms**: Douglas-Peucker on a per-sample tolerance (`preprocessing/dina/designer_waveforms.py`),
  knots rounded to 1 ms and to a tenth of the absolute tolerance (a power of ten), written as
  Waveform-Editor linear (`{to, end}`) and constant (`{value, end}`) tendencies; a one-sample jump
  over ten tolerances stays a step (the next tendency restarts with its own value). Tendency keys
  as in Waveform-Editor 0.3.2.dev154 (08eebe84): `tendencies/linear.py:91-119`,
  `tendencies/constant.py`, `waveform.py:116-136` (later tendency wins at a shared time, 0 outside).
- **Machine description** (`md`): the design of waveform-cooker's `add_dynamic`
  (`waveform-cooker/waveform_cooker/waveform_cooker.py:318-435`): read the static IDSs of the
  official MD entry, set the time array, assign each configured dynamic variable. Only pf_active
  gets dynamic data: coil currents (VS3U/VS3L by `vs3_currents`, the other coils by
  `coil_currents`) and, inside `supply_voltages`' window, supply voltages; coils and supplies
  match the reference by index (same 14 names and order, checked for 105073). NICE reads
  `pf_active.coil(i).current.data(kslice)` without a size check (`nice_imas.cc:4180-4188`), so an
  MD entry without currents cannot be given to it: the currents are always written, 0 A with `zero`.
  They are NICE's starting point and its regularisation reference for the free coils
  (`solver_inv.cpp:359-365, 402-403`: `IgNoTurns_ref`, weight 1/max(abserrIg, relerrIg·|Ig|)), and
  the fixed values of groups 11/12 (VS3).
- **waveforms.yaml**: the designed tendencies, the keyframe shapes by reference (`shapes`
  import: the keyframe entry interpolated onto the case's export times by
  `preprocessing/inverse_convergence/interpolate_keyframe_shapes.py`, outlines being 2-D),
  the machine description (`input_md` = `<output>/md`, whose coil currents NICE takes as prior
  and fixed VS3 values, at the closest keyframe) and the loop state (ports).
- **Shapes**: one pass of inverse_convergence without transport (`custom_implementations: null`
  for transport and its sinks; the loop then stops after NICE, `outer_convergence_loop.py`
  "no transport connected: single pass") on the keyframe times (`solve_grid.yaml` `times`), with
  the base case's NICE set-up and waveforms (DINA Ip, psi_boundary, p', FF'), `input_md` =
  `<output>/md`, and as boundary targets `<case>/targets`: the base case's input outlines at the
  keyframes cut to their closed loop around the magnetic axis (`closed_outline`: the closest pair of
  non-neighbouring points whose loop encloses the axis, i.e. the X-point or the closure; the PDS
  DINA input continues the separatrix down the divertor legs, or down a leg to z = -6 m at
  1.5176 s).
- **Keyframes**: each slice of the run's `out_nice` is checked (output_flag 0, more than 10
  boundary points, minor radius > 0.5 m, Ip within 1 % of the target, 90 % of the target
  outline points within 5 cm of the NICE boundary (the maximum, often at the X-point corner, is
  reported, not tested); accepted slices (equilibrium, pf_active) go to
  `<output>/keyframes`, the table to `keyframes_check.txt`, contours to `keyframes_<n>.png`.

105073, 13 keyframes, 2026-11-30 (jobs 1351567-1351570, cleaned targets, `config_nice_inverse` of
`cases/inverse_convergence_105073_solvegrid_smoke`): with `coil_currents: zero` NICE fails at
1.5176 s (output_flag -1) and 7 keyframes miss the target (90th percentile 5-14 cm); with
`coil_currents: from_reference` all 13 pass (90th percentile 0.2-1.2 cm, maximum 0.6-7.2 cm,
minor radius within 1.5 cm, Ip exact). `vs3_currents` changes nothing with that XML: VS3U/VS3L
come out at 0 A in every variant (fixed and penalised to zero).

## Design cases from the plasma-shape library

`design_clean_105073.yaml` drives a design that takes nothing from the reference after the
initial state (equilibrium and core_profiles at 1.5176 s) and its supply voltages there:

```bash
CFG=preprocessing/pulse_design/design_clean_105073.yaml
python preprocessing/pulse_design/prepare_waveforms_from_ref.py waveforms $CFG   # designer tendencies
python preprocessing/pulse_design/keyframes_from_library.py $CFG    # <output>/library_keyframes
python preprocessing/pulse_design/case_from_library.py $CFG <case-dir> [--branch T --ramp ...]
```

- `keyframes_from_library.py`: per designer keyframe the library shape's `outline_target`,
  the designer Ip and B0, psi_boundary held at the initial value and the prior coil currents
  I = Ip k_shape + psi_b k_flux.
- `case_from_library.py`: the case's loop source entry (iteration-0 state on the designer
  solve grid: keyframe outlines, the shape-editor profile rule with alpha, beta, gamma
  interpolated between the keyframe shapes, psi_boundary held), its `md` (official static MD,
  prior currents on the solve times, supply voltages inside `supply_voltages`) and
  `shapes_interp_imas`; with `--branch` an Ip-keyed termination branch as
  `remap_shapes_on_ip.py`, writing the branch Ip, EC power and n_e_bar tendencies into the
  case's waveforms yaml. `--prior-only` writes only the loop's `k_shape`, `k_flux`, `k_li` and
  `k_beta_pol` entries (the shapes' `current_model`, li_3_0 and beta_pol_0 as core_profiles in
  the last two), for a case built otherwise (keyed on its `tau_map.json` when it has one).
