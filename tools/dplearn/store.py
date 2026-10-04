"""Чтение и проверка данных учащегося.

Определения (цели, карта компетенций, банк задач, проекты) — TOML, их
пишет человек; события (попытки, ошибки, сессии) — JSONL, только
дописываются (D-02, D-04). Неизвестный ключ — ошибка, а не молчаливо
пропущенная настройка: опечатка не должна выключать правило.
"""
import datetime as dt
import json
import os
import re
import tomllib

from . import rules

ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.\-]*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class DataError(Exception):
    """Ошибка в данных учащегося: путь, место и что не так."""


# ---- Схемы ----
#
# Поле: (тип, обязательность, ограничение). Ограничение — кортеж допустимых
# значений, (мин, макс) для чисел или None.

def _spec(kind, required=False, limit=None):
    return (kind, required, limit)


SCHEMAS = {
    "profile": {
        "name": _spec(str),
        "weekly_minutes": _spec(int, True, (0, 10080)),
        "session_minutes": _spec(int, True, (5, 600)),
        "constraints": _spec(list),
        "notes": _spec(str),
    },
    "goal": {
        "id": _spec(str, True),
        "statement": _spec(str, True),
        "why": _spec(str),
        "horizon": _spec(str),
        "evidence": _spec(str, True),
        "competencies": _spec(list, True),
        "priority": _spec(int, False, (1, 5)),
    },
    "domain": {
        "id": _spec(str, True),
        "title": _spec(str, True),
        "description": _spec(str),
    },
    "competency": {
        "id": _spec(str, True),
        "title": _spec(str, True),
        "description": _spec(str),
        "layer": _spec(str, True, rules.LAYERS),
        "ktype": _spec(str, True, rules.KTYPES),
        "requires": _spec(list),
        "difficulty": _spec(int, False, (1, 5)),
        "importance": _spec(int, True, (1, 5)),
        "critical": _spec(bool),
        "required_level": _spec(int, True, (1, 6)),
        "needs_project": _spec(bool),
        "target_time_min": _spec(int, False, (1, 600)),
        "misconceptions": _spec(list),
        "related": _spec(list),
    },
    "item": {
        "id": _spec(str, True),
        "competency": _spec(str, True),
        "gate": _spec(str, True, rules.GATES),
        "format": _spec(str, True, rules.ITEM_FORMATS),
        "text": _spec(str, True),
        "answer": _spec(str),
        "tolerance": _spec(float, False, (0, 1e9)),
        "rubric": _spec(str),
        "source": _spec(str),
    },
    "template": {
        "id": _spec(str, True),
        "competency": _spec(str, True),
        "gate": _spec(str, True, rules.GATES),
        "format": _spec(str, True, ("numeric",)),
        "text": _spec(str, True),
        "answer": _spec(str, True),
        "tolerance": _spec(float, True, (0, 1e9)),
        "params": _spec(dict, True),
        "derived": _spec(dict),
        "constraint": _spec(str),
        "context": _spec(str),
        "source": _spec(str),
    },
    "project": {
        "id": _spec(str, True),
        "title": _spec(str, True),
        "goal": _spec(str),
        "competencies": _spec(list, True),
        "status": _spec(str, True, ("planned", "active", "done", "dropped")),
        "description": _spec(str),
    },
    "milestone": {
        "id": _spec(str, True),
        "title": _spec(str, True),
        "criterion": _spec(str, True),
        "competencies": _spec(list, True),
    },
    "backlog": {
        "id": _spec(str, True),
        "kind": _spec(str, True, ("project", "experiment", "system", "assessment", "learning", "other")),
        "title": _spec(str, True),
        "competency": _spec(str),
        "priority": _spec(int, True, (1, 5)),
        "minutes": _spec(int, False, (1, 6000)),
        "status": _spec(str, True, ("open", "done", "dropped")),
        "why": _spec(str),
    },
    "claim": {
        "id": _spec(str, True),
        "text": _spec(str, True),
        "source": _spec(str, True),
        "status": _spec(str, True, rules.CLAIM_STATUSES),
        "confidence": _spec(int, True, (0, 100)),
        "critical": _spec(bool),
        "checked": _spec(str),
        "note": _spec(str),
    },
    "experiment": {
        "id": _spec(str, True),
        "hypothesis": _spec(str, True),
        "method_a": _spec(str, True),
        "method_b": _spec(str, True),
        "competencies_a": _spec(list, True),
        "competencies_b": _spec(list, True),
        "metric": _spec(str, True),
        "decision_rule": _spec(str, True),
        "start": _spec(str),
        "end": _spec(str),
        "status": _spec(str, True, ("draft", "running", "done", "abandoned")),
        "result": _spec(str),
    },
}

