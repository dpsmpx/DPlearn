"""Правила системы: уровни, ворота, пороги, веса.

Все числа системы живут только здесь: документы объясняют их и ссылаются
сюда, но не повторяют значения (D-03). Изменение любого числа — новая
версия системы: строка в docs/CHANGELOG.md с ожидаемым эффектом и
способом проверки (D-12). Смена смысла правила — ещё и запись в
docs/direction/DECISIONS.md.

Все пороги — гипотезы v0.1, а не доказанные значения (docs/EVIDENCE.md,
раздел «Гипотезы системы»): первый аудит системы сверяет их с данными.
"""

SYSTEM_VERSION = "0.1.0"

# ---- Уровни компетентности (docs/COMPETENCY_MODEL.md) ----

LEVELS = {
    0: "незнакомо",
    1: "узнавание",
    2: "воспроизведение",
    3: "применение",
    4: "самостоятельное решение",
    5: "перенос",
    6: "экспертное использование",
}

# Ворота — виды доказательств. Уровень L достигнут, когда выполнены все
# ворота с GATE_LEVEL <= L. Удержание (retention) и проект (project) уровня
# не дают: это условия статуса mastered.
GATE_LEVEL = {
    "knowledge": 1,
    "recall": 2,
    "application": 3,
    "error_detection": 3,
    "independent": 3,
    "novel": 4,
    "transfer": 5,
    "design": 6,
}
GATES = tuple(GATE_LEVEL) + ("retention", "project")

GATE_TITLES = {
    "knowledge": "понимание понятий",
    "recall": "воспроизведение без подсказок",
    "application": "стандартное применение",
    "error_detection": "поиск ошибок",
    "independent": "самостоятельное выполнение",
    "novel": "новая задача",
    "transfer": "перенос",
    "design": "проектирование и критика",
    "retention": "отложенное удержание",
    "project": "практический проект",
}

# Удержание обязательно для mastered начиная с этого требуемого уровня.
RETENTION_FROM_LEVEL = 2

# ---- Режимы (docs/LEARNING_LOOP.md, «Режимы») ----

MODES = (
    "learn", "retrieve", "practice", "apply", "explain", "debug",
    "transfer", "review", "challenge", "assessment", "project",
)

# Какой режим закрывает какие ворота: план выбирает режим по первым
# незакрытым воротам.
GATE_MODE = {
    "knowledge": "learn",
    "recall": "retrieve",
    "application": "practice",
    "error_detection": "debug",
    "independent": "apply",
    "novel": "challenge",
    "transfer": "transfer",
    "design": "project",
    "retention": "review",
    "project": "project",
}

# ---- Качество доказательства (docs/ASSESSMENT.md, «Качество доказательства») ----
#
# evidence_quality = 100 × независимость проверяющего × свежесть задачи ×
# самостоятельность. Три множителя, а не формула с десятком весов: каждый
# виден в `dpl explain`.

# Уровни поддержки (§27 постановки).
SUPPORT = {
    "S0": ("полное ведение", 0.1),
    "S1": ("частичное ведение", 0.3),
    "S2": ("минимальная подсказка", 0.6),
    "S3": ("без подсказок", 1.0),
    "S4": ("самостоятельное выполнение", 1.0),
}

# Кто оценил попытку (D-07).
GRADERS = {
    "self": ("самооценка", 0.3),
    "ai_same": ("ИИ в том же контексте, что учил", 0.5),
    "ai_fresh": ("ИИ в чистом контексте, по рубрике", 0.8),
    "ai_other": ("другая модель в чистом контексте", 0.85),
    "auto": ("детерминированная проверка: ключ, тесты", 1.0),
    "human": ("человек по рубрике", 1.0),
    "external": ("внешний результат: экзамен, прод, заказчик", 1.0),
}

# Свежесть задачи для учащегося на момент попытки (§24 постановки).
# new — не встречалась; used — уже решалась (с разбором ответа);
# seen — решение показано до самостоятельной попытки.
FRESHNESS = {"new": 1.0, "used": 0.5, "seen": 0.3}
EXPOSURE_ORDER = ("new", "used", "seen")

# Для этих ворот свежесть считается по шаблону задачи, а не по варианту:
# другой набор чисел в знакомом сюжете — не новая задача и не перенос.
TEMPLATE_FRESH_GATES = ("novel", "transfer", "design")

Q_MIN = 50        # доказательство засчитывается в ворота
Q_VERIFIED = 80   # доказательство независимое (independently_verified)

PASS_PERF = 80    # попытка успешна при performance >= PASS_PERF
WEAK_PERF = 60    # средняя по последним попыткам ниже — статус weak
WEAK_WINDOW = 3   # сколько последних засчитанных попыток смотреть

# «Одного успешного результата недостаточно» (§15): для критичных
# компетенций нужно столько успехов на разных задачах в разные дни.
K_SUCCESS = {"critical": 2, "normal": 1}

# Сколько успехов подряд после провала снимает нестабильность ворот.
UNSTABLE_CLEAR = 2

# ---- Память (docs/MEMORY.md) ----

# Задержки отложенных проверок, обязательные для mastered (дни от
# последнего касания компетенции до проверки).
RETENTION_DELAYS = {"critical": (7, 21), "normal": (7,)}

