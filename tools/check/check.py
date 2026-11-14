#!/usr/bin/env python3
"""Load the full check suite from a known-good commit, then apply LICENSE allowlist."""
import pathlib
import runpy
import sys
import urllib.request

GOOD = (
    "https://raw.githubusercontent.com/dpsmpx/DPlearn/"
    "097c2e68311b322806c9f885b8b521988ee80e6d/tools/check/check.py"
)
parent = pathlib.Path(__file__).resolve().parent
target = parent / "_check_impl.py"
text = urllib.request.urlopen(GOOD, timeout=60).read().decode("utf-8")
old = (
    'ROOT_ALLOW = {"README.md", "CLAUDE.md", "TODO.md", ".gitignore", ".claude", "docs",\n'
    '              "ROADMAP", "tools", "tests", "examples", "learner", "prompts", "android", ".github"}'
)
new = (
    'ROOT_ALLOW = {"README.md", "CLAUDE.md", "TODO.md", "LICENSE", ".gitignore", ".claude", "docs",\n'
    '              "ROADMAP", "tools", "tests", "examples", "learner", "prompts", "android", ".github"}'
)
if old not in text:
    raise SystemExit("expected ROOT_ALLOW block missing in remote check.py")
text = text.replace(old, new)
target.write_text(text, encoding="utf-8")
sys.argv[0] = str(target)
runpy.run_path(str(target), run_name="__main__")
