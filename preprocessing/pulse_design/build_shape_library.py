"""Plasma-shape library from reference keyframes (build_shape_library.yaml).

build_shape_library.py fit <config>      # alpha, beta, gamma fits of the reference p', FF'
build_shape_library.py run <config>      # NICE inverse, one case per entry (Slurm)
build_shape_library.py library <config>  # <staging>/<name>/shape.yaml + sheet.png, index.yaml
build_shape_library.py map <config> <name> [--priors]  # operating map of a staged shape (Slurm)
build_shape_library.py rebuild <config> [<name> ...]  # the library <source> with the current NICE (Slurm)

Each entry is a single-pass NICE inverse solution (prepare_waveforms_from_ref.py `shapes` on
the base case: its XML, the reference outline cut to the closed loop, the reference Ip and
psi_boundary) with the shape-editor profile rule p' = beta/r0 (1 - psi_n^alpha)^gamma,
FF' = (1 - beta) mu0 r0 (1 - psi_n^alpha)^gamma (Waveform-Editor
shape_editor/plasma_properties_calc.py::compute_profiles_from_params) fitted to the
reference p', FF' and given as arrays (NICE useInputAB=1 rescales them to Ip). NICE's prior
coil currents: I = Ip k_shape + psi_b k_flux of the build_prior inverse solution at the same
time, used once at build time. Accepted: the keyframe tool's check and every NICE current
within the MD limit. k_flux: regularised least-squares group currents
giving 1 Wb uniformly on the outline (Green's functions of the coil rectangles); k_shape =
(I_NICE - psi_b k_flux) / Ip; per-turn currents, Ip and psi in COCOS 17.
"""

import argparse
import datetime
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from os.path import commonprefix
from pathlib import Path

import numpy as np
import yaml
from matplotlib.path import Path as Polygon
from scipy.optimize import least_squares, minimize
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu
from scipy.special import ellipe, ellipk

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_waveforms_from_ref import (
    REPO,
    _distance,
    closed_outline,
    cmd_keyframes,
    cmd_shapes,
)

MU0 = 4e-7 * np.pi


def context(cfg):
    """Reference, base case, MD coils (filaments per NICE group, limits) and wall."""
    import imas

    prep = yaml.safe_load((REPO / cfg["prepare"]).read_text())
    xml = next((REPO / prep["shapes"]["base_case"]).glob("config/*nice_inverse.xml"))
    root = ET.parse(xml).getroot()
    index = [int(v) for v in str(root.findtext("coil_group_index")).split()]
    fixed = {int(v) for v in str(root.findtext("group_fixed_index")).split()}
    md = prep["machine_description"]["static"]
    with imas.DBEntry(md, "r") as e:
        pf, wall = (
            e.get("pf_active", autoconvert=False),
            e.get("wall", autoconvert=False),
        )
    names = [str(c.name) for c in pf.coil]
    groups = [
        [i for i, g in enumerate(index) if g == k] for k in sorted(set(index) - fixed)
    ]
    d = (np.arange(6) + 0.5) / 6 - 0.5
    fil, lim = [], []
    for g in groups:
        f, gl = [], []
        for c in (pf.coil[i] for i in g):
            for el in c.element:
                b = el.geometry.rectangle
                rr, zz = np.meshgrid(b.r + d * b.width, b.z + d * b.height)
                w = np.full(rr.size, float(el.turns_with_sign) / rr.size)
                f.append(np.stack([rr.ravel(), zz.ravel(), w], 1))
            # current_limit_max at the lowest tabulated field, 4.3 K
            t = np.asarray(c.temperature)
            gl.append(np.asarray(c.current_limit_max)[0, np.argmin(np.abs(t - 4.3))])
        fil.append(np.vstack(f))
        lim.append(min(gl))
    return {
        "prep": prep,
        "xml": xml,
        "names": names,
        "groups": groups,
        "circuits": [commonprefix([names[i] for i in g]) for g in groups],  # noqa: RUF071
        "fil": fil,
        "limit": np.asarray(lim),
        "wall": [
            (np.asarray(u.outline.r), np.asarray(u.outline.z))
            for u in wall.description_2d[0].limiter.unit
        ],
        "source": REPO / prep["shapes"]["base_case"] / "preprocess/in",
    }


def g_loop(R, Z, r, z):
    """Flux [Wb] at (R, Z) per ampere in a filament loop at (r, z)."""
    m = 4 * R * r / ((R + r) ** 2 + (Z - z) ** 2)
    return MU0 * np.sqrt(R * r / m) * ((2 - m) * ellipk(m) - 2 * ellipe(m))


def k_flux(ctx, r, z, alpha):
    """Group currents [A/turn per Wb] minimising |G k - 1|^2 / n + alpha^2 |k / 1 kA|^2 on
    200 points equally spaced along the outline, and the residual flux [Wb/Wb]."""
    s = np.r_[0, np.cumsum(np.hypot(np.diff(r), np.diff(z)))]
    u = np.linspace(0, s[-1], 200, endpoint=False)
    R, Z = np.interp(u, s, r)[:, None], np.interp(u, s, z)[:, None]
    G = np.stack(
        [(g_loop(R, Z, f[:, 0], f[:, 1]) * f[:, 2]).sum(1) for f in ctx["fil"]], 1
    )
    n, m = G.shape
    A = np.vstack([G / np.sqrt(n), alpha / 1e3 * np.eye(m)])
    k = np.linalg.lstsq(A, np.r_[np.ones(n) / np.sqrt(n), np.zeros(m)], rcond=None)[0]
    return k, G @ k - 1


def fit_profiles(psi, dp, ff, r0, constraint=None):
    """The profile rule fitted to p', FF' (as r0 p' and FF'/(mu0 r0), the two parts of j_phi
    at r0) with a free scale, least squares in the L2 norm over psi_n (trapezoid weights:
    the reference grid crowds the axis); relative errors of both together and of j_phi at
    r0. With constraint(alpha, beta, gamma) -> residuals, that L2 misfit is minimised
    subject to constraint == 0 (SLSQP from the unconstrained fit)."""
    x = (psi - psi[0]) / (psi[-1] - psi[0])
    w = np.sqrt(np.gradient(x))
    u, v = w * r0 * dp, w * ff / (MU0 * r0)

    def res(q):
        """Residual at log alpha, beta, log gamma with the best scale, and that scale."""
        f = w * (1 - x ** np.exp(q[0])) ** np.exp(q[2])
        c = np.r_[q[1] * f, (1 - q[1]) * f]
        lam = c @ np.r_[u, v] / (c @ c)
        return np.r_[u, v] - lam * c, lam

    def res2(p):
        f = w * (1 - x ** np.exp(p[0])) ** np.exp(p[1])
        return np.r_[u - f @ u / (f @ f) * f, v - f @ v / (f @ f) * f]

    best = min(
        (
            least_squares(res2, np.log(s), bounds=(np.log(0.05), np.log(100)))
            for s in [(0.5, 1), (1, 1), (2, 1), (1, 2), (2, 3), (4, 2)]
        ),
        key=lambda o: o.cost,
    )
    f = w * (1 - x ** np.exp(best.x[0])) ** np.exp(best.x[1])
    pu, pv = f @ u / (f @ f), f @ v / (f @ f)
    q = np.array([best.x[0], pu / (pu + pv), best.x[1]])
    norm = np.linalg.norm(np.r_[u, v])
    out = {}
    if constraint is not None:
        o = minimize(
            lambda q: (res(q)[0] @ res(q)[0]) / norm**2,
            q,
            method="SLSQP",
            bounds=[(np.log(0.05), np.log(100)), (-2, 3), (np.log(0.05), np.log(100))],
            constraints={
                "type": "eq",
                "fun": lambda q: constraint(np.exp(q[0]), q[1], np.exp(q[2])),
            },
            options={"eps": 1e-4, "ftol": 1e-10, "maxiter": 200},
        )
        q = o.x
        out["constraint_residual"] = np.asarray(
            constraint(np.exp(q[0]), q[1], np.exp(q[2]))
        )
        out["converged"] = bool(o.success)
    r, lam = res(q)
    f = (1 - x ** np.exp(q[0])) ** np.exp(q[2])
    return out | {
        "alpha": np.exp(q[0]),
        "beta": q[1],
        "gamma": np.exp(q[2]),
        "scale": lam,
        "rel_rms": np.linalg.norm(r) / norm,
        "rel_rms_j": np.linalg.norm(u + v - lam * w * f) / np.linalg.norm(u + v),
    }


