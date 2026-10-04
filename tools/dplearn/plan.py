"""Что делать дальше: действия с приоритетом и объяснением, долг обучения.

Приоритет — прозрачное произведение нескольких множителей, а не
оптимизация (§8 постановки, D-09): каждое действие несёт ответ на семь
вопросов дня (§49) — что, почему сейчас, какую компетенцию улучшает, как
практикуем, как проверим, что при провале и что при успехе.
"""
from dataclasses import dataclass, field

from . import rules

PROGRESS = ("working", "weak", "unstable", "regressing")


@dataclass
class Action:
    kind: str
    competency: str
    title: str
    why: str
    mode: str
    support: str
    verify: str
    if_fail: str
    if_success: str
    minutes: int
    score: float = 0.0
    refs: list = field(default_factory=list)

    @property
    def key(self):
        return f"{self.kind}:{self.competency}"


def goal_competencies(defs):
    """Компетенции целей и все их предпосылки."""
    seen = set()
    stack = [c for g in defs.goals for c in g.get("competencies", [])]
    while stack:
        c = stack.pop()
        if c in seen or c not in defs.competencies:
            continue
        seen.add(c)
        stack.extend(defs.competencies[c].get("requires", []))
    return seen


def dependents(defs):
    """Сколько компетенций (прямо и через других) зависит от каждой."""
    rev = {c: set() for c in defs.competencies}
    for c, spec in defs.competencies.items():
        for r in spec.get("requires", []):
            rev[r].add(c)
    out = {}
    for c in defs.competencies:
        seen, stack = set(), list(rev[c])
        while stack:
            n = stack.pop()
            if n not in seen:
                seen.add(n)
                stack.extend(rev[n])
        out[c] = seen
    return out


def next_gate(comp):
    for g in comp.required:
        if g in ("retention",):
            continue
        if not comp.gates[g].satisfied:
            return g
    return None


def unverified_gates(comp):
    return [g for g in comp.required
            if comp.gates[g].satisfied and not comp.gates[g].verified]


def _score(kind, comp, deps_in_goals, urgency=1.0):
    spec = comp.spec
    s = rules.ACTION_BASE[kind] * spec["importance"] / 3
    if spec.get("critical"):
        s *= rules.CRITICAL_BOOST
    s *= 1 + rules.DEPENDENT_BOOST * deps_in_goals
    s *= urgency
    return round(s, 1)


