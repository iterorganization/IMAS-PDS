"""
Preprocessing of the DINA-derived data (equilibrium, core_profiles, core_sources,
the pf_active coil-current trace and the EC power) into valid PDS coupling input.
"""

import logging

import numpy as np
from imas import IDSFactory, convert_ids
from imas.ids_defs import CLOSEST_INTERP, IDS_TIME_MODE_HOMOGENEOUS
from packaging.version import Version
from scipy.integrate import cumulative_trapezoid as cumtrapz
from scipy.interpolate import interp1d as interp1

from preprocessing.machine_description.preprocess_machine_description import (
    _fix_pf_active_md_geometry,
    quiet_expected_conversion_drops,
)

DD_VERSION = "4.0.0"
logger = logging.getLogger(__name__)


def write_dina_data(db_out, db_in, db_sum, db_md_pf_active, n_timeslices):
    """Write the data derived from the DINA source run: equilibrium, core_profiles and
    core_sources at the selected timeslices, plus a pf_active trace that merges DINA's
    actual coil currents onto machine-description geometry (kept for later validation
    plots comparing DINA's currents against NICE's inverse solution).

    The timeslices are n_timeslices picked by find_interesting_time_slices or, with
    n_timeslices 0, every DINA equilibrium time with plasma; each equilibrium slice is
    written once. Returns the list of selected timeslices.
    """
    summary = db_sum.get("summary", autoconvert=False)
    time_array = summary.time
    if n_timeslices:
        candidates = [
            time_array[idx : idx + 10]
            for idx in find_interesting_time_slices(summary, n_timeslices)
        ]
    else:
        t_eq = np.asarray(db_in.get("equilibrium", lazy=True, autoconvert=False).time)
        near = np.rint(np.interp(t_eq, time_array, np.arange(len(time_array))))
        candidates = [[t] for t in t_eq[_with_plasma(summary)[near.astype(int)]]]
    skipped = []
    t_list = []
    seen = set()

    for ts in candidates:
        # equilibrium ids: the first candidate time whose slice has a boundary
        for t in ts:
            eq_orig = db_in.get_slice(
                "equilibrium",
                time_requested=t,
                interpolation_method=CLOSEST_INTERP,
                autoconvert=False,
            )
            if Version(eq_orig._dd_version) < Version(DD_VERSION):
                bndr_len = len(eq_orig.time_slice[0].boundary_separatrix.outline.r)
            else:
                bndr_len = len(eq_orig.time_slice[0].boundary.outline.r)
            if bndr_len >= 1:
                break
        if bndr_len == 0:
            skipped.append(t)
            continue
        if float(eq_orig.time[0]) in seen:
            continue
        seen.add(float(eq_orig.time[0]))
        if Version(eq_orig._dd_version) < Version(DD_VERSION):
            eq_orig_ts = eq_orig.time_slice[0]

            # DINA input - NICE output defined at psi_norm:
            # profiles_1d.psi: 0..0.995 - 0..1
            # boundary: 0.995 - 1
            # boundary_separatrix: 1 - na
            eq_orig_ts.boundary.psi = eq_orig_ts.boundary_separatrix.psi
            eq_orig_ts.boundary.outline.r = eq_orig_ts.boundary_separatrix.outline.r
            eq_orig_ts.boundary.outline.z = eq_orig_ts.boundary_separatrix.outline.z
        with quiet_expected_conversion_drops():
            eq = convert_ids(eq_orig, DD_VERSION)
        psi = eq.time_slice[0].profiles_1d.psi
        psi_a = psi[0]
        psi_b = eq.time_slice[0].boundary.psi
        eq.time_slice[0].profiles_1d.psi_norm = abs(psi - psi_a) / abs(psi_b - psi_a)
        db_out.put_slice(eq)

        # time dependent standard
        for ids_name, db in [
            ("core_profiles", db_in),
            ("core_sources", db_sum),
        ]:
            slice_orig = db.get_slice(
                ids_name,
                time_requested=t,
                interpolation_method=CLOSEST_INTERP,
                autoconvert=False,
            )
            with quiet_expected_conversion_drops():
                slice = convert_ids(slice_orig, DD_VERSION)
            db_out.put_slice(slice)
        t_list.append(t)

    preprocess_pf_active(db_out, db_in, db_md_pf_active, t_list)
    write_ec_power(db_out, summary)

    logger.info(
        "Following timeslices during preprocessing were not viable: %s", skipped
    )
    return t_list


def write_ec_power(db_out, summary):
    """Write DINA's EC power trace as summary.heating_current_drive.power_ec.

    DINA leaves power_ec empty and fills power_additional; EC is its only additional
    heating, which is checked here.
    """
    hcd = summary.heating_current_drive
    for name in ("power_nbi", "power_ic", "power_lh"):
        other = np.asarray(getattr(hcd, name).value)
        if other.size and np.nanmax(np.abs(other)) > 0:
            raise ValueError(f"DINA summary has non-zero {name}")
    ec = IDSFactory(version=DD_VERSION).summary()
    ec.ids_properties.homogeneous_time = IDS_TIME_MODE_HOMOGENEOUS
    ec.time = summary.time
    ec.heating_current_drive.power_ec.value = hcd.power_additional.value
    db_out.put(ec)


