"""PSC-3: events/exception_handling/psc blocks -> four PSC mask files; D20 window cut."""

from __future__ import annotations

import re
import runpy
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
import yaml
from ip_waveform_export import ValidationError, load_design
from ip_waveform_export.cut import cut_design, cut_note
from ip_waveform_export.export_psc_config import (
    FILES,
    TYPE_ADDITIONS,
    fill_unset,
    parse_psc,
    write_psc_config,
)
from ip_waveform_export.export_psps_dto import COILS, IMAS_TO_PCS_CURRENT_SIGN
from ip_waveform_export.export_refgen_xml import IMAS_TO_PCS_IP_SIGN, write_refgen_xml
from ip_waveform_export.predict_psc_waveform import predict
from psxml_rules import parse_psxml, reconstruct, req

TOOL = Path(__file__).resolve().parent.parent
PSC_EXAMPLE = TOOL / "examples" / "ip_105073_psc.yaml"
LIKE_EXAMPLE = TOOL / "examples" / "ip_105073_like.yaml"
T_CUT = 84.317598
GLOBMON_NS = "{http://www.ipp.mpg.de/2004/Schema/Exceptions_Desc}"


@pytest.fixture
def cut():
    return cut_design(load_design(PSC_EXAMPLE), T_CUT)


@pytest.fixture
def files(cut, tmp_path):
    d = write_psc_config(cut, tmp_path)
    return cut, {k: d / v for k, v in FILES.items()}


def _strip(tag: str) -> str:
    return tag.split("}")[-1]


def _cli():
    import importlib.util

    import ip_waveform_export as pkg  # noqa: F401  (package importable)

    spec = req(
        importlib.util.spec_from_file_location("cli", TOOL / "ip_waveform_export.py")
    )
    cli = importlib.util.module_from_spec(spec)
    req(spec.loader).exec_module(cli)
    return cli


def _coil_run():
    t = np.arange(70.0, 200.0, 2.5)
    cur = {n: 1e3 * (k + 1) + 10.0 * k * t for k, n in enumerate(COILS)}
    cur |= {"Rpl_ref": 6.0 + 1e-3 * t, "Zpl_ref": 0.5 - 1e-3 * t}
    cur["Gaps_ref"] = np.stack([0.1 * (k + 1) + 1e-4 * t for k in range(6)], 1)
    return t, cur


# ----------------------------------------------------------------------------- D20 cut
def test_cut_shifts_first_segment_and_keeps_values():
    d = load_design(PSC_EXAMPLE)
    c = cut_design(d, T_CUT)
    first = c.segments[0]
    assert first.start == pytest.approx(T_CUT) and first.id == 0
    assert first.duration == pytest.approx(94.817598 - T_CUT)
    assert req(c.cut_info)["shift_s"] == pytest.approx(5.1)
    assert c.waveform.time[0] == pytest.approx(T_CUT)
    grid = np.linspace(T_CUT, 94.817598, 501)
    assert np.allclose(
        c.waveform.sample(grid), d.waveform.sample(grid), rtol=0, atol=1e-6
    )
    assert "84.317598" in cut_note(c) and "-5.100000" in cut_note(c)


def test_cut_drops_earlier_segments_and_keeps_ids(tmp_path):
    d = load_design(LIKE_EXAMPLE)
    c = cut_design(d, 80.0)
    assert [s.name for s in c.segments] == ["flat-top", "ramp-down", "STOP"]
    assert [s.id for s in c.segments] == [1, 2, 99]
    assert req(c.cut_info)["dropped_segments"] == ["ramp-up"]
    parsed = parse_psxml(write_refgen_xml(c, tmp_path / "c.xml"))
    first = parsed["segments"][0]
    assert first["attrib"]["wd_time"] == str(195 - 80)
    t0, v0 = first["trajectories"]["Ipl_ref"]["points"][0]
    assert t0 == 0.0
    assert v0 == pytest.approx(IMAS_TO_PCS_IP_SIGN * float(d.waveform.sample(80.0)))
    root = ET.parse(tmp_path / "c.xml").getroot()
    assert "PSC clock t = 0 at designer t = 80.000000 s" in req(root.get("comment"))
    t, v = reconstruct(parsed, "Ipl_ref")
    assert np.allclose(
        np.interp(t, t, v), IMAS_TO_PCS_IP_SIGN * d.waveform.sample(t + 80.0)
    )


@pytest.mark.parametrize("t_cut", [-1.0, 270.0, 400.0])
def test_cut_outside_raises(t_cut):
    with pytest.raises(ValidationError):
        cut_design(load_design(LIKE_EXAMPLE), t_cut)


def test_cut_drops_escalation_of_dropped_segments():
    d = load_design(
        TOOL.parents[2]
        / "cases/input/psc/full_ip_story_mockup/full_ip_story_mockup.yaml"
    )
    c = cut_design(d, 114.917598)
    dropped = req(c.cut_info)["dropped_segments"]
    assert dropped == [
        "plasma_initiation",
        "rampup_limiter",
        "rampup_elongated",
        "rampup_diverted",
    ]
    esc = req(parse_psc(c).escalation)
    assert set(esc) == set(req(d.exception_handling)["escalation"]) - set(dropped)


