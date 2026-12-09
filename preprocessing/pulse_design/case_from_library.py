"""Inverse_convergence case inputs from the plasma-shape library (README.md next to this file).

case_from_library.py <config> <case-dir> [--branch T --ramp dur=D:I|rate=R:I ...]
case_from_library.py <config> <case-dir> --prior-only

Times: the case's solve grid (solve_grid.yaml ticks, not mapped onto reference slices) and
TORAX's fixed_dt grid from the first of them. Writes into <case-dir>:

- source (the loop's source entry): equilibrium on the solve times, the initial state's slice
  (config `library.initial_state`) at the first, then the interpolated keyframe outline, the
  designer Ip, psi on a linear psi_n grid ending at the iteration-0 psi_boundary (config
  `flux_model`: the initial value minus a designer flux consumption; extent 0.5 mu0 r0 |Ip|
  as the loop's cold start) and the shape-editor profile rule p' = beta/r0 f,
  FF' = (1 - beta) mu0 r0 f, f = (1 - psi_n^alpha)^gamma, with the keyframe shapes' alpha,
  beta, gamma linear in time and amplitude |Ip| / (pi a^2 kappa) (NICE rescales the pair to
  Ip); the signs of psi and FF' are the initial state's. core_profiles: the initial slice.
- md: the official static MD, pf_active on the solve times with the library prior
  I = Ip k_shape + psi_b k_flux (the shapes' current_model at li_3_0, beta_pol_0, k linear in
  time between the keyframe shapes, psi_b the iteration-0 one, VS3 0) and the reference's
  supply voltages inside `supply_voltages`, 0 else; k_shape, k_flux, k_li, k_beta_pol:
  pf_active entries holding the current_model coefficients per coil on the solve times, for
  the loop's prior I = Ip k_shape + psi_b k_flux + Ip (li_3 - li_3_0) k_li
  + Ip (beta_pol - beta_pol_0) k_beta_pol (li_3_0, beta_pol_0 as core_profiles in the k_li,
  k_beta_pol entries).
- shapes_interp_imas: the keyframe interpolation (interpolate_keyframe_shapes.py).

--prior-only writes only the four coefficient entries, on the case's solve times keyed on the design
time of its tau_map.json (remap_shapes_on_ip.py; tau = t without it), for a case whose other
inputs come from elsewhere.

With --branch T (Ip-keyed as remap_shapes_on_ip.py): after T, |Ip| follows the ramps and every
other prescription is read at the design time tau where the ramp-down keyframes' |Ip| equals
it; config/inverse_convergence_105073_waveforms.yaml gets the branch Ip, EC power and n_e_bar
tendencies (the design ones up to T, after it the ramps and fits of the design values at tau),
and the solve times stop at the last with |Ip| >= --ip-stop.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[2]
# the repository, and remap_shapes_on_ip.py's directory for its sibling import
sys.path[:0] = [str(REPO), str(REPO / "preprocessing/inverse_convergence")]
from preprocessing.dina.designer_waveforms import evaluate, fit, tendencies  # noqa: E402
from preprocessing.inverse_convergence.interpolate_keyframe_shapes import (  # noqa: E402
    KeyframeInterpolator,
    read_keyframes,
    write_entry,
)
from preprocessing.inverse_convergence.remap_shapes_on_ip import (  # noqa: E402
    IpKeyed,
    ip_knots,
)
from workflows.lib.actors.solve_grid import due_ticks  # noqa: E402

MU0, R0 = 4e-7 * np.pi, 6.2
WAVEFORMS = "config/inverse_convergence_105073_waveforms.yaml"
IP = "equilibrium/time_slice/global_quantities/ip"
BRANCHED = {
    "ec_power": "core_sources/source(1)/global_quantities/power",
    "n_e_bar": "summary/line_average/n_e/value",
}
COEFFICIENTS = ("k_shape", "k_flux", "k_li", "k_beta_pol")


def segments(tend):
    """(t0, v0, t1, v1) of a Waveform-Editor tendency list as the `waveforms` step writes
    (float(): YAML 1.1 reads 8e+17 as a string)."""
    segs, t, v = [], 0.0, 0.0
    for d in tend:
        t0 = d.get("start", t)
        v0 = float(d.get("value", d.get("from", v)))
        v1 = float(d.get("value", d.get("to", v0)))
        segs.append((t0, v0, d["end"], v1))
        t, v = d["end"], v1
    return segs


def cut(segs, t_end):
    """The segments up to t_end, the one across it ending there."""
    out = [s for s in segs if s[2] <= t_end]
    out += [
        (t0, v0, t_end, v0 + (v1 - v0) * (t_end - t0) / (t1 - t0))
        for t0, v0, t1, v1 in segs
        if t0 < t_end < t1
    ]
    return out


def replace_block(text, key, lines):
    """Replace the `- ...` list below `  <key>:` in a waveforms yaml."""
    head, _, rest = text.partition(f"  {key}:\n")
    tail = rest.splitlines(keepends=True)
    while tail and tail[0].startswith("    - "):
        tail.pop(0)
    return head + f"  {key}:\n" + "".join(f"    {s}\n" for s in lines) + "".join(tail)


def write_coefficients(case, pf, shapes, at, taus, dd):
    """The shapes' current_model coefficients k_shape, k_flux, k_li, k_beta_pol [A/turn per
    A, per Wb, per A, per A] per coil of pf at the design times taus, written as pf_active
    entries on pf.time for the loop's prior (loop.pf_active_<k>); the k_li and k_beta_pol
    entries also hold core_profiles with the model's li_3_0 and beta_pol_0 there."""
    import imas

    models = [s["current_model"] for s in shapes]
    names = [str(c.name) for c in pf.coil]
    coef = np.zeros((4, len(names), len(taus)))
    for k, t in enumerate(taus):
        for j, key in enumerate(COEFFICIENTS):
            unit, scale = ("Wb", 1e3) if key == "k_flux" else ("MA", 1e-3)
            values = at(t, [m[f"{key}_kA_per_{unit}"] for m in models]) * scale
            for c, v in zip(shapes[0]["circuits"], values, strict=True):
                for coil in shapes[0]["circuit_coils"][c]:
                    coef[j, names.index(coil), k] = v
    ref = np.array(
        [at(t, [[m["li_3_0"], m["beta_pol_0"]] for m in models]) for t in taus]
    )
    for j, name in enumerate(COEFFICIENTS):
        for coil, row in zip(pf.coil, coef[j], strict=True):
            coil.current.data = row
        with imas.DBEntry(f"imas:hdf5?path={case / name}", "w", dd_version=dd) as e:
            e.put(pf)
            if j > 1:
                cp = e.factory.core_profiles()
                cp.ids_properties.homogeneous_time = 1
                cp.time = pf.time
                cp.global_quantities.li_3 = ref[:, 0]
                cp.global_quantities.beta_pol = ref[:, 1]
                e.put(cp)
    return coef


