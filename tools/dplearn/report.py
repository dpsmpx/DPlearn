"""Отчёты: состояние, объяснение статуса, панель решений, недельный обзор.

Панель отвечает на вопрос «что делать», а не показывает графики (§32):
первым разделом — решение на сегодня, последним — здоровье самой системы.
"""
import datetime as dt

from . import rules
from .plan import debt, goal_competencies, plan

LVL = lambda v: "—" if v is None else f"L{v}"  # noqa: E731

STATUS_RU = {
    "mastered": "освоено", "strong": "крепко", "working": "в работе",
    "weak": "слабо", "unknown": "неизвестно", "unstable": "нестабильно",
    "regressing": "разрушается", "blocked": "заблокировано",
}


def status_table(state):
    rows = ["| Компетенция | Статус | Уровень (подтв.) | Требуется | Срок проверки | Почему |",
            "|---|---|---|---|---|---|"]
    for cid, c in state.comps.items():
        rows.append(
            f"| `{cid}` {c.spec['title']} | {c.status} | {LVL(c.level)} ({LVL(c.verified_level)}) "
            f"| L{c.spec['required_level']} | {c.due or '—'} | {c.reason} |")
    return "\n".join(rows)


def explain(state, cid):
    c = state.comps[cid]
    s = c.spec
    out = [f"{cid} — {s['title']}",
           f"  статус: {c.status} ({STATUS_RU[c.status]}) — {c.reason}",
           f"  уровень: {LVL(c.level)}, подтверждённый независимо: {LVL(c.verified_level)}, требуется: L{s['required_level']}"
           + (" · критичная" if s.get("critical") else "")
           + (f" · норма времени {s['target_time_min']} мин" if s.get("target_time_min") else ""),
           "  ворота DoD:"]
    k = rules.K_SUCCESS["critical" if s.get("critical") else "normal"]
    for g in c.required:
        gs = c.gates[g]
        mark = "✓" if gs.verified else ("~" if gs.satisfied else "✗")
        extra = ""
        if g == "retention":
            need = ", ".join(f"≥{d} дн." for d in rules.RETENTION_DELAYS["critical" if s.get("critical") else "normal"])
            extra = f" (нужно: {need}; есть {gs.count})"
            if gs.next_delay and not gs.satisfied:
                extra += f"; следующая — с задержкой ≥{gs.next_delay} дн."
        else:
            extra = f" ({gs.count}/{k})"
        if gs.unstable:
            extra += " · нестабильно"
        ev = (" ← " + ", ".join(gs.evidence[-3:])) if gs.evidence else ""
        out.append(f"    {mark} {rules.GATE_TITLES[g]}{extra}{ev}")
    out.append("    (✓ — подтверждено независимо, ~ — засчитано без независимой проверки, ✗ — нет)")
    if c.interval:
        out.append(f"  память: интервал {round(c.interval, 1)} дн., последнее касание {c.last_touch}, "
                   f"срок {c.due}" + (f", просрочка ×{c.risk}" if c.risk else ""))
    if c.open_errors:
        out.append("  открытые ошибки: " + ", ".join(c.open_errors))
    if c.blocked_by:
        out.append("  блокирует: " + ", ".join(c.blocked_by))
    out.append("  попытки (дата · id · ворота · режим · поддержка · проверяющий · свежесть · задержка → q · результат):")
    for a in c.attempts[-12:]:
        grader = a.grader if a.grader_eff == a.grader else f"{a.grader}→{a.grader_eff}"
        out.append(f"    {a.date} {a.id} {a.gate} {a.mode} {a.support} {grader} {a.fresh} "
                   f"{'—' if a.delay is None else str(a.delay) + 'д'} → q{a.q} · "
                   f"{'✓' if a.success else '✗'} {a.performance}"
                   + (f" · ув. {a.confidence}" if a.confidence is not None else "")
                   + (f" · {round(a.time_s / 60, 1)} мин" if a.time_s else "")
                   + (" · не засчитана" if a.q < rules.Q_MIN else ""))
    return "\n".join(out)