EVENT_SCHEMAS = {
    "session": {
        "session": _spec(str, True),
        "minutes": _spec(int, True, (1, 1440)),
        "admin_min": _spec(int, False, (0, 1440)),
        "fatigue_start": _spec(int, False, (1, 5)),
        "fatigue_end": _spec(int, False, (1, 5)),
        "focus": _spec(str),
        "note": _spec(str),
    },
    "attempt": {
        "competency": _spec(str, True),
        "item": _spec(str, True),
        "mode": _spec(str, True, rules.MODES),
        "gate": _spec(str, True, rules.GATES),
        "support": _spec(str, True, tuple(rules.SUPPORT)),
        "hints": _spec(int, False, (0, 100)),
        "confidence": _spec(int, False, (0, 100)),
        "method": _spec(str),
        "predicted_difficulty": _spec(int, False, (1, 5)),
        "performance": _spec(int, True, (0, 100)),
        "time_s": _spec(int, False, (0, 86400)),
        "grader": _spec(str, True, tuple(rules.GRADERS)),
        "grader_model": _spec(str),
        "session": _spec(str),
        "errors": _spec(list),
        "closes": _spec(list),
        "note": _spec(str),
    },
    "exposure": {
        "item": _spec(str, True),
        "competency": _spec(str),
        "kind": _spec(str, True, ("seen", "used")),
        "note": _spec(str),
    },
    "error": {
        "competency": _spec(str, True),
        "attempt": _spec(str),
        "class": _spec(str, True, tuple(rules.ERROR_CLASSES)),
        "what": _spec(str, True),
        "why": _spec(str),
        "systematic": _spec(bool),
        "premise": _spec(str),
        "root": _spec(str),
        "intervention": _spec(str),
        "retest": _spec(str),
    },
    "error_update": {
        "error": _spec(str, True),
        "status": _spec(str, False, ("open", "diagnosed", "wontfix")),
        "class": _spec(str, False, tuple(rules.ERROR_CLASSES)),
        "why": _spec(str),
        "systematic": _spec(bool),
        "premise": _spec(str),
        "root": _spec(str),
        "intervention": _spec(str),
        "retest": _spec(str),
        "reason": _spec(str),
    },
    "grader_probe": {
        "grader": _spec(str, True, tuple(rules.GRADERS)),
        "grader_model": _spec(str),
        "competency": _spec(str),
        "seeded": _spec(str, True),
        "caught": _spec(bool, True),
        "note": _spec(str),
    },
    "override": {
        "competency": _spec(str, True),
        "status": _spec(str, True, rules.OVERRIDE_STATUSES),
        "reason": _spec(str, True),
    },
    "note": {
        "text": _spec(str, True),
        "competency": _spec(str),
    },
}
EVENT_COMMON = {
    "type": _spec(str, True, tuple(EVENT_SCHEMAS)),
    "id": _spec(str),
    "date": _spec(str, True),
    "sys": _spec(str),
}


def check_record(rec, schema, where):
    """Сверяет словарь со схемой; возвращает список сообщений об ошибках."""
    problems = []
    if not isinstance(rec, dict):
        return [f"{where}: ожидалась таблица, а не {type(rec).__name__}"]
    for key in rec:
        if key not in schema:
            problems.append(f"{where}: неизвестный ключ «{key}»")
    for key, (kind, required, limit) in schema.items():
        if key not in rec:
            if required:
                problems.append(f"{where}: нет обязательного ключа «{key}»")
            continue
        val = rec[key]
        if kind is float and isinstance(val, int) and not isinstance(val, bool):
            val = float(val)
        if kind is int and isinstance(val, bool):
            problems.append(f"{where}.{key}: ожидалось целое, а не логическое")
            continue
        if not isinstance(val, kind):
            problems.append(f"{where}.{key}: ожидался тип {kind.__name__}, а не {type(val).__name__}")
            continue
        if isinstance(limit, tuple) and limit and isinstance(limit[0], str):
            if val not in limit:
                problems.append(f"{where}.{key}: «{val}» не из {', '.join(limit)}")
        elif isinstance(limit, tuple) and len(limit) == 2 and kind in (int, float):
            if not limit[0] <= val <= limit[1]:
                problems.append(f"{where}.{key}: {val} вне [{limit[0]}, {limit[1]}]")
    return problems


