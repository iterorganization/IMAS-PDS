#!/bin/bash
# Writes <case-dir>/shapes_interp_imas, the target entry of the 105073 design case
# (cases/overrides/inverse_convergence_105073_design.ymmsl), from the 11 keyframes in imas_11slices.
# Export times: the case's DINA input times within loop.t_min/t_max (10, 208 s; iteration 0) and TORAX's
# fixed_dt 0.3 s grid from the first of them to the last (iterations >= 1 export on TORAX slice times, see
# preprocessing/inverse_convergence/interpolate_keyframe_shapes.py). Needs the PDS module (imas):
#   bash cases/input/shape_editor_105073/make_shapes_interp.sh cases/inverse_convergence_105073_design
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
CASE_DIR=$(cd "${1:?usage: make_shapes_interp.sh <case-dir>}" && pwd)
TIMES=$(python - "$CASE_DIR/preprocess/in" <<'PY'
import sys

import imas
import numpy as np

with imas.DBEntry(f"imas:hdf5?path={sys.argv[1]}", "r") as e:
    t = np.asarray(e.get("equilibrium", lazy=True).time, float)
t = t[(t >= 10) & (t <= 208)]
grid = t[0] + 0.3 * np.arange(int(np.floor((t[-1] - t[0]) / 0.3)) + 1)
print(",".join(f"{x:.10f}" for x in np.unique(np.round(np.concatenate([t, grid]), 10))))
PY
)
rm -rf "$CASE_DIR/shapes_interp_imas"
python "$HERE/../../../preprocessing/inverse_convergence/interpolate_keyframe_shapes.py" \
  "imas:hdf5?path=$HERE/imas_11slices" "imas:hdf5?path=$CASE_DIR/shapes_interp_imas" --times "$TIMES" \
  --topology limiter,limiter,limiter,diverted,diverted,diverted,diverted,diverted,diverted,diverted,diverted \
  --switch-times 10.918
