# I. Модель данных

Что хранится, где и в каком формате. Источник истины для полей —
`SCHEMAS` и `EVENT_SCHEMAS` в `tools/dplearn/store.py`; этот документ
объясняет смысл. Что каждое поле есть здесь, проверяет
`tools/check/run.sh` (`docs.schema`).

Главное правило (D-01): **хранится то, что произошло и что задумано;
всё, что можно вычислить, вычисляется.** Нет поля «текущий уровень», нет
файла метрик, нет таблицы статусов.

## Раскладка

```
DPlearn/
├── README.md  CLAUDE.md  TODO.md     точки входа
├── docs/                              как устроено (A–P), решения, аудиты
├── ROADMAP/ROADMAP.md                 MVP и версии
├── prompts/                           роли ИИ и контракт блока свидетельств
├── tools/dpl, tools/dplearn/          ядро
├── tools/check/                       проверки репозитория
├── tests/                             тесты ядра и сценарии-тесты системы
├── examples/pilot/                    полигон: пилотный домен
├── learner/                           данные автора
│   ├── profile.toml                   бюджет времени, ограничения
│   ├── goals.toml                     цели: способность + внешний критерий
│   ├── backlog.toml                   ручной бэклог: проекты, эксперименты, система
│   ├── domains/<домен>/map.toml       карта компетенций
│   ├── domains/<домен>/items.toml     банк задач и шаблонов
│   ├── projects/<id>.toml             проекты и этапы с внешним критерием
│   ├── experiments/<id>.toml          эксперименты: гипотеза, правило решения
│   ├── sources/claims.toml            реестр проверки фактов
│   ├── log/ГГГГ-ММ.jsonl              события — только дописываются
│   ├── reviews/weekly/ГГГГ-Wнн.md     недельные обзоры
│   └── audits/ГГГГ-ММ-ДД.md           аудиты системы
└── build/                             вычисленное: панель; не в git
```

### Раскладка постановки (§47) — что где

| Каталог постановки | Здесь | Почему так |
|---|---|---|
| `README` | `README.md` | вход |
| `goals/` | `learner/goals.toml` | целей единицы — один файл |
| `competencies/` | `learner/domains/<домен>/map.toml` | карта — по доменам, граф целиком в одном файле |
| `assessments/`, `exercises/` | `learner/domains/<домен>/items.toml` | одна задача служит и практике, и проверке; различие — в свежести и режиме попытки, а не в папке |
| `mistakes/` | события `error` в `learner/log/` | ошибка — событие с жизненным циклом; отдельный файл разошёлся бы с журналом |
| `reviews/` | `learner/reviews/weekly/` | обзоры — тексты решений человека |
| `projects/` | `learner/projects/` | как есть |
| `metrics/` | нет | метрики вычисляются (D-01); хранимые разошлись бы с событиями |
| `experiments/` | `learner/experiments/` | как есть |
| `sources/` | `learner/sources/claims.toml` | реестр фактов (§38) |
| `reports/` | `build/` и `learner/audits/` | панель пересчитывается; аудиты — тексты с датой |
| `prompts/` | `prompts/` | как есть |
| `system/` | `tools/`, `docs/`, `docs/direction/DECISIONS.md`, `docs/CHANGELOG.md` | код, правила и версии системы |

## Определения (TOML, пишет человек)

Общие правила: неизвестный ключ — ошибка; id — латиница в нижнем
регистре, цифры, «.», «_», «-» (D-15); строка `dpl:fill` в комментарии —
незаполненная заглушка, о ней напоминает проверка.

### `profile.toml` — `[profile]`

| Поле | Обяз. | Смысл |
|---|---|---|
| `name` | | имя профиля |
| `weekly_minutes` | да | недельный бюджет |
| `session_minutes` | да | длина обычной сессии — бюджет плана |
| `constraints` | | ограничения словами |
| `notes` | | заметки |

### `goals.toml` — `[[goal]]`

| Поле | Обяз. | Смысл |
|---|---|---|
| `id` | да | `G-NN` |
| `statement` | да | что смогу делать — глаголом, в рабочей ситуации |
| `why` | | зачем сейчас |
| `horizon` | | срок, `ГГГГ-ММ-ДД` |
| `evidence` | да | внешний критерий: что увидит другой человек или реальность |
| `competencies` | да | компетенции цели; их предпосылки система находит по графу |
| `priority` | | 1–5 |

### `domains/<домен>/map.toml` — `[domain]` и `[[competency]]`

`[domain]`: `id`, `title`, `description`. Поля компетенции и их смысл —
`docs/COMPETENCY_MODEL.md`, «Компетенция — узел графа»: `id`, `title`,
`description`, `layer`, `ktype`, `requires`, `difficulty`, `importance`,
`critical`, `required_level`, `needs_project`, `target_time_min`,
`misconceptions`, `related`.

### `domains/<домен>/items.toml` — `[[item]]` и `[[template]]`

| Поле | `item` | `template` | Смысл |
|---|---|---|---|
| `id` | да | да | без «#»: «#» отделяет вариант шаблона |
| `competency` | да | да | компетенция |
| `gate` | да | да | ворота (`rules.GATES`) |
| `format` | да | да, только `numeric` | `numeric`, `choice`, `free`, `code`, `task` |
| `text` | да | да | текст; в шаблоне — с `{параметрами}` |
| `answer` | для `numeric`, `choice` | да, формула | ключ; в шаблоне — выражение от параметров |
| `tolerance` | для `numeric` | да | допуск ответа |
| `rubric` | для `free`, `code`, `task` | | рубрика для Examiner |
| `params` | | да | параметр → список значений |
| `derived` | | | производная величина → формула (для текста) |
| `constraint` | | | условие на параметры |
| `context` | | | сюжет: для переноса — что за контекст |
| `source` | | | откуда задача |