def candidates(defs, state):
    comps = state.comps
    goal = goal_competencies(defs)
    deps = dependents(defs)
    scope = goal if goal else set(comps)
    acts = {}

    def add(a, comp):
        a.score = _score(a.kind, comp, len(deps[comp.id] & scope),
                         getattr(a, "_urgency", 1.0))
        if a.key not in acts or acts[a.key].score < a.score:
            acts[a.key] = a

    errs = sorted(state.errors.values(), key=lambda e: e["id"])
    for e in errs:
        if e["status"] not in ("open", "diagnosed"):
            continue
        c = comps.get(e["competency"])
        if not c:
            continue
        root = e["root"]
        if e["status"] == "open":
            add(Action(
                "diagnose", c.id, f"Разобрать ошибку {e['id']}: {e['what']}",
                "ошибка не классифицирована и без первопричины — новая практика без диагноза лечит симптом",
                "assessment", "S3",
                "короткие свежие пробы по каждой предпосылке (протокол провала, шаги 2–3)",
                "провал предпосылки — она становится корнем, компетенция блокируется",
                "все предпосылки целы — корень в самой компетенции, назначить интервенцию",
                rules.ACTION_MINUTES["diagnose"], refs=[e["id"]]), c)
        elif root and root != c.id and comps[root].status not in ("strong", "mastered"):
            rc = comps[root]
            g = next_gate(rc) or "application"
            add(Action(
                "foundation", root,
                f"Укрепить основание {root} ({rc.spec['title']}) — корень {e['id']}",
                f"ошибка в {c.id} вызвана слабостью {root}: урок по {c.id} не поможет",
                rules.GATE_MODE[g], "S1→S3",
                f"свежая задача на ворота «{rules.GATE_TITLES[g]}» {root} без подсказок",
                "искать корень глубже по графу",
                f"повторная проверка {e['id']} на свежей задаче {c.id}",
                rules.ACTION_MINUTES["foundation"], refs=[e["id"]]), rc)
        elif root == c.id and not e["practiced"]:
            add(Action(
                "intervene", c.id, f"Интервенция по {e['id']}: {e['intervention']}",
                f"корень — в самой {c.id} ({rules.ERROR_CLASSES[e['class']]}); "
                "интервенция подбирается под класс ошибки, а не «ещё раз тот же урок»",
                _intervention_mode(e["class"]), "S2→S3",
                "в конце — задача без подсказок; повторная проверка — отдельно, на свежей задаче",
                "уточнить класс ошибки и корень",
                f"повторная проверка {e['id']}",
                rules.ACTION_MINUTES["intervene"], refs=[e["id"]]), c)
        else:
            add(Action(
                "retest", c.id, f"Повторная проверка {e['id']} на свежей задаче",
                "интервенция проведена — ошибка не закрыта, пока свежая проверка этого не подтвердит",
                "assessment", "S3",
                f"свежая задача, проверяющий auto или ai_fresh; критерий: {e['retest'] or 'успех без подсказок'}",
                "сменить интервенцию: та же не сработала (протокол провала, шаг 6)",
                "ошибка закрыта; через 7+ дней — отложенная проверка на рецидив",
                rules.ACTION_MINUTES["retest"], refs=[e["id"]]), c)

    for c in comps.values():
        spec = c.spec
        if c.status == "blocked":
            continue
        if c.due and c.due <= state.today and c.level:
            urg = 1 + min(rules.REVIEW_URGENCY_CAP, c.risk)
            a = Action(
                "review", c.id, f"Отложенная проверка {c.id} ({spec['title']})",
                f"срок {c.due}, интервал {round(c.interval or 0)} дн.: проверка памяти, пока она не разрушилась",
                "review", "S3",
                "задача на вывод из памяти или применение, без конспекта; уверенность — до ответа",
                "интервал сокращается, разбор ошибки; на высокой уверенности — разбор самоуверенности",
                "интервал растёт",
                rules.ACTION_MINUTES["review"])
            a._urgency = urg
            add(a, c)
        over = [x for x in state.calibration["overconfident_recent"]
                if any(at.id == x for at in c.attempts)]
        if len(over) >= rules.CALIBRATE_TRIGGER and not _calibrated_since(c, over[-1]):
            add(Action(
                "calibrate", c.id, f"Состязательная проверка уверенности по {c.id}",
                f"{len(over)} ошибки с уверенностью ≥{rules.OVERCONF} за {rules.CALIBRATION_WINDOW_DAYS} дн.: ощущение знания обгоняет знание",
                "challenge", "S3",
                "задачи с изменёнными условиями и ложными подсказками; прогноз результата до решения",
                "разобрать каждую уверенную ошибку (гиперкоррекция), сократить интервалы",
                "калибровка выровнялась — вернуть обычный план",
                rules.ACTION_MINUTES["calibrate"], refs=over), c)
        unv = unverified_gates(c)
        if unv and c.status not in ("unknown",):
            add(Action(
                "verify", c.id, f"Независимая проверка {c.id}: {', '.join(rules.GATE_TITLES[g] for g in unv)}",
                "доказательства есть, но не независимые: тот же контекст, самооценка или знакомые задачи",
                "assessment", "S3",
                "свежие задачи, проверяющий auto или ИИ в чистом контексте без истории урока",
                "ворота снова открыты — практика именно их",
                "ворота подтверждены",
                rules.ACTION_MINUTES["verify"]), c)
        if c.status == "unknown" and (spec.get("critical") or spec["importance"] >= 4) and c.id in scope:
            # диагностика сверху вниз: сначала верхние неизвестные, провал — вниз по графу
            above = [d for d in deps[c.id] & scope if comps[d].status == "unknown"]
            if not above:
                add(Action(
                    "baseline", c.id, f"Диагностика {c.id} ({spec['title']})",
                    c.reason + " — неизвестное по важной компетенции дороже любой новой темы",
                    "assessment", "S3",
                    "по задаче на каждые ворота до требуемого уровня, ответы — только после всех",
                    "уровень и пробелы известны — карта и бэклог обновятся",
                    "часть ворот закрыта сразу — время экономится",
                    rules.ACTION_MINUTES["baseline"]), c)
        if c.status in PROGRESS and c.id in scope:
            g = next_gate(c)
            if g:
                add(Action(
                    "learn", c.id, f"{c.id}: ворота «{rules.GATE_TITLES[g]}»",
                    f"следующие незакрытые ворота DoD; статус {c.status}: {c.reason}",
                    rules.GATE_MODE[g], _support_for(c, g),
                    f"в конце — свежая задача на «{rules.GATE_TITLES[g]}» без подсказок",
                    "разобрать ошибку по протоколу, не повторять урок",
                    "следующие ворота или отложенная проверка",
                    rules.ACTION_MINUTES["learn"]), c)

    active = [c for c in comps.values() if c.status in PROGRESS]
    if len(active) < rules.WIP_LIMIT:
        for c in comps.values():
            if c.attempts or c.id not in scope or c.status == "blocked":
                continue
            reqs = c.spec.get("requires", [])
            if all(comps[r].status in ("strong", "mastered") for r in reqs):
                if c.spec.get("critical") or c.spec["importance"] >= 4:
                    continue  # для важной сначала диагностика (baseline)
                add(Action(
                    "start", c.id, f"Начать {c.id} ({c.spec['title']})",
                    "предпосылки освоены, в работе меньше лимита",
                    "learn", "S1",
                    "пробный вопрос до урока (pretest), в конце — свежая задача без подсказок",
                    "разбор ошибки по протоколу",
                    "следующие ворота",
                    rules.ACTION_MINUTES["start"]), c)
    # «укрепить основание» и «интервенция» по одной компетенции — одна работа:
    # остаётся интервенция, у неё есть план под класс ошибки.
    for key in [k for k in acts if k.startswith("foundation:")]:
        twin = "intervene:" + key.split(":", 1)[1]
        if twin in acts:
            acts[twin].refs = sorted(set(acts[twin].refs) | set(acts[key].refs))
            acts[twin].why += "; она же — корень " + ", ".join(acts[key].refs)
            del acts[key]
    return sorted(acts.values(), key=lambda a: (-a.score, a.key))


