"""Offline E4 masking unit tests (no LLM, no private predictions)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_verify_masks_ok():
    p = subprocess.run(
        [sys.executable, str(ROOT / "experiments" / "E4" / "verify_masks.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert p.returncode == 0, p.stdout + p.stderr
    assert "All 5 masks verified OK" in p.stdout


def test_run_masking_dry_run():
    p = subprocess.run(
        [sys.executable, str(ROOT / "experiments" / "E4" / "run_masking.py"), "--limit", "2"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Dry-run only" in p.stdout


def test_check_raw_artifacts_runs():
    p = subprocess.run(
        [sys.executable, str(ROOT / "experiments" / "E4" / "check_raw_artifacts.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert p.returncode == 0, p.stdout + p.stderr
    assert "BLOCKED" in p.stdout or "all required raw artifacts present" in p.stdout
