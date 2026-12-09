"""Light copy of a preprocessed entry for the waveform editor's `input`/`input_md`
imports: every time, but only what workflows/inverse_convergence/waveforms.yaml reads.
The editor reads each imported IDS whole (Waveform-Editor import_resolver._full), so the
full equilibrium and core_profiles make it slow.

usage: waveform_input.py <in-uri> <out-uri>
"""

import sys

import imas

WHOLE = ("summary", "pf_active", "wall", "pf_passive", "iron_core")
SLICE_FIELDS = (
    "global_quantities.ip",
    "global_quantities.psi_boundary",
    "boundary.outline.r",
    "boundary.outline.z",
)


def _set(dst, src, path):
    *parents, leaf = path.split(".")
    for p in parents:
        dst, src = getattr(dst, p), getattr(src, p)
    setattr(dst, leaf, getattr(src, leaf))


def main():
    with imas.DBEntry(sys.argv[1], "r") as src:
        idss = {n: src.get(n, autoconvert=False) for n in (*WHOLE, "equilibrium")}
        cp = src.get("core_profiles", autoconvert=False)
    eq = idss.pop("equilibrium")
    factory = imas.IDSFactory(version=eq._dd_version)
    out_eq, out_cp = factory.equilibrium(), factory.core_profiles()
    for out, ids in ((out_eq, eq), (out_cp, cp)):
        out.ids_properties.homogeneous_time = ids.ids_properties.homogeneous_time
        out.time = ids.time
    _set(out_cp, cp, "global_quantities.ip")
    _set(out_eq, eq, "vacuum_toroidal_field.r0")
    _set(out_eq, eq, "vacuum_toroidal_field.b0")
    out_eq.time_slice.resize(len(eq.time_slice))
    for d, s in zip(out_eq.time_slice, eq.time_slice, strict=True):
        d.time = s.time
        for path in SLICE_FIELDS:
            _set(d, s, path)
    with imas.DBEntry(sys.argv[2], "w", dd_version=eq._dd_version) as dst:
        for ids in (*idss.values(), out_eq, out_cp):
            dst.put(ids)


if __name__ == "__main__":
    main()
