"""Times the outer convergence loop solves, shared by outer_convergence_loop.py,
bin/pds-run-case.sbatch and cases/input/shape_editor_105073/make_shapes_interp.sh
(through main() below).

Without a solve grid the loop solves every stored equilibrium time within
loop.t_min/t_max. A solve grid is written in the case dir's solve_grid.yaml
(pds-create-case copies cases/overrides/<workflow>_<shot>_solve_grid.yaml there), with
the orchestrator's piecewise period syntax:

  solve_grid:
    t_start: 1.5176          # default: first stored time
    t_end: 208.0             # default: last stored time
    base_dt: 0.1             # tick spacing, default: the smallest dt
    period:                  # piece i applies while t < until_i; the last has no until
      - {until: 20.0, dt: 0.2}
      - {until: 190.0, dt: 5.0}
      - {dt: 0.5}
    # or, instead of period, explicit times:  times: [1.5176, 2.0, ...]

ymmsl settings take no list of dicts, so pds-run-case.sbatch converts the file
(flat_settings()) into loop.solve_grid_* settings stacked after the case's own.

As in pds/orchestrator/schedule.py, a tick t is due when t - t_last >= dt(t) - 1e-9 (the
first tick always). Due ticks map to the nearest stored slice, duplicates dropped;
loop.t_min/t_max and loop.max_slices still apply on top.
"""

import argparse
from itertools import pairwise
from pathlib import Path

import numpy as np

EPS = 1e-9
GRID_KEYS = {"t_start", "t_end", "base_dt", "period", "times"}


def due_ticks(t_start, t_end, base_dt, dts, untils):
    if len(untils) != len(dts) - 1:
        raise ValueError("solve_grid_period_until needs one entry less than _period_dt")
    due, last = [], None
    for i in range(round((t_end - t_start) / base_dt) + 1):
        t = t_start + i * base_dt
        dt = dts[int(np.searchsorted(untils, t, side="right"))]
        if last is None or t - last >= dt - EPS:
            due.append(t)
            last = t
    return due


def flat_settings(grid):
    """Validate a solve_grid.yaml mapping; return its loop.solve_grid_* settings."""
    if not isinstance(grid, dict) or set(grid) - GRID_KEYS:
        raise ValueError(
            "solve_grid takes t_start, t_end, base_dt and either period or times"
        )
    if ("period" in grid) == ("times" in grid):
        raise ValueError("solve_grid needs either period or times")
    flat: dict[str, float | list[float]] = {
        f"loop.solve_grid_{k}": float(grid[k])
        for k in ("t_start", "t_end", "base_dt")
        if k in grid
    }
    if grid.get("base_dt", 1.0) <= 0:
        raise ValueError("solve_grid base_dt must be > 0")
    if "times" in grid:
        if not grid["times"]:
            raise ValueError("solve_grid times is empty")
        flat["loop.solve_grid_times"] = [float(t) for t in grid["times"]]
        return flat
    period = grid["period"]
    if not period or any(
        not isinstance(p, dict) or set(p) - {"until", "dt"} for p in period
    ):
        raise ValueError("solve_grid period is a list of {until, dt} pieces")
    untils = [p.get("until") for p in period]
    if None in untils[:-1] or untils[-1] is not None:
        raise ValueError("every solve_grid period piece but the last needs an until")
    if any(b <= a for a, b in pairwise(untils[:-1])):
        raise ValueError("solve_grid period until values must increase")
    if any(p.get("dt") is None or p["dt"] <= 0 for p in period):
        raise ValueError("every solve_grid period piece needs a dt > 0")
    flat["loop.solve_grid_period_dt"] = [float(p["dt"]) for p in period]
    flat["loop.solve_grid_period_until"] = [float(u) for u in untils[:-1]]
    return flat


