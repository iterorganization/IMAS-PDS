#!/bin/bash
# evolutive_controller 105073 with the Pulse Supervision Controller (PSC) and the MCLS (Magnetic Control Local
# Supervisor) in the controller actor: launcher of the case ip_story_mockup. The controller program is
# magnetic_controller_psc (workflows/lib/local_programs.ymmsl: the usual init muscle_controller_NICE_IMAS_iter_init.m,
# with the PSC added by the init when psc_enabled = 1; with mcls_enabled = 1 the init runs
# controllers/CCS/pcssp_controller_and_ps_mcls.slx, built once by controllers/CCS/mcls/model_build/build_mcls_controller.sh).
# The case settings otherwise (1 ms exchange, VS1+VS3, PS model). VARIANT =
#   ip_story_mockup  the single Ip story case (cases/input/psc/ip_story_mockup/README.md): window 115.817598 -> 203.0 s,
#                    seven MCLS modes (MCM0-6, start MCM5), gap control dispatched by the MCLS; warm start, coil-current
#                    import and TORAX core_profiles from the design run named by the overlay's source.source_uri;
#                    nice_evo_rd starts from a one-slice warm-start entry built before the run (see "warm start" below);
#                    overlay cases/overrides/evolutive_controller_105073_ip_story_mockup.ymmsl (RUN_TIMEOUT default 41000 s);
#                    case folder cases/evolutive_controller_105073_ip_story_mockup
#   test12_story     Test 12 of the story (cases/input/psc/test12_story/README.md): window 115.817598 -> 167.0 s;
#                    overlay cases/overrides/evolutive_controller_105073_test12_story.ymmsl (RUN_TIMEOUT default 30000 s)
#   test13_story     Test 13 = Test 12 with isoflux shape control in MCM2 (X-point) and MCM3 (cases/input/psc/test13_story/README.md);
#                    overlay cases/overrides/evolutive_controller_105073_test13_story.ymmsl (RUN_TIMEOUT default 30000 s)
# Options (environment variables):
#   SHORT_WINDOW=1   smoke check of ip_story_mockup on a 0.2 s window (115.817598 -> 116.02 s: torax.t_final =
#                    nice_evo_rd.t_end = 116.02 s, written into the case folder as smoke_window.ymmsl): checks that the
#                    model initialises and exchanges with NICE; case folder cases/evolutive_controller_105073_ip_story_mockup_smoke
#   DRY_RUN=1        login node, no Slurm: builds the case folder, expands the overlays and generates the workflow, then
#                    stops before the lock and the run
#   RUN_TIMEOUT=<s>  time limit of the run inside the job (default 41000 s = 11.4 h for ip_story_mockup: 87.2 s of plasma
#                    at ~6.5 min of wall time per plasma second = 9.4 h, plus ~10 min of MATLAB/PSC init and the
#                    post-processing; the sbatch --time must cover it, --time=12:00:00 below and in the case README;
#                    5100 s with SHORT_WINDOW=1)
# MATLAB controller inits are serialised with a mkdir lock (cases/runs/psc5_init.lockdir or PSC_INIT_LOCK, shared with
# controllers/CCS/mcls/model_build/build_mcls_controller.sh: the inits regenerate the same PCS *.sldd).
#SBATCH -J psc_evo
#SBATCH --partition=all
#SBATCH --time=12:00:00
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=24 --mem=96G
#SBATCH -o cases/runs/psc_logs/psc_evo_%x_%j.log
# The -o path is relative to the submission directory and its folder must exist:
#   mkdir -p <repo>/cases/runs/psc_logs
#   sbatch --chdir=<repo> --export=ALL,PDS_REPO=<repo>,VARIANT=ip_story_mockup workflows/evolutive_controller/run_psc_cases.sh
# The 12:00:00 above covers RUN_TIMEOUT (41000 s = 11.4 h) plus the job set-up; the smoke check fits in --time=01:30:00:
#   sbatch --time=01:30:00 --chdir=<repo> --export=ALL,PDS_REPO=<repo>,VARIANT=ip_story_mockup,SHORT_WINDOW=1 workflows/evolutive_controller/run_psc_cases.sh
# Dry run:  DRY_RUN=1 VARIANT=ip_story_mockup PDS_REPO=<repo> bash workflows/evolutive_controller/run_psc_cases.sh
# The case override holds ${PDS_REPO} (repo root) and ${CASE_DIR} (case folder) placeholders: they are expanded
# below (envsubst, as bin/pds-create-case does) into the case folder before muscle_manager sees them.
# After the run a non-fatal summary of RUN_DIR/simulink_log.csv (the controller logs the four PSC columns psc_segment /
# psc_ip_too_high / psc_end_of_flux / psc_z_excursion there) and of RUN_DIR/mcls_log.csv (ControlModeIndex /
# ForceControlMode changes) is printed.
set -uo pipefail
# Repo root: an exported PDS_REPO, else the sbatch submission directory (sbatch copies this script to the
# spool, so BASH_SOURCE cannot locate the repo there), else this file's location (workflows/evolutive_controller).
PDS_REPO="${PDS_REPO:-${SLURM_SUBMIT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}}"
export PDS_REPO
[[ -f "$PDS_REPO/bin/pds-run-case.sbatch" ]] || { echo "PDS_REPO=$PDS_REPO is not the PDS repo root"; exit 1; }
cd "$PDS_REPO"
source /usr/share/lmod/lmod/init/bash
module use /work/projects/pds/modules/all
# The recorders listen on f_init ports, which IMAS-MUSCLE3 1.0.0 (PDS/1.0) cannot serve (bin/pds-run-case.sbatch refuses it).
module load PDS/1.2.1
echo "HEAD $(git rev-parse --short HEAD) (+ uncommitted: $(git status --short | wc -l) entries)"
VARIANTS="ip_story_mockup test12_story test13_story"
V=${VARIANT:?VARIANT must be one of: $VARIANTS}
DRY_RUN=${DRY_RUN:-0}
SHORT_WINDOW=${SHORT_WINDOW:-0}
OVD=$PDS_REPO/cases/overrides
WARM=0
# per variant: case input folder, overlays, MCLS or not, default timeout of the run (s), case folder
case $V in
  ip_story_mockup)
    IN=cases/input/psc/ip_story_mockup;  OVS=(evolutive_controller_105073_ip_story_mockup.ymmsl);  RT=41000; MCLS=1; WARM=1
    C=cases/evolutive_controller_105073_ip_story_mockup ;;
  test12_story)
    IN=cases/input/psc/test12_story;  OVS=(evolutive_controller_105073_test12_story.ymmsl);  RT=30000; MCLS=1
    C=cases/evolutive_controller_105073_test12_story ;;
  test13_story)
    IN=cases/input/psc/test13_story;  OVS=(evolutive_controller_105073_test13_story.ymmsl);  RT=30000; MCLS=1
    C=cases/evolutive_controller_105073_test13_story ;;
  *) echo "unknown VARIANT $V ($VARIANTS)"; exit 1 ;;
