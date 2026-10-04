"""Состояние компетенций — вычисляется из событий, а не хранится (D-01).

Один вход: derive(defs, events, today). Те же события, те же правила и та
же дата дают то же состояние байт в байт: его можно пересчитать с новыми
правилами и сравнить версии системы (D-12). Ручной статус «освоено» не
существует: статус — следствие доказательств.
"""
import datetime as dt
from dataclasses import dataclass, field

from . import rules
from .store import parse_date


@dataclass
class Attempt:
    id: str
    date: dt.date
    competency: str
    item: str
    template: str
    mode: str
    gate: str
    support: str
    grader: str
    performance: int
    success: bool
    confidence: object
    time_s: object
    hints: int
    fresh: str
    q: int
    delay: object
    closes: list
    session: object
    probe: bool = False  # отложенная проверка ранее показанных ворот
    grader_eff: str = ""  # проверяющий после понижения за пропущенные подложенные ошибки


@dataclass
class Gate:
    gate: str
    need: int
    count: int = 0
    satisfied: bool = False
    verified: bool = False
    last: object = None        # True / False / None — исход последней засчитанной попытки
    unstable: bool = False
    next_delay: object = None  # для retention: какая задержка ещё нужна
    evidence: list = field(default_factory=list)


@dataclass
class Comp:
    id: str
    spec: dict
    attempts: list = field(default_factory=list)
    gates: dict = field(default_factory=dict)
    required: list = field(default_factory=list)
    level: object = None
    verified_level: object = None
    status: str = "unknown"
    reason: str = ""
    interval: object = None
    last_touch: object = None
    last_evidence: object = None
    due: object = None
    risk: float = 0.0
    open_errors: list = field(default_factory=list)
    blocked_by: list = field(default_factory=list)
    override: object = None
    shown: set = field(default_factory=set)  # ворота, где уже был засчитанный успех


@dataclass
class State:
    today: dt.date
    comps: dict
    errors: dict
    sessions: list
    probes: list
    calibration: dict
    exposure: dict
    attempts: list


def template_of(item):
    return item.split("#", 1)[0]


def _crit(spec):
    return "critical" if spec.get("critical") else "normal"


def required_gates(spec):
    lvl = spec["required_level"]
    gates = [g for g, l in rules.GATE_LEVEL.items() if l <= lvl]
    if lvl >= rules.RETENTION_FROM_LEVEL:
        gates.append("retention")
    if spec.get("needs_project"):
        gates.append("project")
    return gates


def quality(grader, fresh, support):
    return round(100 * rules.GRADERS[grader][1] * rules.FRESHNESS[fresh] * rules.SUPPORT[support][1])


def _bump(exposure, key, kind):
    cur = exposure.get(key, "new")
    if rules.EXPOSURE_ORDER.index(kind) > rules.EXPOSURE_ORDER.index(cur):
        exposure[key] = kind


def eval_gate(attempts, gate, k):
    g = Gate(gate, k)
    seq = [a for a in attempts if a.gate == gate and a.q >= rules.Q_MIN]
    if not seq:
        return g
    succ = [a for a in seq if a.success]
    items = {a.item for a in succ}
    days = {a.date for a in succ}
    g.count = min(len(items), len(days)) if k > 1 else len(items)
    g.last = seq[-1].success
    g.satisfied = len(items) >= k and len(days) >= min(k, 2) and g.last
    g.verified = g.satisfied and any(a.q >= rules.Q_VERIFIED for a in succ)
    g.evidence = [a.id for a in succ]
    fails = [i for i, a in enumerate(seq) if not a.success]
    if fails:
        f = fails[-1]
        if any(a.success for a in seq[:f]):
            after = {a.date for a in seq[f + 1:] if a.success}
            g.unstable = len(after) < rules.UNSTABLE_CLEAR
    return g


def eval_retention(attempts, crit):
    need = sorted(rules.RETENTION_DELAYS[crit])
    g = Gate("retention", len(need))
    delayed = [a for a in attempts if a.probe]
    if not delayed:
        g.next_delay = need[0]
        return g
    succ = [a for a in delayed if a.success]
    used = []
    for n in need:
        cand = [a for a in succ if a.delay >= n and a not in used]
        if not cand:
            g.next_delay = n
            break
        used.append(min(cand, key=lambda a: a.delay))
    g.count = len(used)
    g.last = delayed[-1].success
    g.satisfied = len(used) == len(need) and g.last
    g.verified = g.satisfied and any(a.q >= rules.Q_VERIFIED for a in used)
    g.evidence = [a.id for a in used]
    fails = [i for i, a in enumerate(delayed) if not a.success]
    if fails and any(a.success for a in delayed[:fails[-1]]):
        g.unstable = not any(a.success for a in delayed[fails[-1] + 1:])
    return g