def fb_setup(r, z, n=(129, 257)):
    """Finite-difference Grad-Shafranov operator (Delta* psi, psi = 0 outside) on the grid
    points inside the outline, LU-factorised; grid radii and cell area."""
    R1 = np.linspace(r.min() - 0.05, r.max() + 0.05, n[0])
    Z1 = np.linspace(z.min() - 0.05, z.max() + 0.05, n[1])
    dR, dZ = R1[1] - R1[0], Z1[1] - Z1[0]
    RR, ZZ = np.meshgrid(R1, Z1, indexing="ij")
    inside = (
        Polygon(np.stack([r, z], 1))
        .contains_points(np.stack([RR.ravel(), ZZ.ravel()], 1))
        .reshape(RR.shape)
    )
    idx = -np.ones(RR.shape, int)
    idx[inside] = np.arange(inside.sum())
    ii, jj = np.nonzero(inside)
    Rv, n0 = RR[ii, jj], np.arange(ii.size)
    rows, cols, vals = [n0], [n0], [np.full(ii.size, -2 / dR**2 - 2 / dZ**2)]
    for di, dj, c in (
        (1, 0, 1 / dR**2 - 1 / (2 * Rv * dR)),
        (-1, 0, 1 / dR**2 + 1 / (2 * Rv * dR)),
        (0, 1, np.full(ii.size, 1 / dZ**2)),
        (0, -1, np.full(ii.size, 1 / dZ**2)),
    ):
        k = idx[ii + di, jj + dj]
        rows, cols, vals = [*rows, n0[k >= 0]], [*cols, k[k >= 0]], [*vals, c[k >= 0]]
    L = coo_matrix(
        (np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
        shape=(ii.size, ii.size),
    )
    return {"lu": splu(L.tocsc()), "R": Rv, "A": dR * dZ}


def fb_globals(s, ip, a, b, g, r0):
    """beta_pol and li_3 (globals_2d definitions) of the fixed-boundary equilibrium with the
    profile rule, Ip and the outline of fb_setup (Picard on psi_n, psi per radian)."""
    R, A = s["R"], s["A"]
    xn, psi = ((R - R.mean()) / np.ptp(R)) ** 2 * 4, 0.0
    for _ in range(300):
        f = (1 - np.clip(xn, 0, 1) ** a) ** g * (b * R / r0 + (1 - b) * r0 / R)
        j = abs(ip) * f / np.sum(f * A)
        psi = 0.5 * psi + 0.5 * s["lu"].solve(-MU0 * R * j)
        xn, old = 1 - psi / psi.max(), xn
        if np.max(np.abs(xn - old)) < 1e-9:
            break
    x = np.linspace(0, 1, 401)
    fx = (1 - x**a) ** g
    tail = np.r_[np.cumsum(((fx[1:] + fx[:-1]) / 2 * np.diff(x))[::-1])[::-1], 0]
    p = abs(ip) / np.sum(f * A) * b / r0 * psi.max() * np.interp(xn, x, tail)
    return globals_values(
        np.sum(p * 2 * np.pi * R * A), 2 * np.pi * MU0 * np.sum(psi * j * A), ip, r0
    )


def globals_values(pv, bp2v, ip, r0):
    """beta_pol = 4 int p dV / (r0 mu0 Ip^2), li_3 = 2 int Bp^2 dV / (mu0^2 Ip^2 r0)."""
    return {
        "beta_pol": 4 * pv / (r0 * MU0 * ip**2),
        "li_3": 2 * bp2v / (MU0**2 * ip**2 * r0),
    }


def globals_2d(R, Z, A, psi, psi1, dp, ff, outline, ip, r0):
    """beta_pol, li_3 of an equilibrium given by psi samples (COCOS 17) at (R, Z) with areas
    A and its profiles_1d psi, p', FF': j_phi = 2 pi (R p' + FF'/(mu0 R)), p = -int p' dpsi
    from the boundary, int Bp^2 dV = mu0 |int (psi - psi_b) j_phi dA| (plasma: psi_n < 1
    inside the outline); also the current closure int j_phi dA / Ip."""
    xn = (psi - psi1[0]) / (psi1[-1] - psi1[0])
    m = (xn < 1) & Polygon(np.stack(outline, 1)).contains_points(np.stack([R, Z], 1))
    R, A, psi, xn = R[m], A[m], psi[m], np.clip(xn[m], 0, 1)
    x1 = (psi1 - psi1[0]) / (psi1[-1] - psi1[0])
    j = 2 * np.pi * (R * np.interp(xn, x1, dp) + np.interp(xn, x1, ff) / (MU0 * R))
    tail = np.r_[np.cumsum(((dp[1:] + dp[:-1]) / 2 * np.diff(psi1))[::-1])[::-1], 0]
    p = -np.interp(xn, x1, tail)
    bp2v = MU0 * abs(np.sum((psi - psi1[-1]) * j * A))
    return globals_values(np.sum(p * 2 * np.pi * R * A), bp2v, ip, r0) | {
        "current_closure": np.sum(j * A) / ip
    }


def reference(ctx, t):
    import imas
    from imas.ids_defs import CLOSEST_INTERP

    with imas.DBEntry(f"imas:hdf5?path={ctx['source']}", "r") as e:
        return (
            e.get_slice("equilibrium", t, CLOSEST_INTERP, autoconvert=False),
            e.get_slice("core_profiles", t, CLOSEST_INTERP, autoconvert=False),
        )


def fit_slice(eq, r0, target=None):
    """Profile fit at a reference slice matching its beta_pol and li_3 (globals_2d on its
    profiles_2d), or the target's, with the fixed-boundary model on its outline cut to the
    closed loop."""
    ts = eq.time_slice[0]
    p, p2, gq = ts.profiles_1d, ts.profiles_2d[0], ts.global_quantities
    psi1, dp, ff = (np.asarray(v) for v in (p.psi, p.dpressure_dpsi, p.f_df_dpsi))
    b, ax, ip = ts.boundary.outline, gq.magnetic_axis, float(gq.ip)
    outline = closed_outline(np.asarray(b.r), np.asarray(b.z), (ax.r, ax.z))
    r, z = np.asarray(p2.grid.dim1), np.asarray(p2.grid.dim2)
    RR, ZZ = np.meshgrid(r, z, indexing="ij")
    area = np.full(RR.size, (r[1] - r[0]) * (z[1] - z[0]))
    args = (np.asarray(p2.psi).ravel(), psi1, dp, ff, outline, ip, r0)
    ref = globals_2d(RR.ravel(), ZZ.ravel(), area, *args)
    s = fb_setup(*outline)

    def con(a, be, g):
        m = fb_globals(s, ip, a, be, g, r0)
        return [m[k] / (target or ref)[k] - 1 for k in ("beta_pol", "li_3")]

    fit = fit_profiles(psi1, dp, ff, r0, con)
    model = fb_globals(s, ip, fit["alpha"], fit["beta"], fit["gamma"], r0)
    return {k: float(v) for k, v in fit.items() if np.ndim(v) == 0} | {
        "reference": {k: float(v) for k, v in ref.items()},
        "model": {k: float(v) for k, v in model.items()},
        "stored_reference": {"beta_pol": float(gq.beta_pol), "li_3": float(gq.li_3)},
    }


def nice_globals(run, t, r0):
    """globals_2d of the NICE solution at t (ggd psi on the triangle mesh) and its own
    beta_pol, li_3."""
    import imas

    with imas.DBEntry(f"imas:hdf5?path={run / 'out_nice'}", "r") as e:
        eq = e.get("equilibrium", lazy=True, autoconvert=False)
        ts = eq.time_slice[int(np.argmin(np.abs(np.asarray(eq.time) - t)))]
        sp = eq.grids_ggd[0].grid[0].space[0]
        nodes = np.array(
            [np.asarray(o.geometry) for o in sp.objects_per_dimension[0].object]
        )
        tri = np.array(
            [np.asarray(o.nodes) for o in sp.objects_per_dimension[2].object]
        )
        c = nodes[tri.astype(int)]  # 0-based node indices
        d1, d2 = c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]
        p, gq, b = ts.profiles_1d, ts.global_quantities, ts.boundary.outline
        g = globals_2d(
            c[:, :, 0].mean(1),
            c[:, :, 1].mean(1),
            0.5 * np.abs(d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]),
            np.asarray(ts.ggd[0].psi[0].values)[tri.astype(int)].mean(1),
            np.asarray(p.psi),
            np.asarray(p.dpressure_dpsi),
            np.asarray(p.f_df_dpsi),
            (np.asarray(b.r), np.asarray(b.z)),
            float(gq.ip),
            r0,
        )
        return {k: float(v) for k, v in g.items()} | {
            "stored": {"beta_pol": float(gq.beta_pol), "li_3": float(gq.li_3)}
        }