def parse_date(s, where="дата"):
    if not isinstance(s, str) or not DATE_RE.match(s):
        raise DataError(f"{where}: ожидалась дата ГГГГ-ММ-ДД, а не «{s}»")
    try:
        return dt.date.fromisoformat(s)
    except ValueError as e:
        raise DataError(f"{where}: {e}") from None


class Definitions:
    """Всё, что описывает человек: профиль, цели, карта, задачи, проекты."""

    def __init__(self):
        self.profile = {}
        self.goals = []
        self.domains = {}
        self.competencies = {}
        self.items = {}
        self.templates = {}
        self.projects = {}
        self.backlog = []
        self.claims = []
        self.experiments = []
        self.sources = {}  # id -> файл, для сообщений
        self.unfilled = []  # файлы с пометкой dpl:fill


def _load_toml(path):
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8")
    try:
        return tomllib.loads(text), ("dpl:fill" in text)
    except tomllib.TOMLDecodeError as e:
        raise DataError(f"{path}: TOML не разобран: {e}") from None


def _rel(root, path):
    return os.path.relpath(path, root)


def load_definitions(root):
    """Читает определения из каталога данных; бросает DataError при ошибках."""
    d = Definitions()
    problems = []

    def take(path, key, schema_name, target_list=None, single=False):
        data, unfilled = _load_toml(path)
        rel = _rel(root, path)
        if unfilled:
            d.unfilled.append(rel)
        allowed = {key}
        for k in data:
            if k not in allowed:
                problems.append(f"{rel}: неизвестный раздел «{k}»")
        if key not in data:
            return []
        recs = data[key]
        if single:
            problems.extend(check_record(recs, SCHEMAS[schema_name], f"{rel}:[{key}]"))
            return recs
        if not isinstance(recs, list):
            problems.append(f"{rel}: «{key}» должен быть массивом таблиц [[{key}]]")
            return []
        for i, r in enumerate(recs):
            problems.extend(check_record(r, SCHEMAS[schema_name], f"{rel}:[[{key}]] №{i + 1}"))
        return recs

    p = os.path.join(root, "profile.toml")
    if os.path.exists(p):
        d.profile = take(p, "profile", "profile", single=True) or {}
    p = os.path.join(root, "goals.toml")
    if os.path.exists(p):
        d.goals = take(p, "goal", "goal")
    p = os.path.join(root, "backlog.toml")
    if os.path.exists(p):
        d.backlog = take(p, "entry", "backlog")
    p = os.path.join(root, "sources", "claims.toml")
    if os.path.exists(p):
        d.claims = take(p, "claim", "claim")

    ddir = os.path.join(root, "domains")
    if os.path.isdir(ddir):
        for name in sorted(os.listdir(ddir)):
            mp = os.path.join(ddir, name, "map.toml")
            if not os.path.isfile(mp):
                continue
            data, unfilled = _load_toml(mp)
            rel = _rel(root, mp)
            if unfilled:
                d.unfilled.append(rel)
            for k in data:
                if k not in ("domain", "competency"):
                    problems.append(f"{rel}: неизвестный раздел «{k}»")
            dom = data.get("domain", {})
            problems.extend(check_record(dom, SCHEMAS["domain"], f"{rel}:[domain]"))
            if isinstance(dom, dict) and "id" in dom:
                d.domains[dom["id"]] = dom
            for i, c in enumerate(data.get("competency", [])):
                where = f"{rel}:[[competency]] №{i + 1}"
                problems.extend(check_record(c, SCHEMAS["competency"], where))
                cid = c.get("id")
                if isinstance(cid, str):
                    if cid in d.competencies:
                        problems.append(f"{where}: компетенция {cid} уже определена в {d.sources[cid]}")
                    d.competencies[cid] = c
                    d.sources[cid] = rel
            ip = os.path.join(ddir, name, "items.toml")
            if os.path.isfile(ip):
                data, unfilled = _load_toml(ip)
                rel = _rel(root, ip)
                if unfilled:
                    d.unfilled.append(rel)
                for k in data:
                    if k not in ("item", "template"):
                        problems.append(f"{rel}: неизвестный раздел «{k}»")
                for kind, store in (("item", d.items), ("template", d.templates)):
                    for i, it in enumerate(data.get(kind, [])):
                        where = f"{rel}:[[{kind}]] №{i + 1}"
                        problems.extend(check_record(it, SCHEMAS[kind], where))
                        iid = it.get("id")
                        if isinstance(iid, str):
                            if iid in d.items or iid in d.templates:
                                problems.append(f"{where}: задача {iid} уже определена")
                            if "#" in iid:
                                problems.append(f"{where}: «#» в id зарезервирован для вариантов шаблона")
                            store[iid] = it

    pdir = os.path.join(root, "projects")
    if os.path.isdir(pdir):
        for name in sorted(os.listdir(pdir)):
            if not name.endswith(".toml"):
                continue
            pp = os.path.join(pdir, name)
            data, unfilled = _load_toml(pp)
            rel = _rel(root, pp)
            if unfilled:
                d.unfilled.append(rel)
            for k in data:
                if k not in ("project", "milestone"):
                    problems.append(f"{rel}: неизвестный раздел «{k}»")
            pr = data.get("project", {})
            problems.extend(check_record(pr, SCHEMAS["project"], f"{rel}:[project]"))
            ms = data.get("milestone", [])
            for i, m in enumerate(ms):
                problems.extend(check_record(m, SCHEMAS["milestone"], f"{rel}:[[milestone]] №{i + 1}"))
            if isinstance(pr, dict) and "id" in pr:
                d.projects[pr["id"]] = dict(pr, milestones=ms)

    edir = os.path.join(root, "experiments")
    if os.path.isdir(edir):
        for name in sorted(os.listdir(edir)):
            if name.endswith(".toml"):
                ep = os.path.join(edir, name)
                d.experiments.extend(take(ep, "experiment", "experiment"))

    problems.extend(_cross_check(d))
    if problems:
        raise DataError("\n".join(problems))
    return d