def action_block(a, n):
    return "\n".join([
        f"{n}. **{a.title}** · {a.minutes} мин · приоритет {a.score}",
        f"   - Почему сейчас: {a.why}",
        f"   - Что улучшает: `{a.competency}`",
        f"   - Как практикуем: режим {a.mode}, поддержка {a.support}",
        f"   - Как проверим: {a.verify}",
        f"   - Если провал: {a.if_fail}",
        f"   - Если успех: {a.if_success}",
    ])


def next_text(defs, state, minutes=None, fatigue=None, brief=False):
    if not defs.competencies:
        return ("Карта компетенций пуста. Этап 0 — docs/PROTOCOLS.md, «Старт»: "
                "цели в learner/goals.toml, карта в learner/domains/<домен>/map.toml, затем диагностика.")
    chosen, allacts, notes = plan(defs, state, minutes, fatigue)
    if brief:
        lines = [f"dpl {rules.SYSTEM_VERSION} · {state.today} · план на сессию:"]
        for a in chosen:
            lines.append(f"  · {a.title} ({a.minutes} мин)")
        if not chosen:
            lines.append("  · нечего делать по правилам — проверить карту и цели")
        lines.extend(f"  ! {n}" for n in notes)
        return "\n".join(lines)
    total = sum(a.minutes for a in chosen)
    out = [f"## План на {state.today} — {total} мин", ""]
    out.extend(f"> {n}" for n in notes)
    if not chosen:
        out.append("Короткого замыкающего действия нет — сегодня отдых: усталость портит и обучение, и оценку."
                   if notes else "По правилам делать нечего — проверить цели и карту (docs/PROTOCOLS.md, «Старт»).")
    for i, a in enumerate(chosen, 1):
        out.append(action_block(a, i))
    rest = [a for a in allacts if a not in chosen][:5]
    if rest:
        out.append("")
        out.append("Не вошло по времени: " + "; ".join(f"{a.title} ({a.score})" for a in rest))
    return "\n".join(out)


def _coverage(defs, state):
    rows = []
    for g in defs.goals:
        cs = [state.comps[c] for c in g["competencies"] if c in state.comps]
        done = [c for c in cs if c.status == "mastered"]
        strong = [c for c in cs if c.status == "strong"]
        rows.append(f"- **{g['id']}** {g['statement']} — освоено {len(done)}/{len(cs)}, "
                    f"крепко {len(strong)}; внешний критерий: {g['evidence']}")
    return rows or ["- целей нет — заполнить learner/goals.toml"]


def system_health(state):
    out = []
    mins = sum(s.get("minutes", 0) for s in state.sessions)
    admin = sum(s.get("admin_min", 0) for s in state.sessions)
    if mins:
        share = admin / mins
        flag = " ⚠ выше порога" if share > rules.ADMIN_SHARE_ALARM else ""
        out.append(f"- Доля администрирования: {round(100 * share)}% "
                   f"(цель ≤{round(100 * rules.ADMIN_SHARE_TARGET)}%){flag}")
    else:
        out.append("- Доля администрирования: нет данных о сессиях")
    qs = [a.q for a in state.attempts]
    if qs:
        out.append(f"- Среднее качество доказательства: {round(sum(qs) / len(qs))}; "
                   f"независимых (q≥{rules.Q_VERIFIED}): {sum(1 for q in qs if q >= rules.Q_VERIFIED)} из {len(qs)}")
    by = {}
    for p in state.probes:
        by.setdefault(p["grader"] + (f"/{p['grader_model']}" if p.get("grader_model") else ""), []).append(p["caught"])
    if by:
        for g, vals in sorted(by.items()):
            fp = 1 - sum(vals) / len(vals)
            flag = " ⚠ проверяющий пропускает ошибки" if fp > rules.GRADER_FALSE_PASS_MAX else ""
            out.append(f"- Проверка проверяющего {g}: пропущено {round(100 * fp)}% подложенных ошибок из {len(vals)}{flag}")
    else:
        out.append("- Проверка проверяющего: ни одной подложенной ошибки — строгость ИИ-оценки неизвестна")
    out.append(f"- Версия системы: {rules.SYSTEM_VERSION}")
    return out


