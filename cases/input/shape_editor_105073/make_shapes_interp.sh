#!/bin/bash
# Writes <case-dir>/shapes_interp_imas, the target entry of the 105073 design case
# (cases/overrides/inverse_convergence_105073_design.ymmsl), from the 11 keyframes in imas_11slices.
# Export times: the case's loop solve times (iteration 0; loop.t_min/t_max and the case's solve_grid.yaml,
# see workflows/lib/actors/solve_grid.py) and TORAX's fixed_dt grid from the first of them to the last
# (iterations >= 1 export on TORAX slice times, see
# preprocessing/inverse_convergence/interpolate_keyframe_shapes.py). Needs the PDS module (imas):
#   bash cases/input/shape_editor_105073/make_shapes_interp.sh cases/inverse_convergence_105073_design
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
CASE_DIR=$(cd "${1:?usage: make_shapes_interp.sh <case-dir>}" && pwd)
TIMES=$(python "$HERE/../../../workflows/lib/actors/solve_grid.py" "$CASE_DIR" --with-torax)
rm -rf "$CASE_DIR/shapes_interp_imas"
python "$HERE/../../../preprocessing/inverse_convergence/interpolate_keyframe_shapes.py" \
  "imas:hdf5?path=$HERE/imas_11slices" "imas:hdf5?path=$CASE_DIR/shapes_interp_imas" --times "$TIMES" \
  --topology limiter,limiter,limiter,diverted,diverted,diverted,diverted,diverted,diverted,diverted,diverted \
  --switch-times 10.918
