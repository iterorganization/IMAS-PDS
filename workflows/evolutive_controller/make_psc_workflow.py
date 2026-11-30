"""Derive the case workflow.ymmsl of the PSC (and PSC + MCLS) cases from workflows/evolutive_controller/workflow.ymmsl:
magnetic_controller keeps its name, ports and conduits; only its implementation becomes
magnetic_controller_psc (workflows/lib/local_programs.ymmsl), imported next to the original.
With --warm-start, nice_evo_rd.equilibrium_f_init comes from a second source component, warm_start (settings
warm_start.source_uri / warm_start.iterative), instead of the waveform_editor: the one-slice warm-start entry of
preprocessing/evolutive_controller/warm_start_entry.py, while torax and the controller keep the source's trace.
Called by workflows/evolutive_controller/run_psc_cases.sh.
usage: python make_psc_workflow.py <workflow.ymmsl in> <workflow.ymmsl out> [--warm-start]
"""

import sys
from pathlib import Path

src, dst = sys.argv[1:3]
s = Path(src).read_text()
IMP = "- from lib.local_programs import implementation magnetic_controller\n"
SUBS = [
    (
        IMP,
        IMP
        + "- from lib.local_programs import implementation magnetic_controller_psc\n",
    ),
    (
        "implementation: magnetic_controller,",
        "implementation: magnetic_controller_psc,",
    ),
]
if "--warm-start" in sys.argv[3:]:
    EQ = "      waveform_editor.equilibrium_out: [torax.equilibrium_in_f, magnetic_controller.equilibrium_in_f"
    SUBS += [
        (
            "      waveform_editor: {",
            "      warm_start: {description: one-slice warm-start equilibrium of nice_evo_rd, implementation: "
            "source_component, ports: {o_i: [equilibrium_out]}}\n      waveform_editor: {",
        ),
        (
            EQ + ", nice_evo_rd.equilibrium_f_init]\n",
            EQ
            + "]\n      warm_start.equilibrium_out: nice_evo_rd.equilibrium_f_init\n",
        ),
    ]
for old, new in SUBS:
    if s.count(old) != 1:
        sys.exit(f"expected one {old!r} in {src}, found {s.count(old)}")
    s = s.replace(old, new)
Path(dst).write_text(s)
print(
    f"{dst}: magnetic_controller -> implementation magnetic_controller_psc{', warm_start source' * ('--warm-start' in sys.argv)}"
)
