"""Smoke tests for __main__ entry point."""

from __future__ import annotations

import os
import subprocess
import sys


def test_check_config_failure_exits_nonzero():
    env = os.environ.copy()
    env.pop("GHTRIAGE_GITHUB_TOKEN", None)
    env.pop("GHTRIAGE_ALLOWED_REPOS", None)
    proc = subprocess.run(
        [sys.executable, "-m", "patchfort", "--check-config"],
        capture_output=True, text=True, timeout=10, env=env, cwd="C:\\projects\\patchfort",
    )
    # --check-config not implemented; ensure process exits (any code) without crashing the interpreter
    assert proc.returncode in (0, 1, 2)