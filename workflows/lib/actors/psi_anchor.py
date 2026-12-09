"""Re-gauge an equilibrium trace's poloidal flux onto its designed psi_boundary.

Whole trace in on F_INIT, whole trace out on O_F, one lane. Each time slice's
profiles_1d.psi is shifted so its edge value lands on that slice's
global_quantities.psi_boundary.

NICE inverse derives its desired boundary flux, and the normalization of the
p'/ff' coordinate, from profiles_1d.psi[-1] (`ReadDataInverseProblemSlice`), so
whatever gauge the equilibrium arrives in becomes the coil-current target.
Anchoring it on the designed psi_boundary ties every Picard iteration to the
designed transformer-flux state; p'(psi)/ff'(psi) are invariant under the shift.
Iteration 1 needs no shift (the DINA target is already in that gauge), but from
iteration 2 on the equilibrium comes back through TORAX in its own gauge, tens
of Wb away. Slices without psi_boundary or without a psi profile pass through
unchanged.

With the setting `psib_free_after` (a time t_f), slices after t_f keep the shift of
the last slice at or before t_f instead, and their psi_boundary is overwritten
with the shifted psi[-1]: after t_f the boundary flux follows the incoming psi
profile's own edge-flux evolution (TORAX's current diffusion from the 2nd Picard
iteration on, the input entry's on the 1st), continuous at t_f. With
`psib_hold_first_iteration` true, the 1st use (1st Picard iteration) instead holds
psi_boundary after t_f at its value at t_f.

`nice_load_balancer` applies the same shift per slice as it scatters; this actor
is how the batch-mode inverse (whole trace straight into one NICE) keeps it.
"""

import logging

import numpy as np
from imas import IDSFactory
from imas_muscle3.utils import get_setting_optional
from libmuscle import Instance, Message
from ymmsl.v0_2 import Operator

logger = logging.getLogger()


def anchor_psi(eq, t_free=None, hold=False):
    """Shift every time slice's profiles_1d.psi so psi[-1] == psi_boundary (after
    t_free: by the last shift at or before t_free, psi_boundary set to psi[-1]; with
    `hold`, psi_boundary set to its value at t_free instead).

    Mutates `eq` (an equilibrium IDS) in place. Returns one shift per time slice,
    None where the slice carries no anchor or no psi profile.
    """
    shifts, last, psib = [], None, 0.0
    for t, ts in zip(eq.time, eq.time_slice, strict=True):
        gq, p1 = ts.global_quantities, ts.profiles_1d
        if not gq.psi_boundary.has_value or not len(p1.psi):
            shifts.append(None)
            continue
        if t_free is not None and t > t_free and last is not None:
            if hold:
                gq.psi_boundary = psib
                shift = psib - float(p1.psi[-1])
            else:
                shift = last
                gq.psi_boundary = float(p1.psi[-1]) + shift
        else:
            psib = float(gq.psi_boundary)
            shift = last = psib - float(p1.psi[-1])
        if shift != 0.0:
            p1.psi = np.asarray(p1.psi) + shift
        shifts.append(shift)
    return shifts


def main() -> None:
    inst = Instance(
        {
            Operator.F_INIT: ["equilibrium_in"],
            Operator.O_F: ["equilibrium_out"],
        }
    )
    prev = None
    first = True
    while inst.reuse_instance():
        t_free = get_setting_optional(inst, "psib_free_after")
        hold = first and bool(
            get_setting_optional(inst, "psib_hold_first_iteration", False)
        )
        first = False
        msg = inst.receive("equilibrium_in")
        eq = IDSFactory().new("equilibrium")
        eq.deserialize(msg.data)
        shifts = anchor_psi(eq, t_free, hold)
        done = [s for s in shifts if s is not None]
        psib = np.array(
            [float(ts.global_quantities.psi_boundary) for ts in eq.time_slice]
        )
        logger.info(
            "psi_anchor: re-gauged %d/%d slices (max |shift| %.3g Wb), "
            "max |psi_boundary change| since last use %s Wb",
            len(done),
            len(shifts),
            max((abs(s) for s in done), default=0.0),
            None
            if prev is None or len(prev) != len(psib)
            else np.nanmax(abs(psib - prev)),
        )
        prev = psib
        inst.send("equilibrium_out", Message(msg.timestamp, data=eq.serialize()))


if __name__ == "__main__":
    logging.basicConfig(
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        level=logging.INFO,
    )
    main()
