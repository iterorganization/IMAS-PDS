"""Pulse-design preparation from a reference run (README.md next to this file).

prepare_waveforms_from_ref.py waveforms <config>   # tendencies -> <output>/waveforms.yaml
prepare_waveforms_from_ref.py shapes <config>      # NICE keyframe case from shapes.base_case
prepare_waveforms_from_ref.py keyframes <config> [run-dir]   # -> <output>/keyframes + checks
"""

import argparse
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from preprocessing.dina.designer_waveforms import evaluate, fit, tendencies  # noqa: E402

HEAD = """globals:
  dd_version: 4.0.0
  imports:
    # official machine description topped up with the explicit dynamic data of the config
    # (coil currents: NICE's prior and fixed VS3 values; supply voltages), see the md step
    input_md: "imas:hdf5?path=MD_URI"
    # the keyframes interpolated onto the case's export times:
    # preprocessing/inverse_convergence/interpolate_keyframe_shapes.py <keyframes> <this>
    shapes: "imas:hdf5?path=${CASE_DIR}/shapes_interp_imas"
    eq: {port: equilibrium_in}
    cp: {port: core_profiles_in}

machine_description:
  wall/*:
    - {ref: input_md}
  pf_passive/*:
    - {ref: input_md}
  iron_core/*:
    - {ref: input_md}
  pf_active/*:
    - {ref: input_md}

state:
  equilibrium/time_slice/profiles_1d/psi:
    - {ref: eq}
  equilibrium/time_slice/profiles_1d/f_df_dpsi:
    - {ref: eq}
  equilibrium/time_slice/profiles_1d/dpressure_dpsi:
    - {ref: eq}
  core_profiles/global_quantities/v_loop:
    - {ref: cp}
  core_profiles/profiles_1d/time:
    - {ref: cp}
  core_profiles/profiles_1d/grid/rho_tor_norm:
    - {ref: cp}
  core_profiles/profiles_1d/grid/psi:
    - {ref: cp}
  core_profiles/profiles_1d/electrons/temperature:
    - {ref: cp}
  core_profiles/profiles_1d/electrons/density:
    - {ref: cp}
  core_profiles/profiles_1d/t_i_average:
    - {ref: cp}

targets:
  # r0 of the official machine description (tf IDS), not of the reference
  equilibrium/vacuum_toroidal_field/r0:
    - {ref: input_md, path: tf/r0}
  equilibrium/time_slice/global_quantities/psi_boundary:
    - {ref: shapes, interp: linear}
  equilibrium/time_slice/boundary/outline/r:
    - {ref: shapes}
  equilibrium/time_slice/boundary/outline/z:
    - {ref: shapes}
  core_sources/source(1)/identifier/name:
    - {value: ec}
"""


def read_trace(uri, path):
    """(time, values) of a time-dependent scalar IDS leaf."""
    import imas

    if path == "derived/n_e_bar_outer_midplane":
        return n_e_bar_outer_midplane(uri)
    name, *attrs = path.split("/")
    with imas.DBEntry(uri, "r") as entry:
        node = ids = entry.get(name, lazy=True, autoconvert=False)
        for a in attrs:
            node = getattr(node, a)
        t = np.asarray(ids.time, dtype=float)
        return t, np.asarray(node, dtype=float)


def n_e_bar_outer_midplane(uri, dt=0.2):
    """TORAX's n_e_bar (torax/_src/core_profiles/getters.py:125-140): n_e averaged in R along
    the outer midplane, magnetic axis to separatrix, from the reference's psi(R, Z) and
    core_profiles n_e(rho_tor_norm), on equilibrium slices at least dt apart."""
    import imas
    from scipy.interpolate import RegularGridInterpolator

    out_t, out_y = [], []
    with imas.DBEntry(uri, "r") as entry:
        eq = entry.get("equilibrium", lazy=True, autoconvert=False)
        cp = entry.get("core_profiles", lazy=True, autoconvert=False)
        te, tc = np.asarray(eq.time), np.asarray(cp.time)
        last = -np.inf
        for i, t in enumerate(te):
            ts = eq.time_slice[i]
            if (
                t - last < dt
                or len(ts.profiles_2d) == 0
                or abs(ts.global_quantities.ip) < 1e5
            ):
                continue
            last = t
            p2, p1, ax = (
                ts.profiles_2d[0],
                ts.profiles_1d,
                ts.global_quantities.magnetic_axis,
            )
            r, z = np.asarray(p2.grid.dim1), np.asarray(p2.grid.dim2)
            psi = RegularGridInterpolator((r, z), np.asarray(p2.psi))
            psi1 = np.asarray(p1.psi)
            rs = np.linspace(ax.r, r[-1], 400)
            psin = (psi(np.stack([rs, np.full_like(rs, ax.z)], 1)) - psi1[0]) / (
                psi1[-1] - psi1[0]
            )
            k = int(np.argmax(psin >= 1.0))
            if k < 2:
                continue
            rho = np.interp(
                psin[:k], (psi1 - psi1[0]) / (psi1[-1] - psi1[0]), p1.rho_tor_norm
            )
            c = cp.profiles_1d[int(np.argmin(np.abs(tc - t)))]
            ne = np.interp(rho, c.grid.rho_tor_norm, c.electrons.density)
            out_t.append(t)
            out_y.append(np.trapezoid(ne, rs[:k]) / (rs[k - 1] - rs[0]))
    return np.asarray(out_t), np.asarray(out_y)