def preprocess_pf_active(db_out, db_in, db_md_pf_active, t_list):
    """
    Merge DINA's actual per-timeslice coil currents onto machine-description geometry
    (kept for later validation plots comparing DINA's currents against NICE's inverse
    solution -- not used by the waveform editor, see preprocess_pf_active_md):
    -size(time) was different from size(current.data) for coils 0 to 7, I corrected this
    """
    name_mismatches = set()
    for t in t_list:
        # pf_active ids
        slice_orig = db_in.get_slice(
            "pf_active",
            time_requested=t,
            interpolation_method=CLOSEST_INTERP,
            autoconvert=False,
        )
        slice_backup = db_md_pf_active.get_slice(
            "pf_active",
            time_requested=t,
            interpolation_method=CLOSEST_INTERP,
            autoconvert=False,
        )
        _fix_pf_active_md_geometry(slice_backup)

        # VS coils have incompatible geometry_type for NICE in input,
        # should be identical across shots so getting geometry from backup is fine
        with quiet_expected_conversion_drops():
            slice = convert_ids(slice_orig, DD_VERSION)
        for i, coil in enumerate(slice.coil):
            if len(slice.coil) == len(slice_backup.coil):
                if slice.coil[i].name != slice_backup.coil[i].name:
                    # DINA and the machine description name coils differently ("CS3U"
                    # vs "Central Solenoid 3U (CS3U)"); ITER coil order lines up by index.
                    name_mismatches.add(
                        (i, str(slice.coil[i].name), str(slice_backup.coil[i].name))
                    )
                # make sure geometry_type is nice compatible
                slice.coil[i].element[0].geometry = (
                    slice_backup.coil[i].element[0].geometry
                )
                # make sure resistance is filled
                slice.coil[i].resistance = slice_backup.coil[i].resistance
            else:
                slice.coil[i].resistance = slice_backup.coil[0].resistance
                if len(coil.element) > 1:
                    if "VS" in coil.name:
                        slice.coil[i].resistance = (
                            slice_backup.coil[-2].resistance
                            + slice_backup.coil[-1].resistance
                        )
                    else:
                        slice.coil[i].resistance *= len(coil.element)
                for j in range(len(coil.element)):
                    slice.coil[i].element[j].geometry.geometry_type = 2

        db_out.put_slice(slice)

    if name_mismatches:
        logger.warning(
            "pf_active coil names differ from the machine description for %d coils; "
            "matched by index. e.g. %s",
            len(name_mismatches),
            ", ".join(
                f"[{i}] {a!r} vs {b!r}" for i, a, b in sorted(name_mismatches)[:2]
            ),
        )


def _with_plasma(sm):
    return (np.asarray(sm.boundary.magnetic_axis_r.value) > 1) & (
        np.abs(np.asarray(sm.global_quantities.ip.value)) > 50e3
    )


def find_interesting_time_slices(sm, n_timeslices):
    t = sm.time
    # energy signal
    wth = sm.global_quantities.energy_thermal.value
    wbp = sm.global_quantities.energy_b_field_pol.value
    # for Bv
    ip = sm.global_quantities.ip.value
    li = sm.global_quantities.li.value
    betap = sm.global_quantities.beta_pol.value
    R = sm.boundary.magnetic_axis_r.value
    a = sm.boundary.minor_radius.value
    K = sm.boundary.elongation.value
    indice_valid = np.flatnonzero(_with_plasma(sm))
    R = max(np.array(R) + np.array([1]))
    # constante
    mu0 = 4 * np.pi * 1e-7
    # proxy for vertical magnetic field
    denom = 4 * np.pi * R * (8 * R / a / np.sqrt(K) + betap + li / 2 - 3 / 2)
    bv = mu0 * ip / denom
    # time derivative
    dwthdt = np.gradient(wth, t, edge_order=1)
    dwbpdt = np.gradient(wbp, t, edge_order=1)
    dbvdt = np.gradient(bv, t, edge_order=1)
    # control variable
    fwi = cumtrapz(t, abs(dwthdt) + abs(dwbpdt), initial=0)
    fwi = (fwi - min(fwi)) / (max(fwi) - min(fwi))
    fbvi = cumtrapz(t, abs(dbvdt), initial=0)
    fbvi = (fbvi - min(fbvi)) / (max(fbvi) - min(fbvi))
    # added to be strictely monotonic and have some points in flattop
    ft = (t - min(t)) / (max(t) - min(t))
    # f = (fwi + fbvi + ft) / 3
    f = ft
    # juste to take into account validity
    f = (f - min(f[indice_valid])) / (max(f[indice_valid] - min(f[indice_valid])))
    # time selection
    f_nearest = interp1(
        f[indice_valid],
        list(range(len(f[indice_valid]))),
        kind="linear",
    )
    # f_nearest gives positions within indice_valid; map them back to summary indices
    return sorted(
        {int(indice_valid[int(i)]) for i in f_nearest(np.linspace(0, 1, n_timeslices))}
    )
