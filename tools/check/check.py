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
            r.add(f"{name}: в корне только точки входа и каталоги (CLAUDE.md, «Где что лежит»)")


def check_format(r):
    for rel, raw in texts():
        r.scanned += 1
        if raw.startswith(b"\xef\xbb\xbf"):
            r.add(f"{rel}:1: BOM")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as e:
            r.add(f"{rel}: не UTF-8 ({e.reason})")
            continue
        if b"\r\n" in raw:
            r.add(f"{rel}: CRLF — нужен LF")
        if raw and not raw.endswith(b"\n"):
            r.add(f"{rel}: нет перевода строки в конце")
        for n, line in enumerate(text.splitlines(), 1):
            if line.startswith(("<<<<<<< ", ">>>>>>> ", "|||||||")):
                r.add(f"{rel}:{n}: маркер конфликта слияния")


PIPE = re.compile(r"(?<!\\)\|")
TABLE_RULE = re.compile(r"^\|[-| :]+\|$")


def check_tables(r):
    """Строка таблицы Markdown с другим числом колонок, чем заголовок, —
    обычно «|» внутри ячейки (в том числе в `коде`): его нужно экранировать."""
    for rel in FILES:
        if not rel.endswith(".md"):
            continue
        raw, _ = read_text(rel)
        head = None
        for n, line in enumerate(strip_code_blocks(raw.decode("utf-8")), 1):
            if not line.startswith("|"):
                head = None
                continue
            if TABLE_RULE.match(line):
                continue
            cols = len(PIPE.findall(line)) - 1
            r.scanned += 1
            if head is None:
                head = cols
            elif cols != head:
                r.add(f"{rel}:{n}: в строке таблицы {cols} колонок, в заголовке {head}")


def check_secrets(r):
    for rel in FILES:
        r.scanned += 1
        if KEY_FILES.search(rel):
            r.add(f"{rel}: файлу ключей не место в репозитории")
            continue
        raw, _ = read_text(rel)
        if raw is None:
            continue
        text = raw.decode("utf-8", "replace")
        for rule, rx in SECRETS:
            m = rx.search(text)
            if m:
                line = text.count("\n", 0, m.start()) + 1
                r.add(f"{rel}:{line}: похоже на {rule} ({m.group(0)[:4]}…) — убрать и отозвать")


def slug(heading):
    """Якорь заголовка по правилам GitHub: нижний регистр, без знаков, пробел — «-»."""
    h = heading.strip().lower()
    h = re.sub(r"[^\w\- ]", "", h, flags=re.UNICODE)
    return h.replace(" ", "-")


def anchors(rel):
    raw, _ = read_text(rel)
    out, seen = set(), {}
    in_code = False
    for line in raw.decode("utf-8").splitlines():
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = re.match(r"^#{1,6}\s+(.*)$", line)
        if m:
            s = slug(re.sub(r"`", "", m.group(1)))
            n = seen.get(s, 0)
            out.add(s if n == 0 else f"{s}-{n}")
            seen[s] = n + 1
        for a in re.findall(r'<a id="([^"]+)"', line):
            out.add(a)
    return out


LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
TICK = re.compile(r"`([^`\n]+)`")


def strip_code_blocks(text):
    out, in_code = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
            out.append("")
            continue
        out.append("" if in_code else line)
    return out


def check_links(r):
    for rel in FILES:
        if not rel.endswith(".md"):
            continue
        raw, _ = read_text(rel)
        lines = strip_code_blocks(raw.decode("utf-8"))
        base = os.path.dirname(rel)
        for n, line in enumerate(lines, 1):
            for target in LINK.findall(TICK.sub("", line)):
                if target.startswith(("http:", "https:", "mailto:")):
                    continue
                r.scanned += 1
                path, _, anchor = target.partition("#")
                full = os.path.normpath(os.path.join(base, path)) if path else rel
                if not os.path.exists(os.path.join(ROOT, full)):
                    r.add(f"{rel}:{n}: ссылка ведёт в пустоту: {target}")
                elif anchor and full.endswith(".md") and anchor not in anchors(full):
                    r.add(f"{rel}:{n}: в {full} нет якоря #{anchor}")
            if rel.startswith(HISTORICAL):
                continue
            for tick in TICK.findall(line):
                cand = tick.strip().split()[0] if tick.strip() else ""
                cand = cand.lstrip("./").rstrip(".,:;)")
                if not cand.startswith(PATH_PREFIXES):
                    continue
                if any(ch in cand for ch in "<>{}$…*") or "ГГГГ" in cand:
                    continue
                cand = cand.split("#", 1)[0]
                r.scanned += 1
                if not os.path.exists(os.path.join(ROOT, cand)):
                    r.add(f"{rel}:{n}: путь не существует: {cand}")