esac
if [[ $SHORT_WINDOW != 0 ]]; then
  RT=5100; C=${C}_smoke
fi
RUN_TIMEOUT=${RUN_TIMEOUT:-$RT}
REQ=("$OVD/${OVS[0]}" "$IN/psc_config/PS.xml" "$IN/psc_config/BTree.xml" "$IN/psc_config/PSCGlobalMonConfig.xml"
     "$IN/psc_config/PSCIntConfig.xml")
[[ $MCLS == 1 ]] && REQ+=(controllers/CCS/pcssp_controller_and_ps_mcls.slx controllers/CCS/mcls/mcls_library_defaults.yaml
                          "$IN/mcls_table.yaml")
for f in "${REQ[@]}"; do
  [[ -f $f ]] || { echo "$f missing (case inputs: $IN/README.md; MCLS model: controllers/CCS/mcls/model_build/build_mcls_controller.sh)"; exit 1; }
done
# fresh case folder (a copy of the base case, rebuilt at every call)
rm -rf "$C"; cp -a cases/evolutive_controller_105073 "$C"
export CASE_DIR="$PDS_REPO/$C"
OV=()
for f in "${OVS[@]}"; do envsubst '${PDS_REPO} ${CASE_DIR}' < "$OVD/$f" > "$C/$f"; OV+=("$C/$f"); done
# Warm-start trace: the overlay's source.source_uri (else the base case's inverse_convergence_105073); its coil currents
# (waveforms.yaml import nice) and its TORAX core_profiles (import torax, dedup'd as preprocess.sh does) replace the base
# yaml's, so that the plant starts from the run that gives the segment-0 PSC references (as run_isoflux_cases.sh)
SRC_URI=$(sed -n 's/^ *source\.source_uri: *//p' "${OV[0]}")
SRC_RUN=$(sed 's#^"*imas:hdf5?path=\(.*\)/out_nice"*$#\1#' <<< "${SRC_URI:-imas:hdf5?path=$PDS_REPO/cases/runs/inverse_convergence_105073/out_nice}")
[[ -f $SRC_RUN/out_nice/equilibrium.h5 ]] || { echo "$SRC_RUN/out_nice/equilibrium.h5 missing (warm-start trace of source)"; exit 1; }
if [[ -n $SRC_URI ]]; then
  CP=$CASE_DIR/preprocess/trace_core_profiles
  IMAS_AL_DISABLE_VALIDATE=1 python preprocessing/inverse_convergence/dedup_core_profiles_grid.py \
    "imas:hdf5?path=$SRC_RUN/out_torax" "imas:hdf5?path=$CP" || exit 1
  WF=$CASE_DIR/config/waveforms_ff.yaml
  sed -e "s#^\( *nice: \).*#\1$SRC_URI#" -e "s#^\( *torax: \).*#\1\"imas:hdf5?path=$CP\"#" \
    "$C/config/evolutive_controller_105073_waveforms.yaml" > "$WF"
  echo "  waveform_editor.waveforms: $WF" >> "${OV[0]}"