# ----------------------------------------------------------------------------- the four files
@pytest.mark.parametrize("which", ["PS.xml", "refgen"])
def test_schedule_comment_has_no_imas_statements(files, tmp_path, which):
    """The SCHEDULE comment goes to the PCS/PSPS side: no IDS path, IMAS sign, DD version."""
    c, f = files
    path = f["refgen"] if which == "PS.xml" else write_refgen_xml(c, tmp_path / "r.xml")
    comment = req(ET.parse(path).getroot().get("comment"))
    for bad in ("pulse_schedule", "IMAS", "Imas", "imas", "DD "):
        assert bad not in comment, (bad, comment)
    assert f"from the design '{c.name}'" in comment
    assert "Ipl_ref > 0 (PCS frame)" in comment
    assert "t = 0 at plasma initiation" in comment
    assert "PSC clock t = 0 at designer t = 84.317598 s" in comment
    assert comment.startswith("PROPOSAL") == (which == "PS.xml")


def test_schedule_parses_with_psxml_rules(files):
    c, f = files
    parsed = parse_psxml(f["refgen"])
    assert set(parsed["outputs"]) == {"Ipl_ref", "CSPF_curr_ref", "Rpl_ref", "Zpl_ref"}
    assert parsed["outputs"]["CSPF_curr_ref"]["dimension"] == "11"
    by_id = {s["attrib"]["id"]: s for s in parsed["segments"]}
    assert list(by_id) == ["0", "99", "21", "22", "41", "42"]
    flat = by_id["0"]["trajectories"]
    assert len(flat["CSPF_curr_ref"]["points"][0][1]) == 11
    # Zpl_ref = current centre z of the inverse slice since the student's branch (2026-11-13)
    assert flat["Zpl_ref"]["points"] == [
        (0.0, 0.59340371),
        (pytest.approx(10.5), 0.59340371),
    ]
    assert by_id["22"]["trajectories"] == {}  # hold: no trajectory -> last value held
    term = by_id["41"]["trajectories"]["Ipl_ref"]["points"]
    assert term[0] == (0.0, 15.25e6) and term[1] == (2.0, 0.0)
    t, v = reconstruct(parsed, "Ipl_ref")
    assert np.allclose(v, IMAS_TO_PCS_IP_SIGN * c.waveform.sample(t + T_CUT), atol=1e-6)


def test_globmon_format_and_events(files):
    c, f = files
    root = ET.parse(f["glob"]).getroot()
    assert _strip(root.tag) == "EXCEPTIONS"
    assert [_strip(ch.tag) for ch in root] == [
        "SCENARIOS",
        "SIGNAL_VALIDS",
        "MONITORINGS",
        "GOALS",
    ]
    # parserGlobMonConf.m: a section with child nodes (even only a comment) but no element
    # yields one nameless entry and fails; parse WITH comments to check it
    tb = ET.TreeBuilder(insert_comments=True)
    full = ET.parse(f["glob"], parser=ET.XMLParser(target=tb)).getroot()
    for sec in full:
        if not isinstance(sec.tag, str):
            continue
        elements = [
            ch for ch in sec if isinstance(ch.tag, str) and ch.tag is not ET.Comment
        ]
        assert elements or (len(sec) == 0 and not (sec.text or "").strip()), sec.tag
    mons = {
        m.get("output"): req(req(m.find(f"{GLOBMON_NS}SCRIPT")).get("code"))
        for m in root.iter(f"{GLOBMON_NS}MONITORING")
    }
    assert mons["glb_ps__ip_too_high"] == "{ip_ip__meas.value} > 15250000.0"
    assert mons["glb_ps__end_of_flux"].endswith(
        "or {glb_ps__end_of_flux} == 1"
    )  # latch
    z = mons["glb_ps__z_excursion"]
    # z reference = current centre z of the inverse slice since the student's branch (2026-11-13)
    assert (
        z.startswith("abs({z_meas.value} - 0.5934) > 0.02") and "> 0.01" in z
    )  # hysteresis
    goal = req(next(root.iter(f"{GLOBMON_NS}GOAL")).find(f"{GLOBMON_NS}SCRIPT")).get(
        "code"
    )
    assert goal == "{simTime} > 10.5"


def _keys(intf_root):
    keys = {}
    for u in intf_root.iter("USAGE"):
        name = u.get("name")
        keys[name[2:] if ":" in name else name] = (
            u.get("class"),
            u.find("SIGNAL").attrib,
        )
    return keys


