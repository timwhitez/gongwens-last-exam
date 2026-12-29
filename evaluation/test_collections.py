"""Check the complete public release and fail closed on altered group files."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import adapter
import grade


class Collections(unittest.TestCase):
    def test_scope(self):
        sources = {}
        groups = {}
        self.assertEqual(set(grade.SPLITS), {"release", "dev", "smoke"})
        self.assertEqual(set(grade.SPLITS), set(adapter.TASKS))
        for split, size in (("release", 120), ("dev", 24), ("smoke", 8)):
            folder = adapter.COLLECTIONS / split
            tasks = adapter.prompts(folder)
            self.assertEqual(len(tasks), size)
            sources[split], labels, _ = grade.data(split, dict.fromkeys(tasks, "模拟稿"))
            groups[split] = labels
            self.assertEqual(set(labels), set(tasks))
            if split != "smoke":
                counts = Counter(r["genre"] for r in labels.values())
                self.assertEqual(counts, dict.fromkeys(("纪要", "请示", "批复", "报告", "通知", "函"),
                                                       size // 6))
        self.assertEqual(len(set(sources["dev"].values()) | set(sources["release"].values())), 144)
        self.assertTrue(set(sources["dev"]).isdisjoint(sources["release"]))
        families = {s: {r["family"] for r in rows.values()} for s, rows in groups.items()}
        self.assertTrue(families["dev"].isdisjoint(families["release"]))
        for row_id, prompt in sources["smoke"].items():
            self.assertEqual(sources["dev"][row_id], prompt)
            self.assertEqual(groups["dev"][row_id], groups["smoke"][row_id])

    def test_dev_grading(self):
        with TemporaryDirectory() as td:
            work = Path(td)
            tasks = adapter.prompts(adapter.COLLECTIONS / "dev")
            drafts = work / "drafts.jsonl"
            adapter.write_rows(drafts, ({"id": src, "text": "模拟稿"} for src in tasks))
            batch = work / "batch"
            self.assertEqual(grade.issue("dev", drafts, batch), 24)
            _, _, assignments = grade.verify_batch("dev", drafts, batch)
            votes = [dict.fromkeys(assignments[lane], '{"verdict":"U","note":"模拟","quote":""}')
                     for lane in grade.LANES]
            report = grade.score("dev", drafts, batch, *votes, work / "scores")
            self.assertEqual(report["overall"]["cases"], 6)
            self.assertEqual(report["overall"]["U"], 24)

    def test_unexpected_group_fields_or_incomplete_design(self):
        with TemporaryDirectory() as td:
            folder = Path(td) / "smoke"
            folder.mkdir()
            src = adapter.COLLECTIONS / "smoke"
            (folder / "tasks.jsonl").write_bytes((src / "tasks.jsonl").read_bytes())
            tasks = adapter.prompts(src)
            for failure in ("extra", "repeated", "quartet", "mixed", "missing"):
                rows = list(adapter.rows(src / "groups.jsonl"))
                same = next(r for r in rows[1:] if r["family"] == rows[0]["family"])
                if failure == "extra":
                    rows[0]["extra"] = 1
                elif failure == "repeated":
                    rows[0]["id"] = rows[1]["id"]
                elif failure == "quartet":
                    rows[0]["side"], rows[0]["noise"] = same["side"], same["noise"]
                elif failure == "mixed":
                    rows[0]["genre"] = "其他"
                else:
                    rows.pop()
                group_file = folder / "groups.jsonl"
                adapter.write_rows(group_file, rows)
                revision = grade.file_hash(group_file)
                with self.subTest(failure=failure), patch.object(grade, "COLLECTIONS", Path(td)), \
                        patch.dict(grade.SPLITS, smoke=revision), self.assertRaises(ValueError):
                    grade.data("smoke", dict.fromkeys(tasks, "模拟稿"))
                group_file.unlink()