def dashboard(defs, state, minutes=None, fatigue=None):
    cal = state.calibration
    goal = goal_competencies(defs) or set(state.comps)
    crit = [c for c in state.comps.values() if c.id in goal and (c.spec.get("critical") or c.spec["importance"] >= 4)]
    out = [f"# Панель решений — {state.today}", "",
           "Сгенерировано `tools/dpl dash`; не править руками — пересчитывается из событий.", ""]
    out.append(next_text(defs, state, minutes, fatigue))
    out += ["", "## Цели", *(_coverage(defs, state))]
    out += ["", "## Слабейшие критические области"]
    order = {"regressing": 0, "blocked": 1, "weak": 2, "unstable": 3, "unknown": 4, "working": 5, "strong": 6, "mastered": 7}
    weak = sorted(crit, key=lambda c: (order[c.status], -c.spec["importance"], c.id))
    weak = [c for c in weak if c.status not in ("mastered", "strong")][:6]
    out += [f"- `{c.id}` — {c.status}: {c.reason}" for c in weak] or ["- нет"]
    out += ["", "## Мы не знаем"]
    unk = [c for c in state.comps.values() if c.status == "unknown" and c.id in goal]
    out += [f"- `{c.id}` — {c.reason}" for c in unk] or ["- нет неизвестных в целях"]
    out += ["", "## Риск забывания"]
    due = sorted([c for c in state.comps.values() if c.due and c.level], key=lambda c: (c.due, c.id))
    out += [f"- `{c.id}` — срок {c.due}" + (f", просрочено ×{c.risk}" if c.risk else "") for c in due[:8]] or ["- нет"]
    out += ["", "## Открытые ошибки"]
    errs = [e for e in state.errors.values() if e["status"] in ("open", "diagnosed")]
    errs.sort(key=lambda e: (not e["systematic"], e["id"]))
    out += [f"- {e['id']} `{e['competency']}` [{rules.ERROR_CLASSES[e['class']]}"
            f"{', систематическая' if e['systematic'] else ''}{', рецидив' if e['recurring'] else ''}] "
            f"{e['what']} — {e['status']}" + (f", корень `{e['root']}`" if e['root'] else "")
            for e in errs] or ["- нет"]
    out += ["", "## Калибровка уверенности"]
    for name, key in (("за всё время", "all"), (f"за {rules.CALIBRATION_WINDOW_DAYS} дн.", "recent")):
        s = cal[key]
        if s["n"]:
            out.append(f"- {name}: n={s['n']}, Брайер {s['brier']} (0 — идеально, 0.25 — монетка), "
                       f"уверенность {s['confidence']}% при точности {s['accuracy']}% → смещение {s['bias']:+d} п.п.")
        else:
            out.append(f"- {name}: прогнозов уверенности нет")
    if cal["overconfident"]:
        out.append(f"- уверенные ошибки (≥{rules.OVERCONF}): {', '.join(cal['overconfident'][-6:])}")
    if cal["underconfident"]:
        out.append(f"- неуверенные успехи (≤{rules.UNDERCONF}): {', '.join(cal['underconfident'][-6:])}")
    out += ["", "## Долг обучения"]
    d = debt(defs, state)
    out += [f"- {kind} · `{cid}` — {msg}" for kind, cid, msg in d] or ["- нет"]
    out += ["", "## Проекты"]
    out += [f"- {p['id']} — {p['title']} ({p['status']}), этапов: {len(p['milestones'])}"
            for p in defs.projects.values()] or ["- нет"]
    out += ["", "## Ближайшие проверки"]
    up = [c for c in state.comps.values() if c.due and c.due > state.today]
    up.sort(key=lambda c: (c.due, c.id))
    out += [f"- {c.due} — `{c.id}`" for c in up[:6]] or ["- нет"]
    out += ["", "## Состояние системы", *system_health(state), ""]
    return "\n".join(out)