def test_interface_declares_every_referenced_name(files):
    c, f = files
    keys = _keys(ET.parse(f["intf"]).getroot())
    assert keys["current_segment"][1]["value"] == "0"
    assert [k for k, v in keys.items() if v[0] == "Input"] == [
        "ip_ip__meas",
        "plasma_exist",
        "z_meas",
        "cs_current_min",
        "cs_current_max",
    ]
    assert [k for k, v in keys.items() if v[0] == "Output"] == [
        "Ipl_ref",
        "CSPF_curr_ref",
        "Rpl_ref",
        "Zpl_ref",
    ]
    assert keys["CSPF_curr_ref"][1]["dimension"] == "11"
    assert keys["plasma_exist"][1]["name"] == "plasma_state__exist_diag"
    texts = [
        m.get("code", "") for m in ET.parse(f["glob"]).getroot().iter() if m.get("code")
    ]
    bt = ET.parse(f["bt"]).getroot()
    texts += [
        e.get(a, "")
        for e in bt.iter()
        for a in ("condition", "source", "target")
        if e.get(a)
    ]
    refs = {m.split(".")[0] for t in texts for m in re.findall(r"{([^}]+)}", t)}
    assert refs <= set(keys), refs - set(keys)
    for name in refs:  # Pcssignal inputs are read through .value, the others directly
        is_input = keys[name][0] == "Input"
        for t in texts:
            if f"{{{name}" in t:
                assert (f"{{{name}.value}}" in t) == is_input, (name, t)


def test_cut_sets_current_segment_default(tmp_path):
    def two_segments(doc):
        doc["segments"] = [
            {"name": "late-ramp", "id": 0, "start": 79.217598, "end": 80.0},
            {"name": "flat-top", "id": 1, "end": 94.817598},
            {"name": "STOP", "id": 99},
        ]

    c = cut_design(_variant(tmp_path, two_segments), T_CUT)
    assert [s.id for s in c.segments] == [1, 99]
    d = write_psc_config(c, tmp_path)
    assert (
        _keys(ET.parse(d / FILES["intf"]).getroot())["current_segment"][1]["value"]
        == "1"
    )


def test_btree_priorities_and_watchdogs_match_schedule(files):
    c, f = files
    bt = ET.parse(f["bt"]).getroot()
    top = req(bt.find("BehaviorTree/Fallback"))
    assert top.get("name") == "FallbackNomEH" and top.get("Reactive") == "1"
    assert [ch.get("name") for ch in top] == [
        "FallHrdEHListSudden",
        "ParSegNom",
        "FallHrdEHList",
    ]
    sudden = req(top[0].find("Precondition"))
    assert req(sudden.get("condition")).startswith("{glb_ps__ip_too_high} == 1")
    assigns = sudden.findall("ForceFailure/Sequence/Action")
    assert (
        assigns[-1].get("source") == "41"
        and assigns[-1].get("target") == "{current_segment}"
    )
    par = top[1]  # soft overlays before the nominal list, STOP last of the hard list:
    # every watchdog target is entered in the tick of the watchdog (no re-exposed base)
    assert par.get("mainTask") == "2" and par[0].get("mainTask") == "-1"
    assert [p.get("condition") for p in top[2]][-1] == "{current_segment} == 99"
    assert "99" not in str([p.get("condition") for p in par[1]])
    soft_conds = [p.get("condition", "") for p in par[0]]
    assert soft_conds[0].startswith("{glb_ps__end_of_flux} == 1") and soft_conds[
        1
    ].startswith("{glb_ps__z_excursion} == 1")
    subtrees = {b.get("ID") for b in bt.findall("BehaviorTree")}
    assert {s.get("ID") for s in bt.iter("SubTree") if s.get("ID")} <= subtrees
    parsed = parse_psxml(f["refgen"])
    by_id = {s["attrib"]["id"]: s["attrib"] for s in parsed["segments"]}
    id_of = {a["name"]: a["id"] for a in by_id.values()}
    actions = [a for a in bt.iter("Action") if a.get("ID") == "RefGen"]
    assert actions
    for a in actions:
        assert a.get("typeAddition") in ("replace", *TYPE_ADDITIONS)
        seg = by_id[a.get("segmentID")]
        if (
            "wd_time" in seg
        ):  # schedule and BT carry identical watchdogs (BT values are the ones read)
            assert a.get("wd_time") == seg["wd_time"]
            assert a.get("wd_target") == id_of[seg["wd_target"]]
    z = next(a for a in actions if a.get("name") == "PathZHold")
    assert (
        z.get("condition") == "{glb_ps__z_excursion} == 0"
        and z.get("typeAddition") == "silence,replace"
    )
    eof = next(a for a in actions if a.get("name") == "PathEofRampdown")
    assert eof.get("condition") is None and eof.get("wd_target") == "42"
    term = next(a for a in actions if a.get("name") == "PathIpTermination")
    assert (
        term.get("signal") == "all"
        and term.get("entryRule") == "Linear"
        and term.get("wd_target") == "99"
    )


# ----------------------------------------------------------------------------- validation
def _variant(tmp_path, mutate):
    doc = yaml.safe_load(PSC_EXAMPLE.read_text())
    mutate(doc)
    p = tmp_path / "v.yaml"
    p.write_text(yaml.safe_dump(doc))
    return load_design(p)


