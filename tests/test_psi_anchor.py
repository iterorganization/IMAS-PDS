import sys
from pathlib import Path

import numpy as np
from imas import IDSFactory

sys.path.insert(0, str(Path(__file__).parents[1] / "workflows/lib/actors"))
from psi_anchor import anchor_psi  # ty: ignore[import-not-found]


def _eq():
    eq = IDSFactory().new("equilibrium")
    eq.time = [1.0, 2.0, 3.0]
    eq.time_slice.resize(3)
    for ts, edge, psib in zip(
        eq.time_slice, (5.0, 7.0, 10.0), (1.0, 50.0, 60.0), strict=True
    ):
        ts.profiles_1d.psi = [0.0, edge]
        ts.global_quantities.psi_boundary = psib
    return eq


def test_free_after_follows_edge_hold_keeps_psib():
    eq = _eq()
    assert anchor_psi(eq, 1.5) == [-4.0, -4.0, -4.0]
    assert [ts.global_quantities.psi_boundary for ts in eq.time_slice] == [
        1.0,
        3.0,
        6.0,
    ]
    eq = _eq()
    assert anchor_psi(eq, 1.5, hold=True) == [-4.0, -6.0, -9.0]
    for ts in eq.time_slice:
        assert ts.global_quantities.psi_boundary == 1.0
        assert np.isclose(ts.profiles_1d.psi[-1], 1.0)