def solve_times(stored, get, fixed_dt=None):
    """Stored times to solve, or None without a solve grid. get(name) returns the
    solve_grid_<name> setting or None; fixed_dt is TORAX's step, which must not exceed
    the grid spacing (TORAX would return fewer slices than were solved)."""
    stored = np.asarray(stored, float)
    if get("times") is not None:
        req = np.asarray(get("times"), float)
    elif get("period_dt") is not None:
        dts = [float(d) for d in get("period_dt")]
        req = np.asarray(
            due_ticks(
                stored[0] if get("t_start") is None else float(get("t_start")),
                stored[-1] if get("t_end") is None else float(get("t_end")),
                min(dts) if get("base_dt") is None else float(get("base_dt")),
                dts,
                [float(u) for u in get("period_until") or []],
            )
        )
    else:
        return None
    half = 0.5 * np.max(np.diff(stored)) if len(stored) > 1 else 0.0
    if req.min() < stored[0] - half - EPS or req.max() > stored[-1] + half + EPS:
        raise ValueError(
            f"solve grid [{req.min()}, {req.max()}] s leaves the stored times "
            f"[{stored[0]}, {stored[-1]}] s; widen source.t_min/t_max"
        )
    times = sorted({float(stored[np.abs(stored - t).argmin()]) for t in req})
    if fixed_dt and len(times) > 1:
        gap, a, b = min((b - a, a, b) for a, b in pairwise(times))
        if gap < float(fixed_dt) - EPS:
            raise ValueError(
                f"solve times {a} and {b} s are closer than transport.torax.fixed_dt "
                f"= {fixed_dt} s: TORAX would return fewer slices than were solved; "
                "coarsen the solve grid or lower fixed_dt"
            )
    return times


def loop_times(stored, get, fixed_dt=None):
    """The loop's solve times; get(name) returns the loop's setting <name> or None."""
    times = solve_times(stored, lambda k: get(f"solve_grid_{k}"), fixed_dt)
    if times is None:
        times = [float(t) for t in stored]
    if get("t_min") is not None:
        times = [t for t in times if t >= float(get("t_min"))]
    if get("t_max") is not None:
        times = [t for t in times if t <= float(get("t_max"))]
    if get("max_slices"):
        times = times[: get("max_slices")]
    return times


def main():
    import yaml

    p = argparse.ArgumentParser(
        description="Print a case's loop solve times, comma-separated (settings stacked "
        "as bin/pds-run-case.sbatch does)"
    )
    p.add_argument("case_dir", type=Path)
    p.add_argument(
        "--with-torax",
        action="store_true",
        help="add TORAX's fixed_dt steps from the first solve time to the last",
    )
    p.add_argument(
        "--ymmsl",
        action="store_true",
        help="print <case_dir>/solve_grid.yaml as a ymmsl file of loop.solve_grid_* settings",
    )
    args = p.parse_args()
    grid = args.case_dir / "solve_grid.yaml"
    flat = (
        flat_settings((yaml.safe_load(grid.read_text()) or {}).get("solve_grid"))
        if grid.exists()
        else {}
    )
    if args.ymmsl:
        print(
            yaml.safe_dump({"ymmsl_version": "v0.2", "settings": flat}, sort_keys=False)
        )
        return
    import imas

    settings = {}
    for name in ("workflow_settings", "scenario_settings", "preprocess_settings"):
        f = args.case_dir / f"{name}.ymmsl"
        if f.exists():
            settings.update(yaml.safe_load(f.read_text()).get("settings") or {})
    settings.update(flat)
    with imas.DBEntry(settings["source.source_uri"], "r") as entry:
        stored = np.asarray(entry.get("equilibrium", lazy=True).time, float)
    stored = stored[
        (stored >= settings.get("source.t_min", -np.inf))
        & (stored <= settings.get("source.t_max", np.inf))
    ]
    fixed_dt = settings.get("transport.torax.fixed_dt")
    times = loop_times(stored, lambda k: settings.get(f"loop.{k}"), fixed_dt)
    if args.with_torax:
        step = float(settings["transport.torax.fixed_dt"])
        n = int(np.floor((times[-1] - times[0]) / step + EPS))
        times = np.concatenate([times, times[0] + step * np.arange(n + 1)])
    print(",".join(f"{t:.10f}" for t in np.unique(np.round(times, 10))))


if __name__ == "__main__":
    main()
