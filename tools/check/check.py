#!/usr/bin/env python3
"""Temporary restore loader for check.py body."""
import base64
import pathlib
import runpy
import sys

p = pathlib.Path(__file__).resolve().parent / "_check_body_b64.txt"
code = base64.b64decode(p.read_text().encode("ascii"))
target = pathlib.Path(__file__).resolve().parent / "_check_impl.py"
target.write_bytes(code)
sys.argv[0] = str(target)
runpy.run_path(str(target), run_name="__main__")