def prepare(cfg, ctx, e, prior, prior_from):
    """Case cases/<case_prefix><name>: solve times [t, t + 0.5] (the loop rejects a single
    time and needs them fixed_dt = 0.3 s apart; the second is discarded), prior currents at
    both, source entry preprocess/in_param = the reference slice at t with the fitted
    profiles at both times."""
    import imas

    name, t = e["name"], float(e["time"])
    times = [t, round(t + 0.5, 4)]
    work = Path(cfg["work"]) / name
    work.mkdir(parents=True, exist_ok=True)
    static = ctx["prep"]["machine_description"]["static"]
    with imas.DBEntry(static, "r") as src:
        pf = src.get("pf_active", autoconvert=False)
    pf.ids_properties.homogeneous_time = 1
    pf.time = times
    for c, i in zip(pf.coil, prior, strict=True):
        c.current.data = [i, i]
    for s in pf.supply:
        s.voltage.data = [0.0, 0.0]
    with imas.DBEntry(f"imas:hdf5?path={work / 'prior'}", "w") as dst:
        dst.put(pf)
    (work / "prior.yaml").write_text(
        yaml.safe_dump({"from": prior_from, "currents_A": [float(i) for i in prior]})
    )
    tcfg = {
        "reference": ctx["prep"]["reference"],
        "output": str(work),
        "machine_description": {
            "static": static,
            "coil_currents": f"imas:hdf5?path={work / 'prior'}",
            "vs3_currents": "zero",
        },
        "shapes": {
            "base_case": ctx["prep"]["shapes"]["base_case"],
            "case": f"cases/{cfg['case_prefix']}{name}",
            "times": times,
        },
    }
    cmd_shapes(tcfg, work)
    case = REPO / tcfg["shapes"]["case"]
    eq, cp = reference(ctx, t)
    fit = fit_slice(eq, cfg["r0"])
    (work / "fit.yaml").write_text(yaml.safe_dump(fit, sort_keys=False))
    p = eq.time_slice[0].profiles_1d
    psi = np.asarray(p.psi)
    f = (1 - ((psi - psi[0]) / (psi[-1] - psi[0])) ** fit["alpha"]) ** fit["gamma"]
    p.dpressure_dpsi = fit["scale"] * fit["beta"] / cfg["r0"] * f
    p.f_df_dpsi = fit["scale"] * (1 - fit["beta"]) * MU0 * cfg["r0"] * f
    with imas.DBEntry(f"imas:hdf5?path={case / 'preprocess/in_param'}", "w") as dst:
        for s in times:
            eq.time, cp.time = [s], [s]
            eq.time_slice[0].time = cp.profiles_1d[0].time = s
            dst.put_slice(eq)
            dst.put_slice(cp)
    f = case / "workflow_settings.ymmsl"
    text, n = re.subn(
        r'(  source\.source_uri: ".*/preprocess/in)"', r'\1_param"', f.read_text()
    )
    assert n == 1, f"{f}: source.source_uri not found"
    f.write_text(text)
    return tcfg