@pytest.mark.parametrize(
    "mutate, msg",
    [
        (
            lambda d: d["exception_handling"]["hard_sudden"][0].update(event="nope"),
            "not defined",
        ),
        (
            lambda d: d["exception_handling"]["soft"][0].update(type_addition="add"),
            "type_addition",
        ),
        (lambda d: d["events"]["ip_too_high"].update(signal="ip_x"), "not declared"),
        (lambda d: d["events"]["z_excursion"].update(reference="nope"), "not declared"),
        (lambda d: d["psc"]["references"]["Rpl_ref"].pop("source"), "source"),
        (
            lambda d: d["exception_handling"]["soft"][1].update(wd_target="flat-top"),
            "wd_target",
        ),
        (
            lambda d: d["events"]["z_excursion"].update(release_threshold=0.03),
            "release_threshold",
        ),
        (lambda d: d["exception_handling"]["soft"][0].update(id=0), "ids"),
    ],
)
def test_invalid_blocks_raise(tmp_path, mutate, msg):
    d = _variant(tmp_path, mutate)
    with pytest.raises(ValidationError, match=msg):
        parse_psc(d)


def test_debounce_warns(tmp_path):
    d = _variant(
        tmp_path, lambda doc: doc["events"]["ip_too_high"].update(debounce=0.02)
    )
    with pytest.warns(UserWarning, match="debounce"):
        parse_psc(d)


def test_cli_psc_config_with_cut(tmp_path, capsys):
    rc = _cli().main(
        [
            "--yaml",
            str(PSC_EXAMPLE),
            "--out-dir",
            str(tmp_path),
            "--psc-config",
            "--cut-at",
            str(T_CUT),
        ]
    )
    assert rc == 0
    d = tmp_path / "psc_config_ip_105073_psc"
    assert sorted(p.name for p in d.iterdir()) == sorted(FILES.values())
    assert "D20 window cut" in capsys.readouterr().out


# ----------------------------------------------------------------------------- coil references
def test_coil_constant_is_written_in_the_pcs_frame(files):
    c, f = files
    by_id = {s["attrib"]["id"]: s for s in parse_psxml(f["refgen"])["segments"]}
    _, v = by_id["0"]["trajectories"]["CSPF_curr_ref"]["points"][0]
    yaml_vals = req(c.psc)["references"]["CSPF_curr_ref"]["value"]
    assert v == pytest.approx(IMAS_TO_PCS_CURRENT_SIGN * np.asarray(yaml_vals))
    assert "PCS frame" in f["refgen"].read_text(encoding="ISO-8859-1")


def test_schedule_comments_survive_a_double_dash_in_the_source(tmp_path):
    def mutate(doc):
        doc["psc"]["references"]["CSPF_curr_ref"]["source"] += " (--coil-run)"

    d = write_psc_config(cut_design(_variant(tmp_path, mutate), T_CUT), tmp_path)
    ET.parse(d / FILES["refgen"])
    assert "- -coil-run" in (d / FILES["refgen"]).read_text(encoding="ISO-8859-1")


def test_coil_runs_replace_constants_per_segment(cut, tmp_path):
    t, cur = _coil_run()
    d = write_psc_config(
        cut,
        tmp_path,
        {"flat-top": ("runA", None), "ip_termination": ("runB", 90.0)},
        read=lambda run: (t, cur),
    )
    by_id = {s["attrib"]["id"]: s for s in parse_psxml(d / FILES["refgen"])["segments"]}
    for sid, t0, end in (("0", T_CUT, 10.5), ("41", 90.0, 2.5)):
        pts = by_id[sid]["trajectories"]["CSPF_curr_ref"]["points"]
        x, v = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
        assert x[0] == 0 and x[-1] == pytest.approx(end)
        for k, n in enumerate(COILS):
            assert v[:, k] == pytest.approx(
                IMAS_TO_PCS_CURRENT_SIGN * np.interp(x + t0, t, cur[n])
            )
        for n in (
            "Rpl_ref",
            "Zpl_ref",
        ):  # declared scalar references of the run, as read
            pts = by_id[sid]["trajectories"][n]["points"]
            assert [p[0] for p in pts] == pytest.approx(x)
            assert [p[1] for p in pts] == pytest.approx(np.interp(x + t0, t, cur[n]))
        assert "Gaps_ref" not in by_id[sid]["trajectories"]  # not declared
    assert len(by_id["0"]["trajectories"]["CSPF_curr_ref"]["points"]) > 2
    assert by_id["41"]["trajectories"]["CSPF_curr_ref"]["ENTRY_RULE"] == "Step"
    assert "CSPF_curr_ref" not in by_id["42"]["trajectories"]
    assert "CSPF_curr_ref" not in by_id["99"]["trajectories"]
    assert by_id["22"]["trajectories"] == {}
    text = (d / FILES["refgen"]).read_text(encoding="ISO-8859-1")
    assert "trajectories of inverse runs in flat-top, ip_termination" in text
    assert "CSPF_curr_ref, Rpl_ref, Zpl_ref from runB at run time 90 s" in text
    p = predict(cut, {"ip_too_high": [(T_CUT + 3.0, None)]}, psc_config_dir=d)
    assert p.segment_id[-1] == 99