DECISION_HEAD = re.compile(r"^### (D-\d{2})\b")
DECISION_REF = re.compile(r"\bD-(\d{2})\b")


def decisions():
    path = os.path.join(ROOT, "docs", "direction", "DECISIONS.md")
    if not os.path.exists(path):
        return None, {}
    text = open(path, encoding="utf-8").read()
    blocks, cur = {}, None
    order = []
    for line in text.splitlines():
        m = DECISION_HEAD.match(line)
        if m:
            cur = m.group(1)
            order.append(cur)
            blocks.setdefault(cur, [])
            continue
        if line.startswith("## "):
            cur = None
        if cur:
            blocks[cur].append(line)
    return order, blocks


def check_decisions(r):
    order, blocks = decisions()
    if order is None:
        r.add("нет docs/direction/DECISIONS.md")
        return
    seen = set()
    prev = 0
    for d in order:
        r.scanned += 1
        if d in seen:
            r.add(f"DECISIONS.md: {d} определено дважды — номер не переиспользуется")
        seen.add(d)
        num = int(d[2:])
        if num < prev:
            r.add(f"DECISIONS.md: {d} идёт после D-{prev:02d} — номера по возрастанию")
        prev = max(prev, num)
        body = "\n".join(blocks[d])
        for field in DECISION_FIELDS:
            if field not in body:
                r.add(f"DECISIONS.md: у {d} нет поля {field} — решение без проверки — пожелание")
    for rel, raw in texts():
        if not rel.endswith((".md", ".py", ".toml", ".sh")):
            continue
        for n, line in enumerate(raw.decode("utf-8").splitlines(), 1):
            for num in DECISION_REF.findall(line):
                r.scanned += 1
                if f"D-{num}" not in seen:
                    r.add(f"{rel}:{n}: ссылка на несуществующее решение D-{num}")


def check_todo(r):
    path = os.path.join(ROOT, "TODO.md")
    if not os.path.exists(path):
        r.add("нет TODO.md")
        return
    for n, line in enumerate(open(path, encoding="utf-8").read().splitlines(), 1):
        if line.startswith("- "):
            r.scanned += 1
            if re.match(r"^- \[[x+X]\]", line):
                r.add(f"TODO.md:{n}: закрытый пункт — сделанное удаляется")
            elif not TODO_LABEL.match(line):
                r.add(f"TODO.md:{n}: пункт без метки размера `М`/`С`/`Т`/`К`")


def check_trace(r):
    path = os.path.join(ROOT, "docs", "direction", "TASK_REVIEW.md")
    req = os.path.join(ROOT, "docs", "direction", "REQUEST.md")
    if not os.path.exists(path) or not os.path.exists(req):
        r.add("нет docs/direction/TASK_REVIEW.md или REQUEST.md")
        return
    sections = sorted({int(m) for m in re.findall(r"^## (\d+)\. ", open(req, encoding="utf-8").read(), re.M)})
    rows = {}
    for n, line in enumerate(open(path, encoding="utf-8").read().splitlines(), 1):
        m = re.match(r"^\| §(\d+) \|", line)
        if m:
            k = int(m.group(1))
            if k in rows:
                r.add(f"TASK_REVIEW.md:{n}: §{k} в трассировке дважды")
            rows[k] = line
    for s in sections:
        r.scanned += 1
        if s not in rows:
            r.add(f"TASK_REVIEW.md: в трассировке нет §{s} постановки")
    for k in rows:
        if k not in sections:
            r.add(f"TASK_REVIEW.md: §{k} нет в постановке")


def check_prompts(r):
    pdir = os.path.join(ROOT, "prompts")
    if not os.path.isdir(pdir):
        r.add("нет каталога prompts/")
        return
    for name in sorted(os.listdir(pdir)):
        if not name.endswith(".md") or name == "README.md":
            continue
        r.scanned += 1
        text = open(os.path.join(pdir, name), encoding="utf-8").read()
        heads = set(re.findall(r"^## (.+?)\s*$", text, re.M))
        for s in PROMPT_SECTIONS:
            if s not in heads:
                r.add(f"prompts/{name}: нет раздела «## {s}» (контракт роли, prompts/README.md)")


def check_data(r):
    for data in ("learner", "examples/pilot"):
        r.scanned += 1
        p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(ROOT, "tools", "dpl"),
                            "--data", os.path.join(ROOT, data), "validate"], capture_output=True, text=True)
        if p.returncode != 0:
            for line in (p.stdout + p.stderr).strip().splitlines()[:20]:
                r.add(f"{data}: {line.strip()}")