def check(cfg, e, tcfg, run=True):
    """Run the case (Slurm job context) and the tool's keyframe check at t; the check row."""
    work, case = Path(cfg["work"]) / e["name"], REPO / tcfg["shapes"]["case"]
    if run:
        with (work / "run.log").open("w") as log:
            subprocess.run(
                [
                    "bash",
                    "bin/pds-run-case.sbatch",
                    str(case),
                    str(case / "overlay_keyframes.ymmsl"),
                ],
                cwd=REPO,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
    tcfg["shapes"]["times"] = [float(e["time"])]
    cmd_keyframes(tcfg, work, REPO / "cases/runs" / case.name)
    return (work / "keyframes_check.txt").read_text().splitlines()[1].split()


def ip_range(ks, kf, limit, psib, sign):
    """[|Ip|min, |Ip|max] with |Ip sign k_shape + psi_b k_flux| <= limit on every circuit,
    and the limiting circuit index of each bound; None if empty."""
    lo, hi, ilo, ihi = 0.0, np.inf, None, None
    for i, (a, b, lim) in enumerate(zip(sign * ks, psib * kf, limit, strict=True)):
        x1, x2 = sorted(((-lim - b) / a, (lim - b) / a))
        if x1 > lo:
            lo, ilo = x1, i
        if x2 < hi:
            hi, ihi = x2, i
    return None if lo > hi else (lo, hi, ilo, ihi)


def make_entry(cfg, ctx, e, row):
    import imas
    from imas.ids_defs import CLOSEST_INTERP

    work, t = Path(cfg["work"]) / e["name"], float(e["time"])
    run = (REPO / "cases/runs" / f"{cfg['case_prefix']}{e['name']}").resolve()
    with imas.DBEntry(f"imas:hdf5?path={run / 'out_nice'}", "r") as src:
        eq = src.get_slice("equilibrium", t, CLOSEST_INTERP, autoconvert=False)
        pf = src.get_slice("pf_active", t, CLOSEST_INTERP, autoconvert=False)
    ts = eq.time_slice[0]
    b, gq = ts.boundary, ts.global_quantities
    r, z = np.asarray(b.outline.r), np.asarray(b.outline.z)
    current = np.array([float(c.current.data[0]) for c in pf.coil])
    ig = np.array([current[g[0]] for g in ctx["groups"]])
    assert all(np.allclose(current[g], current[g[0]]) for g in ctx["groups"])
    ip, psib = float(gq.ip), float(gq.psi_boundary)
    kf, res = k_flux(ctx, r, z, cfg["tikhonov"])
    ks = (ig - psib * kf) / ip
    # the limiter units are open polylines: traced there and back, closing adds nothing
    gap = np.min(
        [
            _distance(r, z, np.r_[wr, wr[::-1]], np.r_[wz, wz[::-1]])
            for wr, wz in ctx["wall"]
        ],
        0,
    )
    inner = gap[r < b.geometric_axis.r].min()
    ref = reference(ctx, t)[0]
    rb, ax = (
        ref.time_slice[0].boundary.outline,
        ref.time_slice[0].global_quantities.magnetic_axis,
    )
    target = closed_outline(np.asarray(rb.r), np.asarray(rb.z), (ax.r, ax.z))
    fit = yaml.safe_load((work / "fit.yaml").read_text())
    ng = nice_globals(run, t, cfg["r0"])
    md = REPO / "preprocessing/machine_description/iter.env"
    table = []
    for pb in np.arange(
        cfg["psi_b_table"][0], cfg["psi_b_table"][1] + 1e-9, cfg["psi_b_table"][2]
    ):
        rg = ip_range(ks, kf, ctx["limit"], pb, np.sign(ip))
        table.append(
            {"psi_b_Wb": float(pb)}
            | (
                {"ip_abs_min_MA": None, "ip_abs_max_MA": None}
                if rg is None
                else {
                    "ip_abs_min_MA": round(float(rg[0]) / 1e6, 3),
                    "limited_by_min": None if rg[2] is None else ctx["circuits"][rg[2]],
                    "ip_abs_max_MA": round(float(rg[1]) / 1e6, 3),
                    "limited_by_max": ctx["circuits"][rg[3]],
                }
            )
        )
    gref = ref.time_slice[0].global_quantities
    return {
        "name": e["stem"]
        + (
            f"_k{float(b.elongation):.2f}".replace(".", "p")
            if e.get("kappa_in_name", True)
            else ""
        ),
        "phase": e["phase"],
        # the designer target (reference outline cut to its closed loop, NICE's target)
        "outline_target": dict(
            zip("rz", (np.round(v, 4).tolist() for v in target), strict=True)
        ),
        "outline_achieved": {
            "r": np.round(r, 4).tolist(),
            "z": np.round(z, 4).tolist(),
        },
        "descriptors": {
            "R0_m": round(float(b.geometric_axis.r), 4),
            "Z0_m": round(float(b.geometric_axis.z), 4),
            "a_m": round(float(b.minor_radius), 4),
            "kappa": round(float(b.elongation), 3),
            "delta_upper": round(float(b.triangularity_upper), 3),
            "delta_lower": round(float(b.triangularity_lower), 3),
            "configuration": "diverted" if int(b.type) == 1 else "limited",
            "wall_gap_min_m": round(float(gap.min()), 4),
            "inner_wall_gap_m": round(float(inner), 4),
            "inner_limiter_contact": bool(inner < 0.01),
        },
        "profiles": {
            "rule": "p' = beta/r0 (1-psi_n^alpha)^gamma, FF' = (1-beta) mu0 r0 (1-psi_n^alpha)^gamma, scaled to Ip",
            "r0_m": cfg["r0"],
            **{k: round(float(fit[k]), 4) for k in ("alpha", "beta", "gamma")},
            "fit_rel_rms": round(float(fit["rel_rms"]), 4),
            "fit_rel_rms_j_phi_r0": round(float(fit["rel_rms_j"]), 4),
            "fit": "L2 misfit minimised subject to beta_pol and li_3 of the reference, "
            "evaluated with a fixed-boundary Grad-Shafranov model on the reference outline",
        },
        "beta_pol_li_3": {
            "definition": "beta_pol = 4 int p dV / (r0 mu0 Ip^2), li_3 = 2 int Bp^2 dV / "
            "(mu0^2 Ip^2 r0), r0 = 6.2 m; p = -int p' dpsi, int Bp^2 dV = mu0 |int (psi - "
            "psi_b) j_phi dA|, j_phi from p', FF' on the 2-D psi (reference profiles_2d, "
            "NICE ggd)",
            "reference": {
                k: round(fit["reference"][k], 4) for k in ("beta_pol", "li_3")
            },
            "nice": {k: round(ng[k], 4) for k in ("beta_pol", "li_3")},
            "model": {k: round(fit["model"][k], 4) for k in ("beta_pol", "li_3")},
            "stored_reference": {
                k: round(v, 4) for k, v in fit["stored_reference"].items()
            },
            "stored_nice": {k: round(v, 4) for k, v in ng["stored"].items()},
        },
        "circuits": ctx["circuits"],
        "circuit_coils": {
            c: [ctx["names"][i] for i in g]
            for c, g in zip(ctx["circuits"], ctx["groups"], strict=True)
        },
        "held_at_zero": sorted(
            set(ctx["names"]) - {ctx["names"][i] for g in ctx["groups"] for i in g}
        ),
        "k_shape_kA_per_MA": np.round(ks * 1e3, 4).tolist(),
        "k_flux_kA_per_Wb": np.round(kf / 1e3, 5).tolist(),
        "k_flux_residual": {
            "rms_Wb_per_Wb": round(float(res.std()), 5),
            "peak_to_peak_Wb_per_Wb": round(float(np.ptp(res)), 5),
            "mean_Wb_per_Wb": round(float(res.mean()), 5),
        },
        "current_limits_kA": np.round(ctx["limit"] / 1e3, 2).tolist(),
        "build": {
            "time_s": t,
            "ip_A": ip,
            "psi_boundary_Wb": round(psib, 4),
            "reference_ip_A": float(gref.ip),
            "reference_psi_boundary_Wb": round(float(gref.psi_boundary), 4),
            "currents_kA": np.round(ig / 1e3, 3).tolist(),
            "max_current_over_limit": round(
                float(np.max(np.abs(ig) / ctx["limit"])), 3
            ),
            "max_current_circuit": ctx["circuits"][
                int(np.argmax(np.abs(ig) / ctx["limit"]))
            ],
            "check": dict(
                zip(
                    [
                        "flag",
                        "npts",
                        "a_nice",
                        "a_ref",
                        "ip_nice_MA",
                        "ip_ref_MA",
                        "dmax_cm",
                        "d90_cm",
                        "dback_cm",
                    ],
                    row[2:11],
                    strict=True,
                )
            ),
        },
        "ip_allowed": {"sign": "Ip of the build sign", "table": table},
        "provenance": {
            "reference": ctx["prep"]["reference"],
            "base_case": ctx["prep"]["shapes"]["base_case"],
            "keyframe_times_s": e.get("merged", [t]),
            "build_prior": yaml.safe_load((work / "prior.yaml").read_text())["from"],
            "case": f"cases/{cfg['case_prefix']}{e['name']}",
            "run": str(run),
            "machine_description": ctx["prep"]["machine_description"]["static"],
            "official_md": dict(
                re.findall(r'^(MD_\w+)="(.*)"', md.read_text(), re.MULTILINE)
            ),
            "nice": "local_installs/nice "
            + subprocess.run(
                [
                    "git",
                    "-C",
                    str(REPO / "local_installs/nice"),
                    "describe",
                    "--always",
                ],
                capture_output=True,
                text=True,
            ).stdout.strip(),
            "nice_xml": str(ctx["xml"].relative_to(REPO)),
            "script": "preprocessing/pulse_design/build_shape_library.py",
            "repo_commit": subprocess.run(
                ["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
            ).stdout.strip(),
            "date": datetime.date.today().isoformat(),
        },
    }


def sheet(d, wall, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 14})
    fig = plt.figure(figsize=(11.7, 6.6))
    ax = fig.add_axes((0.07, 0.09, 0.27, 0.83))
    for wr, wz in wall:
        ax.plot(wr, wz, color="0.5", lw=1.5)
    ax.plot(
        d["outline_target"]["r"],
        d["outline_target"]["z"],
        color="0.6",
        lw=4,
        label="target",
    )
    ax.plot(
        d["outline_achieved"]["r"],
        d["outline_achieved"]["z"],
        color="C0",
        lw=1.8,
        label="NICE",
    )
    fig.legend(fontsize=14, loc="lower left", bbox_to_anchor=(0.35, 0.12), ncol=2)
    ax.set_aspect("equal")
    ax.set_xlabel("R [m]")
    ax.set_ylabel("Z [m]")
    fig.suptitle(d["name"], fontsize=18, x=0.5, y=0.985)
    b, s, p = d["build"], d["descriptors"], d["profiles"]
    rows = [f"{'':5}{'k_shape':>8}{'k_flux':>7}{'I_build':>8}{'limit':>6}"]
    rows += [f"{'':5}{'kA/MA':>8}{'kA/Wb':>7}{'kA':>8}{'kA':>6}"]
    rows += [
        f"{c:5}{a:8.2f}{f:7.3f}{i:8.1f}{lim:6.0f}"
        for c, a, f, i, lim in zip(
            d["circuits"],
            d["k_shape_kA_per_MA"],
            d["k_flux_kA_per_Wb"],
            b["currents_kA"],
            d["current_limits_kA"],
            strict=True,
        )
    ]
    fig.text(0.35, 0.88, "\n".join(rows), family="monospace", fontsize=14, va="top")
    own = min(
        d["ip_allowed"]["table"],
        key=lambda x: abs(x["psi_b_Wb"] - b["psi_boundary_Wb"]),
    )
    info = [
        f"R0 {s['R0_m']:.2f} m  Z0 {s['Z0_m']:.2f} m",
        f"a {s['a_m']:.2f} m  kappa {s['kappa']:.3f}",
        f"delta u/l {s['delta_upper']:.2f}/{s['delta_lower']:.2f}",
        f"{s['configuration']}, inner gap {100 * s['inner_wall_gap_m']:.0f} cm",
        f"Ip {b['ip_A'] / 1e6:.2f} MA, psi_b {b['psi_boundary_Wb']:.1f} Wb",
        f"alpha {p['alpha']:.2f} beta {p['beta']:.2f}",
        f"gamma {p['gamma']:.2f} (fit {100 * p['fit_rel_rms_j_phi_r0']:.0f} %)",
        f"d90 {float(b['check']['d90_cm']):.1f} cm (NICE vs target)",
        f"max |I|/limit {b['max_current_over_limit']:.2f} ({b['max_current_circuit']})",
        f"|Ip| max at psi_b {own['psi_b_Wb']:.0f} Wb:",
        "  none"
        if own["ip_abs_max_MA"] is None
        else f"  {own['ip_abs_max_MA']:.1f} MA ({own['limited_by_max']})",
    ]
    fig.text(0.70, 0.88, "\n".join(info), fontsize=14, va="top")
    fig.text(
        0.37,
        0.06,
        "I_start = Ip k_shape + psi_b k_flux (per turn, COCOS 17)",
        fontsize=14,
    )
    fig.savefig(path, dpi=150)
    plt.close(fig)


def build_prior(cfg, ctx, t, ip, psib):
    """Per-coil Ip k_shape + psi_b k_flux of the build_prior inverse solution at t."""
    import imas
    from imas.ids_defs import CLOSEST_INTERP

    with imas.DBEntry(f"imas:hdf5?path={REPO / cfg['build_prior']}", "r") as e:
        # lazy: get_slice fails on this entry's equilibrium (boundary fields)
        eq = e.get("equilibrium", lazy=True, autoconvert=False)
        ts = eq.time_slice[int(np.argmin(np.abs(np.asarray(eq.time) - t)))]
        r, z = np.asarray(ts.boundary.outline.r), np.asarray(ts.boundary.outline.z)
        ip0, psib0 = (
            float(ts.global_quantities.ip),
            float(ts.global_quantities.psi_boundary),
        )
        pf = e.get_slice("pf_active", t, CLOSEST_INTERP, autoconvert=False)
    kf = k_flux(ctx, r, z, cfg["tikhonov"])[0]
    ig = np.array([float(pf.coil[g[0]].current.data[0]) for g in ctx["groups"]])
    ks = (ig - psib0 * kf) / ip0
    prior = np.zeros(len(ctx["names"]))
    for g, i in zip(ctx["groups"], ip * ks + psib * kf, strict=True):
        prior[g] = i
    return prior


def chain(cfg, run):
    """Entries in order; with run, prepare and run every entry without a check table."""
    ctx = context(cfg)
    out = []
    for e in cfg["entries"]:
        work, t = Path(cfg["work"]) / e["name"], float(e["time"])
        if "from" in e:  # an entry of an earlier version, kept as stored
            out.append(yaml.safe_load((Path(e["from"]) / "shape.yaml").read_text()))
            continue
        if run and not (work / "keyframes_check.txt").exists():
            gq = reference(ctx, t)[0].time_slice[0].global_quantities
            prior = build_prior(cfg, ctx, t, float(gq.ip), float(gq.psi_boundary))
            prior_from = (
                f"NICE inverse keyframe solution {cfg['build_prior']} at {t} s, "
                "used once at build time"
            )
            tcfg = prepare(cfg, ctx, e, prior, prior_from)
            (work / "config.yaml").write_text(yaml.safe_dump(tcfg, sort_keys=False))
            row = check(cfg, e, tcfg)
        elif (work / "keyframes_check.txt").exists():
            row = (work / "keyframes_check.txt").read_text().splitlines()[1].split()
        else:
            print(f"{e['name']}: not built", file=sys.stderr)
            continue
        d = make_entry(cfg, ctx, e, row)
        b = d["build"]
        over = b["max_current_over_limit"] > 1
        print(
            " ".join(row),
            e["name"],
            f"max|I|/limit {b['max_current_over_limit']} ({b['max_current_circuit']})",
            "REJECT current limit" if over else "",
            flush=True,
        )
        # d90_max_cm: the entry's relaxed outline acceptance (else 5 cm)
        relaxed = "d90_max_cm" in e and row[2] == "0" and float(row[4]) > 0.5
        relaxed &= abs(float(row[6]) / float(row[7]) - 1) <= 0.01
        relaxed &= float(row[9]) < e.get("d90_max_cm", 5)
        if relaxed:
            d["build"]["check"]["acceptance_d90_max_cm"] = e["d90_max_cm"]
        if (row[-1] == "OK" or relaxed) and not over:
            out.append(d)
    for d in out:
        stage(cfg, ctx, d)
    write_index(cfg, out)


def stage(cfg, ctx, d):
    """<staging>/<name>: shape.yaml with the operating conditions and, if
    <work>/<name>/map/map.yaml exists, operating_map.yaml and current_model; sheet.png."""
    staging = Path(cfg["staging"])
    (staging / d["name"]).mkdir(parents=True, exist_ok=True)
    d["operating_conditions"] = conditions(ctx, d)
    m = Path(cfg["work"]) / d["name"] / "map/map.yaml"
    if m.exists():
        d |= model(d, yaml.safe_load(m.read_text()))
        shutil.copy(m, staging / d["name"] / "operating_map.yaml")
    (staging / d["name"] / "shape.yaml").write_text(
        yaml.safe_dump(d, sort_keys=False, width=100)
    )
    sheet(d, ctx["wall"], staging / d["name"] / "sheet.png")


def write_index(cfg, out):
    (Path(cfg["staging"]) / "index.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "name": d["name"],
                    "phase": d["phase"],
                    "times_s": d["provenance"]["keyframe_times_s"],
                    "descriptors": d["descriptors"],
                    "file": f"{d['name']}/shape.yaml",
                }
                for d in out
            ],
            sort_keys=False,
        )
    )