def test_gap_reference_from_runs_needs_the_declared_dimension(tmp_path):
    t, cur = _coil_run()

    def gaps(n):
        def mutate(doc):
            doc["psc"]["references"]["Gaps_ref"] = {
                "description": "gaps",
                "source": "test",
                "value": [0.1] * n,
            }

        return cut_design(_variant(tmp_path, mutate), T_CUT)

    d = write_psc_config(
        gaps(6), tmp_path, {"flat-top": ("runA", None)}, read=lambda run: (t, cur)
    )
    seg0 = parse_psxml(d / FILES["refgen"])["segments"][0]
    pts = seg0["trajectories"]["Gaps_ref"]["points"]
    assert np.array([p[1] for p in pts]) == pytest.approx(
        np.stack(
            [
                np.interp(
                    np.array([p[0] for p in pts]) + T_CUT, t, cur["Gaps_ref"][:, k]
                )
                for k in range(6)
            ],
            1,
        )
    )
    with pytest.raises(ValidationError, match="6 columns, declared 5"):
        write_psc_config(
            gaps(5), tmp_path, {"flat-top": ("runA", None)}, read=lambda run: (t, cur)
        )


def test_fill_unset_interpolates_unset_gaps():
    t = np.arange(5.0)
    g = np.array([[1.0, -9e40], [2.0, 0.5], [np.nan, 0.7], [4.0, -9e40], [5.0, 0.9]])
    with pytest.warns(UserWarning, match="gap 1: 1 slice"):
        f = fill_unset(t, g, "gap")
    assert f[:, 0] == pytest.approx([1, 2, 3, 4, 5])
    assert f[:, 1] == pytest.approx([0.5, 0.5, 0.7, 0.8, 0.9])
    with pytest.raises(ValueError, match="no slice"):
        fill_unset(t, np.full((5, 1), np.nan), "gap")


def test_event_reference_can_name_a_schedule_output(tmp_path):
    def mutate(doc):
        doc["events"]["z_excursion"]["reference"] = "Zpl_ref"

    d = write_psc_config(cut_design(_variant(tmp_path, mutate), T_CUT), tmp_path)
    root = ET.parse(d / FILES["glob"]).getroot()
    code = {
        m.get("output"): req(req(m.find(f"{GLOBMON_NS}SCRIPT")).get("code"))
        for m in root.iter(f"{GLOBMON_NS}MONITORING")
    }["glb_ps__z_excursion"]
    assert code.startswith("abs({z_meas.value} - {Zpl_ref}) > 0.02")
    keys = _keys(ET.parse(d / FILES["intf"]).getroot())
    assert keys["Zpl_ref"][1]["value"] == "0.59340371"  # first-tick value of {Zpl_ref}
    assert keys["CSPF_curr_ref"][1]["value"] == "0"


def test_coil_runs_coverage_and_validation(cut, tmp_path):
    t = np.linspace(T_CUT, T_CUT + 5.0, 4)
    with pytest.warns(UserWarning, match="covers"):
        d = write_psc_config(
            cut,
            tmp_path,
            {"flat-top": ("runA", None)},
            read=lambda run: (t, dict.fromkeys(COILS, t)),
        )
    seg0 = parse_psxml(d / FILES["refgen"])["segments"][0]
    assert seg0["trajectories"]["CSPF_curr_ref"]["points"][-1][0] == pytest.approx(5.0)
    with pytest.raises(ValidationError):
        write_psc_config(
            cut,
            tmp_path,
            {"nope": ("runA", None)},
            read=lambda run: (t, dict.fromkeys(COILS, t)),
        )
    with pytest.raises(ValueError, match="cover the start"):
        write_psc_config(
            cut,
            tmp_path,
            {"flat-top": ("runA", None)},
            read=lambda run: (t + 1.0, dict.fromkeys(COILS, t)),
        )


def test_cli_coil_run_feeds_psc_config(tmp_path, monkeypatch):
    t, cur = _coil_run()
    monkeypatch.setattr(
        "ip_waveform_export.export_psc_config.run_signals", lambda run: (t, cur)
    )
    rc = _cli().main(
        [
            "--yaml",
            str(PSC_EXAMPLE),
            "--out-dir",
            str(tmp_path),
            "--psc-config",
            "--cut-at",
            str(T_CUT),
            "--coil-run",
            "flat-top=runA",
            "--coil-run",
            "ip_termination=runB@90",
        ]
    )
    assert rc == 0
    ps = parse_psxml(tmp_path / "psc_config_ip_105073_psc" / FILES["refgen"])
    assert len(ps["segments"][0]["trajectories"]["CSPF_curr_ref"]["points"]) > 2