def evaluate_gates(spec, attempts):
    crit = _crit(spec)
    k = rules.K_SUCCESS[crit]
    gates = {}
    for gate in rules.GATE_LEVEL:
        gates[gate] = eval_gate(attempts, gate, k)
    gates["retention"] = eval_retention(attempts, crit)
    gates["project"] = eval_gate(attempts, "project", k)
    pg = gates["project"]
    # проект засчитывается только с внешним или автоматическим критерием
    proj = [a for a in attempts if a.gate == "project" and a.success and a.q >= rules.Q_VERIFIED]
    pg.satisfied = pg.satisfied and len({a.item for a in proj}) >= k
    pg.verified = pg.satisfied
    return gates


def level_of(gates, key):
    lvl = 0
    for L in range(1, 7):
        if all(getattr(gates[g], key) for g, l in rules.GATE_LEVEL.items() if l <= L):
            lvl = L
        else:
            break
    return lvl


def _peak_before(spec, attempts, idx):
    """Была ли компетенция strong или выше до попытки №idx."""
    gates = evaluate_gates(spec, attempts[:idx])
    req = [g for g in required_gates(spec) if g not in ("retention", "project")]
    return all(gates[g].verified for g in req) or gates["retention"].satisfied


def derive(defs, events, today):
    comps = {cid: Comp(cid, spec) for cid, spec in sorted(defs.competencies.items())}
    exposure = {}
    errors = {}
    sessions = []
    probes = []
    probe_stats = {}  # (grader, model) -> [подложено, поймано]
    all_attempts = []
    ordered = sorted(enumerate(events), key=lambda p: (p[1]["date"], p[0]))
    for _, ev in ordered:
        t = ev["type"]
        date = parse_date(ev["date"])
        if date > today:
            continue
        if t == "session":
            sessions.append(dict(ev))
        elif t == "grader_probe":
            probes.append(dict(ev))
            st = probe_stats.setdefault((ev["grader"], ev.get("grader_model", "")), [0, 0])
            st[0] += 1
            st[1] += 1 if ev["caught"] else 0
        elif t == "exposure":
            _bump(exposure, ev["item"], ev["kind"])
            _bump(exposure, template_of(ev["item"]), ev["kind"])
            c = comps.get(ev.get("competency"))
            if c:
                c.last_touch = date
        elif t == "override":
            c = comps.get(ev["competency"])
            if c:
                c.override = (date, ev["status"], ev["reason"])
        elif t == "error":
            _add_error(errors, ev, date)
        elif t == "error_update":
            _update_error(errors, ev, date)
        elif t == "attempt":
            c = comps.get(ev["competency"])
            if not c:
                continue
            a = _make_attempt(ev, date, c, exposure, probe_stats)
            c.attempts.append(a)
            all_attempts.append(a)
            _retention_step(c, a)
            c.last_touch = date
            if a.q >= rules.Q_MIN:
                c.last_evidence = date
                if a.success:
                    c.shown.add(a.gate)
                    if a.gate in rules.IMPLIED_GATES:
                        _imply(comps, c, date)
            for e in errors.values():
                if (e["status"] == "diagnosed" and e["diagnosed_on"] and date >= e["diagnosed_on"]
                        and a.mode not in ("assessment", "review")
                        and a.competency in (e["competency"], e["root"])):
                    e["practiced"] = True
            _bump(exposure, a.item, "used")
            _bump(exposure, a.template, "used")
            for eid in a.closes:
                _close_error(errors, eid, a)

    for c in comps.values():
        _finish(c, today, errors)
    first = {cid: c.status for cid, c in comps.items()}
    for c in comps.values():
        _block(c, errors, first, comps)
    calib = calibration(all_attempts, today)
    return State(today, comps, errors, sessions, probes, calib, exposure, all_attempts)


def effective_grader(grader, model, probe_stats):
    """ИИ-проверяющий, который пропускает подложенные ошибки чаще порога,
    считается проверяющим того же контекста (D-16), пока снова не ловит."""
    if grader not in ("ai_fresh", "ai_other"):
        return grader
    st = probe_stats.get((grader, model or ""))
    if st is None:  # для этой модели проверок не было — по всем моделям этого вида
        rows = [v for (g, _), v in probe_stats.items() if g == grader]
        st = [sum(r[0] for r in rows), sum(r[1] for r in rows)] if rows else None
    if st and st[0] and (st[0] - st[1]) / st[0] > rules.GRADER_FALSE_PASS_MAX:
        return "ai_same"
    return grader