fi
if [[ $WARM == 1 ]]; then
  # warm start of nice_evo_rd (cases/input/psc/ip_story_mockup/README.md): a single-slice NICE inverse of the slice
  # source.t_min on the mesh of the case NICE XML stores the slice with its grids_ggd, which the XML's
  # algoStartPsiFromInData 1 needs; its one-slice entry reaches nice_evo_rd.equilibrium_f_init through the warm_start
  # source (make_psc_workflow.py --warm-start) and gives the coil currents of the import nice; torax and the
  # controller keep the trace of source.source_uri. DRY_RUN prepares the inverse but does not run it.
  WS=$CASE_DIR/preprocess/warm_start
  T0=$(sed -n 's/^ *source\.t_min: *//p' "${OV[0]}")
  EVO_XML=$(sed -n 's/^ *nice_evo_rd\.xml_path: *"*\([^"]*\)"*/\1/p' "${OV[0]}")
  python preprocessing/evolutive_controller/warm_start_entry.py prepare "$SRC_RUN" "$EVO_XML" "$T0" "$WS" || exit 1
  if [[ $DRY_RUN == 0 ]]; then
    mkdir -p "$WS/run"
    YMMSL_PATH=$PDS_REPO/workflows muscle_manager --start-all --run-dir "$WS/run" \
      workflows/evolutive_controller/warm_start_inverse.ymmsl "$WS/settings.ymmsl" > "$WS/run.log" 2>&1 || {
      echo "warm-start inverse failed: $WS/run.log"; exit 1; }
    python preprocessing/evolutive_controller/warm_start_entry.py entry "$SRC_RUN" "imas:hdf5?path=$WS/run/out_nice" \
      "imas:hdf5?path=$WS/entry" || exit 1
  fi
  sed -i "s#^\( *nice: \).*#\1\"imas:hdf5?path=$WS/entry\"#" "$WF"
  printf 'ymmsl_version: v0.2\n# warm-start entry written by run_psc_cases.sh\nsettings:\n  warm_start.source_uri: "imas:hdf5?path=%s/entry"\n  warm_start.iterative: false\n' \
    "$WS" > "$C/warm_start.ymmsl"
  OV+=("$C/warm_start.ymmsl")
fi
if [[ $SHORT_WINDOW != 0 ]]; then
  # 0.2 s smoke window on top of the case settings (later overlays win)
  printf 'ymmsl_version: v0.2\n# 0.2 s smoke window written by run_psc_cases.sh (115.817598 -> 116.02 s)\nsettings:\n  torax.t_final: 116.02\n  nice_evo_rd.t_end: 116.02\n' > "$C/smoke_window.ymmsl"
  OV+=("$C/smoke_window.ymmsl")
fi
python workflows/evolutive_controller/make_psc_workflow.py workflows/evolutive_controller/workflow.ymmsl "$C/workflow.ymmsl" \
  $([[ $WARM == 1 ]] && echo --warm-start) || exit 1
echo "VARIANT=$V MCLS=$MCLS WARM=$WARM SHORT_WINDOW=$SHORT_WINDOW RUN_TIMEOUT=$RUN_TIMEOUT overlays=${OV[*]} case input=$IN trace=$SRC_RUN"
if [[ "$DRY_RUN" != 0 ]]; then
  for o in "${OV[@]}"; do echo "=== DRY RUN: expanded overlay $o (settings only)"; command grep -v '^ *#' "$o"; done
  echo "=== DRY RUN: paths named in the expanded overlays"
  command grep -oh '"[^"]*"' "${OV[@]}" | tr -d '"' | sed 's/^imas:hdf5?path=//' | while read -r p; do
    if [[ -d $p ]]; then echo "DIR  $p ($(ls "$p" | wc -l) entries)"; elif [[ -f $p ]]; then echo "FILE $p ($(stat -c %s "$p") bytes)"; else echo "MISSING $p"; fi
  done
  echo "=== DRY RUN: controller implementation in $C/workflow.ymmsl"
  command grep -n "magnetic_controller_psc" "$C/workflow.ymmsl"
  echo "DRY RUN done (nothing submitted, nothing run)"; exit 0