def _calibrated_since(comp, last_over_id):
    """После последней уверенной ошибки — CALIBRATE_CLEAR оценённых попыток без новой."""
    idx = next(i for i, a in enumerate(comp.attempts) if a.id == last_over_id)
    rated = [a for a in comp.attempts[idx + 1:] if a.confidence is not None and a.q >= rules.Q_MIN]
    return len(rated) >= rules.CALIBRATE_CLEAR and not any(
        a.confidence >= rules.OVERCONF and not a.success for a in rated)


def _intervention_mode(cls):
    return rules.ERROR_INTERVENTION_MODE[cls]


def _support_for(comp, gate):
    """Поддержка снижается по мере доказательств (§27): чем больше успехов, тем меньше помощи."""
    if gate == "independent":
        return "S4"
    ok = sum(1 for a in comp.attempts if a.success and a.q >= rules.Q_MIN)
    if ok == 0:
        return "S1"
    if ok < 3:
        return "S2"
    return "S3"


def plan(defs, state, minutes=None, fatigue=None):
    acts = candidates(defs, state)
    notes = []
    if fatigue is not None and fatigue >= rules.FATIGUE_HIGH:
        acts = [a for a in acts if a.kind in rules.LOW_LOAD_ACTIONS]
        notes.append(f"усталость {fatigue}/5: только короткие проверки, без нового материала")
    if minutes is None:
        minutes = defs.profile.get("session_minutes", 45)
    chosen, left = [], minutes
    for a in acts:
        if a.minutes <= left:
            chosen.append(a)
            left -= a.minutes
    return chosen, acts, notes


def debt(defs, state):
    """Долг обучения (§52): что числится знанием, но не доказано."""
    out = []
    comps = state.comps
    for c in comps.values():
        spec = c.spec
        unv = unverified_gates(c)
        if unv:
            out.append(("unverified", c.id, "не подтверждено независимо: "
                        + ", ".join(rules.GATE_TITLES[g] for g in unv)))
        if c.status in ("working", "strong", "mastered", "unstable"):
            bad = [r for r in spec.get("requires", [])
                   if comps[r].status in ("weak", "unknown", "regressing", "blocked")]
            if bad:
                out.append(("weak_foundation", c.id, "слабые предпосылки: " + ", ".join(
                    f"{r} ({comps[r].status})" for r in bad)))
        if c.risk > 0:
            out.append(("overdue_review", c.id, f"просрочена проверка памяти: срок {c.due}"))
        if "transfer" in c.required and c.gates["application"].satisfied \
                and not c.gates["transfer"].satisfied:
            out.append(("insufficient_transfer", c.id, "применение есть, переноса нет"))
        if c.status == "unknown" and spec.get("critical"):
            out.append(("unknown_critical", c.id, c.reason))
        study = [a for a in c.attempts if a.mode not in ("assessment", "review")]
        verified = [a for a in c.attempts if a.q >= rules.Q_VERIFIED]
        last_v = verified[-1].date if verified else None
        since = [a for a in study if last_v is None or a.date > last_v]
        if len(since) >= rules.MISSING_ASSESSMENT_STUDY and \
                (state.today - since[0].date).days >= rules.MISSING_ASSESSMENT_DAYS:
            out.append(("missing_assessment", c.id,
                        f"{len(since)} учебных попыток с {since[0].date} без независимой проверки"))
        bank = {it["gate"] for it in list(defs.items.values()) + list(defs.templates.values())
                if it["competency"] == c.id}
        holes = [g for g in c.required if g not in ("retention", "project", "independent", "design") and g not in bank]
        if holes:
            out.append(("missing_items", c.id, "в банке нет задач на: "
                        + ", ".join(rules.GATE_TITLES[g] for g in holes)))
    for e in state.errors.values():
        if e["recurring"] and e["status"] != "closed":
            out.append(("repeated_misconception", e["competency"], f"{e['id']}: рецидив — {e['what']}"))
        if e["status"] == "wontfix":
            out.append(("wontfix_error", e["competency"], f"{e['id']}: оставлена — {e['reason'] or 'без причины'}"))
    return sorted(out, key=lambda t: (t[0], t[1]))