def _make_attempt(ev, date, c, exposure, probe_stats):
    item = ev["item"]
    tpl = template_of(item)
    gate = ev["gate"]
    key = tpl if gate in rules.TEMPLATE_FRESH_GATES else item
    fresh = exposure.get(key, "new")
    perf = ev["performance"]
    delay = (date - c.last_touch).days if c.last_touch else None
    grader_eff = effective_grader(ev["grader"], ev.get("grader_model"), probe_stats)
    q = quality(grader_eff, fresh, ev["support"])
    probe = (q >= rules.Q_MIN and delay is not None and delay >= rules.DELAYED_MIN_DAYS
             and gate in rules.RETENTION_PROBE_GATES and gate in c.shown)
    return Attempt(
        id=ev.get("id", ev.get("_where", "?")), date=date, competency=c.id,
        item=item, template=tpl, mode=ev["mode"], gate=gate,
        support=ev["support"], grader=ev["grader"], performance=perf,
        success=perf >= rules.PASS_PERF, confidence=ev.get("confidence"),
        time_s=ev.get("time_s"), hints=ev.get("hints", 0), fresh=fresh,
        q=q, delay=delay, closes=list(ev.get("closes", [])),
        session=ev.get("session"), probe=probe, grader_eff=grader_eff,
    )


def _imply(comps, c, date):
    """Успешное применение зависимой — свидетельство использования прямых
    предпосылок: освежает срок их оценки, но не открывает их ворота."""
    for r in c.spec.get("requires", []):
        p = comps.get(r)
        if p and p.last_evidence and date > p.last_evidence:
            p.last_evidence = date


def _retention_step(c, a):
    if a.q < rules.Q_MIN:
        return
    if c.interval is None:
        if a.success:
            c.interval = rules.INTERVAL_START
        return
    if not a.probe:
        return
    if a.success:
        if a.delay >= rules.GROW_WHEN_DELAY * c.interval:
            sure = a.confidence is not None and a.confidence >= rules.CONF_SURE
            grow = rules.INTERVAL_GROW if sure else rules.INTERVAL_GROW_UNSURE
            c.interval = min(rules.INTERVAL_MAX, max(c.interval, a.delay) * grow)
    else:
        c.interval = max(rules.INTERVAL_MIN, c.interval * rules.INTERVAL_SHRINK)


def _add_error(errors, ev, date):
    e = {
        "id": ev["id"], "competency": ev["competency"], "class": ev["class"],
        "what": ev["what"], "why": ev.get("why", ""), "premise": ev.get("premise", ""),
        "root": ev.get("root", ""), "intervention": ev.get("intervention", ""),
        "retest": ev.get("retest", ""), "attempt": ev.get("attempt", ""),
        "systematic": bool(ev.get("systematic", False)), "created": date,
        "closed": None, "closed_by": None, "retests": 0, "recurring": False,
        "reason": "", "diagnosed_on": None, "practiced": False,
    }
    for old in errors.values():
        if (old["competency"] == e["competency"] and old["class"] == e["class"]
                and old["closed"] and (date - old["closed"]).days <= rules.RECUR_DAYS):
            e["recurring"] = True
            e["systematic"] = True
    e["status"] = "diagnosed" if e["root"] and e["intervention"] else "open"
    if e["status"] == "diagnosed":
        e["diagnosed_on"] = date
    errors[e["id"]] = e


def _update_error(errors, ev, date):
    e = errors.get(ev["error"])
    if not e or e["status"] == "closed":
        return
    for k in ("class", "why", "premise", "root", "intervention", "retest", "reason"):
        if k in ev:
            e[k] = ev[k]
    if "systematic" in ev:
        e["systematic"] = ev["systematic"]
    if "status" in ev:
        e["status"] = ev["status"]
    if e["status"] == "open" and e["root"] and e["intervention"]:
        e["status"] = "diagnosed"
    if e["status"] == "diagnosed" and not e["diagnosed_on"]:
        e["diagnosed_on"] = date


def _close_error(errors, eid, a):
    e = errors.get(eid)
    if not e or e["status"] in ("closed", "wontfix"):
        return
    e["retests"] += 1
    # закрывает только успех на свежей задаче той же компетенции после ошибки (§17, §54)
    if (a.success and a.q >= rules.Q_MIN and a.fresh == "new"
            and a.competency == e["competency"] and a.date >= e["created"]):
        e["status"] = "closed"
        e["closed"] = a.date
        e["closed_by"] = a.id


