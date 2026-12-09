"""Keyframe entry from the plasma-shape library (README.md next to this file).

keyframes_from_library.py <config>   # -> <output>/library_keyframes

Per keyframe time of the config's `library.keyframes` (time: shape name): the shape's
`outline_target` (repeated and polar back-step vertices dropped) and topology (boundary.type 0 limited, 1
diverted), Ip and B0 of the designer waveforms (<output>/waveforms.yaml), psi_boundary held
at the initial state's value (`library.initial_state` at the first keyframe) and the
library prior coil currents per turn, I = Ip k_shape + psi_b k_flux per circuit (CS1 to
CS1U and CS1L, VS3 at 0).
"""

import sys
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[2]
CENTRE = (6.2, 0.5)  # interpolate_keyframe_shapes.py's default centre


def designer(tendencies, t):
    """Value at t of a Waveform-Editor tendency list as written by the `waveforms` step
    (constant `value`, linear `from`/`to`, `start` defaulting to the previous end; the
    later tendency wins at a shared time)."""
    value, t_prev, v_prev = 0.0, 0.0, 0.0
    for d in tendencies:
        t0 = d.get("start", t_prev)
        v0 = d.get("value", d.get("from", v_prev))
        v1 = d.get("value", d.get("to", v0))
        if t0 <= t <= d["end"]:
            value = v0 + (v1 - v0) * (t - t0) / (d["end"] - t0)
        t_prev, v_prev = d["end"], v1
    return value


def main():
    import imas
    from imas.ids_defs import CLOSEST_INTERP

    cfg = yaml.safe_load(Path(sys.argv[1]).read_text())
    lib, out = cfg["library"], REPO / cfg["output"]
    targets = yaml.safe_load((out / "waveforms.yaml").read_text())["targets"]
    times = sorted(float(t) for t in lib["keyframes"])
    with imas.DBEntry(cfg["machine_description"]["static"], "r") as md:
        dd_version = md.dd_version
        pf = md.get("pf_active", autoconvert=False)
        r0 = float(md.get("tf", autoconvert=False).r0)
    with imas.DBEntry(lib["initial_state"], "r") as e:
        init = e.get_slice("equilibrium", times[0], CLOSEST_INTERP, autoconvert=False)
        psib0 = float(init.time_slice[0].global_quantities.psi_boundary)

    eq = imas.IDSFactory(dd_version).equilibrium()
    eq.ids_properties.homogeneous_time = pf.ids_properties.homogeneous_time = 1
    eq.time = pf.time = times
    eq.vacuum_toroidal_field.r0 = r0
    eq.time_slice.resize(len(times))
    names = [str(c.name) for c in pf.coil]
    currents = np.zeros((len(names), len(times)))
    b0 = []
    for k, t in enumerate(times):
        name = lib["keyframes"][t]
        shape = yaml.safe_load((Path(lib["path"]) / name / "shape.yaml").read_text())
        ip = designer(targets["equilibrium/time_slice/global_quantities/ip"], t)
        ts = eq.time_slice[k]
        ts.time = t
        outline = shape["outline_target"]
        r, z = np.asarray(outline["r"]), np.asarray(outline["z"])
        keep = np.r_[True, np.hypot(np.diff(r), np.diff(z)) > 0]  # repeated vertices
        r, z = r[keep], z[keep]
        # vertices that step back in polar angle about the interpolation centre (the
        # X-point closure of a cut outline): interpolate_keyframe_shapes.py needs
        # star-shaped outlines
        while True:
            dth = np.diff(np.unwrap(np.arctan2(z - CENTRE[1], r - CENTRE[0])))
            back = np.flatnonzero(dth * np.sign(np.median(dth)) <= 0)
            if not back.size:
                break
            print(
                f"{name}: vertex ({r[back[0] + 1]:.4f}, {z[back[0] + 1]:.4f}) dropped"
            )
            r, z = np.delete(r, back[0] + 1), np.delete(z, back[0] + 1)
        if np.median(dth) < 0:  # one direction for all keyframes (counter-clockwise)
            r, z = r[::-1], z[::-1]
        ts.boundary.outline.r, ts.boundary.outline.z = r, z
        ts.boundary.type = int(shape["descriptors"]["configuration"] == "diverted")
        ts.boundary.psi = ts.global_quantities.psi_boundary = psib0
        ts.global_quantities.ip = ip
        b0.append(designer(targets["equilibrium/vacuum_toroidal_field/b0"], t))
        for c, ks, kf in zip(
            shape["circuits"],
            shape["k_shape_kA_per_MA"],
            shape["k_flux_kA_per_Wb"],
            strict=True,
        ):
            for coil in shape["circuit_coils"][c]:
                currents[names.index(coil), k] = 1e3 * (ks * ip / 1e6 + kf * psib0)
        print(f"{t:9.4f} {name:28s} Ip {ip / 1e6:7.3f} MA")
    eq.vacuum_toroidal_field.b0 = b0
    for coil, row in zip(pf.coil, currents, strict=True):
        coil.current.data = row
    uri = f"imas:hdf5?path={out / 'library_keyframes'}"
    with imas.DBEntry(uri, "w", dd_version=dd_version) as dst:
        dst.put(eq)
        dst.put(pf)
    print(uri)


if __name__ == "__main__":
    main()