INTERVAL_START = 2.0     # первый интервал после первого засчитанного успеха
INTERVAL_GROW = 2.5      # успех с уверенностью >= CONF_SURE
INTERVAL_GROW_UNSURE = 1.8
INTERVAL_SHRINK = 0.4    # провал отложенной проверки
INTERVAL_MIN = 1.0
INTERVAL_MAX = 180.0
GROW_WHEN_DELAY = 0.8    # интервал растёт, если задержка >= 0.8 интервала
CONF_SURE = 60

# Отложенной считается попытка не раньше чем через столько дней после
# прошлого касания: в тот же день — это ещё не память.
DELAYED_MIN_DAYS = 2

# Какие ворота годятся для отложенной проверки: узнавание через неделю —
# слабое свидетельство памяти, нужен хотя бы вывод из памяти.
RETENTION_PROBE_GATES = (
    "recall", "application", "error_detection", "independent", "novel", "transfer",
)

# Успех зависимой компетенции на этих воротах освежает срок оценки её
# прямых предпосылок (но не открывает их ворота): решённая задача на
# Байеса — свидетельство, что доли и проценты не забыты. Гипотеза v0.1.
IMPLIED_GATES = ("application", "independent", "novel", "transfer", "project")

# Оценка устаревает: без засчитанных попыток дольше
# max(STALE_MIN_DAYS, STALE_FACTOR × интервал) — статус unknown (§18).
STALE_MIN_DAYS = 30
STALE_FACTOR = 3.0

# ---- Метапознание (docs/METRICS.md, «Калибровка») ----

OVERCONF = 80   # уверенность >= OVERCONF и провал — сигнал самоуверенности
UNDERCONF = 40  # уверенность <= UNDERCONF и успех — сигнал недооценки
CALIBRATION_WINDOW_DAYS = 30
CALIBRATE_TRIGGER = 2  # столько сигналов самоуверенности за окно — действие calibrate
CALIBRATE_CLEAR = 3    # столько оценённых попыток после последнего сигнала без нового — снято

# ---- Ошибки (docs/ERRORS.md) ----

ERROR_CLASSES = {
    "knowledge_gap": "пробел в знании",
    "misconception": "ошибочное представление",
    "procedural": "ошибка процедуры",
    "reasoning": "ошибка рассуждения",
    "attention": "невнимательность",
    "memory": "забывание",
    "transfer": "провал переноса",
    "overconfidence": "самоуверенность",
    "underconfidence": "недооценка себя",
    "strategy": "неверная стратегия",
}
ERROR_STATUSES = ("open", "diagnosed", "closed", "wontfix")
# Режим интервенции по классу ошибки (docs/ERRORS.md, «Класс → интервенция»).
ERROR_INTERVENTION_MODE = {
    "knowledge_gap": "learn", "misconception": "debug", "procedural": "practice",
    "reasoning": "explain", "attention": "practice", "memory": "retrieve",
    "transfer": "transfer", "overconfidence": "challenge", "underconfidence": "challenge",
    "strategy": "practice",
}
RECUR_DAYS = 30  # та же ошибка снова за столько дней после закрытия — рецидив

# ---- План (docs/LEARNING_LOOP.md, «Выбор следующего шага») ----

# База приоритета по виду действия. Порядок важнее чисел: замкнуть начатое
# (повторная проверка, диагностика) — раньше нового.
ACTION_BASE = {
    "retest": 90,
    "diagnose": 85,
    "foundation": 80,
    "intervene": 80,
    "review": 70,
    "calibrate": 65,
    "verify": 60,
    "baseline": 55,
    "learn": 50,
    "start": 40,
}
ACTION_MINUTES = {
    "retest": 10,
    "diagnose": 15,
    "foundation": 25,
    "intervene": 25,
    "review": 8,
    "calibrate": 10,
    "verify": 15,
    "baseline": 15,
    "learn": 25,
    "start": 25,
}
# Под усталостью остаются только короткие действия, замыкающие начатое.
LOW_LOAD_ACTIONS = ("review", "retest")
FATIGUE_HIGH = 4     # самооценка усталости 1..5
WIP_LIMIT = 3        # компетенций в работе одновременно
CRITICAL_BOOST = 1.5
DEPENDENT_BOOST = 0.25  # за каждую зависимую компетенцию целей
REVIEW_URGENCY_CAP = 2.0

# ---- Здоровье системы (docs/METRICS.md, «Состояние системы») ----

ADMIN_SHARE_TARGET = 0.10
ADMIN_SHARE_ALARM = 0.15
GRADER_FALSE_PASS_MAX = 0.10
MISSING_ASSESSMENT_DAYS = 7  # учимся без независимой проверки дольше — долг
MISSING_ASSESSMENT_STUDY = 3

# ---- Справочники данных ----

LAYERS = ("knowledge", "skill")
KTYPES = (
    "fact", "concept", "model", "procedure", "heuristic",
    "mental_model", "skill", "judgement", "strategy",
)
ITEM_FORMATS = ("numeric", "choice", "free", "code", "task")
CLAIM_STATUSES = ("unverified", "single_source", "verified", "disputed", "refuted")
STATUSES = (
    "mastered", "strong", "working", "weak",
    "unknown", "unstable", "regressing", "blocked",
)
# Ручная поправка статуса — только вниз (D-01): человек может сказать
# «не знаю» или «плохо», но не «освоено».
OVERRIDE_STATUSES = ("unknown", "weak", "blocked")