def _finish(c, today, errors):
    spec = c.spec
    c.required = required_gates(spec)
    c.gates = evaluate_gates(spec, c.attempts)
    qual = [a for a in c.attempts if a.q >= rules.Q_MIN]
    c.level = level_of(c.gates, "satisfied") if qual else None
    c.verified_level = level_of(c.gates, "verified") if qual else None
    c.open_errors = sorted(e["id"] for e in errors.values()
                           if e["competency"] == c.id and e["status"] in ("open", "diagnosed"))

    # срок проверки памяти — только у того, что есть что помнить (уровень ≥ 1)
    if c.interval is not None and c.last_touch is not None and c.level:
        wait = c.interval
        ret = c.gates["retention"]
        others = [g for g in c.required if g not in ("retention", "project")]
        if "retention" in c.required and not ret.satisfied and ret.next_delay \
                and all(c.gates[g].verified for g in others):
            wait = max(wait, ret.next_delay)
        c.due = c.last_touch + dt.timedelta(days=round(wait))
        if today > c.due:
            c.risk = round((today - c.due).days / max(c.interval, 1.0), 2)

    c.status, c.reason = _status(c, today)


def _status(c, today):
    spec = c.spec
    qual = [a for a in c.attempts if a.q >= rules.Q_MIN]
    last_att = c.attempts[-1].date if c.attempts else None
    if c.override and (last_att is None or c.override[0] >= last_att):
        return c.override[1], f"ручная поправка {c.override[0]}: {c.override[2]}"
    if not qual:
        if c.attempts:
            return "unknown", "есть попытки, но ни одна не засчитана: качество доказательства ниже порога"
        return "unknown", "доказательств нет"
    horizon = max(rules.STALE_MIN_DAYS, rules.STALE_FACTOR * (c.interval or 0))
    idle = (today - c.last_evidence).days
    if idle > horizon:
        return "unknown", f"оценка устарела: {idle} дн. без засчитанной проверки (порог {round(horizon)})"
    delayed = [i for i, a in enumerate(c.attempts) if a.probe]
    if delayed:
        i = delayed[-1]
        if not c.attempts[i].success and _peak_before(spec, c.attempts, i):
            return "regressing", f"провал отложенной проверки {c.attempts[i].date} после достигнутого уровня"
    shaky = [g for g in c.required if c.gates[g].unstable]
    if shaky:
        return "unstable", "успех и провал вперемешку: " + ", ".join(rules.GATE_TITLES[g] for g in shaky)
    missing = [g for g in c.required if not c.gates[g].verified]
    if not missing and not c.open_errors:
        return "mastered", "все ворота DoD подтверждены независимо, открытых ошибок нет"
    core_missing = [g for g in missing if g not in ("retention", "project")]
    if not core_missing and not c.open_errors:
        rest = ", ".join(rules.GATE_TITLES[g] for g in missing)
        return "strong", f"не хватает: {rest}"
    recent = qual[-rules.WEAK_WINDOW:]
    mean = sum(a.performance for a in recent) / len(recent)
    if mean < rules.WEAK_PERF:
        return "weak", f"средний результат последних {len(recent)} засчитанных попыток — {round(mean)}"
    if c.open_errors:
        return "working", "открытые ошибки: " + ", ".join(c.open_errors)
    return "working", "не хватает: " + ", ".join(rules.GATE_TITLES[g] for g in core_missing)


def _block(c, errors, first, comps):
    for e in errors.values():
        if e["competency"] != c.id or e["status"] not in ("open", "diagnosed"):
            continue
        r = e["root"]
        if r and r != c.id and r in comps and first.get(r) not in ("strong", "mastered"):
            c.blocked_by.append(r)
    if c.blocked_by and c.status not in ("unknown",) and not (c.override and c.status == c.override[1]):
        c.blocked_by = sorted(set(c.blocked_by))
        c.status = "blocked"
        c.reason = "первопричина ошибки — в " + ", ".join(c.blocked_by) + "; сначала она"


def calibration(attempts, today):
    """Калибровка уверенности: Брайер, смещение, сигналы (§16, §30)."""
    def stats(sample):
        rated = [a for a in sample if a.confidence is not None]
        if not rated:
            return {"n": 0}
        brier = sum((a.confidence / 100 - (1 if a.success else 0)) ** 2 for a in rated) / len(rated)
        conf = sum(a.confidence for a in rated) / len(rated)
        acc = 100 * sum(1 for a in rated if a.success) / len(rated)
        return {"n": len(rated), "brier": round(brier, 3), "confidence": round(conf),
                "accuracy": round(acc), "bias": round(conf - acc)}

    window = today - dt.timedelta(days=rules.CALIBRATION_WINDOW_DAYS)
    recent = [a for a in attempts if a.date >= window]
    over = [a for a in attempts if a.confidence is not None
            and a.confidence >= rules.OVERCONF and not a.success]
    under = [a for a in attempts if a.confidence is not None
             and a.confidence <= rules.UNDERCONF and a.success]
    return {"all": stats(attempts), "recent": stats(recent),
            "overconfident": [a.id for a in over], "underconfident": [a.id for a in under],
            "overconfident_recent": [a.id for a in over if a.date >= window]}