def running_median(t, y, width):
    """Running median of y(t) over `width` s, on a sample-and-hold resampling at the finest
    sample spacing (the reference's spacing varies): excursions shorter than width/2 go,
    monotonic stretches and steps stay unchanged."""
    from scipy.ndimage import median_filter

    dt = float(np.min(np.diff(t)))
    tu = np.arange(t[0], t[-1] + dt, dt)
    size = 2 * round(width / dt / 2) + 1
    held = y[np.searchsorted(t, tu, side="right") - 1]
    back = np.minimum(np.searchsorted(tu, t - 1e-9), tu.size - 1)  # first tu >= each t
    return median_filter(held, size, mode="nearest")[back]


def end_to_zero(segs):
    """Designer end rule: trailing zero segments dropped, a nonzero last value extended to 0 at
    the rate of the last ramp lasting at least 1 s (no step to 0)."""
    while segs[-1][1] == segs[-1][3] == 0:
        segs = segs[:-1]
    t0, v0, t1, v1 = next(
        s for s in reversed(segs) if s[1] != s[3] and s[2] - s[0] >= 1
    )
    end, last = segs[-1][2], segs[-1][3]
    if last:
        segs = [*segs, (end, last, end + abs(last * (t1 - t0) / (v1 - v0)), 0.0)]
    return segs


def fitted(cfg):
    for w in cfg["waveforms"]:
        if "value" in w:
            continue
        t, y = read_trace(cfg["reference"], w["path"])
        if "window" in w:
            keep = (t >= w["window"][0]) & (t <= w["window"][1])
            t, y = t[keep], y[keep]
        if "median_window" in w:
            y = running_median(t, y, w["median_window"])
        if y.size == 0 and w.get("optional"):
            print(f"{w['name']}: no data at {w['path']}, skipped", file=sys.stderr)
            continue
        tol = w["tolerance"]
        segs, err, ratio = fit(
            t,
            y,
            tol.get("relative", 0.0),
            tol.get("absolute", 0.0),
            w.get("steps", True),
        )
        if w.get("end_to_zero"):
            segs = end_to_zero(segs)
        yield w, t, y, segs, err, ratio


def cmd_waveforms(cfg, out):
    lines = [
        f"# Designer waveforms from {cfg['reference']}, written by",
        "# preprocessing/pulse_design/prepare_waveforms_from_ref.py: only waveforms (tendencies,",
        "# keyframe shapes by reference, port state), no computed quantity of the reference.",
    ]
    body, end = [], 0.0
    for w, _, _, segs, err, ratio in fitted(cfg):
        lines.append(
            f"# {w['name']} ({w['path']}): {len(segs)} tendencies, max error {err:.4g} "
            f"({ratio:.2f} of the tolerance)"
        )
        for k in w["targets"]:
            body += [f"  {k}:", *("    " + s for s in tendencies(segs))]
        end = max(end, segs[-1][2])
    for w in (w for w in cfg["waveforms"] if "value" in w):
        for k in w["targets"]:
            body += [f"  # {w['comment']}"] * ("comment" in w) + [
                f"  {k}:",
                f"    - {{value: {w['value']}, start: 0, end: {end:g}}}",
            ]
    out.mkdir(parents=True, exist_ok=True)
    (out / "waveforms.yaml").write_text(
        "\n".join(lines)
        + "\n"
        + HEAD.replace("MD_URI", str(out / "md"))
        + "\n".join(body)
        + "\n"
    )
    print(out / "waveforms.yaml")


