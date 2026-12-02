import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "workflows/lib/actors"))
from solve_grid import (  # ty: ignore[import-not-found]
    due_ticks,
    flat_settings,
    loop_times,
)

STORED = [round(0.1 * i, 10) for i in range(101)]  # 0.0 ... 10.0 s


def settings(grid=None, **kw):
    flat = (
        {k.removeprefix("loop."): v for k, v in flat_settings(grid).items()}
        if grid
        else {}
    )
    return lambda k: {**flat, **kw}.get(k)


def test_piecewise_period_rounds_up_on_ticks():
    # dt 0.25 on a 0.1 grid lands on the next tick >= 0.25 (0.3); dt 1.0 from t = 1.0 on
    ticks = due_ticks(0.0, 3.0, 0.1, [0.25, 1.0], [1.0])
    assert ticks == pytest.approx([0.0, 0.3, 0.6, 0.9, 1.9, 2.9])


def test_yaml_grid_to_flat_settings():
    grid = {
        "t_start": 1,
        "base_dt": 0.1,
        "period": [{"until": 2, "dt": 0.2}, {"dt": 5}],
    }
    assert flat_settings(grid) == {
        "loop.solve_grid_t_start": 1.0,
        "loop.solve_grid_base_dt": 0.1,
        "loop.solve_grid_period_dt": [0.2, 5.0],
        "loop.solve_grid_period_until": [2.0],
    }
    assert loop_times(STORED, settings(grid)) == [1.0, 1.2, 1.4, 1.6, 1.8, 6.8]


@pytest.mark.parametrize(
    ("grid", "match"),
    [
        ({"t_start": 1.0}, "either period or times"),
        ({"times": [1.0], "period": [{"dt": 1.0}]}, "either period or times"),
        ({"times": [1.0], "dt": 1.0}, "takes t_start"),
        ({"period": [{"until": 2.0, "dt": 1.0}]}, "but the last"),
        ({"period": [{"dt": 1.0}, {"dt": 2.0}]}, "but the last"),
        (
            {
                "period": [
                    {"until": 3.0, "dt": 1.0},
                    {"until": 2.0, "dt": 1.0},
                    {"dt": 1.0},
                ]
            },
            "increase",
        ),
        ({"period": [{"dt": 0.0}]}, "dt > 0"),
        ({"base_dt": -0.1, "period": [{"dt": 1.0}]}, "base_dt"),
    ],
)
def test_invalid_yaml_grid(grid, match):
    with pytest.raises(ValueError, match=match):
        flat_settings(grid)


def test_grid_maps_to_nearest_stored_slice_and_dedups():
    # 0.04 s ticks map to the 0.1 s slices, several per slice
    grid = {"t_start": 1.0, "t_end": 1.3, "period": [{"dt": 0.04}]}
    assert loop_times(STORED, settings(grid)) == [1.0, 1.1, 1.2, 1.3]


def test_times_list_window_and_truncation():
    get = settings({"times": [2.04, 2.96, 7.01, 9.0]}, t_max=8.0, max_slices=2)
    assert loop_times(STORED, get) == [2.0, 3.0]
    assert loop_times(STORED, settings(t_min=9.75)) == [9.8, 9.9, 10.0]


def test_grid_finer_than_torax_step_or_outside_data_fails():
    with pytest.raises(ValueError, match="fixed_dt"):
        loop_times(STORED, settings({"period": [{"dt": 0.2}]}), fixed_dt=0.3)
    with pytest.raises(ValueError, match="widen source"):
        loop_times(STORED, settings({"times": [12.0]}))
