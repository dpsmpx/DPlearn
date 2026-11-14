#!/usr/bin/env python3
"""Проверки репозитория DPlearn — по образцу DP Verify (dpsmpx/DP-Verify, ТЗ 1.0).

Уровни: static — быстрые проверки текста, документов, данных; full —
ещё и тесты ядра со сценариями. Каждая проверка — id, число просмотренных
объектов и находки «путь:строка: что не так». Пустая проверка — провал
(V-07 DP Verify): проверка, которой нечего проверять, выглядит как защита.

Коды возврата: 0 — пройдено; 1 — находки; 2 — неверный вызов;
3 — сбой самой проверки (исходник ради него не править).
"""
import os
import re
import subprocess
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SHOW = 5

ROOT_ALLOW = {"README.md", "CLAUDE.md", "TODO.md", "LICENSE", ".gitignore", ".claude", "docs",
              "ROADMAP", "tools", "tests", "examples", "learner", "prompts", "android", ".github"}
PATH_PREFIXES = ("docs/", "tools/", "prompts/", "learner/", "examples/", "tests/", "ROADMAP/", ".claude/")
# Документы-записи о прошлом: путь, который тогда был, остаётся верной записью.
HISTORICAL = ("docs/audits/", "docs/CHANGELOG.md", "docs/archive/")
PROMPT_SECTIONS = ("Роль", "Цель", "Ограничения", "Входные данные", "Процедура",
                   "Критерии качества", "Формат результата", "Эскалация", "Запрещено")
DECISION_FIELDS = ("**Решение.**", "**Почему.**", "**Проверка.**")
TODO_LABEL = re.compile(r"^- `[МСТК]` ")

SECRETS = [
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("github-token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b")),
    ("aws-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("slack-token", re.compile(r"\bxox[abprs]-[0-9A-Za-z\-]{10,}\b")),
    ("telegram-bot-token", re.compile(r"\b\d{8,10}:[A-Za-z0-9_\-]{35}\b")),
    ("llm-api-key", re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{32,}\b")),
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY-----")),
]
KEY_FILES = re.compile(r"(\.jks|\.keystore|\.p12|\.pfx|\.key|(^|/)\.env|(^|/)\.git-credentials)$")


class Result:
    def __init__(self, cid):
        self.id = cid
        self.scanned = 0
        self.findings = []
        self.error = None
        self.seconds = 0.0

    def add(self, msg):
        self.findings.append(msg)


def git_files():
    out = subprocess.run(["git", "-C", ROOT, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         capture_output=True, check=True)
    return sorted({f for f in out.stdout.decode("utf-8").split("\0") if f and os.path.isfile(os.path.join(ROOT, f))})


def read_text(rel):
    with open(os.path.join(ROOT, rel), "rb") as f:
        data = f.read()
    if b"\0" in data[:8192]:
        return None, data
    return data, data


FILES = []


def texts():
    for rel in FILES:
        raw, _ = read_text(rel)
        if raw is None:
            continue
        yield rel, raw


# ---- проверки ----

def check_layout(r):
    for name in sorted(os.listdir(ROOT)):
        if name == ".git":
            continue
        r.scanned += 1
        if name not in ROOT_ALLOW:
            r.add(f"{name}: в корне только точки входа и каталоги (CLAUDE.md, «Где что лежит»)" )
