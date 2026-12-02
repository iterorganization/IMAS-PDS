#!/bin/bash
#SBATCH -J pds_case
#SBATCH -A iter
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --time=00:59:00
#SBATCH --partition=sun,vega,sirius,sun_debug,vega_debug,sirius_debug
set -euo pipefail

# SLURM wrapper that runs a case folder created by bin/pds-create-case. Submit from the
# repo root, e.g.:
#
#   bin/pds-create-case inverse_convergence 105084
#   sbatch bin/pds-run-case.sbatch cases/inverse_convergence_105084
#
# Override resources for a smaller run:
#
#   sbatch --time=00:20:00 --cpus-per-task=8 bin/pds-run-case.sbatch cases/prescribed_transport_105084
#
# Extra arguments are passed to muscle_manager as overlay yMMSL files, stacked after the
# case (the last value given for a key wins):
#
#   sbatch bin/pds-run-case.sbatch cases/inverse_convergence_105084 ./cold-start.ymmsl
#
# If the case has an env.sh (bin/pds-create-case copies it in from workflows/<workflow>/env.sh,
# if that exists -- see its header), it's sourced right before muscle_manager starts, so an
# imported implementation with no env: override of its own (base_env: MANAGER) still gets a
# run-wide variable it needs -- e.g. workflows/metis_from_dina/env.sh.
#
# If the case has a postprocess.sh (bin/pds-create-case copies it in from
# workflows/<workflow>/postprocess.sh, if that exists -- see its header), it runs once after
# muscle_manager finishes (e.g. validation plots against the run's own output -- see
# workflows/metis_from_dina/postprocess.sh). It gets PDS_REPO/SHOT/CASE_DIR/
# RUN_DIR/PYTHON (the same interpreter muscle_manager itself resolved to -- use "$PYTHON"
# rather than a bare `python`) and should write into $RUN_DIR/ (preprocessing, if any,
# already ran once at bin/pds-create-case time -- see that script's header).

CASE_ARG="${1:-}"
[[ -n "$CASE_ARG" ]] || { echo "usage: $0 <case-dir> [overlay.ymmsl ...]" >&2; exit 1; }
shift
OVERLAYS=("$@")

PDS_REPO="${PDS_REPO:-${SLURM_SUBMIT_DIR:-$PWD}}"
export PDS_REPO

CASE_DIR="$CASE_ARG"
[[ -d "$CASE_DIR" ]] || CASE_DIR="$PDS_REPO/$CASE_ARG"
[[ -d "$CASE_DIR" ]] || { echo "$0: no case dir $CASE_ARG" >&2; exit 1; }
export CASE_DIR

export YMMSL_PATH="$PDS_REPO/workflows${YMMSL_PATH:+:$YMMSL_PATH}"

if [[ -z "${MANAGER:-}" ]]; then
  : "${PDS_MODULEPATH:=/work/projects/pds/modules/all}"
  if [[ -z "${EBROOTIMASMINMUSCLE3:-}" ]]; then
    LMOD_INIT="/usr/share/lmod/lmod/init/bash"
    if [[ -f "$LMOD_INIT" ]]; then
      source "$LMOD_INIT"
      module use "$PDS_MODULEPATH" 2>/dev/null || true
      module load PDS/1.2.1 2>/dev/null || true
    fi
  fi
  : "${EBROOTIMASMINMUSCLE3:?$0: PDS/1.2.1 not loaded and could not be loaded automatically -- run 'module use $PDS_MODULEPATH && module load PDS/1.2.1' first}"
  # The workflows' recorders listen on f_init ports; the IMAS-MUSCLE3 1.0.0 recorder ignores them and
  # leaves its reuse loop, so the senders hang at the end of the run.
  case "${EBVERSIONIMASMINMUSCLE3:-}" in
    0.*|1.0.0*) echo "$0: IMAS-MUSCLE3 $EBVERSIONIMASMINMUSCLE3 cannot serve the f_init recorder ports (the run would hang at its end) -- load PDS/1.2.1 instead" >&2; exit 1 ;;
  esac
  MANAGER="$(command -v muscle_manager)"
  : "${MANAGER:?$0: muscle_manager not on PATH even though IMAS-MUSCLE3 is loaded -- its MUSCLE3 dependency is missing}"
fi

# muscle_manager's own shebang is `#!/usr/bin/env python`, i.e. it trusts this exact PATH
# lookup too -- pin postprocess.sh to the same interpreter instead of re-doing a bare `python`
# PATH lookup itself later, after who knows what else has run in between.
PYTHON="$(command -v python3 2>/dev/null || command -v python)"
export PYTHON

# Timestamped so successive runs of the same case don't collide or overwrite each other --
# cases/runs/<case> is kept as a symlink to the latest one, updated below.
RUN_DIR="$PDS_REPO/cases/runs/$(basename "$CASE_DIR")_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$RUN_DIR"
export RUN_DIR

for f in postprocess.sh; do
  [[ -f "$CASE_DIR/$f" ]] && cp "$CASE_DIR/$f" "$RUN_DIR/$f"
done

stack=()
for f in workflow.ymmsl workflow_settings.ymmsl scenario_settings.ymmsl preprocess_settings.ymmsl; do
  [[ -f "$CASE_DIR/$f" ]] && stack+=("$CASE_DIR/$f")
done

# A case's solve_grid.yaml (see workflows/lib/actors/solve_grid.py) is validated and
# converted to the loop.solve_grid_* settings the loop reads, stacked after the case.
if [[ -f "$CASE_DIR/solve_grid.yaml" ]]; then
  "$PYTHON" "$PDS_REPO/workflows/lib/actors/solve_grid.py" "$CASE_DIR" --ymmsl > "$RUN_DIR/solve_grid.ymmsl"
  stack+=("$RUN_DIR/solve_grid.ymmsl")
fi

# sbatch forwards the submitter's environment. A NoMachine desktop session preloads
# VirtualGL (LD_PRELOAD=libdlfaker.so:libvglfaker.so) into every process; on the compute
# node that leaves MATLAB's Simulink engine start hung until the 10 min peer timeout.
unset LD_PRELOAD VGL_ISACTIVE VGL_DISPLAY DISPLAY

[[ -f "$CASE_DIR/env.sh" ]] && source "$CASE_DIR/env.sh"

"$MANAGER" --start-all --run-dir "$RUN_DIR" "${stack[@]}" "${OVERLAYS[@]}"

# Stable path to this case's most recent run, for consumers that need one fixed location
# (e.g. evolutive_controller/settings.ymmsl reading inverse_convergence's output) instead of
# having to know the timestamp. rm -rf first: ln -sfn only replaces an existing symlink --
# if a pre-timestamp run left a real directory at this path, ln would silently nest the new
# symlink inside it instead of replacing it.
rm -rf "$PDS_REPO/cases/runs/$(basename "$CASE_DIR")"
ln -sfn "$(basename "$RUN_DIR")" "$PDS_REPO/cases/runs/$(basename "$CASE_DIR")"

POSTPROCESS="$RUN_DIR/postprocess.sh"
if [[ -x "$POSTPROCESS" ]]; then
  [[ -f "$CASE_DIR/case.env" ]] && source "$CASE_DIR/case.env"
  export SHOT
  "$POSTPROCESS"
fi
