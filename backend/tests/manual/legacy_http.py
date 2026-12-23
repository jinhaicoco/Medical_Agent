"""Compatibility launcher for tests/manual/http_manual.py."""

import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


if __name__ == "__main__":
    runpy.run_module("tests.manual.http_manual", run_name="__main__")
