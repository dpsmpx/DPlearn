"""Прогон сценария: тест самой системы обучения (§64 постановки).

Сценарий — шаги с датой, событиями и ожиданиями. После каждого шага ядро
пересчитывает состояние и план; расхождение с ожиданием — провал теста.
Тот же прогон печатает отчёт для docs/audits/.
"""
import os
import tomllib

from . import report
from .derive import derive
from .plan import debt, plan
from .store import DataError, check_events, load_definitions, parse_date, prepare_new

SCENARIO_KEYS = {"scenario", "step"}
STEP_KEYS = {"date", "title", "story", "event", "expect", "fatigue", "minutes"}
EXPECT_KEYS = {"status", "level", "verified_level", "errors", "next", "next_has", "no_next", "debt_has"}


def load(path):
    with open(path, "rb") as f:
        sc = tomllib.load(f)
    bad = set(sc) - SCENARIO_KEYS
    if bad:
        raise DataError(f"{path}: неизвестные разделы {sorted(bad)}")
    for i, st in enumerate(sc.get("step", []), 1):
        bad = set(st) - STEP_KEYS
        if bad:
            raise DataError(f"{path}: шаг {i}: неизвестные ключи {sorted(bad)}")
        bad = set(st.get("expect", {})) - EXPECT_KEYS
        if bad:
            raise DataError(f"{path}: шаг {i}: неизвестные ожидания {sorted(bad)}")
    return sc


def run(path):
    sc = load(path)
    base = os.path.dirname(os.path.abspath(path))
    defs = load_definitions(os.path.normpath(os.path.join(base, sc["scenario"]["data"])))
    events, results = [], []
    for i, st in enumerate(sc["step"], 1):
        today = parse_date(st["date"], f"шаг {i}")
        new = [dict(e) for e in st.get("event", [])]
        for e in new:
            e.setdefault("date", st["date"])
        new = prepare_new(new, events, today)
        events.extend(new)
        probs = check_events([dict(e, _where=f"шаг {i}") for e in events], defs)
        if probs:
            raise DataError("\n".join(probs))
        state = derive(defs, events, today)
        chosen, allacts, notes = plan(defs, state, st.get("minutes"), st.get("fatigue"))
        fails = _expect(st.get("expect", {}), state, chosen, allacts, debt(defs, state))
        results.append({"n": i, "step": st, "state": state, "chosen": chosen,
                        "all": allacts, "notes": notes, "fails": fails, "new": new})
    return sc, defs, results


def _expect(exp, state, chosen, allacts, debts):
    fails = []
    for cid, want in exp.get("status", {}).items():
        got = state.comps[cid].status
        if got != want:
            fails.append(f"статус {cid}: ждали {want}, получили {got} ({state.comps[cid].reason})")
    for key in ("level", "verified_level"):
        for cid, want in exp.get(key, {}).items():
            got = getattr(state.comps[cid], key)
            if got != want:
                fails.append(f"{key} {cid}: ждали {want}, получили {got}")
    for eid, want in exp.get("errors", {}).items():
        got = state.errors.get(eid, {}).get("status")
        if got != want:
            fails.append(f"ошибка {eid}: ждали {want}, получили {got}")
    if "next" in exp:
        top = chosen[0].key if chosen else None
        if top != exp["next"]:
            fails.append(f"первое действие: ждали {exp['next']}, получили {top}")
    keys = {a.key for a in allacts}
    for k in exp.get("next_has", []):
        if k not in keys:
            fails.append(f"в плане нет {k}; есть: {sorted(keys)}")
    for k in exp.get("no_next", []):
        if k in keys:
            fails.append(f"в плане не должно быть {k}")
    dk = {f"{kind}:{cid}" for kind, cid, _ in debts}
    for k in exp.get("debt_has", []):
        if k not in dk:
            fails.append(f"в долге нет {k}; есть: {sorted(dk)}")
    return fails


def render(sc, defs, results, focus=None):
    title = sc["scenario"].get("title", "Сценарий")
    out = [f"# {title}", "", sc["scenario"].get("description", "").strip(), ""]
    for r in results:
        st, state = r["step"], r["state"]
        out += [f"## Шаг {r['n']}. {st['date']} — {st['title']}", ""]
        if st.get("story"):
            out += [st["story"].strip(), ""]
        if r["new"]:
            out.append("События:")
            for e in r["new"]:
                out.append("- " + _event_line(e))
            out.append("")
        comps = [focus] if focus else list(state.comps)
        out.append("Состояние после шага:")
        out.append("")
        out.append("| Компетенция | Статус | Уровень (подтв.) | Почему |")
        out.append("|---|---|---|---|")
        shown = 0
        for cid in comps:
            c = state.comps[cid]
            if not c.attempts and c.status == "unknown" and cid != focus:
                continue
            shown += 1
            out.append(f"| `{cid}` | {c.status} | {report.LVL(c.level)} ({report.LVL(c.verified_level)}) | {c.reason} |")
        if not shown:
            out.append("| все | unknown | — | доказательств нет |")
        out.append("")
        if r["notes"]:
            out += [f"> {n}" for n in r["notes"]] + [""]
        out.append("План системы: " + ("; ".join(f"{a.key} ({a.score})" for a in r["chosen"]) or "пусто"))
        out.append("")
        out.append("Проверка ожиданий: " + ("✓ все сбылись" if not r["fails"] else "✗ " + "; ".join(r["fails"])))
        out.append("")
    return "\n".join(out)


def _event_line(e):
    t = e["type"]
    if t == "attempt":
        s = (f"{e['id']} попытка `{e['competency']}` · {e['item']} · ворота {e['gate']} · {e['mode']} · {e['support']} · "
             f"{e['grader']} · результат {e['performance']}")
        if "confidence" in e:
            s += f" · уверенность {e['confidence']}"
        if e.get("closes"):
            s += f" · закрывает {', '.join(e['closes'])}"
        return s
    if t == "error":
        return (f"ошибка {e['id']} `{e['competency']}` [{e['class']}] {e['what']}"
                + (f" · корень `{e['root']}`" if e.get("root") else "")
                + (f" · интервенция: {e['intervention']}" if e.get("intervention") else ""))
    if t == "error_update":
        return f"уточнение {e['error']}: " + ", ".join(f"{k}={v}" for k, v in e.items()
                                                       if k not in ("type", "error", "date", "sys", "id"))
    if t == "session":
        return f"сессия {e['session']}: {e['minutes']} мин, администрирование {e.get('admin_min', 0)} мин"
    if t == "grader_probe":
        return f"проверка проверяющего {e['grader']}: подложено «{e['seeded']}», поймано: {'да' if e['caught'] else 'нет'}"
    if t == "exposure":
        return f"показан материал {e['item']} ({e['kind']})"
    return f"{t}: " + ", ".join(f"{k}={v}" for k, v in e.items() if k not in ("type", "date", "sys"))
