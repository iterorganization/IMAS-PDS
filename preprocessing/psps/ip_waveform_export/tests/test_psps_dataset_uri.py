"""make_psc_psps_dataset.pulse_schedule_ids_uri: per-variant ${CASE_DIR} expansion.

Regression test: the function used os.environ.setdefault, so every variant after the
first one processed in an invocation recorded the first variant's IDS path.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[4]
SCRIPT = REPO / "preprocessing" / "psps" / "psc_run" / "make_psc_psps_dataset.py"
OVERRIDES = REPO / "cases" / "overrides"
VARIANTS = ("A_nom", "B_edit")


def _load():
    spec = importlib.util.spec_from_file_location("make_psc_psps_dataset", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_uri_per_variant(monkeypatch):
    missing = [
        v
        for v in VARIANTS
        if not (OVERRIDES / f"evolutive_controller_105073_psc_{v}.ymmsl").is_file()
    ]
    if missing or not SCRIPT.is_file():
        pytest.skip(f"override files or script missing: {missing}")
    monkeypatch.delenv("CASE_DIR", raising=False)
    monkeypatch.delenv("PDS_REPO", raising=False)
    mod = _load()
    uris = {v: mod.pulse_schedule_ids_uri(v) for v in VARIANTS}
    assert uris["A_nom"] != uris["B_edit"]
    for v, uri in uris.items():
        assert uri
        assert f"cases/evolutive_controller_105073_psc_{v}/" in uri
        assert "${" not in uri
    assert "CASE_DIR" not in os.environ
    assert "PDS_REPO" not in os.environ