def _mode(spec, t):
    """A top-up mode: a string, or {time: mode, ..., default: mode} per keyframe."""
    if not isinstance(spec, dict):
        return spec
    return next(
        (m for k, m in spec.items() if k != "default" and abs(k - t) < 1e-3),
        spec.get("default", "zero"),
    )


def cmd_md(cfg, out):
    """Official static MD topped up with the config's explicit dynamic data, as
    waveform-cooker's add_dynamic (static IDS read from the MD entry, time array set,
    each dynamic variable assigned): pf_active coil currents (VS3U/VS3L by vs3_currents,
    the others by coil_currents) and supply voltages inside supply_voltages' window."""
    import imas
    from imas.ids_defs import CLOSEST_INTERP

    md = cfg["machine_description"]
    times = [float(t) for t in md.get("times", cfg["shapes"]["times"])]
    shutil.rmtree(out / "md", ignore_errors=True)
    with (
        imas.DBEntry(md["static"], "r") as src,
        imas.DBEntry(cfg["reference"], "r") as ref,
        imas.DBEntry(f"imas:hdf5?path={out / 'md'}", "w") as dst,
    ):
        for name in ("wall", "pf_passive", "iron_core", "tf"):
            dst.put(src.get(name, autoconvert=False))
        pf = src.get("pf_active", autoconvert=False)
        pf.ids_properties.homogeneous_time = 1
        pf.time = times
        refs = [
            ref.get_slice("pf_active", t, CLOSEST_INTERP, autoconvert=False)
            for t in times
        ]
        prior = md.get("coil_currents", "zero")
        inv = refs
        if prior not in ("zero", "from_reference"):
            with imas.DBEntry(prior, "r") as e:
                inv = [
                    e.get_slice("pf_active", t, CLOSEST_INTERP, autoconvert=False)
                    for t in times
                ]
        window = md.get("supply_voltages")
        for i, coil in enumerate(pf.coil):
            vs3 = str(coil.name).startswith("VS3")
            cur = []
            for k, t in enumerate(times):
                mode = _mode(md.get("vs3_currents", "zero"), t) if vs3 else prior
                cur.append(
                    0.0
                    if mode == "zero"
                    else float(refs[k].coil[i].current.data[0])
                    if mode == "from_reference"
                    else float(inv[k].coil[i].current.data[0])
                )
            coil.current.data = cur
        for i, supply in enumerate(pf.supply):
            supply.voltage.data = [
                float(refs[k].supply[i].voltage.data[0])
                if window and window[0] <= t <= window[1]
                else 0.0
                for k, t in enumerate(times)
            ]
        dst.put(pf)
    print(out / "md")


def closed_outline(r, z, axis, gap=5):
    """The closed loop around the magnetic axis of an outline that runs on down divertor
    legs (or a limiter leg): cut at the closest pair of non-neighbouring points whose loop
    encloses the axis (the X-point or the closure), and closed."""
    from matplotlib.path import Path as Polygon

    d = np.hypot(r[:, None] - r[None], z[:, None] - z[None])
    idx = np.arange(r.size)
    d[np.abs(idx[:, None] - idx[None]) <= gap] = np.inf
    for k in np.argsort(d, axis=None):
        i, j = sorted(np.unravel_index(k, d.shape))
        loop = np.stack([r[i : j + 1], z[i : j + 1]], 1)
        if Polygon(loop).contains_point(axis):
            if not np.allclose(loop[0], loop[-1]):
                loop = np.vstack([loop, loop[:1]])
            return loop[:, 0], loop[:, 1]
    raise ValueError("no closed loop around the magnetic axis")


