"""Integration contracts for the Android adapter against the unmodified core."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'android/app/src/main/python'))
import mobile  # noqa: E402


class AndroidAdapter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.call('init')

    def tearDown(self):
        self.tmp.cleanup()

    def raw(self, op, **payload):
        return json.loads(mobile.call(str(self.home), str(ROOT), op, json.dumps(payload)))

    def call(self, op, **payload):
        response = self.raw(op, **payload)
        self.assertTrue(response['ok'], response)
        return response['data']

    def start(self, item='prog.vars.expr', **extra):
        return self.call('start', item=item, confidence=80, support='S3', mode='assessment', **extra)

    def test_original_plan_and_complete_scenario(self):
        snap = self.call('snapshot')
        self.assertGreaterEqual(len(snap['competencies']), 5)
        flat = set()
        for c in snap['competencies']:
            if isinstance(c, dict):
                flat.add(c.get('id', ''))
            else:
                flat.add(str(c))
        self.assertTrue(
            any(x.startswith('prog.') for x in flat)
            or any('prog' in str(a) for a in snap.get('actions', [])),
            snap,
        )
        self.assertNotIn('answer', json.dumps(snap['bank']))
        self.assertTrue(self.call('report', kind='simulate')['text'])

    def test_numeric_grade_and_retry_is_exactly_once(self):
        task = self.start()
        self.assertNotIn('key', task)
        self.assertNotIn('rubric', task)
        defs = mobile.load_definitions(str(self.home / 'spaces/pilot'))
        _, _, key = mobile.items.lookup(defs, task['item'])
        result = self.call('answer', token=task['token'], answer=str(key))
        again = self.call('answer', token=task['token'], answer='a different answer')
        self.assertEqual(result, again)
        self.assertEqual(result['quality'], 100)
        snap = self.call('snapshot')
        self.assertEqual(snap['stats']['attempts'], 1)
        self.assertEqual(snap['events'][0]['confidence'], 80)
        self.assertEqual(snap['events'][0]['note'], str(key))

    def test_bad_numeric_input_does_not_freeze_answer(self):
        task = self.start()
        self.assertFalse(self.raw('answer', token=task['token'], answer='oops')['ok'])
        self.assertFalse(self.call('resume', token=task['token'])['answered'])
        self.call('answer', token=task['token'], answer='0')
        self.assertEqual(self.call('snapshot')['stats']['attempts'], 1)

    def test_free_answer_has_information_barrier_and_honest_grader(self):
        task = self.start('prog.vars.recall')
        self.assertNotIn('rubric', task)
        self.assertFalse(self.raw('packet', token=task['token'])['ok'])
        self.assertFalse(self.raw('assess', token=task['token'], performance=100)['ok'])
        after = self.call('answer', token=task['token'], answer='20 из 10000')
        self.assertTrue(after['needs_assessment'])
        self.assertIn('rubric', after)
        self.assertIn('переменн', self.call('packet', token=task['token'])['text'])
        self.assertFalse(self.raw('assess', token=task['token'], performance=100, grader='auto')['ok'])
        result = self.call('assess', token=task['token'], performance=100, grader='self')
        self.assertEqual(result['quality'], 30)
        self.assertEqual(self.call('snapshot')['stats']['verified'], 0)

    def test_new_variants_are_reserved_and_pending_survives_reload(self):
        first, second = self.start(), self.start()
        self.assertNotEqual(first['item'], second['item'])
        self.assertEqual(self.call('resume', token=first['token'])['item'], first['item'])
        self.assertEqual(len(self.call('snapshot')['pending']), 2)

    def test_invalid_definition_rolls_back_and_events_are_append_only(self):
        before = self.call('read', path='profile.toml')['text']
        self.assertFalse(self.raw('save', path='profile.toml', text='[profile]\nunknown=1')['ok'])
        self.assertEqual(self.call('read', path='profile.toml')['text'], before)
        self.assertFalse(self.raw('save', path='log/2026-11.jsonl', text='')['ok'])
        self.assertFalse(self.raw('read', path='../personal/profile.toml')['ok'])
        self.assertFalse(self.raw('read', path='domains/nope/items.toml')['ok'])

    def test_external_event_blocks_cannot_claim_auto(self):
        self.assertFalse(self.raw('log', text=json.dumps(dict(type='attempt', grader='auto')))['ok'])
        self.assertFalse(self.raw('log', text='{"type":"override","competency":"prog.vars","status":"mastered","reason":"vibes"}')['ok'])

    def test_export_round_trip_and_separate_personal_space(self):
        self.call('log', text='{"type":"note","text":"hello"}')
        path = Path(self.call('export')['path'])
        (self.home / 'import.zip').write_bytes(path.read_bytes())
        imported = self.call('import')['space']
        self.assertEqual(self.call('snapshot', space=imported)['events'][0]['text'], 'hello')
        self.assertEqual(self.call('snapshot', space='personal')['events'], [])
        self.assertEqual(self.call('snapshot', space='personal')['competencies'], [])

    def test_zip_traversal_duplicate_and_invalid_import_rejected(self):
        for names in (['../escape.toml'], ['profile.toml', 'profile.toml'], ['profile.toml']):
            with self.subTest(names=names):
                with zipfile.ZipFile(self.home / 'import.zip', 'w') as z:
                    for name in names:
                        z.writestr(name, '[profile]\ninvalid = true')
                self.assertFalse(self.raw('import')['ok'])
        self.assertFalse((self.home / 'escape.toml').exists())
        self.assertEqual(len(self.call('init')['spaces']), 2)

    def test_crash_outbox_recovery_is_idempotent(self):
        task = self.start()
        path = mobile._pending(self.home / 'spaces/pilot', task['token'])
        saved = json.loads(path.read_text())
        saved['outbox'] = dict(type='note', id='N-0099', text='recover', date='2026-11-14', sys='0.1.0')
        path.write_text(json.dumps(saved))
        self.call('snapshot')
        self.call('snapshot')
        events = self.call('snapshot')['events']
        self.assertEqual(sum(e.get('id') == 'N-0099' for e in events), 1)


if __name__ == '__main__':
    unittest.main()