def _cross_check(d):
    """Связи между определениями: ссылки, ацикличность графа, ворота задач."""
    problems = []
    comps = d.competencies
    for cid, c in comps.items():
        if not ID_RE.match(cid):
            problems.append(f"{d.sources[cid]}: id «{cid}» — только латиница в нижнем регистре, цифры, «.», «_», «-»")
        for r in c.get("requires", []):
            if r not in comps:
                problems.append(f"{d.sources[cid]}: {cid} зависит от неизвестной {r}")
        for r in c.get("related", []):
            if r not in comps:
                problems.append(f"{d.sources[cid]}: {cid} связан с неизвестной {r}")
    # ацикличность: обход в глубину с цветами
    color = {}

    def visit(n, stack):
        color[n] = 1
        for m in comps[n].get("requires", []):
            if m not in comps:
                continue
            if color.get(m) == 1:
                cyc = stack[stack.index(m):] + [m] if m in stack else [n, m]
                problems.append("цикл в графе зависимостей: " + " → ".join(cyc))
            elif color.get(m) is None:
                visit(m, stack + [m])
        color[n] = 2

    for n in sorted(comps):
        if color.get(n) is None:
            visit(n, [n])
    for g in d.goals:
        for c in g.get("competencies", []):
            if c not in comps:
                problems.append(f"goals.toml: цель {g.get('id')} ссылается на неизвестную компетенцию {c}")
    for store in (d.items, d.templates):
        for iid, it in store.items():
            c = it.get("competency")
            if c not in comps:
                problems.append(f"задача {iid}: неизвестная компетенция {c}")
    for pid, p in d.projects.items():
        for c in p.get("competencies", []):
            if c not in comps:
                problems.append(f"проект {pid}: неизвестная компетенция {c}")
    for b in d.backlog:
        c = b.get("competency")
        if c and c not in comps:
            problems.append(f"backlog.toml: {b.get('id')} — неизвестная компетенция {c}")
    return problems


# ---- События ----

def log_files(root):
    ldir = os.path.join(root, "log")
    if not os.path.isdir(ldir):
        return []
    return [os.path.join(ldir, n) for n in sorted(os.listdir(ldir)) if n.endswith(".jsonl")]