def test_ids_records_psc_clock_offset(cut, tmp_path):
    pytest.importorskip("imas")
    from ip_waveform_export.export_pulse_schedule_ids import (
        read_back,
        write_pulse_schedule_ids,
    )

    uri = write_pulse_schedule_ids(cut, tmp_path / "ids", "4.0.0")
    back = read_back(uri)
    assert back["time"][0] == pytest.approx(T_CUT)
    import imas

    with imas.DBEntry(uri, "r") as e:
        comment = str(e.get("pulse_schedule").ids_properties.comment)
    assert "psc_clock_offset_s = 84.317598" in comment


# ----------------------------------------------------------------------------- F_story v2 (2026-11-16)
def test_stop_reference_is_an_explicit_zero_with_step_entry(files):
    """STOP carries Ipl_ref = 0 (Step entry) so that it never holds a re-exposed base value
    (run F_story v1: Ipl_ref 15.08 MA after STOP); the BT STOP action steps too."""
    _, f = files
    parsed = parse_psxml(f["refgen"])
    stop = next(s for s in parsed["segments"] if s["attrib"]["name"] == "STOP")
    assert (
        "wd_time" not in stop["attrib"]
    )  # still terminal: the BT self-loop carries the watchdog
    tr = stop["trajectories"]
    assert set(tr) == {"Ipl_ref"}  # the other outputs hold their last value
    assert [v for _, v in tr["Ipl_ref"]["points"]] == [0.0, 0.0]
    assert tr["Ipl_ref"]["ENTRY_RULE"] == "Step"
    bt = ET.parse(f["bt"]).getroot()
    act = next(a for a in bt.iter("Action") if a.get("name") == "PathSegStop")
    assert act.get("entryRule") == "Step" and act.get("wd_target") == act.get(
        "segmentID"
    )


def _eof_hard_chain(doc):
    """end_of_flux -> hard eof_rampdown -> (watchdog) hard eof_termination -> STOP, Step entries."""
    eh = doc["exception_handling"]
    eh["soft"] = [s for s in eh["soft"] if s["name"] != "eof_rampdown"]
    eh["hard_sudden"].append({"event": "end_of_flux", "target": "eof_rampdown"})
    eh["hard"] = [
        {
            "name": "ip_termination",
            "id": 41,
            "from_value": 15.06e6,
            "to_value": 0.0,
            "ramp_s": 2.0,
            "hold_s": 0.5,
            "entry_rule": "Step",
        },
        {
            "name": "eof_rampdown",
            "id": 31,
            "from_value": 15.06e6,
            "to_value": 14.06e6,
            "ramp_s": 2.0,
            "hold_s": 0.0,
            "entry_rule": "Step",
            "wd_target": "eof_termination",
        },
        {
            "name": "eof_termination",
            "id": 43,
            "from_value": 14.06e6,
            "to_value": 0.0,
            "ramp_s": 2.0,
            "hold_s": 0.5,
            "entry_rule": "Step",
            "wd_target": "STOP",
        },
    ]


def test_hard_to_hard_watchdog_chain_with_step_entries(tmp_path):
    c = cut_design(_variant(tmp_path, _eof_hard_chain), T_CUT)
    d = write_psc_config(c, tmp_path)
    bt = ET.parse(d / FILES["bt"]).getroot()
    acts = {a.get("name"): a for a in bt.iter("Action") if a.get("ID") == "RefGen"}
    ramp, term = acts["PathEofRampdown"], acts["PathEofTermination"]
    assert ramp.get("signal") == "all" and ramp.get("typeAddition") == "replace"
    assert ramp.get("entryRule") == "Step" and ramp.get("wd_target") == "43"
    assert term.get("entryRule") == "Step" and term.get("wd_target") == "99"
    # sudden hard events leave only the nominal schedule: no re-entry from the chain
    nominal = {s.id for s in c.timed_segments}
    for pre in bt.iter("Precondition"):
        if pre.get("name", "").endswith("HrdEHSudden"):
            cond = req(pre.get("condition"))
            ids = {int(x) for x in re.findall(r"\{current_segment\} == (\d+)", cond)}
            assert ids == nominal and "!=" not in cond, cond
    hard = [p for p in bt.iter("Precondition") if p.get("name") == "EofRampdownHrdEH"]
    assert hard and hard[0].get("condition") == "{current_segment} == 31"
    parsed = parse_psxml(d / FILES["refgen"])
    by_name = {s["attrib"]["name"]: s for s in parsed["segments"]}
    assert by_name["eof_rampdown"]["attrib"]["wd_target"] == "eof_termination"
    pts = by_name["eof_termination"]["trajectories"]["Ipl_ref"]["points"]
    assert pts[0] == (0.0, 14.06e6)  # = the end value of eof_rampdown


@pytest.mark.parametrize(
    "mutate, msg",
    [
        (lambda h: h[2].update(from_value=15.0e6), "needs from_value"),
        (lambda h: h[2].update(wd_target="eof_rampdown"), "loops"),
        (
            lambda h: h[1].update(wd_target="eof_rampdown"),
            "must be 'STOP' or another hard",
        ),
        (
            lambda h: h[1].update(entry_rule="Blend"),
            "entry_rule must be Step or Linear",
        ),
    ],
)
def test_hard_chain_validation(tmp_path, mutate, msg):
    def m(doc):
        _eof_hard_chain(doc)
        mutate(doc["exception_handling"]["hard"])

    with pytest.raises(ValidationError, match=msg):
        parse_psc(cut_design(_variant(tmp_path, m), T_CUT))


