import sys
from pathlib import Path

from imas import IDSFactory

sys.path.insert(0, str(Path(__file__).parents[1] / "workflows/lib/actors"))
from outer_convergence_loop import (  # ty: ignore[import-not-found]
    _longest_run,
    _nice_failures,
)


def test_nice_failures_and_longest_run():
    pf = IDSFactory().new("pf_active")
    pf.time = [0.0, 1.0, 2.0, 3.0, 4.0]
    assert not _nice_failures(pf).any()
    pf.code.output_flag = [0, -1, -1, 0]
    failed = _nice_failures(pf)
    assert failed.tolist() == [False, True, True, False, False]
    assert _longest_run(failed) == (2, 1)
    assert _longest_run([True, False, True, True, True]) == (3, 2)