def cmd_shapes(cfg, out):
    import imas
    from imas.ids_defs import CLOSEST_INTERP

    s = cfg["shapes"]
    base, case = REPO / s["base_case"], REPO / s["case"]
    shutil.rmtree(case, ignore_errors=True)
    shutil.copytree(
        base, case, symlinks=True, ignore=shutil.ignore_patterns("__pycache__")
    )
    for f in [*case.glob("*.ymmsl"), *case.glob("config/*")]:
        f.write_text(f.read_text().replace(f"/{base.name}/", f"/{case.name}/"))
    times = [float(t) for t in s["times"]]
    # targets: the base case's input outlines at the keyframes, cut to their closed loop
    with (
        imas.DBEntry(f"imas:hdf5?path={case / 'preprocess/in'}", "r") as src,
        imas.DBEntry(f"imas:hdf5?path={case / 'targets'}", "w") as dst,
    ):
        for t in times:
            eq = src.get_slice("equilibrium", t, CLOSEST_INTERP, autoconvert=False)
            b = eq.time_slice[0].boundary.outline
            ax = eq.time_slice[0].global_quantities.magnetic_axis
            b.r, b.z = closed_outline(np.asarray(b.r), np.asarray(b.z), (ax.r, ax.z))
            dst.put_slice(eq)
    cmd_md(cfg, out)
    for f in case.glob("config/*waveforms*.yaml"):
        text = f.read_text()
        for old, new in (
            (
                r'    input_md: ".*"',
                f'    input_md: "imas:hdf5?path={out / "md"}"\n'
                f'    targets: "imas:hdf5?path={case / "targets"}"',
            ),
            (r"(outline/[rz]:\n)    - \{ref: input\}", r"\1    - {ref: targets}"),
            (
                r"(  pf_active/coil\(\*\)/current/data:\n)    - \{ref: input\}",
                r"\1    - {ref: input_md}",
            ),
        ):
            text, n = re.subn(old, new, text)
            assert n, f"{f}: {old} not found"
        f.write_text(text)
    (case / "solve_grid.yaml").write_text(
        yaml.safe_dump({"solve_grid": {"times": times}})
    )
    (case / "overlay_keyframes.ymmsl").write_text(
        "ymmsl_version: v0.2\nsettings:\n"
        f"  source.t_min: {min(times) - 0.01:g}\n  source.t_max: {max(times) + 0.01:g}\n"
        "  loop.t_min: 0.0\n  loop.t_max: 1000.0\n  loop.max_iterations: 1\n"
        "custom_implementations:\n"
        + "".join(
            f"  inverse_convergence.{c}: null\n"
            for c in ("transport", "sink_transport", "recorder_transport", "validator")
        )
    )
    print(
        f"sbatch --partition=all_debug --time=00:30:00 bin/pds-run-case.sbatch "
        f"{case.relative_to(REPO)} {case.relative_to(REPO)}/overlay_keyframes.ymmsl"
    )


def _distance(r, z, rr, zz):
    """Distance of each point (r, z) to the closed polyline (rr, zz)."""
    a = np.stack([rr, zz], 1)
    b = np.roll(a, -1, 0)
    p = np.stack([r, z], 1)[:, None, :]
    d = b - a
    u = np.clip(((p - a) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-30), 0, 1)
    return np.min(np.hypot(*(p - a - u[..., None] * d).transpose(2, 0, 1)), axis=1)


def cmd_keyframes(cfg, out, run_dir):
    import imas
    from imas.ids_defs import CLOSEST_INTERP

    times = [float(t) for t in cfg["shapes"]["times"]]
    dst_uri = f"imas:hdf5?path={out / 'keyframes'}"
    shutil.rmtree(out / "keyframes", ignore_errors=True)
    rows, outlines = [], []
    with (
        imas.DBEntry(f"imas:hdf5?path={run_dir / 'out_nice'}", "r") as src,
        imas.DBEntry(
            f"imas:hdf5?path={REPO / cfg['shapes']['case'] / 'targets'}", "r"
        ) as ref,
        imas.DBEntry(dst_uri, "w") as dst,
    ):
        for t in times:
            eq = src.get_slice("equilibrium", t, CLOSEST_INTERP, autoconvert=False)
            pf = src.get_slice("pf_active", t, CLOSEST_INTERP, autoconvert=False)
            de = ref.get_slice("equilibrium", t, CLOSEST_INTERP, autoconvert=False)
            ts, dts = eq.time_slice[0], de.time_slice[0]
            r, z = np.asarray(ts.boundary.outline.r), np.asarray(ts.boundary.outline.z)
            rr, zz = (
                np.asarray(dts.boundary.outline.r),
                np.asarray(dts.boundary.outline.z),
            )
            # target points to the NICE boundary (90th percentile tested, max reported);
            # NICE points to the target reported as dback
            dist = _distance(rr, zz, r, z) if r.size else np.array([np.inf])
            back = _distance(r, z, rr, zz) if r.size else np.array([np.inf])
            flag = int(eq.code.output_flag[0]) if len(eq.code.output_flag) else None
            ip, ipd = float(ts.global_quantities.ip), float(dts.global_quantities.ip)
            ok = (
                flag == 0
                and r.size > 10
                and ts.boundary.minor_radius > 0.5
                and abs(ip - ipd) <= 0.01 * abs(ipd)
                and np.percentile(dist, 90) < 0.05
            )
            rows.append(
                f"{t:9.4f} {float(eq.time[0]):9.4f} {flag!s:>4} {r.size:5d} "
                f"{float(ts.boundary.minor_radius):6.3f} {float(dts.boundary.minor_radius):6.3f} "
                f"{ip / 1e6:8.4f} {ipd / 1e6:8.4f} {100 * dist.max():7.2f} "
                f"{100 * np.percentile(dist, 90):6.2f} {100 * back.max():7.2f} {'OK' if ok else 'REJECT'}"
            )
            outlines.append((t, r, z, rr, zz, ok))
            if ok:
                dst.put_slice(eq)
                dst.put_slice(pf)
    table = (
        "# t_key    t_nice  flag  npts  a_nice a_ref  Ip_nice  Ip_ref  dmax_cm "
        "d90_cm dback_cm\n" + "\n".join(rows) + "\n"
    )
    (out / "keyframes_check.txt").write_text(table)
    print(table, end="")
    _plot_shapes(outlines, out)