def write_targets(case, r, z):
    """Every slice of <case>/targets with the outline r, z."""
    import imas

    uri = f"imas:hdf5?path={case / 'targets'}"
    with imas.DBEntry(uri, "r") as e:
        eq = e.get("equilibrium", autoconvert=False)
    for ts in eq.time_slice:
        ts.boundary.outline.r, ts.boundary.outline.z = r, z
    with imas.DBEntry(uri, "w") as e:
        e.put(eq)


def cmd_rebuild(cfg, names):
    """The entries of the library cfg['source'] (all indexed ones, or names) rebuilt with the
    current NICE into <staging>: the `run` build at the entry's time on its stored
    outline_target (design kept), the NICE build slice (equilibrium, pf_active) in
    <name>/nice, the operating map of <work>/<name>/map if present; with no names, index.yaml
    in the source order."""
    import imas
    from imas.ids_defs import CLOSEST_INTERP

    ctx, src = context(cfg), Path(cfg["source"])
    version = yaml.safe_load((src / "library.yaml").read_text())["version"]
    out = []
    for s in yaml.safe_load((src / "index.yaml").read_text()):
        if names and s["name"] not in names:
            continue
        old = yaml.safe_load((src / s["file"]).read_text())
        t = old["build"]["time_s"]
        e = {
            "name": f"{s['name']}_{t}".replace(".", "p"),
            "stem": s["name"],
            "kappa_in_name": False,
            "phase": old["phase"],
            "time": t,
            "merged": old["provenance"]["keyframe_times_s"],
        }
        work = Path(cfg["work"]) / e["name"]
        if not (work / "keyframes_check.txt").exists():
            gq = reference(ctx, t)[0].time_slice[0].global_quantities
            prior = build_prior(cfg, ctx, t, float(gq.ip), float(gq.psi_boundary))
            tcfg = prepare(
                cfg,
                ctx,
                e,
                prior,
                f"NICE inverse keyframe solution {cfg['build_prior']} at {t} s, "
                "used once at build time",
            )
            write_targets(
                REPO / tcfg["shapes"]["case"],
                *(old["outline_target"][q] for q in "rz"),
            )
            (work / "config.yaml").write_text(yaml.safe_dump(tcfg, sort_keys=False))
            row = check(cfg, e, tcfg)
        else:
            row = (work / "keyframes_check.txt").read_text().splitlines()[1].split()
        d = make_entry(cfg, ctx, e, row)
        d["outline_target"] = old["outline_target"]
        if "design" in old:
            d["design"] = old["design"]
        if "acceptance_d90_max_cm" in old["build"]["check"]:
            d["build"]["check"]["acceptance_d90_max_cm"] = old["build"]["check"][
                "acceptance_d90_max_cm"
            ]
        run = Path(d["provenance"]["run"])
        d["nice"] = {
            "folder": "nice",
            "content": "IMAS hdf5: equilibrium, pf_active of the NICE build solution at build.time_s",
        }
        d["provenance"]["rebuilt_from"] = f"{src / s['name']} (version {version})"
        (Path(cfg["staging"]) / d["name"]).mkdir(parents=True, exist_ok=True)
        with (
            imas.DBEntry(f"imas:hdf5?path={run / 'out_nice'}", "r") as a,
            imas.DBEntry(
                f"imas:hdf5?path={Path(cfg['staging']) / d['name'] / 'nice'}",
                "w",
                dd_version=a.dd_version,
            ) as dst,
        ):
            for q in ("equilibrium", "pf_active"):
                dst.put(a.get_slice(q, t, CLOSEST_INTERP, autoconvert=False))
        b = d["build"]
        print(
            " ".join(row),
            d["name"],
            f"max|I|/limit {b['max_current_over_limit']} ({b['max_current_circuit']})",
            f"max|dI| vs version {version}",
            round(
                float(
                    np.max(
                        np.abs(
                            np.subtract(b["currents_kA"], old["build"]["currents_kA"])
                        )
                    )
                ),
                3,
            ),
            flush=True,
        )
        stage(cfg, ctx, d)
        out.append(d)
    if not names:
        write_index(cfg, out)


TIME_KEYED = ("startup", "rampup", "flattop")
T_MAP = (
    500.0  # first (synthetic) solve time of an operating-map case, slices 0.3 s apart
)


def lib_prior(ctx, d, ip, psib):
    """Per-coil Ip k_shape + psi_b k_flux of a library entry (VS3 at 0)."""
    prior = np.zeros(len(ctx["names"]))
    for g, a, b in zip(
        ctx["groups"], d["k_shape_kA_per_MA"], d["k_flux_kA_per_Wb"], strict=True
    ):
        prior[g] = 1e-3 * a * ip + 1e3 * b * psib
    return prior


def conditions(ctx, d):
    """Operating point of the build solution: Ip, li_3, beta_pol, psi_b, X-points
    (contour_tree saddles), magnetic axis, circuit currents and their margins."""
    import imas

    b = d["build"]
    with imas.DBEntry(
        f"imas:hdf5?path={Path(d['provenance']['run']) / 'out_nice'}", "r"
    ) as e:
        eq = e.get("equilibrium", lazy=True, autoconvert=False)
        ts = eq.time_slice[int(np.argmin(np.abs(np.asarray(eq.time) - b["time_s"])))]
        gq = ts.global_quantities
        psia, psib = float(gq.psi_axis), float(gq.psi_boundary)
        xp = [
            {
                "r_m": round(float(n.r), 4),
                "z_m": round(float(n.z), 4),
                "on_boundary": bool(abs(float(n.psi) - psib) < 0.01 * abs(psia - psib)),
            }
            for n in ts.contour_tree.node
            if int(n.critical_type) == 1
        ]
        axis = [
            round(float(gq.magnetic_axis.r), 4),
            round(float(gq.magnetic_axis.z), 4),
        ]
    i, lim = np.asarray(b["currents_kA"]), np.asarray(d["current_limits_kA"])
    k = int(np.argmax(np.abs(i) / lim))
    return {
        "ip_MA": round(b["ip_A"] / 1e6, 4),
        "li_3": d["beta_pol_li_3"]["nice"]["li_3"],
        "beta_pol": d["beta_pol_li_3"]["nice"]["beta_pol"],
        "li_3_beta_pol": "NICE solution, definitions of beta_pol_li_3 (r0 = 6.2 m)",
        "psi_boundary_Wb": b["psi_boundary_Wb"],
        "psi": "COCOS 17, Wb (not per radian), free-boundary gauge of NICE (coil Green's "
        "functions, zero at infinity), as given to NICE",
        "magnetic_axis_m": axis,
        "x_points_m": xp,
        "currents_kA": dict(zip(d["circuits"], i.tolist(), strict=True)),
        "margin_kA": dict(
            zip(d["circuits"], np.round(lim - np.abs(i), 3).tolist(), strict=True)
        ),
        "limiting_circuit": d["circuits"][k],
        "limiting_margin_fraction": round(float(1 - abs(i[k]) / lim[k]), 3),
    }


