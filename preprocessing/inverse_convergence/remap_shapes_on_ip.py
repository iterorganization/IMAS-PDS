"""Branch an inverse_convergence case off its design pulse onto a new Ip trajectory, with
every design prescription after the branch keyed on Ip instead of time.

Before the branch time t_b the case is the design case: same input slices, same keyframe
interpolation (interpolate_keyframe_shapes.KeyframeInterpolator), same summary. From t_b on,
|Ip| follows piecewise-linear ramps (``--ramp dur=T:I`` reaches I MA in T s, ``--ramp
rate=R:I`` at R MA/s) from the design |Ip(t_b)| down to ``--ip-stop``, and every other
prescription is read at the design time tau(t) where the design Ip, in its ramp-down
(keyframes at or after ``--t-rampdown``, Ip linear in time between them), equals the case
Ip; tau holds the end keyframe outside the keyframe Ip range:

- outline (and boundary.type, b0): the design interpolation at tau(t);
- psi_boundary: ``--psib ip`` the design increment psi_b(tau(t)) - psi_b(tau(t_b)) added to
  psi_b(t_b) (continuous at t_b); ``--psib hold`` psi_b(t_b);
- input entry: equilibrium (closest input slice at tau, iteration-0 warm start),
  core_profiles (linear at tau, exact on input times: prescribed density) and
  summary power_ec (linear at tau), on the case times;
- tau_map.json (t, tau, |Ip|) for the case TORAX config (time-knotted settings at tau).
- ip_knots.csv (time_s, ip_MA: the |Ip| knots in MA) for the psps-dto exporter.

Slice times: the input times up to one dt before the TORAX grid point g_b <= t_b, g_b,
then every grid point (t0 + k dt, t0 the first input time >= t-min) after t_b to the last
with |Ip| >= ip-stop, so that iteration 0 and TORAX's closest slices coincide. The shapes
entry carries these times and the whole grid [t0, t_end], as the design shapes entry did.

usage:
  remap_shapes_on_ip.py <keyframe-uri> <input-uri> <out-dir> --branch T
      --ramp dur=15:11.92 --ramp rate=0.4:0 [--ip-stop 1.0] [--ip-branch MA] [--psib ip|hold]
      [--t-min 10] [--dt 0.3] [--t-rampdown 148] [--topology ...] [--switch-times ...]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from interpolate_keyframe_shapes import (
    TOPOLOGY_NAMES,
    KeyframeInterpolator,
    read_keyframes,
    write_entry,
)


def ip_knots(t_branch, ip0, ramps):
    """(t, |Ip| in A) knots: from (t_branch, |ip0|) through 'dur=T:I' / 'rate=R:I' ramps."""
    t, i = [t_branch], [abs(ip0)]
    for ramp in ramps:
        kind, rest = ramp.split("=")
        x, target = (float(v) for v in rest.split(":"))
        target *= 1e6
        t.append(t[-1] + (x if kind == "dur" else abs(i[-1] - target) / (x * 1e6)))
        i.append(target)
    return np.array(t), np.array(i)


def design_time_of_ip(interp, t_rampdown, ip):
    """Design time >= t_rampdown where the keyframe |Ip| equals |ip| (ends held)."""
    sel = interp.times >= t_rampdown
    t = interp.times[sel]
    i = np.abs([kf.ip for kf in interp.keyframes])[sel]
    if np.any(np.diff(i) >= 0):
        raise ValueError("design |Ip| is not decreasing over the ramp-down keyframes")
    return np.interp(np.abs(ip), i[::-1], t[::-1])


class IpKeyed:
    """The design interpolation with Ip, psi_b and the shape remapped after the branch."""

    def __init__(self, interp, t_branch, knots, t_rampdown, psib_mode):
        self.interp, self.t_branch, self.knots = interp, t_branch, knots
        self.t_rampdown, self.psib_mode = t_rampdown, psib_mode
        self.sign = np.sign(interp.scalars(t_branch)["ip"])
        self.psib_branch = interp.scalars(t_branch)["psi_boundary"]
        self.tau_branch = self.tau(np.nextafter(t_branch, np.inf))

    def __getattr__(self, name):  # centre, thetas, times, switch_times for write_entry
        return getattr(self.interp, name)

    def ip_abs(self, t):
        return np.interp(t, *self.knots)

    def tau(self, t):
        if t <= self.t_branch:
            return float(t)
        return float(design_time_of_ip(self.interp, self.t_rampdown, self.ip_abs(t)))

    def scalars(self, t):
        sc = self.interp.scalars(self.tau(t))
        if t > self.t_branch:
            sc["ip"] = self.sign * self.ip_abs(t)
            sc["psi_boundary"] = self.psib_branch + (
                sc["psi_boundary"]
                - self.interp.scalars(self.tau_branch)["psi_boundary"]
                if self.psib_mode == "ip"
                else 0.0
            )
        return sc

    def outline(self, t):
        return self.interp.outline(self.tau(t))


def case_times(input_times, t_min, dt, t_branch, t_end):
    """(slice times, TORAX grid up to t_end); see the module docstring."""
    t0 = min(t for t in input_times if t >= t_min)
    grid = t0 + dt * np.arange(int(np.floor((t_end - t0) / dt + 1e-9)) + 1)
    g_b = grid[grid <= t_branch][-1]
    before = [
        t for t in input_times if t_min <= t <= g_b - dt + 1e-9
    ]  # strictly within dt: dropped
    return np.array([*before, g_b, *grid[grid > t_branch]]), grid


def write_input(in_uri, out_uri, remap, times):
    """Case input entry: equilibrium, core_profiles and summary power_ec at tau(t)."""
    import imas
    from imas.ids_defs import (
        CLOSEST_INTERP,
        IDS_TIME_MODE_HOMOGENEOUS,
        LINEAR_INTERP,
    )

    with imas.DBEntry(in_uri, "r") as src:
        dd = src.get("summary", lazy=True).ids_properties.version_put.data_dictionary
        summ = src.get("summary", autoconvert=False)
        with imas.DBEntry(out_uri, "w", dd_version=str(dd)) as out:
            for t in times:
                tau = remap.tau(t)
                for name, mode in (
                    ("equilibrium", CLOSEST_INTERP),
                    ("core_profiles", LINEAR_INTERP),
                ):
                    s = src.get_slice(name, tau, mode, autoconvert=False)
                    s.time = [t]
                    aos = s.time_slice if name == "equilibrium" else s.profiles_1d
                    aos[0].time = t
                    out.put_slice(s)
            ts = np.asarray(summ.time)
            pec = np.asarray(summ.heating_current_drive.power_ec.value)
            fine = np.arange(remap.t_branch, times[-1] + 0.05, 0.05)[1:]
            new = imas.IDSFactory(str(dd)).new("summary")
            new.ids_properties.homogeneous_time = IDS_TIME_MODE_HOMOGENEOUS
            new.time = np.concatenate([ts[ts <= remap.t_branch], fine])
            new.heating_current_drive.power_ec.value = np.concatenate(
                [
                    pec[ts <= remap.t_branch],
                    np.interp([remap.tau(t) for t in fine], ts, pec),
                ]
            )
            out.put(new)
    return str(dd)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("keyframe_uri")
    p.add_argument("input_uri")
    p.add_argument("out_dir")
    p.add_argument("--branch", type=float, required=True)
    p.add_argument("--ramp", action="append", required=True)
    p.add_argument("--ip-stop", type=float, default=1.0, help="MA")
    p.add_argument(
        "--ip-branch", type=float, help="|Ip| at the branch, MA (default: keyframes)"
    )
    p.add_argument("--psib", choices=("ip", "hold"), default="ip")
    p.add_argument("--t-min", type=float, default=10.0)
    p.add_argument("--dt", type=float, default=0.3, help="TORAX fixed_dt [s]")
    p.add_argument("--t-rampdown", type=float, default=148.0)
    p.add_argument("--topology", default="limiter,limiter,limiter" + ",diverted" * 8)
    p.add_argument("--switch-times", default="10.918")
    p.add_argument("--centre", default="6.2,0.5")
    p.add_argument("--n-rays", type=int, default=512)
    args = p.parse_args(argv)

    import imas

    topology = [TOPOLOGY_NAMES[s.strip()] for s in args.topology.split(",")]
    kfs, _ = read_keyframes(args.keyframe_uri, topology)
    interp = KeyframeInterpolator(
        kfs,
        tuple(float(c) for c in args.centre.split(",")),
        args.n_rays,
        [float(s) for s in args.switch_times.split(",") if s.strip()],
    )
    ip0 = (
        interp.scalars(args.branch)["ip"]
        if args.ip_branch is None
        else args.ip_branch * 1e6
    )
    knots = ip_knots(args.branch, ip0, args.ramp)
    remap = IpKeyed(interp, args.branch, knots, args.t_rampdown, args.psib)
    t_end = np.interp(-args.ip_stop * 1e6, -knots[1], knots[0])
    with imas.DBEntry(args.input_uri, "r") as db:
        input_times = list(np.asarray(db.get("equilibrium", lazy=True).time, float))
    times, grid = case_times(input_times, args.t_min, args.dt, args.branch, t_end)
    out = Path(args.out_dir).resolve()
    dd = write_input(args.input_uri, f"imas:hdf5?path={out}/in", remap, times)
    shape_times = np.unique(np.concatenate([times, grid]))
    write_entry(f"imas:hdf5?path={out}/shapes_interp_imas", remap, shape_times, dd)
    (out / "tau_map.json").write_text(
        json.dumps(
            {
                "t": shape_times.tolist(),
                "tau": [remap.tau(t) for t in shape_times],
                "ip_abs": [abs(remap.scalars(t)["ip"]) for t in shape_times],
            }
        )
    )
    np.savetxt(
        out / "ip_knots.csv",
        np.c_[knots[0], knots[1] / 1e6],
        fmt="%.10g",
        delimiter=",",
        header="time_s,ip_MA",
        comments="",
    )
    print(
        f"Ip knots (s, MA): {[(round(a, 4), round(b / 1e6, 4)) for a, b in zip(*knots, strict=True)]}"
    )
    print(
        f"{len(times)} slices {times[0]:.4f}..{times[-1]:.4f} s, {len(shape_times)} shapes"
    )
    for t in times[times >= remap.t_branch - 2 * args.dt][:: max(1, len(times) // 40)]:
        sc = remap.scalars(t)
        print(
            f"t={t:9.4f} tau={remap.tau(t):9.4f} ip={sc['ip'] / 1e6:8.3f} MA "
            f"psi_b={sc['psi_boundary']:8.3f} Wb"
        )


if __name__ == "__main__":
    main()