def week_bounds(week):
    year, w = week.split("-W")
    start = dt.date.fromisocalendar(int(year), int(w), 1)
    return start, start + dt.timedelta(days=6)


def weekly(defs, state, prev_state, week):
    start, end = week_bounds(week)
    atts = [a for a in state.attempts if start <= a.date <= end]
    sess = [s for s in state.sessions if start <= dt.date.fromisoformat(s["date"]) <= end]
    out = [f"# Недельный обзор {week} ({start} — {end})", "",
           "Каркас — `tools/dpl weekly`; разделы «Решения» и «Изменение системы» пишет человек по docs/PROTOCOLS.md, «Недельный цикл».", ""]
    mins = sum(s.get("minutes", 0) for s in sess)
    out += ["## Цифры недели",
            f"- Сессий: {len(sess)}, минут: {mins}, попыток: {len(atts)}",
            f"- Успешных: {sum(1 for a in atts if a.success)}, засчитанных (q≥{rules.Q_MIN}): {sum(1 for a in atts if a.q >= rules.Q_MIN)}, "
            f"независимых (q≥{rules.Q_VERIFIED}): {sum(1 for a in atts if a.q >= rules.Q_VERIFIED)}"]
    fresh = [a for a in atts if a.fresh == "new" and a.q >= rules.Q_MIN]
    if fresh:
        out.append(f"- Точность на свежих задачах: {round(100 * sum(1 for a in fresh if a.success) / len(fresh))}% (n={len(fresh)})")
    delayed = [a for a in atts if a.probe]
    if delayed:
        out.append(f"- Удержание (отложенные проверки): {round(100 * sum(1 for a in delayed if a.success) / len(delayed))}% (n={len(delayed)})")
    for gate, name in (("application", "Применение"), ("transfer", "Перенос")):
        gs = [a for a in atts if a.gate == gate and a.q >= rules.Q_MIN]
        if gs:
            out.append(f"- {name}: {round(100 * sum(1 for a in gs if a.success) / len(gs))}% (n={len(gs)})")
    hints = [a for a in atts if a.support in ("S0", "S1", "S2")]
    if atts:
        out.append(f"- С поддержкой S0–S2: {round(100 * len(hints) / len(atts))}% попыток")
    out += ["", "## Смена статусов"]
    changes = []
    for cid, c in state.comps.items():
        before = prev_state.comps[cid].status if prev_state else "unknown"
        if before != c.status:
            changes.append(f"- `{cid}`: {before} → {c.status} ({c.reason})")
    out += changes or ["- нет"]
    out += ["", "## Ошибки недели"]
    errs = [e for e in state.errors.values() if start <= e["created"] <= end]
    out += [f"- {e['id']} `{e['competency']}` {rules.ERROR_CLASSES[e['class']]}: {e['what']} — {e['status']}" for e in errs] or ["- нет"]
    debts = [f"- {k} · `{c}` — {m}" for k, c, m in debt(defs, state)] or ["- нет"]
    cal = state.calibration["recent"]
    cal_line = (f"- n={cal['n']}, Брайер {cal['brier']}, смещение {cal['bias']:+d} п.п."
                if cal["n"] else "- прогнозов уверенности нет")
    out += ["", "## Калибровка", cal_line, "",
            "## Долг", *debts, "",
            "## Состояние системы", *system_health(state), "",
            "## Решения (пишет человек)", "", "- Приоритеты недели:", "- Что убрать или упростить:", "",
            "## Изменение системы (не больше одного за неделю)", "",
            "- Что меняем, почему, ожидаемый эффект, как проверим, когда сверим:", ""]
    return "\n".join(out)