def samples(cfg, prep):
    """time, Ip, li_3, beta_pol, psi_boundary, output_flag of the reference and the story
    runs' NICE solutions (each code's stored values), cached in <work>/samples.npz."""
    f = Path(cfg["work"]) / "samples.npz"
    if not f.exists():
        import imas

        out = {}
        uris = {"reference": prep["reference"]} | {
            r: f"imas:hdf5?path={REPO / 'cases/runs' / r / 'out_nice'}"
            for r in cfg["story_runs"]
        }
        for k, uri in uris.items():
            with imas.DBEntry(uri, "r") as e:
                eq = e.get("equilibrium", lazy=True, autoconvert=False)
                fl = np.asarray(eq.code.output_flag)
                out[k] = np.array(
                    [
                        [
                            t,
                            *(
                                float(getattr(ts.global_quantities, q))
                                for q in ("ip", "li_3", "beta_pol", "psi_boundary")
                            ),
                            fl[j] if fl.size else 0,
                        ]
                        for j, (t, ts) in enumerate(
                            zip(eq.time, eq.time_slice, strict=True)
                        )
                    ]
                )
        np.savez(f, allow_pickle=False, **out)
    return dict(np.load(f))


def grid(cfg, d, shapes, S):
    """Map levels of a shape from the reference and story slices of its window (time
    between the neighbouring time-keyed shapes, or |Ip| between the neighbouring ramp-down
    shapes after the flat top) with |Ip| in 0.7-1.3 of the build value (or the config's
    ip_min_MA): Ip low/build/high, li_3 and beta_pol low/reference/high (converted to the
    library definitions by the build ratios, at least +-8 % and +-15 %), psi_b low/high
    (at least build -+2 Wb)."""
    b, g = d["build"], d["beta_pol_li_3"]
    t0, ip0, pb0 = b["time_s"], abs(b["ip_A"]) / 1e6, b["psi_boundary_Wb"]
    tk = d["phase"] in TIME_KEYED
    peers = [s for s in shapes if (s["phase"] in TIME_KEYED) == tk]
    x = sorted(
        s["build"]["time_s"] if tk else abs(s["build"]["ip_A"]) / 1e6 for s in peers
    )
    i = x.index(t0 if tk else ip0)
    w = [(x[i - 1] + x[i]) / 2 if i else -np.inf]
    w += [(x[i] + x[i + 1]) / 2 if i + 1 < len(x) else np.inf]
    if tk and i + 1 == len(x):
        w[1] = max(d["provenance"]["keyframe_times_s"])
    ip_lo = cfg.get("ip_min_MA", {}).get(d["name"], 0.7 * ip0)
    rows = []
    for k, a in S.items():
        t, ip, li, bp, pb, fl = a.T
        ip = np.abs(ip) / 1e6
        if tk:
            m = (t >= w[0]) & (t <= w[1])
        else:
            m = (t > t[np.flatnonzero(ip >= 0.98 * ip.max())[-1]]) & (ip >= w[0])
            m &= ip <= w[1]
        m &= (fl == 0) & (ip >= ip_lo) & (ip <= 1.3 * ip0) & (li > 0) & (bp > 0)
        src = (
            ("reference", "stored_reference")
            if k == "reference"
            else ("nice", "stored_nice")
        )
        c = [g[src[0]][q] / g[src[1]][q] for q in ("li_3", "beta_pol")]
        rows.append(np.stack([ip[m], c[0] * li[m], c[1] * bp[m], pb[m]], 1))
    r = np.vstack(rows)
    lo, hi = min(r[:, 0].min(initial=ip0), ip0), max(r[:, 0].max(initial=ip0), ip0)
    lo = cfg.get("ip_min_MA", {}).get(d["name"], lo)
    if hi - ip0 < 0.05 * ip0 and ip0 - lo < 0.05 * ip0:
        lo = 0.9 * ip0
    ipl = (
        [lo, (lo + ip0) / 2, ip0]
        if hi - ip0 < 0.05 * ip0
        else [ip0, (ip0 + hi) / 2, hi]
        if ip0 - lo < 0.05 * ip0
        else [lo, ip0, hi]
    )
    li0, bp0 = g["reference"]["li_3"], g["reference"]["beta_pol"]
    rl = lambda v: [round(float(u), 4) for u in v]  # noqa: E731
    return {
        "window": {
            "time_s" if tk else "ip_abs_MA": rl(w),
            "ip_abs_min_MA": round(ip_lo, 4),
        },
        "samples": len(r),
        "sample_range": {
            q: rl([r[:, j].min(initial=np.inf), r[:, j].max(initial=-np.inf)])
            for j, q in enumerate(("ip_abs_MA", "li_3", "beta_pol", "psi_b_Wb"))
        },
        "ip_abs_MA": rl(ipl),
        "li_3": rl(
            [
                min(r[:, 1].min(initial=li0), 0.92 * li0),
                li0,
                max(r[:, 1].max(initial=li0), 1.08 * li0),
            ]
        ),
        "beta_pol": rl(
            [
                min(r[:, 2].min(initial=bp0), 0.85 * bp0),
                bp0,
                max(r[:, 2].max(initial=bp0), 1.15 * bp0),
            ]
        ),
        "psi_b_Wb": rl(
            [
                min(r[:, 3].min(initial=pb0), pb0 - 2),
                pb0,
                max(r[:, 3].max(initial=pb0), pb0 + 2),
            ]
        ),
    }


def prepare_map(cfg, ctx, d, pts, work, case_rel):
    """Case case_rel solving the points on synthetic times (T_MAP + 0.3 k): target outline
    outline_target, Ip, psi_b (targets and input entries), the profile rule per point
    (amplitude Ip / (2 pi area int f), NICE rescales), prior currents per point, and NICE
    verbose in one batch chunk (serial, relresidX per slice in its stdout)."""
    import imas
    from imas.ids_defs import CLOSEST_INTERP

    t0, n = d["build"]["time_s"], len(pts)
    times = [round(T_MAP + 0.3 * k, 4) for k in range(n)]
    static = ctx["prep"]["machine_description"]["static"]
    with imas.DBEntry(static, "r") as src:
        pf = src.get("pf_active", autoconvert=False)
    pf.ids_properties.homogeneous_time = 1
    pf.time = times
    for i, c in enumerate(pf.coil):
        c.current.data = [float(p["prior_A"][i]) for p in pts]
    for s in pf.supply:
        s.voltage.data = [0.0] * n
    with imas.DBEntry(f"imas:hdf5?path={work / 'prior'}", "w") as dst:
        dst.put(pf)
    tcfg = {
        "reference": ctx["prep"]["reference"],
        "output": str(work),
        "machine_description": {
            "static": static,
            "coil_currents": f"imas:hdf5?path={work / 'prior'}",
            "vs3_currents": "zero",
        },
        "shapes": {
            "base_case": ctx["prep"]["shapes"]["base_case"],
            "case": case_rel,
            "times": times,
        },
    }
    cmd_shapes(tcfg, work)
    case = REPO / case_rel
    ol = d["outline_target"]
    rt, zt = np.asarray(ol["r"]), np.asarray(ol["z"])
    eq, cp = reference(ctx, t0)
    ts = eq.time_slice[0]
    ts.boundary.outline.r, ts.boundary.outline.z = rt, zt
    with imas.DBEntry(f"imas:hdf5?path={case / 'targets'}", "w") as dst:
        for s, p in zip(times, pts, strict=True):
            eq.time, ts.time = [s], s
            ts.global_quantities.ip, ts.global_quantities.psi_boundary = (
                p["ip_A"],
                p["psi_b_Wb"],
            )
            dst.put_slice(eq)
    psi = np.asarray(ts.profiles_1d.psi)
    x = (psi - psi[0]) / (psi[-1] - psi[0])
    area = 0.5 * abs(rt @ np.roll(zt, -1) - zt @ np.roll(rt, -1))
    with imas.DBEntry(f"imas:hdf5?path={case / 'preprocess/in_param'}", "w") as dst:
        for s, p in zip(times, pts, strict=True):
            f = (1 - x ** p["alpha"]) ** p["gamma"]
            amp = p["ip_A"] / (2 * np.pi * area * np.trapezoid(f, x))
            ts.profiles_1d.dpressure_dpsi = amp * p["beta"] / cfg["r0"] * f
            ts.profiles_1d.f_df_dpsi = amp * (1 - p["beta"]) * MU0 * cfg["r0"] * f
            eq.time, cp.time = [s], [s]
            ts.time = cp.profiles_1d[0].time = s
            dst.put_slice(eq)
            dst.put_slice(cp)
    wfs = list(case.glob("config/*waveforms*.yaml"))
    m = re.search(r'    input: "(.*)"', wfs[0].read_text())
    assert m, f"{wfs[0]}: input not found"
    uri = m.group(1)
    with imas.DBEntry(uri, "r") as e:
        ins = [
            e.get_slice(q, t0, CLOSEST_INTERP, autoconvert=False)
            for q in ("equilibrium", "core_profiles", "summary")
        ]
    with imas.DBEntry(f"imas:hdf5?path={work / 'input'}", "w") as dst:
        for s, p in zip(times, pts, strict=True):
            for ids in ins:
                ids.time = [s]
            gq = ins[0].time_slice[0].global_quantities
            ins[0].time_slice[0].time = s
            gq.ip, gq.psi_boundary = p["ip_A"], p["psi_b_Wb"]
            ins[1].global_quantities.ip = [p["ip_A"]]
            for q in ins[1].profiles_1d:
                q.time = s
            for ids in ins:
                dst.put_slice(ids)
    for f in wfs:
        f.write_text(
            re.sub(
                r'    input: ".*"',
                f'    input: "imas:hdf5?path={work / "input"}"',
                f.read_text(),
            )
        )
    f = case / "workflow_settings.ymmsl"
    text, k = re.subn(
        r'(  source\.source_uri: ".*/preprocess/in)"', r'\1_param"', f.read_text()
    )
    assert k == 1, f"{f}: source.source_uri not found"
    f.write_text(text)
    ov = case / "overlay_keyframes.ymmsl"
    ov.write_text(
        ov.read_text().replace(
            "settings:\n",
            f"settings:\n  equilibrium.nice.verbose: 1\n  equilibrium.nice.batch_chunk_slices: {n}\n",
            1,
        )
    )
    with (work / "run.log").open("w") as log:
        subprocess.run(
            ["bash", "bin/pds-run-case.sbatch", str(case), str(ov)],
            cwd=REPO,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )
    return times, (REPO / "cases/runs" / case.name).resolve()