### `projects/<id>.toml` — `[project]` и `[[milestone]]`

`[project]`: `id`, `title`, `goal`, `competencies`, `status` (`planned`,
`active`, `done`, `dropped`), `description`. `[[milestone]]`: `id`,
`title`, `criterion` — внешний критерий этапа, `competencies`. Этап
засчитывается попыткой на воротах `project` с `item` = id этапа.

### `backlog.toml` — `[[entry]]`

`id`, `kind` (`project`, `experiment`, `system`, `assessment`,
`learning`, `other`), `title`, `competency`, `priority` 1–5, `minutes`,
`status` (`open`, `done`, `dropped`), `why`. Только то, чего нет в
событиях (`docs/LEARNING_LOOP.md`, «Бэклог»).

### `experiments/<id>.toml` — `[experiment]`

`id`, `hypothesis`, `method_a`, `method_b`, `competencies_a`,
`competencies_b`, `metric`, `decision_rule` — заранее, до данных; `start`,
`end`, `status` (`draft`, `running`, `done`, `abandoned`), `result`.
Протокол — `docs/PROTOCOLS.md`, «Эксперимент».

### `sources/claims.toml` — `[[claim]]`

`id`, `text`, `source`, `status` (`unverified`, `single_source`,
`verified`, `disputed`, `refuted`), `confidence` 0–100, `critical`,
`checked`, `note`.

## События (JSONL, только дописываются)

Одна строка — одно событие JSON; файл — месяц по дате события. Общие поля:
`type`, `date` (`ГГГГ-ММ-ДД`), `id` (ставит `tools/dpl log`: `A-` попытка,
`E-` ошибка, `S-` сессия, `X-` показ, `G-` проверка проверяющего, `O-`
поправка, `U-` уточнение ошибки, `N-` заметка), `sys` — версия системы
(D-12).

### `attempt` — попытка

| Поле | Обяз. | Смысл |
|---|---|---|
| `competency` | да | компетенция |
| `item` | да | id задачи, вариант шаблона `шаблон#N` или id этапа проекта |
| `mode` | да | режим (§9): `learn` … `project` |
| `gate` | да | ворота, которые попытка доказывает |
| `support` | да | `S0`–`S4` — сколько помощи было на самом деле |
| `hints` | | число подсказок |
| `confidence` | | уверенность 0–100 **до** ответа |
| `method` | | метод, названный до решения |
| `predicted_difficulty` | | ожидаемая сложность 1–5 |
| `performance` | да | 0–100; успех — от `PASS_PERF` |
| `time_s` | | время, секунды |
| `grader` | да | `self`, `ai_same`, `ai_fresh`, `ai_other`, `auto`, `human`, `external` |
| `grader_model` | | имя модели или проверяющего |
| `session` | | id сессии |
| `errors` | | id ошибок, найденных в этой попытке |
| `closes` | | id ошибок, которые попытка проверяет повторно |
| `note` | | заметка: ось усложнения, «состязательная проверка» |

Вычисляется ядром, а не пишется: свежесть, задержка, качество,
отложенная ли это проверка.

### `exposure` — показ материала

`item` (урок `lesson.…` или задача), `competency`, `kind`: `seen` —
решение или разбор показаны до попытки; `used` — задача использована
иначе. `note`. Касание компетенции: обнуляет отсчёт задержки.

### `error` и `error_update` — ошибка

`error`: `id` (`E-NNNN`, обязателен — на него ссылаются), `competency`,
`attempt`, `class`, `what`, `why`, `systematic`, `premise`, `root`,
`intervention`, `retest`. `error_update`: `error` — какую уточняем,
`status` (`open`, `diagnosed`, `wontfix`), `class`, `why`, `systematic`,
`premise`, `root`, `intervention`, `retest`, `reason`. Закрытие — только
попыткой с `closes` (D-09). Подробно — `docs/ERRORS.md`.

### `session` — сессия

`session` (id, например `2026-10-05-a`), `minutes`, `admin_min` — минуты
на запись и администрирование, `fatigue_start`, `fatigue_end` 1–5,
`focus`, `note`.

### `grader_probe` — проверка проверяющего

`grader`, `grader_model`, `competency`, `seeded` — что подложено,
`caught` — поймал ли, `note`.

### `override` — ручная поправка вниз

`competency`, `status` (`unknown`, `weak`, `blocked`), `reason`
(обязательно). Действует до следующей попытки.

### `note` — заметка

`text`, `competency`. Поправки к прошлым записям, наблюдения.

## Что вычисляется

| Величина | Где вычисляется | Где видна |
|---|---|---|
| свежесть, задержка, качество попытки | `derive._make_attempt` | `tools/dpl explain` |
| ворота, уровень, подтверждённый уровень | `derive.evaluate_gates`, `level_of` | `status`, `explain` |
| статус и причина | `derive._status`, `_block` | `status`, панель |
| интервал, срок, просрочка | `derive._retention_step`, `_finish` | панель, «Риск забывания» |
| ошибки и их состояние | `derive._add_error`, `_update_error`, `_close_error` | `tools/dpl errors` |
| калибровка | `derive.calibration` | панель |
| план, долг | `plan.candidates`, `plan.debt` | `next`, `debt`, панель |
| метрики недели | `report.weekly` | недельный обзор |
