"""Native Android adapter. All learning decisions remain in tools/dplearn.

Only this module owns Android storage, drafts and backup transport. No model
or network access is used. Responses for unfinished tasks never contain keys.
"""
import datetime as dt
import io
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import time
import uuid
import zipfile
from dataclasses import asdict

from dplearn import items, report, rules, simulate
from dplearn.derive import derive
from dplearn.plan import debt, plan
from dplearn.store import (DataError, append_events, check_events, load_definitions,
                           log_files, parse_input, prepare_new, read_events)

_LOCK = threading.RLock()


def _write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def _json(path, value):
    _write(path, json.dumps(value, ensure_ascii=False, default=str))


def _safe(root, relative):
    p = (Path(root) / relative).resolve()
    if not p.is_relative_to(Path(root).resolve()):
        raise DataError('Путь за пределами пространства данных')
    return p


def _load(root):
    defs = load_definitions(str(root))
    events = read_events(log_files(str(root)))
    problems = check_events(events, defs) + items.check_bank(defs)
    if problems:
        raise DataError('\n'.join(problems))
    return defs, events, derive(defs, events, dt.date.today())


def _append(root, raw):
    defs, events, _ = _load(root)
    new = prepare_new(raw, events, dt.date.today())
    if not new:
        raise DataError('Нет событий для записи')
    problems = check_events(events + new, defs)
    if problems:
        raise DataError('\n'.join(problems))
    append_events(str(root), new)
    return new


def _pending(root, token):
    if not re.fullmatch(r'[a-f0-9]{32}', token):
        raise DataError('Неверный идентификатор попытки')
    return root / '_mobile' / (token + '.json')


def _public_task(p):
    return {k: p[k] for k in ('token', 'item', 'text', 'competency', 'gate',
                              'format', 'confidence', 'support', 'mode')}


def _recover(root):
    # A durable outbox makes a retry after activity/process death idempotent.
    for path in sorted((root / '_mobile').glob('*.json')):
        p = json.loads(path.read_text(encoding='utf-8'))
        if p.get('outbox'):
            events = read_events(log_files(str(root)))
            if not any(e.get('id') == p['outbox']['id'] for e in events):
                defs = load_definitions(str(root))
                problems = check_events(events + [p['outbox']], defs)
                if problems:
                    raise DataError('\n'.join(problems))
                append_events(str(root), [p['outbox']])
            p.pop('outbox')
            _json(path, p)


def _commit_task(root, path, p, grader, performance, model='', closes=None):
    defs, events, _ = _load(root)
    spec, _, _ = items.lookup(defs, p['item'])
    ev = dict(type='attempt', competency=p['competency'], item=p['item'],
              gate=spec['gate'], mode=p['mode'], support=p['support'],
              confidence=p['confidence'], performance=performance, grader=grader,
              time_s=p['time_s'], note=p['answer'])
    if model:
        ev['grader_model'] = model
    if closes:
        ev['closes'] = closes
    new = prepare_new([ev], events, dt.date.today())[0]
    problems = check_events(events + [new], defs)
    if problems:
        raise DataError('\n'.join(problems))
    p['result'] = dict(message='Попытка записана', event=new,
                       key=p.get('key'), rubric=spec.get('rubric', ''))
    p['outbox'] = new
    _json(path, p)
    _recover(root)
    _, _, state = _load(root)
    attempt = next(a for a in state.attempts if a.id == new['id'])
    p = json.loads(path.read_text(encoding='utf-8'))
    p['result']['quality'] = attempt.q
    p['result']['success'] = attempt.success
    _json(path, p)
    return p['result']