fi
# stamp taken before the run: the dated run directory created by pds-run-case.sbatch (cases/runs/<case>_<YYYYmmdd_HHMMSS>)
# must not be older than it, so an earlier run of the same case is never summarised by mistake
START_STAMP=$(date +%Y%m%d_%H%M%S)
echo "=== RUN $V start $(date +%T) overlays=${OV[*]}"
LOCK=${PSC_INIT_LOCK:-$PDS_REPO/cases/runs/psc5_init.lockdir}
(
  until mkdir $LOCK 2>/dev/null; do sleep 10; done
  echo "init lock acquired $(date +%T)"
  timeout ${RUN_TIMEOUT} bash bin/pds-run-case.sbatch "$C" "${OV[@]}" &
  PID=$!
  B=$(basename $C)
  while kill -0 $PID 2>/dev/null; do
    # only a run directory of THIS submission (stamp >= START_STAMP): in the first seconds the new directory does not
    # exist yet and the newest one may be an earlier run that already contains "Start closed loop" (the lock would
    # then be released after 30 s instead of after the MATLAB init)
    NEWD=$(ls -d cases/runs/${B}_2* 2>/dev/null | sort | tail -1)
    if [[ -n "$NEWD" && ! "${NEWD##*/${B}_}" < "$START_STAMP" ]] && \
       command grep -qs "Start closed loop" "$NEWD/instances/magnetic_controller/stdout.txt"; then break; fi
    sleep 10
  done
  sleep 30
  rmdir $LOCK; echo "init lock released $(date +%T)"
  wait $PID; echo "pds-run-case rc=$?"
)
# The convenience symlink cases/runs/<case> is created by bin/pds-run-case.sbatch only after a successful run:
# use the newest dated run directory of this case instead (exists from the start of the run, so the summary
# below also runs after an aborted simulation).
B=$(basename $C)
RUN_DIR_V=$(ls -d "$PDS_REPO/cases/runs/${B}"_2* 2>/dev/null | sort | tail -1)
RUN_STAMP=${RUN_DIR_V##*/${B}_}
if [[ -z "$RUN_DIR_V" || ! -d "$RUN_DIR_V" || "$RUN_STAMP" < "$START_STAMP" ]]; then
  echo "=== RUN $V end $(date +%T): no run directory cases/runs/${B}_<stamp> newer than $START_STAMP (found: ${RUN_DIR_V:-none}); no summary"
  echo PSC_EVO_DONE; exit 1
fi
echo "=== RUN $V end $(date +%T) run_dir=$RUN_DIR_V"
# --- post-run summary (non-fatal; csv module only) ----------------------------------------------------------
echo "=== SUMMARY $V (simulink_log.csv, mcls_log.csv; non-fatal)"
python - "$RUN_DIR_V" "$MCLS" <<'PYEOF' || echo "summary failed (non-fatal)"
import csv, os, sys
run, mcls = sys.argv[1], sys.argv[2] == "1"
def changes(path, cols, tcol):
    """print the (time, value) pairs at which each of the columns changes value"""
    if not os.path.isfile(path):
        print(f"{os.path.basename(path)}: missing"); return
    with open(path, newline="") as fh:
        rdr = csv.reader(fh); hdr = next(rdr)
        idx = {c: hdr.index(c) for c in cols if c in hdr}
        it = hdr.index(tcol) if tcol in hdr else 0
        last = {c: None for c in idx}; n = 0; t0 = t1 = None
        for r in rdr:
            if len(r) != len(hdr): continue
            n += 1; t = float(r[it]); t0 = t if t0 is None else t0; t1 = t
            for c, i in idx.items():
                v = r[i]
                if v != last[c]:
                    if last[c] is not None or n == 1: print(f"  {c}: {v} from t={t:.3f} s")
                    last[c] = v
    print(f"{os.path.basename(path)}: {n} rows, t {t0} -> {t1} s, columns {len(hdr)}; missing of the expected: {[c for c in cols if c not in idx]}")
if mcls:
    changes(os.path.join(run, "mcls_log.csv"), ["ControlModeIndex", "ShapeIpControlMode", "ForceControlMode"], "t_abs")
changes(os.path.join(run, "simulink_log.csv"), ["psc_segment", "psc_end_of_flux", "psc_z_excursion", "psc_ip_too_high"], "t")
PYEOF
echo PSC_EVO_DONE
