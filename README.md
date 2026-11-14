# DPlearn

Персональная система обучения, устроенная как инженерная система: цель →
диагностика → обучение → практика → независимая проверка → разбор ошибок
→ повторная проверка → отложенная проверка. Оптимизирует не часы и не
пройденный материал, а **доказуемый рост способности самостоятельно
решать всё более сложные задачи**.

Главное отличие: статус «освоено» нельзя записать — его вычисляет ядро
из доказательств, у каждого из которых есть оценка надёжности. Честное
«мы не знаем» — нормальный ответ системы.

**Состояние:** версия 0.1.0 — ядро, протоколы, роли ИИ, проверки и
пилотный домен готовы; сценарий-тест на 22 шага сбывается. Своих целей
и карты у автора пока нет — следующий шаг: `docs/PROTOCOLS.md`, «Старт».

## Быстрый старт

```
tools/dpl --data examples/pilot next          # план на пилотном домене
tools/dpl simulate tests/scenarios/bayes.toml # тест системы: L0 → mastered
tools/dpl item gen bayes.screening            # свежая задача из шаблона
tools/dpl next                                # план по своим данным (learner/)
tools/dpl dash                                # панель решений → build/dashboard.md
tools/check/run.sh full                       # проверки репозитория и тесты
```

Нужен только Python ≥ 3.11.

## Android-приложение

В `android/` — нативное офлайн-приложение в стиле Frutiger Aero с
исходным Python-ядром, пилотным банком задач, картой компетенций,
практикой, журналом, ошибками, обзорами и редактором данных.
Android 8.0+, ARM64/x86-64. Сборка и использование —
[docs/ANDROID.md](docs/ANDROID.md). Workflow релизов обязательно
использует `KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`,
`KEY_PASSWORD` и публикует подписанные APK/AAB в GitHub Releases.

## Карта документов

| Что | Где |
|---|---|
| принципы и архитектура (A, B), что взято из Galdhold и DP-Verify | `docs/ARCHITECTURE.md` |
| модель компетентности, ворота, DoD (C) | `docs/COMPETENCY_MODEL.md` |
| проверка и доказательства (D) | `docs/ASSESSMENT.md` |
| цикл обучения и выбор шага (E) | `docs/LEARNING_LOOP.md` |
| ошибки (F) и память (G) | `docs/ERRORS.md`, `docs/MEMORY.md` |
| роли ИИ (H) | `docs/AI_ROLES.md`, `prompts/` |
| данные (I) и метрики (J) | `docs/DATA_MODEL.md`, `docs/METRICS.md` |
| MVP (K) и версии (L) | `ROADMAP/ROADMAP.md` |
| как система может обманывать (M) | `docs/FAILURE_MODES.md` |
| протоколы сессии, недели, аудита (N, O, P) | `docs/PROTOCOLS.md` |
| инструменты | `docs/TOOLS.md` |
| научная база и гипотезы | `docs/EVIDENCE.md` |
| решения — источник истины | `docs/direction/DECISIONS.md` |
| постановка и её критический разбор | `docs/direction/REQUEST.md`, `docs/direction/TASK_REVIEW.md` |
| симуляция и собственный аудит v0.1 | `docs/audits/` |
| правила для сессий ИИ | `CLAUDE.md`, `docs/PROCESS.md` |
