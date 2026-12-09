import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
from preprocessing.dina.designer_waveforms import apply, evaluate, fit, tendencies

T = np.arange(0.0, 100.0, 0.002)
# ramp-up, noisy flat-top, ramp-down, then a one-sample drop to 0 (termination)
IP = np.interp(T, [0, 40, 70, 90], [0, -15e6, -15e6, -3e6]) * (T < 90.0)
IP += np.random.default_rng(0).normal(0, 1e4, T.size) * (T > 40) * (T < 70)


def test_fit_few_knots_within_tolerance_and_step_kept():
    segs, err, ratio = fit(T, IP, 0.01, 20e3)
    assert len(segs) <= 6 and ratio <= 1.0 and err < 0.01 * 15e6
    v = evaluate(segs, T)
    assert v[T >= 90].max() == 0 and abs(v[np.searchsorted(T, 89.99)] + 3e6) < 20e3
    assert tendencies(segs)[-1].startswith("- {value: 0, end: ")


def test_apply_replaces_marked_entries_only(tmp_path):
    designer = tmp_path / "d.yaml"
    designer.write_text("ip:\n  - {value: -1, start: 0, end: 2}\n")
    w = tmp_path / "w.yaml"
    w.write_text(
        "targets:\n  a/ip:  # designer: ip\n    - {ref: input}\n  b/x:\n    - {ref: input}\n"
    )
    apply(designer, w)
    apply(designer, w)
    assert w.read_text() == (
        "targets:\n  a/ip:  # designer: ip\n    - {value: -1, start: 0, end: 2}\n"
        "  b/x:\n    - {ref: input}\n"
    )