def _snapshot(root, req):
    defs, events, state = _load(root)
    chosen, all_actions, notes = plan(defs, state, req.get('minutes'), req.get('fatigue'))
    comps = []
    for c in state.comps.values():
        comps.append(dict(id=c.id, title=c.spec['title'], spec=c.spec,
                          status=c.status, status_ru=report.STATUS_RU[c.status],
                          level=c.level, verified_level=c.verified_level,
                          reason=c.reason, due=c.due, blocked_by=c.blocked_by,
                          gates=[dict(asdict(c.gates[g]), title=rules.GATE_TITLES[g]) for g in c.required],
                          explain=report.explain(state, c.id)))
    bank = []
    for kind, store in (('template', defs.templates), ('item', defs.items)):
        for iid, s in store.items():
            bank.append(dict(id=iid, kind=kind, competency=s['competency'],
                             gate=s['gate'], gate_title=rules.GATE_TITLES[s['gate']],
                             format=s['format'], fresh=state.exposure.get(iid, 'new')))
    pending = []
    for path in sorted((root / '_mobile').glob('*.json')):
        p = json.loads(path.read_text(encoding='utf-8'))
        if 'result' not in p:
            pending.append(dict(_public_task(p), answered='answer' in p))
    return dict(version=rules.SYSTEM_VERSION, today=state.today, profile=defs.profile,
                competencies=comps, goals=defs.goals, projects=list(defs.projects.values()),
                backlog=defs.backlog, claims=defs.claims, experiments=defs.experiments,
                actions=[asdict(a) for a in chosen], alternatives=[asdict(a) for a in all_actions],
                notes=notes, errors=list(state.errors.values()), bank=bank,
                events=[{k: v for k, v in e.items() if k != '_where'} for e in events],
                debt=debt(defs, state), calibration=state.calibration,
                health=report.system_health(state), pending=pending,
                error_classes=rules.ERROR_CLASSES, modes=rules.MODES, support=rules.SUPPORT,
                stats=dict(attempts=len(state.attempts),
                           verified=sum(a.q >= rules.Q_VERIFIED for a in state.attempts),
                           mastered=sum(c.status == 'mastered' for c in state.comps.values()),
                           reviews=sum(c.due is not None and c.due <= state.today for c in state.comps.values()),
                           open_errors=sum(e['status'] not in ('closed', 'wontfix') for e in state.errors.values())))


