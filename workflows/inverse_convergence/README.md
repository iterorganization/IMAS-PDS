# inverse_convergence

## What it does

A MUSCLE3 workflow that drives a NICE free-boundary inverse equilibrium and TORAX transport
to a self-consistent pulse via an outer Picard loop.
Each iteration the loop:

- sends the whole-trace pulse to the waveform editor(target equilibrium, core_profiles, coil-current seed)
- The `waveform_editor`: 
  - overlays the designed Ip(t)/B0 onto the target equilibrium
  - Mirrors core_profiles through unchanged
  - Imports the EC power
  - Re-exports the scenario's static wall/pf_passive/iron_core machine description
    to the NICE inverse
- One `nice_imas_inv_muscle3` receives the whole trace and solves it in batch mode
- its equilibrium goes to TORAX, whose evolved profiles and NICE's coil currents return to the loop.

It converges when the max coil-current change between iterations drops below `loop.tolerance`
An `imas-validator` actor checks the converged pf_active against the `iter-olc` ruleset.

`equilibrium` is the `nice_inverse` submodel (`workflow.ymmsl`): `psi_anchor`, one NICE inverse
actor and `recorder_equilibrium` on its output. Batch mode splits the trace into chunks of
consecutive slices, one per thread, each warm-starting along the chunk; from the second Picard
iteration each slice restarts from its own previous solution. `psi_anchor` shifts each slice's
`profiles_1d.psi` onto the designed `psi_boundary`, which NICE reads its boundary-flux target
from via `psi[-1]`: a no-op on iteration 1, tens of Wb once the state has been through TORAX.

Structure lives entirely in `workflow.ymmsl`; everything scenario- and run-specific lives
in the case.

## Running it

Build a case folder for a shot, then hand it to SLURM:

```bash
bin/pds-create-case inverse_convergence 105084       # -> cases/inverse_convergence_105084
sbatch bin/pds-run-case.sbatch cases/inverse_convergence_105084
```

`pds-create-case` stacks: `workflow.ymmsl`, this workflow's `settings.ymmsl`, and
`cases/overrides/inverse_convergence_<shot>.ymmsl`.

The `settings.ymmsl` contains (all templated from `${SHOT}`):

- Resources
- Solver config
- This workflow's own `waveforms.yaml` pulse-design template
- The input DBEntry

If an override file was used it is ran by `pds-run-case.sbatch` under `muscle_manager`, writing to `cases/runs/<case>`.

Scenarios available: 105073, 105078, 105084, 105092, 105099, plus `105084_literal` (same
source data as 105084, a literal rather than loop-designed pulse).

`preprocess.sh` builds the input DBEntry from the shot's DINA run into the case (`preprocess/in`, `preprocess/in_md`, see
`preprocessing/dina/scenario_input.sh`). The pulse design (`waveforms.yaml`) lives in this
workflow's own directory, and any per-shot variant or calibrated solver config lives under
`cases/overrides/`, so both are versioned and editable here.

## Solve grid

By default the loop solves every input equilibrium time within `loop.t_min`/`loop.t_max`. To
solve a coarser or piecewise grid instead, put a `solve_grid.yaml` in the case dir (or
`cases/overrides/inverse_convergence_<shot>_solve_grid.yaml`, which `pds-create-case` copies
there):

```yaml
solve_grid:
  t_start: 1.5176     # default: first input time
  t_end: 208.0        # default: last input time
  base_dt: 0.1        # tick spacing, default: the smallest dt
  period:             # each piece applies while t < until; the last has no until
    - {until: 20.0, dt: 0.2}
    - {until: 190.0, dt: 5.0}
    - {dt: 0.5}
  # or, instead of period, explicit times:  times: [1.5176, 2.0, ...]
```

Each due tick maps to the nearest input time (duplicates dropped); `loop.t_min`/`t_max` and
`loop.max_slices` still apply, and the grid spacing must not be finer than
`transport.torax.fixed_dt`. `pds-run-case.sbatch` validates the file and fails before starting
`muscle_manager` if it is wrong. `python workflows/lib/actors/solve_grid.py <case-dir>` prints
the times a case will solve.

## Assumptions

- The pulse design (Ip(t)/B0 boundary target) and the static machine description
  (wall/pf_passive/iron_core) are fixed for the whole run and are not part of the Picard
  iteration -- only the target equilibrium, core_profiles, and coil-current seed are carried
  around the loop.
- Convergence is judged purely on coil currents (`loop.tolerance`/`loop.rel_tolerance`), not on
  a residual of the equilibrium or profiles themselves.
- `equilibrium.nice` runs with 8 threads (`settings.ymmsl` resources), so the batch solve
  scales with the thread count up to the number of slices; `OMP_NUM_THREADS` in
  `lib/easybuild_programs.ymmsl` is overwritten by `resources: threads`.
- `loop.max_iterations` bounds the run regardless of whether `loop.tolerance` was reached --
  a run that hits the iteration cap without converging still produces output, so check the
  loop's own convergence log rather than assuming the presence of output means convergence.

## Input requirements

Produced by `preprocess.sh` at case creation (see `preprocessing/`).

- A DINA-derived source supplying the equilibrium boundary/target trace, plus `core_profiles`
  (electron/ion temperature and density) for TORAX and the EC power
  (`summary.heating_current_drive.power_ec`). The waveform editor sends only that power to
  TORAX, as a power-only `core_sources` `ec` source that the TORAX actor deposits with
  DINA's EC deposition shape; TORAX computes ohmic heating, radiation and the bootstrap
  current itself.
- `preprocess/torax_params.json` (`preprocessing/dina/torax_params.py`): the EC deposition
  shape, impurity ratios (TORAX computes Z_eff) and W radiation multiplier `config_torax.py` takes
  from the shot's DINA run.
- Machine descriptions for `pf_active`, `pf_passive`, `wall`, and `iron_core`.
- The `pf_active` machine description must have exactly one element per coil in the `elements`
  array of structures, and each coil must carry a resistance value -- both required by NICE
  inverse.

## Output

The sinks write into the run directory itself:

- `sink_equilibrium` writes the converged per-time-slice `equilibrium` and `pf_active` to
  `<run_dir>/out_nice`; `sink_transport` writes TORAX's evolved `equilibrium` and
  `core_profiles` to `<run_dir>/out_torax`.
- `recorder_equilibrium`/`recorder_transport` write distilled copies of the NICE and TORAX output for the
  muscle3-dashboard (`visualization/nice_inv.py` / `visualization/kinetic_profiles.py`).