def _plot_shapes(outlines, out, per_fig=4):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 16})
    for k in range(0, len(outlines), per_fig):
        fig, axs = plt.subplots(1, per_fig, figsize=(11.7, 6.3))
        for ax, (t, r, z, rr, zz, ok) in zip(
            axs, outlines[k : k + per_fig], strict=False
        ):
            ax.plot(rr, zz, color="0.6", lw=4, label="reference")
            ax.plot(r, z, color="C0" if ok else "C3", lw=1.8, label="NICE")
            ax.set_title(f"{t:g} s{'' if ok else ' REJECT'}", fontsize=16)
            ax.set_aspect("equal")
            ax.set_xlabel("R [m]")
        axs[0].set_ylabel("Z [m]")
        axs[0].legend(fontsize=14, loc="lower left")
        for ax in axs[len(outlines[k : k + per_fig]) :]:
            ax.axis("off")
        fig.tight_layout()
        fig.savefig(out / f"keyframes_{k // per_fig + 1}.png", dpi=200)
        plt.close(fig)


def cmd_report(cfg, out):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 16})
    for w, t, y, segs, err, ratio in fitted(cfg):
        tol = w["tolerance"]
        lim = np.maximum(tol.get("relative", 0.0) * np.abs(y), tol.get("absolute", 0.0))
        v = evaluate(segs, t)
        kt = [s[0] for s in segs] + [segs[-1][2]]
        fig, (a, b) = plt.subplots(
            2,
            1,
            figsize=(11.7, 6.3),
            sharex=True,
            gridspec_kw={"height_ratios": [3, 1.3]},
        )
        a.plot(t, y, color="0.6", lw=4, label="reference")
        a.plot(t, v, color="C0", lw=1.8, label=f"{len(segs)} tendencies")
        a.plot(kt, evaluate(segs, np.asarray(kt)), "o", color="C3", ms=6, label="knots")
        a.set_title(f"{w['name']}: max error {err:.3g} ({ratio:.2f} of tolerance)")
        a.legend(fontsize=14)
        b.plot(t, np.abs(v - y), lw=1.2, label="|error|")
        b.plot(t, lim, "--", color="C3", lw=1.2, label="tolerance")
        b.set_xlabel("time [s]")
        b.legend(fontsize=14, ncol=2, loc="upper left")
        for ax in (a, b):
            ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(out / f"fit_{w['name']}.png", dpi=200)
        plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("step", choices=["waveforms", "md", "shapes", "keyframes", "report"])
    p.add_argument("config", type=Path)
    p.add_argument("run_dir", type=Path, nargs="?")
    a = p.parse_args()
    cfg = yaml.safe_load(a.config.read_text())
    out = REPO / cfg["output"]
    out.mkdir(parents=True, exist_ok=True)
    if a.step == "keyframes":
        cmd_keyframes(
            cfg,
            out,
            a.run_dir or REPO / "cases/runs" / Path(cfg["shapes"]["case"]).name,
        )
    else:
        globals()[f"cmd_{a.step}"](cfg, out)


if __name__ == "__main__":
    main()