def read_events(paths):
    """Читает JSONL; возвращает события в порядке файлов и строк."""
    events = []
    for p in paths:
        with open(p, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError as e:
                    raise DataError(f"{p}:{n}: не JSON: {e}") from None
                if not isinstance(ev, dict):
                    raise DataError(f"{p}:{n}: событие должно быть объектом")
                ev["_where"] = f"{os.path.basename(p)}:{n}"
                events.append(ev)
    return events


def check_events(events, defs):
    """Схема и ссылки событий; возвращает список ошибок."""
    problems = []
    ids = set()
    error_ids = set()
    attempt_ids = set()
    for ev in events:
        where = ev.get("_where", "событие")
        body = {k: v for k, v in ev.items() if k != "_where"}
        t = body.get("type")
        if t not in EVENT_SCHEMAS:
            problems.append(f"{where}: неизвестный тип события «{t}»")
            continue
        schema = dict(EVENT_COMMON, **EVENT_SCHEMAS[t])
        problems.extend(check_record(body, schema, where))
        try:
            parse_date(body.get("date"), f"{where}.date")
        except DataError as e:
            problems.append(str(e))
        eid = body.get("id")
        if eid:
            if eid in ids:
                problems.append(f"{where}: id {eid} повторяется")
            ids.add(eid)
            if t == "error":
                error_ids.add(eid)
            if t == "attempt":
                attempt_ids.add(eid)
        c = body.get("competency")
        if c and defs is not None and c not in defs.competencies:
            problems.append(f"{where}: неизвестная компетенция {c}")
        if t == "error":
            r = body.get("root")
            if r and defs is not None and r not in defs.competencies:
                problems.append(f"{where}: корень ошибки — неизвестная компетенция {r}")
            if not eid:
                problems.append(f"{where}: у ошибки нет id (dpl log назначает его сам)")
    for ev in events:
        where = ev.get("_where", "событие")
        t = ev.get("type")
        if t == "attempt":
            for e in ev.get("closes", []) + ev.get("errors", []):
                if e not in error_ids:
                    problems.append(f"{where}: ссылка на неизвестную ошибку {e}")
        if t == "error_update" and ev.get("error") not in error_ids:
            problems.append(f"{where}: обновление неизвестной ошибки {ev.get('error')}")
        if t == "error" and ev.get("attempt") and ev["attempt"] not in attempt_ids:
            problems.append(f"{where}: ссылка на неизвестную попытку {ev['attempt']}")
    return problems


def next_id(events, prefix):
    n = 0
    for ev in events:
        eid = ev.get("id", "")
        if eid.startswith(prefix + "-"):
            try:
                n = max(n, int(eid.split("-", 1)[1]))
            except ValueError:
                pass
    return f"{prefix}-{n + 1:04d}"


ID_PREFIX = {"attempt": "A", "error": "E", "session": "S", "grader_probe": "G",
             "exposure": "X", "override": "O", "error_update": "U", "note": "N"}


def prepare_new(new_events, existing, today):
    """Дополняет новые события id, датой и версией системы."""
    out = []
    seen = list(existing)
    for ev in new_events:
        if not isinstance(ev, dict):
            raise DataError("событие должно быть объектом JSON")
        ev = dict(ev)
        ev.setdefault("date", today.isoformat())
        ev.setdefault("sys", rules.SYSTEM_VERSION)
        t = ev.get("type")
        if "id" not in ev and t in ID_PREFIX:
            ev["id"] = next_id(seen, ID_PREFIX[t])
        seen.append(ev)
        out.append(ev)
    return out


def append_events(root, events):
    """Дописывает события в log/ГГГГ-ММ.jsonl по дате события."""
    ldir = os.path.join(root, "log")
    os.makedirs(ldir, exist_ok=True)
    by_file = {}
    for ev in events:
        by_file.setdefault(ev["date"][:7], []).append(ev)
    written = []
    for month, evs in sorted(by_file.items()):
        path = os.path.join(ldir, f"{month}.jsonl")
        with open(path, "a", encoding="utf-8") as f:
            for ev in evs:
                f.write(json.dumps(ev, ensure_ascii=False, sort_keys=True) + "\n")
        written.append(path)
    return written


def parse_input(text):
    """JSON-объект, массив объектов или JSONL — из блока, который выдал ИИ."""
    text = text.strip()
    if not text:
        return []
    # блок ```json ... ``` из ответа модели
    fence = re.search(r"```(?:json|jsonl)?\s*\n(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        data = json.loads(text)
        return data if isinstance(data, list) else [data]
    except json.JSONDecodeError:
        out = []
        for n, line in enumerate(text.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise DataError(f"строка {n}: не JSON: {e}") from None
        return out
