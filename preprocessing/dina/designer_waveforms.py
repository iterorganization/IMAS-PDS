"""Designer Ip and EC-power waveforms from a DINA reference run, as Waveform-Editor tendencies.

    designer_waveforms.py [--force] <uri> <designer.yaml> [<waveforms.yaml> ...]

Writes <designer.yaml> once (unless --force): ``ip`` (summary.global_quantities.ip, IMAS
sign) and ``ec_power`` (summary.heating_current_drive.power_ec, else power_additional,
which DINA fills instead) reduced to linear/constant tendencies with the fewest knots
within the tolerances (Douglas-Peucker as in pds/tendencies.py@2f7c55e, here with a
per-sample tolerance). A one-sample jump over ten tolerances stays a step: the
previous tendency is held to the first sample of the new level, the next one restarts
with an explicit ``from``. The file is the designer's from then on: edit it freely.

Then copies each tendency list into every ``<key>:  # designer: <name>`` entry of the
given waveform files (a new case's config/ copies, see workflows/*/preprocess.sh),
replacing the fallback entries below the key.
"""

import argparse
import re
import sys
from pathlib import Path

import numpy as np

TOL = {"ip": (0.01, 20e3), "ec_power": (0.0, 0.5e6)}  # (relative, absolute)


def read_summary(uri):
    import imas

    with imas.DBEntry(uri, "r") as entry:
        s = entry.get("summary", lazy=True, autoconvert=False)
        hcd = s.heating_current_drive
        pec = np.asarray(hcd.power_ec.value, dtype=float)
        if pec.size == 0:
            pec = np.asarray(hcd.power_additional.value, dtype=float)
        t = np.asarray(s.time, dtype=float)
        return t, {
            "ip": np.asarray(s.global_quantities.ip.value, dtype=float),
            "ec_power": pec,
        }


def douglas_peucker(t, y, tol):
    keep = np.zeros(t.size, dtype=bool)
    keep[[0, -1]] = True
    stack = [(0, t.size - 1)]
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        line = y[i] + (y[j] - y[i]) * (t[i : j + 1] - t[i]) / (t[j] - t[i])
        k = int(np.argmax(np.abs(y[i : j + 1] - line) - tol[i : j + 1]))
        if abs(y[i + k] - line[k]) > tol[i + k]:
            keep[i + k] = True
            stack += [(i, i + k), (i + k, j)]
    return np.flatnonzero(keep)


def segments(t, y, tol, step=1.0, dt=1e-3, steps=True):
    """[(t0, v0, t1, v1)] within tol of y(t); knots rounded to `dt` and `step`."""
    idx = douglas_peucker(t, y, 0.9 * tol)
    tk, v = np.round(t[idx] / dt) * dt, np.round(y[idx] / step) * step + 0.0
    tk[[0, -1]] = np.floor(t[0] / dt) * dt, np.ceil(t[-1] / dt) * dt  # cover the data
    segs = []
    for i in range(idx.size - 1):
        j = i + 1
        if (
            steps
            and idx[j] - idx[i] == 1
            and abs(v[j] - v[i]) > 10 * tol[idx[j]]
            and segs
        ):
            segs[-1][2] = tk[j]  # step at the first sample of the new level
        elif segs and v[i] == v[j] == segs[-1][1] == segs[-1][3]:
            segs[-1][2] = tk[j]  # merge equal constants
        elif tk[j] > tk[i]:
            segs.append([tk[i], v[i], tk[j], v[j]])
    return [tuple(float(x) for x in s) for s in segs]


def evaluate(segs, t):
    """The Waveform-Editor sum of tendencies: later wins at a shared time, 0 outside."""
    out = np.zeros_like(t)
    for t0, v0, t1, v1 in segs:
        m = (t >= t0) & (t <= t1)
        out[m] = v0 + (v1 - v0) * (t[m] - t0) / (t1 - t0)
    return out


def fit(t, y, rel, abs_, steps=True):
    """Segments of y(t) within max(rel*|y|, abs_), knot values rounded to abs_/10 (a power
    of ten); returns (segments, max error, max error / tolerance)."""
    ok = np.isfinite(t) & np.isfinite(y)
    t, y = t[ok], y[ok]
    tol = np.maximum(rel * np.abs(y), abs_)
    step = 10.0 ** np.floor(np.log10(abs_ / 10)) if abs_ > 0 else 1.0
    segs = segments(t, y, tol, step, steps=steps)
    err = np.abs(evaluate(segs, t) - y)
    return segs, float(err.max()), float(np.max(err / tol))


def _num(x):
    return f"{x:.0f}" if x == int(x) and abs(x) < 1e12 else f"{x:.6g}"


def tendencies(segs):
    lines, prev = [], None
    for t0, v0, t1, v1 in segs:
        d = {"value": v0} if v0 == v1 else {"from": v0, "to": v1}
        if prev is not None and v0 == prev[1] and "from" in d:
            del d["from"]
        if prev is None:
            d["start"] = t0
        d["end"] = t1
        lines.append("- {" + ", ".join(f"{k}: {_num(x)}" for k, x in d.items()) + "}")
        prev = (t1, v1)
    return lines


def write_designer(uri, path):
    t, data = read_summary(uri)
    head, body = [], []
    for name, y in data.items():
        segs, err, ratio = fit(t, y, *TOL[name])
        rel, abs_ = TOL[name]
        head.append(
            f"# {name}: {len(segs)} tendencies, {len({k for s in segs for k in (s[:2], s[2:])})} "
            f"knots, max error {err:.4g} "
            f"({ratio:.2f} of the tolerance max({rel:g}*|y|, {abs_:g}))"
        )
        body += [f"{name}:", *("  " + ln for ln in tendencies(segs))]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            [
                f"# Designer waveforms (SI units, IMAS signs) generated by {Path(__file__).name}",
                f"# from {uri}",
                *head,
                "# Edited by hand from here on; copied into the `# designer: <name>`",
                "# entries of each new case's waveforms yaml.",
                *body,
            ]
        )
        + "\n"
    )


def apply(designer, waveforms):
    blocks, name = {}, None
    for line in designer.read_text().splitlines():
        if m := re.match(r"(\w+):\s*$", line):
            name = m[1]
            blocks[name] = []
        elif name and line.strip().startswith("- "):
            blocks[name].append(line.strip())
    out, skip = [], None
    for line in waveforms.read_text().splitlines():
        if skip is not None:
            if line.strip() and len(line) - len(line.lstrip()) > skip:
                continue
            skip = None
        out.append(line)
        if m := re.match(r"(\s*)\S+:\s*#\s*designer:\s*(\w+)", line):
            out += [m[1] + "  " + ln for ln in blocks[m[2]]]
            skip = len(m[1])
    waveforms.write_text("\n".join(out) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--force", action="store_true", help="refit an existing designer file"
    )
    p.add_argument("uri")
    p.add_argument("designer", type=Path)
    p.add_argument("waveforms", type=Path, nargs="*")
    a = p.parse_args()
    if a.force or not a.designer.exists():
        write_designer(a.uri, a.designer)
        print(f"wrote {a.designer}", file=sys.stderr)
    for w in a.waveforms:
        apply(a.designer, w)


if __name__ == "__main__":
    main()
