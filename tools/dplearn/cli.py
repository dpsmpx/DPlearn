"""Командная строка dpl.

Коды возврата (как в DP-Verify, §9.2): 0 — успех; 1 — находки (данные не
прошли проверку, сценарий не сбылся); 2 — неверный вызов или данные не
разобраны; 3 — внутренняя ошибка dpl: исходник данных ради неё не правят.
"""
import argparse
import datetime as dt
import json
import os
import sys
import traceback

from . import items as itemsmod
from . import report, rules, simulate
from .derive import derive
from .plan import debt
from .store import (DataError, append_events, check_events, load_definitions, log_files,
                    parse_date, parse_input, prepare_new, read_events)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _today(args):
    s = args.today or os.environ.get("DPL_TODAY")
    return parse_date(s, "--today") if s else dt.date.today()


def _data(args):
    d = args.data or os.environ.get("DPL_DATA") or os.path.join(ROOT, "learner")
    return os.path.abspath(d)


def _load(args):
    root = _data(args)
    defs = load_definitions(root)
    events = read_events(log_files(root))
    probs = check_events(events, defs)
    if probs:
        raise DataError("\n".join(probs))
    return root, defs, events


def cmd_status(args):
    _, defs, events = _load(args)
    st = derive(defs, events, _today(args))
    print(report.status_table(st))
    return 0


def cmd_explain(args):
    _, defs, events = _load(args)
    st = derive(defs, events, _today(args))
    if args.competency not in st.comps:
        raise DataError(f"нет компетенции {args.competency}")
    print(report.explain(st, args.competency))
    return 0


def cmd_next(args):
    _, defs, events = _load(args)
    st = derive(defs, events, _today(args))
    print(report.next_text(defs, st, args.minutes, args.fatigue, brief=args.brief))
    return 0