# ----------------------------------------------------------------------------- Test 11 (2026-11-23)
def _test11(doc):
    """Hard eof_rampdown 21 -> relative eof_termination 42, ip_termination 41 from the entry, escalation."""
    eh = doc["exception_handling"]
    eh["soft"] = [s for s in eh["soft"] if s["name"] == "z_hold"]
    eh["hard_sudden"].append({"event": "end_of_flux", "target": "eof_rampdown"})
    eh["hard_sudden"].append(
        {"event": "z_excursion", "target": "ip_termination"}
        | {"from": ["eof_rampdown", "eof_termination"]}
    )
    eh["escalation"] = {"flat-top": 0, "z_hold": 1, "eof_rampdown": 2}
    eh["escalation"] |= {"eof_termination": 2, "ip_termination": 3, "STOP": 4}
    rel = {"relative": True, "to_value": 0.0, "hold_s": 0.5, "entry_rule": "Step"}
    eh["hard"] = [
        {"name": "eof_rampdown", "id": 21, "from_value": 15.07e6, "to_value": 14.07e6}
        | {"ramp_s": 2.0, "entry_rule": "Step", "wd_target": "eof_termination"},
        {"name": "eof_termination", "id": 42, "from_value": 14.07e6, "ramp_s": 3.0}
        | rel,
        {"name": "ip_termination", "id": 41, "from_value": 15.1e6, "ramp_s": 7.55}
        | rel
        | {"relative": False, "from_entry": True},
    ]


def test_relative_hard_segments_and_escalation(tmp_path):
    c = cut_design(_variant(tmp_path, _test11), T_CUT)
    d = write_psc_config(c, tmp_path)
    bt = ET.parse(d / FILES["bt"]).getroot()
    conds = {p.get("name"): req(p.get("condition")) for p in bt.iter("Precondition")}
    assert conds["IpTooHighHrdEHSudden"].endswith(
        "({current_segment} == 0 or {current_segment} == 21 or {current_segment} == 42)"
    )
    assert conds["EndOfFluxHrdEHSudden"].endswith("({current_segment} == 0)")
    assert conds["ZHoldSftEH"].endswith("({current_segment} == 0)")
    assert conds["ZExcursionHrdEHSudden"].endswith(
        "({current_segment} == 21 or {current_segment} == 42)"
    )
    hard, off = req(bt.find("BehaviorTree/Parallel[@name='ParEofTermination']"))
    assert (hard.get("signal"), hard.get("typeAddition")) == ("all", "replace")
    assert (off.get("signal"), off.get("typeAddition")) == ("Ipl_ref", "silence,offset")
    assert off.get("segmentID") == "142" and off.get("entryRule") == "Step"
    for k in ("wd_time", "wd_target", "entryRule"):
        assert hard.get(k) == off.get(k)
    (act,) = req(bt.find("BehaviorTree[@ID='SubTreeIpTermination']"))
    assert (act.get("typeAddition"), act.get("wd_time")) == ("replace", "8.05")
    by_id = {s["attrib"]["id"]: s for s in parse_psxml(d / FILES["refgen"])["segments"]}
    assert by_id["42"]["trajectories"] == {}  # holds the entry value
    assert by_id["142"]["trajectories"]["Ipl_ref"]["points"] == [
        (0.0, 0.0),
        (3.0, -14.07e6),
        (3.5, -14.07e6),
    ]
    # replay: 42 starts where 21 ended (no step) and ramps to ~0 (one tick of offset lost)
    p = predict(c, {"end_of_flux": [(85.0, None)]}, t_end=91.0)
    ip, seg = p.value, p.segment_id
    i42 = int(np.argmax(seg == 42))
    assert abs(ip[i42] - ip[i42 - 1]) < 1e4  # one tick at 4.69 MA/s
    assert abs(ip[int(np.argmax(seg == 99)) - 1]) < 1e4
    assert (
        by_id["41"]["trajectories"]["Ipl_ref"]["code"] == "max(0.0, {Ipl_ref} - 2000.0)"
    )
    # replay: 41 entered from 21 at ~14.6 MA ramps at 2 MA/s to exactly 0, held until STOP
    p = predict(
        c, {"end_of_flux": [(85.0, None)], "z_excursion": [(86.0, None)]}, t_end=95.0
    )
    ip, seg = p.value, p.segment_id
    i41, i99 = int(np.argmax(seg == 41)), int(np.argmax(seg == 99))
    assert ip[i41] - ip[i41 + 1000] == pytest.approx(2.0e6)
    assert ip[seg == 41].min() == 0.0 and ip[i99 - 1] == 0.0
    i0 = int(np.argmax((seg == 41) & (ip == 0.0)))
    assert (i0 - i41) * 1e-3 == pytest.approx(ip[i41 - 1] / 2.0e6, abs=2e-3)