def analyse(cfg, ctx, d, pts, times, run):
    """Per point: NICE flag, final relresidX of the inverse SQP (verbose stdout, one block
    per slice), li_3 and beta_pol (library definitions), axis, boundary metrics, circuit
    currents and limits. converged: flag 0, relresidX <= 1e-4 (NICE's accepted stagnation
    bound sqrt(epsStopInv)), a > 0.5 m, Ip within 1 %, 90 % of the target within 5 cm (or
    the entry's acceptance_d90_max_cm) of the NICE boundary, axis inside the target; feasible: converged and every |I| <= limit."""
    import imas
    from imas.ids_defs import CLOSEST_INTERP

    blocks = (run / "instances/equilibrium.nice/stdout.txt").read_text()
    blocks = blocks.split("Static inverse wall clock time")[:-1]
    rel = [
        re.findall(r"(?:iter=\d+  |stagnates at )relresidX=([0-9.eE+-]+)", b)
        for b in blocks
    ]
    rel = (
        [float(v[-1]) if v else None for v in rel]
        if len(rel) == len(times)
        else [None] * len(times)
    )
    rt, zt = (np.asarray(d["outline_target"][q]) for q in "rz")
    poly, lim, circ = Polygon(np.stack([rt, zt], 1)), ctx["limit"], ctx["circuits"]
    rows = []
    with imas.DBEntry(f"imas:hdf5?path={run / 'out_nice'}", "r") as e:
        for t, p, rx in zip(times, pts, rel, strict=True):
            eq = e.get_slice("equilibrium", t, CLOSEST_INTERP, autoconvert=False)
            pf = e.get_slice("pf_active", t, CLOSEST_INTERP, autoconvert=False)
            ts = eq.time_slice[0]
            bd, gq = ts.boundary, ts.global_quantities
            r, z = np.asarray(bd.outline.r), np.asarray(bd.outline.z)
            cur = np.array([float(c.current.data[0]) for c in pf.coil])
            ig = np.array([cur[g[0]] for g in ctx["groups"]])
            flag = int(eq.code.output_flag[0])
            ax = (float(gq.magnetic_axis.r), float(gq.magnetic_axis.z))
            ok = r.size > 10 and np.all(np.isfinite(ig))
            d90 = float(np.percentile(_distance(rt, zt, r, z), 90)) if ok else np.inf
            ng = (
                nice_globals(run, t, cfg["r0"])
                if ok
                else {"li_3": None, "beta_pol": None}
            )
            ok = bool(
                ok
                and flag == 0
                and rx is not None
                and rx <= 1e-4
                and float(bd.minor_radius) > 0.5
                and abs(gq.ip - p["ip_A"]) <= 0.01 * abs(p["ip_A"])
                and d90 < d["build"]["check"].get("acceptance_d90_max_cm", 5) / 100
                and poly.contains_point(ax)
            )
            k = int(np.argmax(np.abs(ig) / lim))
            rows.append(
                {
                    "time_s": t,
                    "ip_MA": round(p["ip_A"] / 1e6, 4),
                    "psi_b_Wb": round(float(p["psi_b_Wb"]), 3),
                    "li_3_target": p["li_3_target"],
                    "beta_pol_target": p["beta_pol_target"],
                    "profiles": {
                        q: round(float(p[q]), 4) for q in ("alpha", "beta", "gamma")
                    },
                    "profile_fit_residual": p.get("fit_residual"),
                    "prior": p["prior"],
                    "prior_kA": np.round(
                        [p["prior_A"][g[0]] / 1e3 for g in ctx["groups"]], 3
                    ).tolist(),
                    "flag": flag,
                    "relresidX": rx,
                    "converged": ok,
                    "li_3": None if ng["li_3"] is None else round(ng["li_3"], 4),
                    "beta_pol": None
                    if ng["beta_pol"] is None
                    else round(ng["beta_pol"], 4),
                    "ip_nice_MA": round(float(gq.ip) / 1e6, 4),
                    "magnetic_axis_m": [round(v, 4) for v in ax],
                    "a_m": round(float(bd.minor_radius), 4),
                    "kappa": round(float(bd.elongation), 3),
                    "d90_cm": round(100 * d90, 2),
                    "currents_kA": np.round(ig / 1e3, 3).tolist(),
                    "max_current_over_limit": round(float(abs(ig[k]) / lim[k]), 3),
                    "limiting_circuit": circ[k],
                    "limiting_margin_kA": round(float(lim[k] - abs(ig[k])) / 1e3, 3),
                    "feasible": bool(ok and np.all(np.abs(ig) <= lim)),
                }
            )
    return rows


def fit_target(cfg, ctx, t, target):
    """fit_slice of the reference slice at t with the target beta_pol, li_3 (process pool)."""
    return fit_slice(reference(ctx, t)[0], cfg["r0"], target)