def _route(home, repository, op, req):
    spaces = home / 'spaces'
    spaces.mkdir(parents=True, exist_ok=True)
    if op == 'init':
        for name, source in (('personal', 'learner'), ('pilot', 'examples/pilot')):
            target = spaces / name
            if not target.exists():
                stage = spaces / ('.init-' + name)
                shutil.rmtree(stage, ignore_errors=True)
                shutil.copytree(repository / source, stage)
                stage.rename(target)
        return dict(spaces=sorted(p.name for p in spaces.iterdir() if p.is_dir() and not p.name.startswith('.')))
    name = req.get('space', 'pilot')
    if not re.fullmatch(r'[a-z0-9_-]+', name):
        raise DataError('Неверное имя пространства')
    root = spaces / name
    if not root.is_dir():
        raise DataError('Пространство данных не найдено')
    _recover(root)
    if op == 'snapshot':
        return _snapshot(root, req)
    if op == 'start':
        defs, _, state = _load(root)
        iid = req['item']
        if iid in defs.templates:
            seed = items.fresh_seed(iid, state.exposure)
            reserved = {json.loads(p.read_text(encoding='utf-8'))['item'] for p in (root / '_mobile').glob('*.json')}
            while f'{iid}#{seed}' in reserved:
                seed += 1
            iid = f'{iid}#{seed}'
        spec, text, _ = items.lookup(defs, iid)
        confidence = req['confidence']
        if type(confidence) is not int or not 0 <= confidence <= 100:
            raise DataError('Уверенность: целое число от 0 до 100')
        if req.get('support', 'S3') not in rules.SUPPORT or req.get('mode', 'assessment') not in rules.MODES:
            raise DataError('Неизвестный режим или поддержка')
        p = dict(token=uuid.uuid4().hex, item=iid, text=text,
                 competency=spec['competency'], gate=spec['gate'], format=spec['format'],
                 confidence=confidence, mode=req.get('mode', 'assessment'),
                 support=req.get('support', 'S3'), started=time.time())
        _json(_pending(root, p['token']), p)
        return _public_task(p)
    if op in ('resume', 'answer', 'assess', 'packet'):
        path = _pending(root, req['token'])
        p = json.loads(path.read_text(encoding='utf-8'))
        if op == 'resume':
            return dict(_public_task(p), answered='answer' in p, result=p.get('result'))
        if p.get('result') and op != 'packet':
            return p['result']
        defs, _, _ = _load(root)
        spec, _, key = items.lookup(defs, p['item'])
        if op == 'answer':
            if 'answer' not in p:
                answer = req['answer'].strip()
                if not answer:
                    raise DataError('Введите ответ')
                # Validate numeric input before freezing the submitted answer.
                if spec['format'] in ('numeric', 'choice'):
                    ok, key = items.grade(defs, p['item'], answer)
                    p['key'] = key
                p.update(answer=answer, time_s=min(86400, max(0, int(time.time() - p['started']))))
                _json(path, p)
            if spec['format'] in ('numeric', 'choice'):
                ok, key = items.grade(defs, p['item'], p['answer'])
                return _commit_task(root, path, p, 'auto', 100 if ok else 0, closes=req.get('closes'))
            return dict(needs_assessment=True, rubric=spec.get('rubric', ''), answer=p['answer'])
        if 'answer' not in p:
            raise DataError('Сначала отправьте собственный ответ')
        if op == 'packet':
            prompt = (repository / 'prompts/examiner.md').read_text(encoding='utf-8')
            return dict(text=prompt + '\n\nПакет независимой проверки (без истории урока):\n' +
                        json.dumps(dict(competency=defs.competencies[p['competency']],
                                        item=p['item'], task=p['text'], rubric=spec.get('rubric', ''),
                                        answer=p['answer'], key=key), ensure_ascii=False, indent=2))
        if spec['format'] in ('numeric', 'choice'):
            raise DataError('Эту задачу оценивает автоматическая проверка')
        grader = req.get('grader', 'self')
        if grader == 'auto' or grader not in rules.GRADERS:
            raise DataError('Выберите проверяющего по рубрике')
        return _commit_task(root, path, p, grader, req['performance'], req.get('model', ''), req.get('closes'))
    if op == 'log':
        raw = parse_input(req['text'])
        # User-pasted evidence cannot manufacture a deterministic grade.
        if any(e.get('type') == 'attempt' and e.get('grader') == 'auto' for e in raw):
            raise DataError('grader=auto доступен только встроенной проверке задач; для внешних данных укажите реального проверяющего')
        return dict(events=_append(root, raw), message='События добавлены в журнал')
    if op == 'report':
        defs, _, state = _load(root)
        kind = req['kind']
        if kind == 'weekly':
            week = req.get('week') or '{}-W{:02d}'.format(*dt.date.today().isocalendar()[:2])
            start, end = report.week_bounds(week)
            events = read_events(log_files(str(root)))
            text = report.weekly(defs, derive(defs, events, end), derive(defs, events, start - dt.timedelta(days=1)), week)
            if req.get('save'):
                target = root / 'reviews' / 'weekly' / (week + '.md')
                if target.exists():
                    raise DataError('Этот недельный обзор уже сохранён')
                _write(target, text)
        elif kind == 'dashboard':
            text = report.dashboard(defs, state, req.get('minutes'), req.get('fatigue'))
        elif kind == 'simulate':
            sc, ds, results = simulate.run(str(repository / 'tests/scenarios/bayes.toml'))
            text = simulate.render(sc, ds, results, None)
        elif kind == 'validate':
            text = f'Данные проверены: {len(defs.competencies)} компетенций, {len(defs.items)} задач, {len(defs.templates)} шаблонов.\nЯдро {rules.SYSTEM_VERSION}'
        else:
            raise DataError('Неизвестный отчёт')
        return dict(text=text)
    if op == 'files':
        return dict(files=sorted(str(p.relative_to(root)) for p in root.rglob('*') if p.is_file() and '_mobile' not in p.parts))
    if op == 'read':
        rel = req['path']
        if '_mobile' in Path(rel).parts:
            raise DataError('Внутренние черновики недоступны редактору')
        # Bank keys are opened only in the explicit authoring context.
        if Path(rel).name == 'items.toml' and not req.get('authoring'):
            raise DataError('Банк задач доступен только в режиме автора')
        return dict(text=_safe(root, rel).read_text(encoding='utf-8'))
    if op == 'save':
        rel = req['path']
        p = Path(rel)
        allowed = (rel in ('profile.toml', 'goals.toml', 'backlog.toml', 'sources/claims.toml') or
                   re.fullmatch(r'domains/[a-z0-9_-]+/(map|items)\.toml', rel) or
                   re.fullmatch(r'(projects|experiments)/[a-z0-9_.-]+\.toml', rel))
        if not allowed or p.is_absolute() or '..' in p.parts:
            raise DataError('Редактируются только определения TOML. Журнал неизменяем.')
        with tempfile.TemporaryDirectory(dir=home) as tmp:
            stage = Path(tmp) / 'data'
            shutil.copytree(root, stage)
            _write(_safe(stage, rel), req['text'])
            _load(stage)
        _write(_safe(root, rel), req['text'])
        return dict(message='Определения проверены и сохранены')
    if op == 'library':
        files = sorted(str(p.relative_to(repository)) for folder in ('docs', 'prompts', 'ROADMAP')
                       for p in (repository / folder).rglob('*.md'))
        return dict(files=files)
    if op == 'document':
        rel = req['path']
        if not rel.endswith('.md') or Path(rel).parts[0] not in ('docs', 'prompts', 'ROADMAP'):
            raise DataError('Документ недоступен')
        return dict(text=_safe(repository, rel).read_text(encoding='utf-8'))
    if op == 'export':
        target = home / 'transfer.zip'
        with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as z:
            for p in sorted(root.rglob('*')):
                if p.is_file() and '_mobile' not in p.parts:
                    z.write(p, str(p.relative_to(root)))
        return dict(path=str(target))
    if op == 'import':
        archive = home / 'import.zip'
        if archive.stat().st_size > 16 * 1024 * 1024:
            raise DataError('Архив больше 16 МБ')
        imported = 'import-' + uuid.uuid4().hex[:8]
        with tempfile.TemporaryDirectory(dir=home) as tmp:
            stage = Path(tmp) / 'data'
            stage.mkdir()
            with zipfile.ZipFile(archive) as z:
                entries = z.infolist()
                if len(entries) > 512 or sum(e.file_size for e in entries) > 64 * 1024 * 1024:
                    raise DataError('Слишком большой распакованный архив')
                seen = set()
                for e in entries:
                    if e.is_dir():
                        continue
                    rel = e.filename
                    p = Path(rel)
                    if p.is_absolute() or '..' in p.parts or '\\' in rel or p.parts[0] == '_mobile':
                        raise DataError('Недопустимый путь в архиве')
                    if p.suffix not in ('.toml', '.jsonl', '.md') or rel in seen:
                        raise DataError('Недопустимый или повторяющийся файл в архиве')
                    seen.add(rel)
                    dest = _safe(stage, rel)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(z.read(e))
            if not (stage / 'profile.toml').is_file():
                raise DataError('В корне архива нужен profile.toml')
            _load(stage)
            shutil.move(str(stage), str(spaces / imported))
        return dict(space=imported, message='Импортировано в отдельное пространство')
    raise DataError('Неизвестное действие')


def call(home, repository, op, payload='{}'):
    with _LOCK:
        try:
            value = _route(Path(home), Path(repository), op, json.loads(payload))
            return json.dumps(dict(ok=True, data=value), ensure_ascii=False, default=str)
        except (DataError, ValueError, OSError, KeyError, TypeError, zipfile.BadZipFile) as exc:
            return json.dumps(dict(ok=False, error=str(exc)), ensure_ascii=False)
