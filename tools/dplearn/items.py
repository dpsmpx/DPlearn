"""Параметрические задачи и автоматическая проверка ответа (§23 постановки).

Шаблон — сюжет, параметры и формула ответа. Вариант `шаблон#N` строится
детерминированно из N: тот же N — та же задача, новый N — свежая задача
того же принципа. Ключ не хранится и не печатается до ответа: его
вычисляет проверка (D-07, проверяющий `auto`).

Формулы — подмножество Python: числа, имена параметров, + - * / **,
унарный минус, сравнения и вызовы round/min/max/abs. Остальное — ошибка,
а не eval.
"""
import ast
import random

from . import rules
from .store import DataError

_BIN = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
        ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
        ast.Pow: lambda a, b: a ** b}
_CMP = {ast.Lt: lambda a, b: a < b, ast.LtE: lambda a, b: a <= b,
        ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a >= b,
        ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b}
_FUN = {"round": round, "min": min, "max": max, "abs": abs}


def safe_eval(expr, env):
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        raise DataError(f"формула «{expr}»: {e.msg}") from None

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.Name):
            if n.id not in env:
                raise DataError(f"формула «{expr}»: неизвестное имя {n.id}")
            return env[n.id]
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            return _BIN[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in _CMP:
            return _CMP[type(n.ops[0])](ev(n.left), ev(n.comparators[0]))
        if isinstance(n, ast.BoolOp):
            vals = [ev(v) for v in n.values]
            return all(vals) if isinstance(n.op, ast.And) else any(vals)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUN and not n.keywords:
            return _FUN[n.func.id](*[ev(a) for a in n.args])
        raise DataError(f"формула «{expr}»: недопустимая конструкция {type(n).__name__}")

    return ev(tree)


def _choose(tpl, seed):
    """Параметры варианта: детерминированно по (шаблон, seed), с ограничением."""
    rng = random.Random(f"{tpl['id']}#{seed}")
    names = sorted(tpl["params"])
    for _ in range(200):
        env = {n: rng.choice(tpl["params"][n]) for n in names}
        for k in sorted(tpl.get("derived", {})):
            env[k] = safe_eval(tpl["derived"][k], env)
        if not tpl.get("constraint") or safe_eval(tpl["constraint"], env):
            return env
    raise DataError(f"шаблон {tpl['id']}: ограничение не выполняется за 200 попыток")


def _fmt(v):
    if isinstance(v, float):
        s = f"{v:.6g}"
        return s.replace(".", ",")
    return str(v)


def render(tpl, seed):
    env = _choose(tpl, seed)
    text = tpl["text"].format_map({k: _fmt(v) for k, v in env.items()})
    key = safe_eval(tpl["answer"], env)
    return text, key


def split_item(item_id):
    if "#" not in item_id:
        return item_id, None
    t, s = item_id.split("#", 1)
    try:
        return t, int(s)
    except ValueError:
        raise DataError(f"вариант «{item_id}»: после # — номер") from None


def fresh_seed(tpl_id, exposure):
    n = 1
    while exposure.get(f"{tpl_id}#{n}", "new") != "new":
        n += 1
    return n


def parse_number(s):
    s = str(s).strip().replace(",", ".").replace(" ", "")
    pct = s.endswith("%")
    if pct:
        s = s[:-1]
    try:
        v = float(s)
    except ValueError:
        raise DataError(f"ответ «{s}» — не число") from None
    return v / 100 if pct else v


def lookup(defs, item_id):
    tpl_id, seed = split_item(item_id)
    if seed is not None:
        tpl = defs.templates.get(tpl_id)
        if not tpl:
            raise DataError(f"нет шаблона {tpl_id}")
        text, key = render(tpl, seed)
        return tpl, text, key
    it = defs.items.get(item_id)
    if not it:
        raise DataError(f"нет задачи {item_id}")
    return it, it["text"], it.get("answer")


def grade(defs, item_id, answer):
    """(успех, ключ) — для числовых и с выбором; свободный ответ — DataError."""
    spec, _, key = lookup(defs, item_id)
    fmt = spec["format"]
    if fmt == "numeric":
        if key is None:
            raise DataError(f"{item_id}: нет ответа для автоматической проверки")
        key_v = float(key) if not isinstance(key, str) else parse_number(key)
        got = parse_number(answer)
        tol = float(spec.get("tolerance", 0))
        return abs(got - key_v) <= tol + 1e-12, key_v
    if fmt == "choice":
        if key is None:
            raise DataError(f"{item_id}: нет ответа для автоматической проверки")
        return str(answer).strip().lower() == str(key).strip().lower(), key
    raise DataError(f"{item_id}: формат {fmt} проверяет Examiner по рубрике, не auto")


def check_bank(defs):
    """Самопроверка банка: каждый шаблон строит варианты и считает ответ."""
    problems = []
    for tid, tpl in sorted(defs.templates.items()):
        try:
            keys = set()
            for seed in range(1, 6):
                _, key = render(tpl, seed)
                if not isinstance(key, (int, float)):
                    problems.append(f"шаблон {tid}: ответ не число")
                    break
                keys.add(round(key, 9))
            if len(keys) < 2:
                problems.append(f"шаблон {tid}: пять вариантов дают один ответ — параметры не меняют задачу")
        except DataError as e:
            problems.append(f"шаблон {tid}: {e}")
        except (ZeroDivisionError, OverflowError, KeyError, ValueError, IndexError) as e:
            problems.append(f"шаблон {tid}: {type(e).__name__}: {e}")
    for iid, it in sorted(defs.items.items()):
        if it["format"] in ("numeric", "choice") and "answer" not in it:
            problems.append(f"задача {iid}: формат {it['format']} без ответа — auto проверить не сможет")
        if it["format"] in ("free", "code", "task") and "rubric" not in it:
            problems.append(f"задача {iid}: свободный ответ без рубрики — Examiner не сможет оценить")
    for store in (defs.items, defs.templates):
        for iid, it in store.items():
            if it["gate"] not in rules.GATES:
                problems.append(f"задача {iid}: неизвестные ворота {it['gate']}")
    return problems