def main():
    import imas
    from imas.ids_defs import CLOSEST_INTERP

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("config", type=Path)
    p.add_argument("case_dir", type=Path)
    p.add_argument("--branch", type=float)
    p.add_argument("--ramp", action="append", default=[])
    p.add_argument("--ip-stop", type=float, default=1.0, help="MA")
    p.add_argument("--dt", type=float, default=0.1, help="TORAX fixed_dt [s]")
    p.add_argument("--prior-only", action="store_true")
    args = p.parse_args()
    cfg = yaml.safe_load(args.config.read_text())
    lib, out, case = cfg["library"], REPO / cfg["output"], args.case_dir.resolve()
    design = yaml.safe_load((out / "waveforms.yaml").read_text())["targets"]
    design_ip = segments(design[IP])

    kf_times = sorted(float(t) for t in lib["keyframes"])
    shapes = [
        yaml.safe_load(
            (Path(lib["path"]) / lib["keyframes"][t] / "shape.yaml").read_text()
        )
        for t in kf_times
    ]
    circuits = shapes[0]["circuits"]
    assert all(s["circuits"] == circuits for s in shapes)

    def at(tau, values):
        return np.array([np.interp(tau, kf_times, v) for v in np.transpose(values)])

    interp = KeyframeInterpolator(
        read_keyframes(f"imas:hdf5?path={out / 'library_keyframes'}")[0],
        switch_times=lib["switch_times"],
    )
    remap, tau = interp, lambda t: t
    ip = lambda t: float(evaluate(design_ip, np.array([t]))[0])  # noqa: E731
    grid = yaml.safe_load((case / "solve_grid.yaml").read_text())["solve_grid"]
    period = grid["period"]
    solve = np.array(
        due_ticks(
            grid["t_start"],
            grid["t_end"],
            grid["base_dt"],
            [q["dt"] for q in period],
            [q["until"] for q in period[:-1]],
        )
    )
    if args.prior_only:
        tm = case / "tau_map.json"
        tm = json.loads(tm.read_text()) if tm.exists() else {"t": solve, "tau": solve}
        with imas.DBEntry(cfg["machine_description"]["static"], "r") as src:
            pf = src.get("pf_active", autoconvert=False)
            dd = src.dd_version
        pf.ids_properties.homogeneous_time = 1
        pf.time = solve
        write_coefficients(
            case, pf, shapes, at, np.interp(solve, tm["t"], tm["tau"]), dd
        )
        print(
            f"{', '.join(COEFFICIENTS)} on {len(solve)} solve times {solve[0]}..{solve[-1]} s"
        )
        return
    if args.branch is not None:
        tb = args.branch
        knots = ip_knots(tb, ip(tb), args.ramp)
        remap = IpKeyed(interp, tb, knots, lib["t_rampdown"], "hold")
        tau, sign, design_ip_at = remap.tau, np.sign(ip(tb)), ip
        ip = lambda t: design_ip_at(t) if t <= tb else sign * remap.ip_abs(t)  # noqa: E731
        solve = solve[
            (solve <= tb) | (np.abs([ip(t) for t in solve]) >= args.ip_stop * 1e6)
        ]
    taus = [tau(t) for t in solve]
    ips = [ip(t) for t in solve]
    li = [s["beta_pol_li_3"]["nice"]["li_3"] for s in shapes]
    n_grid = int(np.floor((solve[-1] - solve[0]) / args.dt + 1e-9))
    shape_times = np.unique(
        np.round(np.r_[solve, solve[0] + args.dt * np.arange(n_grid + 1)], 10)
    )

    with imas.DBEntry(lib["initial_state"], "r") as e:
        dd = e.dd_version
        eq = e.get_slice("equilibrium", solve[0], CLOSEST_INTERP, autoconvert=False)
        cp = e.get_slice("core_profiles", solve[0], CLOSEST_INTERP, autoconvert=False)
    p1 = eq.time_slice[0].profiles_1d
    psib0 = float(eq.time_slice[0].global_quantities.psi_boundary)
    s_psi = 1.0 if p1.psi[-1] >= p1.psi[0] else -1.0
    s_ff = -1.0 if np.mean(p1.f_df_dpsi) < 0 else 1.0
    print(f"initial state {solve[0]}: psi_b {psib0:.3f} Wb, psi sign {s_psi}, FF' sign "
          f"{s_ff}, p' mean {np.mean(p1.dpressure_dpsi):.3g}")  # fmt: skip
    # iteration-0 boundary flux: psi_b0 - sign(Ip) Phi, Phi = C_E mu0 R0 (rise of |Ip|)
    # + (L_i |Ip|)(t) - (L_i |Ip|)(t0) + V_res (t - t_flattop)+, L_i = mu0 R0 li_3 / 2
    fm = cfg["flux_model"]
    tf = np.arange(solve[0], solve[-1] + 0.01, 0.01)
    i_abs = np.abs([ip(t) for t in tf])
    l_i = MU0 * R0 / 2 * np.interp([tau(t) for t in tf], kf_times, li)
    rise = np.r_[0.0, np.cumsum(np.clip(np.diff(i_abs), 0.0, None))]
    phi = (
        fm["ejima"] * MU0 * R0 * rise
        + l_i * i_abs
        - l_i[0] * i_abs[0]
        + fm["v_resistive"] * np.clip(tf - fm["t_flattop"], 0.0, None)
    )
    psibs = psib0 - np.sign(ips[0]) * np.interp(solve, tf, phi)
    print("iteration-0 psi_b [Wb]:", {round(t): round(p, 1) for t, p in
                                      zip(solve[::20], psibs[::20], strict=True)})  # fmt: skip
    eq.time = cp.time = solve[:1]
    eq.time_slice[0].time = cp.profiles_1d[0].time = solve[0]
    eq.vacuum_toroidal_field.b0 = [eq.vacuum_toroidal_field.b0[0]] + [
        interp.scalars(t)["b0"] for t in taus[1:]
    ]
    eq.time = solve
    eq.time_slice.resize(len(solve), keep=True)
    x = np.linspace(0.0, 1.0, 101)
    for k in range(1, len(solve)):
        alpha, beta, gamma, a, kappa = at(
            taus[k],
            [
                [s["profiles"][q] for q in ("alpha", "beta", "gamma")]
                + [s["descriptors"]["a_m"], s["descriptors"]["kappa"]]
                for s in shapes
            ],
        )
        f = (1 - x**alpha) ** gamma * s_ff * abs(ips[k]) / (np.pi * a**2 * kappa)
        ts = eq.time_slice[k]
        ts.time = solve[k]
        r, z, ts.boundary.type = remap.outline(solve[k])
        ts.boundary.outline.r, ts.boundary.outline.z = r, z
        ts.global_quantities.ip = ips[k]
        ts.global_quantities.psi_boundary = psibs[k]
        ts.profiles_1d.psi = psibs[k] - s_psi * 0.5 * MU0 * R0 * abs(ips[k]) * (1 - x)
        ts.profiles_1d.psi_norm = x
        ts.profiles_1d.dpressure_dpsi = beta / R0 * f
        ts.profiles_1d.f_df_dpsi = (1 - beta) * MU0 * R0 * f
    with imas.DBEntry(f"imas:hdf5?path={case / 'source'}", "w", dd_version=dd) as dst:
        dst.put(eq)
        dst.put(cp)

    md = cfg["machine_description"]
    window = md["supply_voltages"]
    with (
        imas.DBEntry(md["static"], "r") as src,
        imas.DBEntry(cfg["reference"], "r") as ref,
        imas.DBEntry(f"imas:hdf5?path={case / 'md'}", "w", dd_version=dd) as dst,
    ):
        for name in ("wall", "pf_passive", "iron_core", "tf"):
            dst.put(src.get(name, autoconvert=False))
        pf = src.get("pf_active", autoconvert=False)
        pf.ids_properties.homogeneous_time = 1
        pf.time = solve
        coef = write_coefficients(case, pf, shapes, at, taus, dd)
        for coil, ks, kf in zip(pf.coil, *coef[:2], strict=True):
            coil.current.data = ks * np.asarray(ips) + kf * psibs
        volts = [
            ref.get_slice("pf_active", t, CLOSEST_INTERP, autoconvert=False)
            if window[0] <= t <= window[1]
            else None
            for t in solve
        ]
        for i, supply in enumerate(pf.supply):
            supply.voltage.data = [
                0.0 if v is None else float(v.supply[i].voltage.data[0]) for v in volts
            ]
        dst.put(pf)
    write_entry(f"imas:hdf5?path={case / 'shapes_interp_imas'}", remap, shape_times, dd)

    if args.branch is not None:
        text = (case / WAVEFORMS).read_text()
        ip_segs = cut(design_ip, tb) + [
            (t0, sign * i0, t1, sign * i1)
            for t0, i0, t1, i1 in zip(
                knots[0][:-1], knots[1][:-1], knots[0][1:], knots[1][1:], strict=True
            )
        ]
        for key in (IP, "core_profiles/global_quantities/ip"):
            text = replace_block(text, key, tendencies(ip_segs))
        tt = np.arange(tb, solve[-1] + args.dt, args.dt)
        for w in cfg["waveforms"]:
            if w["name"] in BRANCHED:
                segs = segments(design[BRANCHED[w["name"]]])
                y = evaluate(segs, np.array([tau(t) for t in tt]))
                tol = w["tolerance"]
                post = fit(tt, y, tol.get("relative", 0.0), tol.get("absolute", 0.0))
                text = replace_block(
                    text, BRANCHED[w["name"]], tendencies(cut(segs, tb) + post[0])
                )
        (case / WAVEFORMS).write_text(text)
        print(f"branch at {tb} s: Ip knots {list(zip(*knots, strict=True))}")
    print(
        f"{len(solve)} solve times {solve[0]}..{solve[-1]} s, {len(shape_times)} shapes"
    )


if __name__ == "__main__":
    main()
