#!/usr/bin/env python3
"""Temporary restore loader for check.py body."""
import base64
import pathlib
import runpy
import sys

parent = pathlib.Path(__file__).resolve().parent
parts = [(parent / n).read_text().strip() for n in ("_check_body_b64_a.txt", "_check_body_b64_b.txt")]
code = base64.b64decode("".join(parts).encode("ascii"))
target = parent / "_check_impl.py"
target.write_bytes(code)
sys.argv[0] = str(target)
runpy.run_path(str(target), run_name="__main__")