@pytest.mark.parametrize(
    "mutate, msg",
    [
        (lambda eh: eh["hard"][1].update(entry_rule="Linear"), "needs entry_rule Step"),
        (lambda eh: eh["hard"].reverse(), "must come after it"),
        (lambda eh: eh["escalation"].pop("z_hold"), "escalation"),
        (lambda eh: eh["escalation"].update({"z_hold": 0}), "never reachable"),
        (lambda eh: eh["hard"][1].update(delta_id=21), "ids"),
        (lambda eh: eh["hard"][2].update(relative=True), "exclude each other"),
        (lambda eh: eh["hard_sudden"][-1]["from"].append("nope"), "nominal or hard"),
        (lambda eh: eh["hard_sudden"][-1]["from"].append("STOP"), "lower escalation"),
    ],
)
def test_relative_and_escalation_validation(tmp_path, mutate, msg):
    def m(doc):
        _test11(doc)
        mutate(doc["exception_handling"])

    with pytest.raises(ValidationError, match=msg):
        parse_psc(cut_design(_variant(tmp_path, m), T_CUT))


def test_levels_is_a_deprecated_alias_of_escalation(tmp_path):
    def m(doc):
        _test11(doc)
        eh = doc["exception_handling"]
        eh["levels"] = eh.pop("escalation")

    esc = parse_psc(cut_design(_variant(tmp_path, m), T_CUT)).escalation
    nominal = {"flat-top": 0, "z_hold": 1, "eof_rampdown": 2, "eof_termination": 2}
    assert esc == nominal | {"ip_termination": 3, "STOP": 4}


# ----------------------------------------------------------------------------- MCLS forced modes
def _make_mcls(files, tmp_path, modes, table=None):
    (tmp_path / "d.yaml").write_text(yaml.safe_dump({"modes": modes}))
    args = [str(files[1]["refgen"].parent), str(tmp_path / "out")]
    args += ["--design", str(tmp_path / "d.yaml")]
    if table:
        (tmp_path / "t.yaml").write_text(yaml.safe_dump({"modes": table}))
        args += ["--mcls-table", str(tmp_path / "t.yaml")]
    runpy.run_path(str(TOOL.parent / "make_mcls_psc_config.py"))["main"](args)
    root = ET.parse(tmp_path / "out" / "PS.xml").getroot()
    return {
        s.get("name"): p.get("value")
        for s in root.iter("SEGMENT")
        for t in s.iter("SIGNAL_TRAJECTORY")
        if t.get("name") == "force_control_mode"
        for p in t.iter("POINT")
    }


def test_mcls_forced_in_sets_force_control_mode(files, tmp_path):
    modes = {  # mcm = MCM number = table row - 1; the force value is the row
        "a": {"mcm": 0, "next": [0, 1]},
        "term": {
            "mcm": 1,
            "vs_kz_scaling": 1.5,
            "forced_in": ["ip_termination", "eof_termination"],
        },
    }
    table = [
        {"Name": "a", "NextEnabledModes": [0, 1]},
        {"Name": "term", "VSKzScaling": 1.5},
    ]
    got = _make_mcls(files, tmp_path, modes, table)
    assert got == {
        "flat-top": "0.0",
        "eof_rampdown": "0.0",
        "ip_termination": "2.0",
        "eof_termination": "2.0",
    }


@pytest.mark.parametrize(
    "modes,table,msg",
    [
        ({"m": {"mcm": -1, "forced_in": ["ip_termination"]}}, None, "integer mcm"),
        ({"m": {"forced_in": ["ip_termination"]}}, None, "integer mcm"),
        (
            {"m": {"mcm": 0, "forced_in": ["s"]}, "n": {"mcm": 1, "forced_in": ["s"]}},
            None,
            "forced by modes",
        ),
        ({"m": {"mcm": 0, "forced_in": ["nope"]}}, None, "not found"),
        (
            {"m": {"mcm": 0, "forced_in": ["ip_termination"]}},
            [{"Name": "x"}],
            "is not row 1",
        ),
        (
            {"m": {"mcm": 1, "forced_in": ["ip_termination"]}},
            [{"Name": "m"}],
            "is not row 2",
        ),
        (
            {"m": {"mcm": 0, "vs_kz_scaling": 1.5, "forced_in": ["ip_termination"]}},
            [{"Name": "m"}],
            "VSKzScaling 1 of",
        ),
        (
            {"m": {"mcm": 0, "next": [0, 1], "forced_in": ["ip_termination"]}},
            [{"Name": "m", "NextEnabledModes": [0]}],
            "NextEnabledModes",
        ),
        (
            {"m": {"mcm": 0, "forced_in": ["ip_termination"]}},
            [{"Name": "m", "NextEnabledModes": [0]}],
            "NextEnabledModes",
        ),
    ],
)
def test_mcls_forced_in_validation(files, tmp_path, modes, table, msg):
    with pytest.raises(SystemExit, match=msg):
        _make_mcls(files, tmp_path, modes, table)
