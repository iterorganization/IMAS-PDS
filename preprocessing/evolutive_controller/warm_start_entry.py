"""One-slice warm-start equilibrium of nice_evo_rd from an inverse_convergence run.

NICE's InitDirectAndInverseFrom2DPsi (algoStartPsiFromInData 1, nice_imas.cc) loads the
stored psi only with grids_ggd on NICE's evolutive mesh, which an inverse run's out_nice
lacks. workflows/evolutive_controller/run_psc_cases.sh therefore solves the warm-start
slice once more with a single-slice NICE inverse (warm_start_inverse.ymmsl) on that mesh:

  prepare <run> <evo-xml> <t> <dir>  inverse input of slice <t> as the run's last Picard
      pass built it (outer_convergence_loop.py _split + _hold_boundary: the run's TORAX
      equilibrium and core_profiles, boundary outline of the run's source), written to
      <dir>/input; <dir>/inverse.xml = the run's NICE XML with the mesh keys of <evo-xml>
      and always_save_grids_ggd 1; <dir>/settings.ymmsl = the mini workflow's settings.
  entry <run> <single-uri> <out-uri>  <out-uri> = the single-slice inverse's equilibrium
      (one time_slice, its grids_ggd) and the run's pf_active, whose coil currents at
      that time are replaced by the single-slice inverse's.
"""

import re
import sys
from pathlib import Path

import imas
import numpy as np
import yaml
from imas.ids_defs import CLOSEST_INTERP


def prepare(run, evo_xml, t, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    s = yaml.safe_load((Path(run) / "configuration.ymmsl").read_text())["settings"]
    with imas.DBEntry(s["source.source_uri"], "r") as db:
        ref = db.get_slice("equilibrium", t, CLOSEST_INTERP, autoconvert=False)
    with imas.DBEntry(f"imas:hdf5?path={run}/out_torax", "r") as db:
        eq = db.get_slice("equilibrium", t, CLOSEST_INTERP, autoconvert=False)
        cp = db.get_slice("core_profiles", t, CLOSEST_INTERP, autoconvert=False)
    eq.time_slice[0].boundary.outline.r = ref.time_slice[0].boundary.outline.r
    eq.time_slice[0].boundary.outline.z = ref.time_slice[0].boundary.outline.z
    dd = imas.util.get_data_dictionary_version(eq)
    with imas.DBEntry(f"imas:hdf5?path={out}/input", "w", dd_version=dd) as db:
        db.put(eq)
        db.put(cp)
    xml = Path(s["equilibrium.nice.xml_path"]).read_text()
    evo = Path(evo_xml).read_text()
    for tag in sorted(set(re.findall(r"<(\w*(?:Zone\d|TriangleArea)\w*)>", xml))):
        pat = re.compile(rf"<{tag}>[^<]*</{tag}>")
        (val,) = pat.findall(evo)
        xml, n = pat.subn(val, xml)
        assert n == 1, (tag, n)
    xml, n = re.subn(
        r"<always_save_grids_ggd>\d</always_save_grids_ggd>",
        "<always_save_grids_ggd>1</always_save_grids_ggd>",
        xml,
    )
    assert n == 1
    (out / "inverse.xml").write_text(xml)
    settings = {
        "source.source_uri": f"imas:hdf5?path={out}/input",
        "waveform_editor.waveforms": s["waveform_editor.waveforms"],
        "nice.xml_path": str(out / "inverse.xml"),
    }
    (out / "settings.ymmsl").write_text(
        yaml.safe_dump({"ymmsl_version": "v0.2", "settings": settings}, width=200)
    )
    print(f"{out}: input t {eq.time[0]!r}, inverse.xml, settings.ymmsl")


def entry(run, single, out):
    with imas.DBEntry(single, "r") as db:
        eq = db.get("equilibrium", autoconvert=False)
        ps = db.get("pf_active", autoconvert=False)
    with imas.DBEntry(f"imas:hdf5?path={run}/out_nice", "r") as db:
        pf = db.get("pf_active", autoconvert=False)
    t = eq.time[0]
    (j,) = np.flatnonzero(pf.time == t)
    for c, cs in zip(pf.coil, ps.coil, strict=True):
        assert c.name == cs.name
        c.current.data[j] = cs.current.data[0]
    dd = imas.util.get_data_dictionary_version(eq)
    with imas.DBEntry(out, "w", dd_version=dd) as db:
        db.put(eq)
        db.put(imas.convert_ids(pf, dd))
    print(f"{out}: equilibrium t {t!r}, grids_ggd {len(eq.grids_ggd)}, pf_active {j}")


if __name__ == "__main__":
    cmd, *args = sys.argv[1:]
    if cmd == "prepare":
        prepare(args[0], args[1], float(args[2]), args[3])
    else:
        entry(*args)
