"""Tests of remap_shapes_on_ip.py on synthetic keyframes (no IMAS needed)."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from interpolate_keyframe_shapes import DIVERTED, Keyframe, KeyframeInterpolator
from remap_shapes_on_ip import IpKeyed, case_times, design_time_of_ip, ip_knots
from test_interpolate_keyframe_shapes import diverted


@pytest.fixture
def remap():
    # flat-top 15 MA to 100 s, ramp-down 15 -> 10 -> 5 MA at 100, 120, 130 s
    shapes = [(1.9, 1.7), (2.0, 1.8), (1.95, 1.6), (1.8, 1.4), (1.7, 1.3)]
    times, ips, psib = [50, 100, 120, 130, 140], [15, 15.2, 10, 5, 2], [0, 1, 5, 9, 11]
    kfs = [
        Keyframe(t, DIVERTED, *diverted(a, k, 5.1, -3.4), -i * 1e6, p, -5.3)
        for t, (a, k), i, p in zip(times, shapes, ips, psib, strict=True)
    ]
    interp = KeyframeInterpolator(kfs)
    knots = ip_knots(60.0, interp.scalars(60.0)["ip"], ["dur=10:10", "rate=1:0"])
    return interp, IpKeyed(interp, 60.0, knots, 100.0, "ip")


def test_ip_knots(remap):
    t, i = remap[1].knots
    assert np.allclose(t, [60, 70, 80]) and np.allclose(i, [15.04e6, 10e6, 0])


def test_design_time_of_ip(remap):
    interp = remap[0]
    assert design_time_of_ip(interp, 100, 10e6) == pytest.approx(120)
    assert design_time_of_ip(interp, 100, -7.5e6) == pytest.approx(125)
    assert design_time_of_ip(interp, 100, 20e6) == 100  # above the range: first held
    assert design_time_of_ip(interp, 100, 1e6) == 140  # below: last keyframe held


def test_remap_before_and_after_branch(remap):
    interp, r = remap
    for t in (55.0, 60.0):  # the design itself up to the branch
        assert r.scalars(t) == interp.scalars(t)
        assert np.array_equal(r.outline(t)[0], interp.outline(t)[0])
    sc = r.scalars(70.0)  # |Ip| 10 MA -> design shape at 120 s
    assert sc["ip"] == pytest.approx(-10e6)
    assert np.array_equal(r.outline(70.0)[0], interp.outline(120.0)[0])
    tau_b = r.tau_branch  # design time of 15.04 MA in the ramp-down
    assert sc["psi_boundary"] == pytest.approx(
        interp.scalars(60.0)["psi_boundary"] + 5 - interp.scalars(tau_b)["psi_boundary"]
    )
    r.psib_mode = "hold"
    assert r.scalars(75.0)["psi_boundary"] == interp.scalars(60.0)["psi_boundary"]


def test_case_times():
    times, grid = case_times([5.0, 11.0, 16.0, 21.0, 26.0], 10.0, 0.3, 21.4, 22.9)
    assert grid[0] == 11.0 and grid[-1] == pytest.approx(22.7)
    # 21.0 lies within one dt of the grid point 21.2 <= branch, so it is dropped
    assert np.allclose(times, [11.0, 16.0, 21.2, 21.5, 21.8, 22.1, 22.4, 22.7])
    # an input time exactly one dt before g_b (input on the grid) is kept
    times, _ = case_times([11.0, 11.3, 11.6], 10.0, 0.3, 11.6, 12.0)
    assert np.allclose(times, [11.0, 11.3, 11.6, 11.9])