def cmd_dash(args):
    _, defs, events = _load(args)
    st = derive(defs, events, _today(args))
    text = report.dashboard(defs, st, args.minutes, args.fatigue)
    if args.stdout:
        print(text)
        return 0
    out = args.out or os.path.join(ROOT, "build", "dashboard.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"✓ панель: {os.path.relpath(out, ROOT)}")
    return 0


def cmd_debt(args):
    _, defs, events = _load(args)
    st = derive(defs, events, _today(args))
    d = debt(defs, st)
    for kind, cid, msg in d:
        print(f"{kind:22} {cid:28} {msg}")
    if not d:
        print("✓ долга обучения нет")
    return 0


def cmd_errors(args):
    _, defs, events = _load(args)
    st = derive(defs, events, _today(args))
    shown = 0
    for e in sorted(st.errors.values(), key=lambda e: e["id"]):
        if not args.all and e["status"] in ("closed", "wontfix"):
            continue
        shown += 1
        print(f"{e['id']} {e['status']:9} {e['competency']} [{e['class']}"
              f"{', систематическая' if e['systematic'] else ''}{', рецидив' if e['recurring'] else ''}]"
              f" {e['what']}" + (f" · корень {e['root']}" if e['root'] else "")
              + (f" · повторных проверок {e['retests']}" if e['retests'] else ""))
    if not shown:
        print("✓ открытых ошибок нет")
    return 0


def cmd_log(args):
    root, defs, events = _load(args)
    text = sys.stdin.read() if args.file in (None, "-") else open(args.file, encoding="utf-8").read()
    new = prepare_new(parse_input(text), events, _today(args))
    if not new:
        raise DataError("нет событий на входе")
    probs = check_events(events + [dict(e, _where=f"новое №{i + 1}") for i, e in enumerate(new)], defs)
    if probs:
        raise DataError("\n".join(probs))
    if args.dry_run:
        print(f"✓ проверено, не записано: {len(new)} событий")
        return 0
    paths = append_events(root, new)
    ids = ", ".join(e.get("id", e["type"]) for e in new)
    print(f"✓ записано {len(new)}: {ids} → " + ", ".join(os.path.relpath(p, ROOT) for p in paths))
    return 0


def cmd_item(args):
    root, defs, events = _load(args)
    if args.action == "list":
        for store, kind in ((defs.templates, "шаблон"), (defs.items, "задача")):
            for iid, it in sorted(store.items()):
                if args.competency and it["competency"] != args.competency:
                    continue
                print(f"{kind:7} {iid:36} {it['competency']:24} {it['gate']:16} {it['format']}")
        return 0
    st = derive(defs, events, _today(args))
    if args.action == "gen":
        if args.id not in defs.templates:
            raise DataError(f"нет шаблона {args.id}")
        seed = args.seed or itemsmod.fresh_seed(args.id, st.exposure)
        iid = f"{args.id}#{seed}"
        _, text, _ = itemsmod.lookup(defs, iid)
        fresh = st.exposure.get(iid, "new")
        print(f"{iid} ({'свежая' if fresh == 'new' else 'уже встречалась: ' + fresh})")
        print(text)
        return 0
    if args.action == "grade":
        spec, _, _ = itemsmod.lookup(defs, args.id)
        ok, key = itemsmod.grade(defs, args.id, args.answer)
        shown = f"{key:.6g}" if isinstance(key, float) else str(key)
        print(("✓ верно" if ok else "✗ неверно") + f"; ключ: {shown}")
        if args.log:
            ev = {"type": "attempt", "competency": spec["competency"], "item": args.id,
                  "mode": args.mode, "gate": spec["gate"], "support": args.support,
                  "performance": 100 if ok else 0, "grader": "auto"}
            for k in ("confidence", "time_s", "session", "hints"):
                v = getattr(args, k)
                if v is not None:
                    ev[k] = v
            if args.closes:
                ev["closes"] = args.closes
            new = prepare_new([ev], events, _today(args))
            probs = check_events(events + new, defs)
            if probs:
                raise DataError("\n".join(probs))
            append_events(root, new)
            print(f"✓ записано {new[0]['id']}")
        return 0
    raise DataError(f"неизвестное действие {args.action}")


def cmd_weekly(args):
    root, defs, events = _load(args)
    week = args.week or "{}-W{:02d}".format(*_today(args).isocalendar()[:2])
    start, end = report.week_bounds(week)
    st = derive(defs, events, end)
    prev = derive(defs, events, start - dt.timedelta(days=1))
    text = report.weekly(defs, st, prev, week)
    if not args.write:
        print(text)
        return 0
    path = os.path.join(root, "reviews", "weekly", f"{week}.md")
    if os.path.exists(path):
        raise DataError(f"{os.path.relpath(path, ROOT)} уже есть — обзор не перезаписывается")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"✓ каркас обзора: {os.path.relpath(path, ROOT)}")
    return 0


def cmd_validate(args):
    root = _data(args)
    try:
        defs = load_definitions(root)
    except DataError as e:
        print(f"✗ {os.path.relpath(root, ROOT)}: определения:\n{e}")
        return 1
    probs = check_events(read_events(log_files(root)), defs)
    probs += itemsmod.check_bank(defs)
    if probs:
        print(f"✗ {os.path.relpath(root, ROOT)}: находок {len(probs)}")
        for p in probs:
            print("    " + p)
        return 1
    note = f"; заглушки dpl:fill — {', '.join(defs.unfilled)}" if defs.unfilled else ""
    print(f"✓ {os.path.relpath(root, ROOT)}: компетенций {len(defs.competencies)}, задач "
          f"{len(defs.items)}, шаблонов {len(defs.templates)}, целей {len(defs.goals)}{note}")
    return 0