def check_append_only(r):
    """События только дописываются (D-02): прошлое свидетельство не правят."""
    for rel in FILES:
        if not (rel.startswith("learner/log/") and rel.endswith(".jsonl")):
            continue
        r.scanned += 1
        old = subprocess.run(["git", "-C", ROOT, "show", f"HEAD:{rel}"], capture_output=True)
        if old.returncode != 0:
            continue  # файла не было в HEAD — новый
        now = open(os.path.join(ROOT, rel), "rb").read()
        if not now.startswith(old.stdout):
            r.add(f"{rel}: изменены или удалены прежние строки — журнал только дописывается; поправка — новым событием")
    if r.scanned == 0:
        r.scanned = -1  # журнала ещё нет — разрешённая пустота (allow_empty)


def check_schema_docs(r):
    """Каждое поле схем описано в docs/DATA_MODEL.md: документ не отстаёт от кода."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from dplearn.store import EVENT_COMMON, EVENT_SCHEMAS, SCHEMAS
    path = os.path.join(ROOT, "docs", "DATA_MODEL.md")
    if not os.path.exists(path):
        r.add("нет docs/DATA_MODEL.md")
        return
    ticks = set(TICK.findall(open(path, encoding="utf-8").read()))
    for group, schemas in (("определения", SCHEMAS), ("события", EVENT_SCHEMAS),
                           ("события", {"общие поля": EVENT_COMMON})):
        for name, schema in schemas.items():
            for key in schema:
                r.scanned += 1
                if key not in ticks:
                    r.add(f"docs/DATA_MODEL.md: поле `{key}` ({group}, {name}) не описано")
    for t in EVENT_SCHEMAS:
        r.scanned += 1
        if t not in ticks:
            r.add(f"docs/DATA_MODEL.md: тип события `{t}` не описан")


def check_tests(r):
    p = subprocess.run([sys.executable, "-X", "utf8", "-m", "unittest", "discover", "-s", "tests"],
                       capture_output=True, text=True, cwd=ROOT)
    m = re.search(r"Ran (\d+) test", p.stderr)
    r.scanned = int(m.group(1)) if m else 0
    if p.returncode != 0:
        tail = [ln for ln in p.stderr.splitlines() if ln.startswith(("FAIL", "ERROR", "AssertionError", "  File"))]
        for ln in tail[:20] or p.stderr.splitlines()[-20:]:
            r.add(ln.strip())


STATIC = [("repo.layout", check_layout), ("format.text", check_format), ("format.tables", check_tables),
          ("security.secrets", check_secrets),
          ("docs.links", check_links), ("process.decisions", check_decisions), ("process.todo", check_todo),
          ("docs.trace", check_trace), ("docs.schema", check_schema_docs), ("prompts.contract", check_prompts),
          ("data.validate", check_data),
          ("data.append_only", check_append_only)]
FULL = STATIC + [("engine.tests", check_tests)]


def main(argv):
    level = "static"
    verbose = False
    for a in argv:
        if a in ("static", "full"):
            level = a
        elif a == "--verbose":
            verbose = True
        else:
            print(f"✗ неизвестный аргумент {a}; tools/check/run.sh [static|full] [--verbose]", file=sys.stderr)
            return 2
    global FILES
    try:
        FILES = git_files()
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"✗ нужен git-репозиторий: {e}", file=sys.stderr)
        return 2
    t0 = time.time()
    results = []
    for cid, fn in (FULL if level == "full" else STATIC):
        r = Result(cid)
        t = time.time()
        try:
            fn(r)
        except Exception:  # noqa: BLE001 — сбой проверки отличим от находки
            r.error = traceback.format_exc().strip().splitlines()[-1]
        r.seconds = time.time() - t
        if r.scanned == 0 and not r.findings and not r.error:
            r.add("пустая проверка: нечего было проверять — проверка, которая ничего не проверяет, не защита")
        results.append(r)
    bad = [r for r in results if r.findings or r.error]
    total = time.time() - t0
    if not bad:
        print(f"✓ {level} пройден: {len(results)} проверок · {total:.1f} с")
        return 0
    print(f"dplearn check · {level}")
    for r in results:
        if r.error:
            print(f"  ! {r.id:18} сбой проверки: {r.error}")
        elif r.findings:
            print(f"  ✗ {r.id:18} находок: {len(r.findings)}")
            for f in (r.findings if verbose else r.findings[:SHOW]):
                print(f"      {f}")
            if not verbose and len(r.findings) > SHOW:
                print(f"      … ещё {len(r.findings) - SHOW} — --verbose")
        elif verbose:
            print(f"  ✓ {r.id:18} просмотрено: {max(r.scanned, 0)}")
    n = sum(len(r.findings) for r in results)
    print(f"✗ {level} не пройден: {len(bad)} из {len(results)} проверок · находок {n} · {total:.1f} с")
    return 3 if any(r.error for r in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