def cmd_map(cfg, name, priors=False):
    """Operating map of a staged shape (<work>/<name>/map/map.yaml): the build point, then
    Ip x li_3 x beta_pol at the build psi_b and Ip x psi_b (low, high) at the reference li_3,
    beta_pol; prior of every point: the entry's own rule Ip k_shape + psi_b k_flux. With
    priors, <work>/<name>/priors: the build point with the library, keyframe-solution and
    reference pf_active (at the build time and 10 s earlier) priors and the library prior
    with +5 kA on PF1 or on CS3U and CS3L in turn (library first, between and last)."""
    import imas
    from imas.ids_defs import CLOSEST_INTERP

    ctx = context(cfg)
    staging = Path(cfg["staging"])
    shapes = [
        yaml.safe_load((staging / s["file"]).read_text())
        for s in yaml.safe_load((staging / "index.yaml").read_text())
    ]
    d = next(s for s in shapes if s["name"] == name)
    work = Path(cfg["work"]) / name / ("priors" if priors else "map")
    work.mkdir(parents=True, exist_ok=True)
    b, pr, g = d["build"], d["profiles"], d["beta_pol_li_3"]["reference"]
    t0, sign, pb0 = b["time_s"], float(np.sign(b["ip_A"])), b["psi_boundary_Wb"]
    stored = {q: pr[q] for q in ("alpha", "beta", "gamma")}
    point = lambda ip, pb, li, bp, prof, prior, ia: {  # noqa: E731
        "ip_A": ip,
        "psi_b_Wb": pb,
        "li_3_target": li,
        "beta_pol_target": bp,
        **prof,
        "prior": prior,
        "prior_A": ia,
    }
    if priors:
        with imas.DBEntry(ctx["prep"]["reference"], "r") as e:
            pf = [
                e.get_slice("pf_active", t, CLOSEST_INTERP, autoconvert=False)
                for t in (t0, t0 - 10)
            ]
        lib = lib_prior(ctx, d, b["ip_A"], pb0)
        P = {
            "library": lib,
            "keyframe_solution": build_prior(cfg, ctx, t0, b["ip_A"], pb0),
            "reference_pf_active": np.array(
                [float(c.current.data[0]) for c in pf[0].coil]
            ),
            "reference_pf_active_10s_earlier": np.array(
                [float(c.current.data[0]) for c in pf[1].coil]
            ),
            "library_PF1_plus_5kA": lib + 5e3 * np.isin(ctx["names"], ["PF1"]),
            "library_CS3U_CS3L_plus_5kA": lib
            + 5e3 * np.isin(ctx["names"], ["CS3U", "CS3L"]),
        }
        order = [o for k in list(P)[1:] for o in ("library", k)] + ["library"]
        pts = [
            point(b["ip_A"], pb0, g["li_3"], g["beta_pol"], stored, o, P[o])
            for o in order
        ]
        lv = None
    else:
        lv = grid(cfg, d, shapes, samples(cfg, ctx["prep"]))
        cache = (
            work / "profiles.yaml"
        )  # the fits per (li_3, beta_pol), reused on a rerun
        fits = yaml.safe_load(cache.read_text()) if cache.exists() else []
        prof = {(f["li_3"], f["beta_pol"]): f["profiles"] for f in fits}
        prof[lv["li_3"][1], lv["beta_pol"][1]] = stored
        todo = [
            {"beta_pol": bp, "li_3": li}
            for li in lv["li_3"]
            for bp in lv["beta_pol"]
            if (li, bp) not in prof
        ]
        with ProcessPoolExecutor(max(len(todo), 1)) as ex:
            for tg, f in zip(
                todo,
                ex.map(fit_target, repeat(cfg), repeat(ctx), repeat(t0), todo),
                strict=True,
            ):
                prof[tg["li_3"], tg["beta_pol"]] = {
                    q: float(f[q]) for q in ("alpha", "beta", "gamma")
                } | {
                    "fit_residual": {
                        q: round(float(f["model"][q] / tg[q] - 1), 4) for q in tg
                    }
                }
                fits.append(tg | {"profiles": prof[tg["li_3"], tg["beta_pol"]]})
                cache.write_text(yaml.safe_dump(fits, sort_keys=False))
                print(
                    name,
                    "profile fit",
                    tg,
                    prof[tg["li_3"], tg["beta_pol"]],
                    flush=True,
                )
        li0, bp0 = lv["li_3"][1], lv["beta_pol"][1]
        combos = [(abs(b["ip_A"]) / 1e6, pb0, li0, bp0)]
        combos += [
            (i, pb0, li, bp)
            for i in lv["ip_abs_MA"]
            for li in lv["li_3"]
            for bp in lv["beta_pol"]
        ]
        combos += [
            (i, pb, li0, bp0)
            for i in lv["ip_abs_MA"]
            for pb in (lv["psi_b_Wb"][0], lv["psi_b_Wb"][2])
        ]
        pts = [
            point(
                sign * i * 1e6,
                pb,
                li,
                bp,
                prof[li, bp],
                "library",
                lib_prior(ctx, d, sign * i * 1e6, pb),
            )
            for i, pb, li, bp in combos
        ]
    case_rel = f"cases/{cfg['case_prefix'].replace('build', 'priors' if priors else 'map')}{name}"
    times, run = prepare_map(cfg, ctx, d, pts, work, case_rel)
    rows = analyse(cfg, ctx, d, pts, times, run)
    (work / "map.yaml").write_text(
        yaml.safe_dump(
            {
                "shape": name,
                "circuits": ctx["circuits"],
                "current_limits_kA": np.round(ctx["limit"] / 1e3, 2).tolist(),
                "prior": "start and regularisation currents of every point: "
                + (
                    "the given prior per point (point.prior)"
                    if priors
                    else "the entry's rule Ip k_shape + psi_b k_flux (stored build coefficients) at the point's Ip, psi_b"
                ),
                "times": "synthetic NICE solve times, one point each; the first point is the build point",
                "grid": lv,
                "case": case_rel,
                "run": str(run),
                "nice": {
                    "xml": str(ctx["xml"].relative_to(REPO)),
                    "abserrIg": ET.parse(ctx["xml"]).getroot().findtext("abserrIg"),
                    "batch_chunk_slices": len(pts),
                    "start": "first point cold, the others warm from the previous point",
                },
                "points": rows,
            },
            sort_keys=False,
            width=110,
        )
    )
    print(
        name,
        sum(r["converged"] for r in rows),
        "converged,",
        sum(r["feasible"] for r in rows),
        "feasible of",
        len(rows),
        flush=True,
    )


def model(d, m):
    """Current model per circuit by least squares over the feasible converged map points
    except the first (the build point): I = Ip k_shape + psi_b k_flux + Ip (li_3 - li_3_0)
    k_li + Ip (beta_pol - beta_pol_0) k_beta_pol, li_3, beta_pol of the NICE solutions; the
    v4 form (k_shape, k_flux only) refitted for comparison; and the map summary."""
    pts = m["points"]
    P = [p for p in pts[1:] if p["feasible"]]
    basis = "feasible"
    if len(P) < 8:
        P, basis = (
            [p for p in pts[1:] if p["converged"]],
            "converged (fewer than 8 feasible)",
        )
    c = d["operating_conditions"]
    li0, bp0 = c["li_3"], c["beta_pol"]
    summary = {
        "file": "operating_map.yaml",
        "points": len(pts),
        "converged": sum(p["converged"] for p in pts),
        "feasible": sum(p["feasible"] for p in pts),
        "limiting_circuits": {
            k: sum(p["converged"] and p["limiting_circuit"] == k for p in pts)
            for k in sorted({p["limiting_circuit"] for p in pts if p["converged"]})
        },
        "grid": {
            k: m["grid"][k] for k in ("ip_abs_MA", "li_3", "beta_pol", "psi_b_Wb")
        },
        "build_point_max_dI_kA": round(
            float(
                np.max(
                    np.abs(
                        np.asarray(pts[0]["currents_kA"])
                        - np.asarray(d["build"]["currents_kA"])
                    )
                )
            ),
            3,
        )
        if pts[0]["converged"]
        else None,
    }
    out = {"operating_map": summary}
    if len(P) < 6:
        return out | {"current_model": {"basis": basis, "points": len(P), "fit": None}}
    ip, pb, li, bp = (
        np.array([p[q] for p in P]) for q in ("ip_MA", "psi_b_Wb", "li_3", "beta_pol")
    )
    current = np.array([p["currents_kA"] for p in P])
    A = np.stack([ip, pb, ip * (li - li0), ip * (bp - bp0)], 1)
    fits = {}
    for form, n in (("li_beta_pol", 4), ("v4", 2)):
        k = np.linalg.lstsq(A[:, :n], current, rcond=None)[0]
        res = current - A[:, :n] @ k
        fits[form] = [np.round(v, 4).tolist() for v in k] + [
            np.round(np.sqrt((res**2).mean(0)), 3).tolist(),
            np.round(np.abs(res).max(0), 3).tolist(),
        ]
    f, v = fits["li_beta_pol"], fits["v4"]
    return out | {
        "current_model": {
            "rule": "I [kA/turn] = Ip [MA] k_shape + psi_b [Wb] k_flux + Ip (li_3 - li_3_0) k_li "
            "+ Ip (beta_pol - beta_pol_0) k_beta_pol, per circuit (order of circuits)",
            "li_3_0": li0,
            "beta_pol_0": bp0,
            "basis": basis,
            "points": len(P),
            "k_shape_kA_per_MA": f[0],
            "k_flux_kA_per_Wb": f[1],
            "k_li_kA_per_MA": f[2],
            "k_beta_pol_kA_per_MA": f[3],
            "residual_rms_kA": f[4],
            "residual_max_kA": f[5],
            "v4_form_refit": {
                "k_shape_kA_per_MA": v[0],
                "k_flux_kA_per_Wb": v[1],
                "residual_rms_kA": v[2],
                "residual_max_kA": v[3],
            },
        }
    }


def cmd_fit(cfg):
    ctx = context(cfg)
    print(
        "# name t alpha beta gamma rel_rms rel_rms_j beta_pol(ref, model) li_3(ref, model) converged"
    )
    for e in cfg["entries"]:
        f = fit_slice(reference(ctx, float(e["time"]))[0], cfg["r0"])
        g, m = f["reference"], f["model"]
        print(
            f"{e['name']:30} {e['time']:8.4f} {f['alpha']:6.3f} {f['beta']:6.3f} {f['gamma']:6.3f}"
            f" {f['rel_rms']:8.3f} {f['rel_rms_j']:9.3f}  beta_pol {g['beta_pol']:.4f}"
            f" {m['beta_pol']:.4f}  li_3 {g['li_3']:.4f} {m['li_3']:.4f} {f['converged']}",
            flush=True,
        )


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("step", choices=["fit", "run", "library", "map", "rebuild"])
    p.add_argument("config", type=Path)
    p.add_argument(
        "shape", nargs="*", help="map: the staged shape; rebuild: the entries"
    )
    p.add_argument("--priors", action="store_true", help="map: the prior test instead")
    a = p.parse_args()
    cfg = yaml.safe_load(a.config.read_text())
    for e in cfg["entries"]:  # case and work dirs
        e["name"] = f"{e['stem']}_{e['time']}".replace(".", "p")
    if a.step == "fit":
        cmd_fit(cfg)
    elif a.step == "map":
        cmd_map(cfg, a.shape[0], a.priors)
    elif a.step == "rebuild":
        cmd_rebuild(cfg, a.shape)
    else:
        chain(cfg, a.step == "run")


if __name__ == "__main__":
    main()