def cmd_simulate(args):
    sc, defs, results = simulate.run(args.scenario)
    fails = [(r["n"], f) for r in results for f in r["fails"]]
    if args.report:
        text = simulate.render(sc, defs, results, args.focus)
        with open(args.report, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        print(f"✓ отчёт: {args.report}")
    if fails:
        for n, f in fails:
            print(f"✗ шаг {n}: {f}")
        return 1
    print(f"✓ сценарий: шагов {len(results)}, все ожидания сбылись")
    return 0


def parser():
    p = argparse.ArgumentParser(prog="dpl", description="DPlearn — ядро персональной системы обучения")
    p.add_argument("--data", help="каталог данных (по умолчанию learner/, или DPL_DATA)")
    p.add_argument("--today", help="дата ГГГГ-ММ-ДД вместо сегодняшней (или DPL_TODAY)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="таблица состояния компетенций")
    s = sub.add_parser("explain", help="почему у компетенции такой статус")
    s.add_argument("competency")
    for name, hlp in (("next", "план на сессию: что, почему, как проверим"),
                      ("dash", "панель решений в build/dashboard.md")):
        s = sub.add_parser(name, help=hlp)
        s.add_argument("--minutes", type=int)
        s.add_argument("--fatigue", type=int, choices=range(1, 6))
        if name == "next":
            s.add_argument("--brief", action="store_true")
        else:
            s.add_argument("--out")
            s.add_argument("--stdout", action="store_true")
    sub.add_parser("debt", help="долг обучения")
    s = sub.add_parser("errors", help="журнал ошибок")
    s.add_argument("--all", action="store_true")
    s = sub.add_parser("log", help="дописать события (JSON, массив или JSONL; блок ```json``` из ответа ИИ)")
    s.add_argument("file", nargs="?")
    s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("item", help="банк задач: list | gen ШАБЛОН | grade ЗАДАЧА ОТВЕТ")
    s.add_argument("action", choices=("list", "gen", "grade"))
    s.add_argument("id", nargs="?")
    s.add_argument("answer", nargs="?")
    s.add_argument("--competency")
    s.add_argument("--seed", type=int)
    s.add_argument("--log", action="store_true", help="записать попытку (grader=auto)")
    s.add_argument("--mode", default="assessment", choices=rules.MODES)
    s.add_argument("--support", default="S3", choices=tuple(rules.SUPPORT))
    s.add_argument("--confidence", type=int)
    s.add_argument("--time", dest="time_s", type=int)
    s.add_argument("--hints", type=int)
    s.add_argument("--session")
    s.add_argument("--closes", nargs="*")
    s = sub.add_parser("weekly", help="каркас недельного обзора")
    s.add_argument("--week", help="ГГГГ-Wнн")
    s.add_argument("--write", action="store_true")
    sub.add_parser("validate", help="проверить данные и банк задач")
    s = sub.add_parser("simulate", help="прогнать сценарий-тест системы")
    s.add_argument("scenario")
    s.add_argument("--report")
    s.add_argument("--focus")
    return p


COMMANDS = {"status": cmd_status, "explain": cmd_explain, "next": cmd_next, "dash": cmd_dash,
            "debt": cmd_debt, "errors": cmd_errors, "log": cmd_log, "item": cmd_item,
            "weekly": cmd_weekly, "validate": cmd_validate, "simulate": cmd_simulate}


def main(argv=None):
    args = parser().parse_args(argv)
    if args.cmd == "item" and args.action in ("gen", "grade") and not args.id:
        print("✗ нужен id шаблона или задачи", file=sys.stderr)
        return 2
    if args.cmd == "item" and args.action == "grade" and args.answer is None:
        print("✗ нужен ответ", file=sys.stderr)
        return 2
    try:
        return COMMANDS[args.cmd](args)
    except DataError as e:
        print(f"✗ {e}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as e:
        print(f"✗ {e}", file=sys.stderr)
        return 2
    except Exception:  # noqa: BLE001 — сбой инструмента отличим от сбоя данных (V-10 DP-Verify)
        print("! внутренняя ошибка dpl — данные ради неё не править:", file=sys.stderr)
        traceback.print_exc()
        return 3
