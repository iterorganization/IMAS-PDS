import sys
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
from preprocessing.dina.preprocess_dina import find_interesting_time_slices


def test_selection_indexes_the_full_summary_not_the_plasma_subset():
    t = np.linspace(0.0, 10.0, 101)
    ip = np.where(t >= 2.0, 1e6, 0.0)  # no plasma before 2 s
    v = lambda x: NS(value=np.full_like(t, x) if np.isscalar(x) else x)  # noqa: E731
    gq = NS(
        energy_thermal=v(t),
        energy_b_field_pol=v(t),
        ip=v(ip),
        li=v(1.0),
        beta_pol=v(0.5),
    )
    bd = NS(magnetic_axis_r=v(6.0), minor_radius=v(2.0), elongation=v(1.8))
    idx = find_interesting_time_slices(NS(time=t, global_quantities=gq, boundary=bd), 5)
    # without the mapping the selection starts at t[0] = 0 s, 2 s too early
    assert t[idx] == pytest.approx([2.0, 4.0, 6.0, 8.0, 10.0], abs=0.11)
