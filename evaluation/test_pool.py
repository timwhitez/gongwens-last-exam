from pathlib import Path
import tempfile
import unittest

import adapter
import grade
import pool


class Pool(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.writers = []
        tasks = adapter.table(grade.COLLECTIONS / 'smoke/tasks.jsonl', 'prompt', anonymous=False)
        for writer in 'ABC':
            drafts, batch = base / (writer + '.jsonl'), base / writer
            adapter.write_rows(drafts, ({'id': k, 'text': '原文' + writer} for k in tasks))
            grade.issue('smoke', drafts, batch)
            self.writers.append((writer, drafts, batch))
        folder = base / 'mixed'
        pool.mix('smoke', self.writers, folder)
        self.issued = {x: folder / (x + '.jsonl') for x in grade.LANES}
        self.replies = {}
        for lane, path in self.issued.items():
            jobs = adapter.table(path, 'prompt')
            self.assertEqual(len(jobs), 24)
            self.replies[lane] = {
                uid: ('{"verdict":"F","quote":"原文C","note":"测试"}' if '原文C' in jobs[uid]
                      else '{"verdict":"P","quote":"","note":"测试"}') for uid in reversed(jobs)}
        self.out = base / 'scored'

    def audit(self):
        pool.audit('smoke', self.writers, self.issued, self.replies, self.out)

    def test_restore(self):
        self.audit()
        for w in 'ABC':
            rows = list(adapter.rows(self.out / w / 'scores.jsonl'))
            self.assertEqual([r['verdict'] for r in rows], ['F' if w == 'C' else 'P'] * 8)

    def test_reject_missing_or_swapped(self):
        self.replies['a'].popitem()
        with self.assertRaises(ValueError):
            self.audit()
        self.assertFalse(self.out.exists())
        self.issued['a'] = self.issued['b']
        with self.assertRaisesRegex(ValueError, "wrong pooled"):
            self.audit()

    def test_reused_batch(self):
        _, drafts, folder = self.writers[0]
        self.writers.append(('D', drafts, folder))
        with self.assertRaisesRegex(ValueError, "repeated job"):
            self.audit()
