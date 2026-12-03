#!/bin/bash
# The shot's DINA-derived input, machine description and TORAX settings into the case (see
# workflows/inverse_convergence/preprocess.sh), plus the completed inverse_convergence
# run's TORAX core_profiles minus TORAX's repeated axis grid point (see
# preprocessing/inverse_convergence/dedup_core_profiles_grid.py), for waveforms.yaml's
# `torax` import. Rebuild the case after rerunning inverse_convergence.
set -euo pipefail

IC_TORAX="$PDS_REPO/cases/runs/inverse_convergence_${SHOT}/out_torax"
[[ -d "$IC_TORAX" ]] || { echo "preprocess.sh: no $IC_TORAX -- run inverse_convergence $SHOT first" >&2; exit 1; }

"$PDS_REPO/preprocessing/dina/scenario_input.sh" "$CASE_DIR/preprocess/in" "$CASE_DIR/preprocess/in_md"
source "$PDS_REPO/preprocessing/dina/shots/${SHOT%%_*}.env"
python "$PDS_REPO/preprocessing/dina/torax_params.py" "$SOURCE_URI" "$CASE_DIR/preprocess/torax_params.json"

export IMAS_AL_DISABLE_VALIDATE=1
python "$PDS_REPO/preprocessing/inverse_convergence/dedup_core_profiles_grid.py" \
  "imas:hdf5?path=$IC_TORAX" "imas:hdf5?path=$CASE_DIR/preprocess/inverse_convergence_${SHOT}_core_profiles"

# NICE XML of nice_init (workflow.ymmsl), the single-slice inverse whose psi starts nice_evo_rd: the case's nice_evo_rd
# XML (same mesh) with psi initialised from scratch and grids_ggd in the output, which nice_evo_rd's
# InitDirectAndInverseFrom2DPsi needs. Rebuild the case after changing that XML.
EVO_XML=$({ cat "$CASE_DIR/workflow_settings.ymmsl"; cat "$CASE_DIR/scenario_settings.ymmsl" 2>/dev/null || true; } |
  sed -n 's/^ *nice_evo_rd\.xml_path: *"*\([^"]*\)"*$/\1/p' | tail -1)
INIT_XML=$CASE_DIR/preprocess/config_nice_init.xml
sed -e 's#<algoStartPsiFromInData>1<#<algoStartPsiFromInData>0<#' \
  -e 's#<always_save_grids_ggd>0<#<always_save_grids_ggd>1<#' "$EVO_XML" > "$INIT_XML"
for t in algoStartPsiFromInData\>0 always_save_grids_ggd\>1; do
  [[ $(grep -c "<$t<" "$INIT_XML") == 1 ]] || { echo "preprocess.sh: no <$t< in $INIT_XML (from $EVO_XML)" >&2; exit 1; }
done
printf 'ymmsl_version: v0.2\nsettings:\n  nice_init.xml_path: %s\n' "$INIT_XML" > "$CASE_DIR/preprocess_settings.ymmsl"
