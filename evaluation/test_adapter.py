"""Exercise the writing pipeline on frozen prompts and synthetic answers."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

import adapter
import final_text
import grade


class Writing(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.source = adapter.COLLECTIONS / "smoke"
        self.batch = self.root / "batch"
        self.jobs = self.batch / "jobs.jsonl"
        self.mapping = self.batch / "map.jsonl"
        self.out = self.root / "out"
        adapter.issue(self.source, self.batch)
        self.prompts, self.sources = adapter.check_batch(self.source, self.jobs, self.mapping)
        self.replies = [{"id": k, "text": f"模拟原文 {i}。\n"} for i, k in enumerate(self.prompts)]

    def write(self, filename, data):
        path = self.root / filename
        adapter.write_rows(path, data)
        return path

    def collect(self, replies):
        return adapter.collect(self.source, self.jobs, self.mapping, replies, self.out)

    def test_all_writing_splits(self):
        for split, (size, _) in adapter.TASKS.items():
            src, out = adapter.COLLECTIONS / split, self.root / split
            self.assertEqual(adapter.issue(src, out), size)
            jobs, sources = adapter.check_batch(src, out / "jobs.jsonl", out / "map.jsonl")
            self.assertEqual(len(jobs), size)
            self.assertEqual(set(sources.values()), set(adapter.prompts(src)))
            self.assertFalse(set(sources).intersection(self.sources))
            self.assertEqual({f.name for f in out.iterdir()}, {"jobs.jsonl", "map.jsonl"})

    def test_unlisted_split(self):
        with self.assertRaises(ValueError):
            adapter.issue(self.root / "unknown", self.out)
        self.assertFalse(self.out.exists())

    def test_modified_source_copy(self):
        damaged = self.root / "smoke"
        damaged.mkdir()
        (damaged / "tasks.jsonl").write_bytes((self.source / "tasks.jsonl").read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "revision"):
            adapter.issue(damaged, self.out)
        self.assertFalse(self.out.exists())

    def test_mapping_swap(self):
        items = list(adapter.rows(self.mapping))
        items[0]["source"], items[1]["source"] = items[1]["source"], items[0]["source"]
        wrong = self.write("changed_map.jsonl", items)
        with self.assertRaisesRegex(ValueError, "remapped"):
            adapter.check_batch(self.source, self.jobs, wrong)

    def test_modified_prompt(self):
        items = list(adapter.rows(self.jobs))
        items[0]["prompt"] += " "
        wrong = self.write("changed_prompt.jsonl", items)
        with self.assertRaisesRegex(ValueError, "changed"):
            adapter.check_batch(self.source, wrong, self.mapping)

    def test_reused_mapping(self):
        items = list(adapter.rows(self.mapping))
        items[1]["source"] = items[0]["source"]
        wrong = self.write("changed_map.jsonl", items)
        with self.assertRaisesRegex(ValueError, "duplicated source"):
            adapter.check_batch(self.source, self.jobs, wrong)

    def test_wrong_batch(self):
        other = self.root / "other"
        adapter.issue(self.source, other)
        with self.assertRaisesRegex(ValueError, "mismatch"):
            adapter.check_batch(self.source, self.jobs, other / "map.jsonl")
        path = self.write("other.jsonl", adapter.respond(other / "jobs.jsonl", lambda _: "模拟文稿"))
        with self.assertRaises(ValueError):
            self.collect(path)
        self.assertFalse(self.out.exists())

    def test_prompt_only(self):
        model = Mock(return_value="原文。")
        records = list(adapter.respond(self.jobs, model))
        self.assertEqual([c.args for c in model.call_args_list], [(p,) for p in self.prompts.values()])
        self.assertTrue(all(not c.kwargs for c in model.call_args_list))
        self.assertEqual(records, [{"id": k, "text": "原文。"} for k in self.prompts])

    def test_no_synthetic_blank_on_error(self):
        model = Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            list(adapter.respond(self.jobs, model))
        model.assert_called_once()
        with self.assertRaises(ValueError):
            list(adapter.respond(self.jobs, lambda _: None))

    def test_shards_out_of_order_and_blanks(self):
        self.replies[0]["text"] = "\n  \t"
        self.replies[1]["text"] = ""
        paths = [self.write("last.jsonl", reversed(self.replies[2:])),
                 self.write("first.jsonl", self.replies[:2])]
        report = self.collect(paths)
        self.assertEqual(report["blank_deliveries"], 2)
        self.assertTrue(report["complete"])
        drafts = self.out / "drafts.jsonl"
        self.assertEqual(grade.file_hash(drafts), report["drafts_sha256"])
        self.assertEqual(grade.texts(drafts, dict.fromkeys(self.sources.values())),
                         {self.sources[r["id"]]: r["text"] for r in self.replies})
        self.assertEqual(adapter.verified_texts(self.jobs, paths),
                         {r["id"]: r["text"] for r in self.replies})

    def test_missing_and_recovery(self):
        path = self.write("partial.jsonl", self.replies[1:])
        args = ["--collection", str(self.source), "--jobs", str(self.jobs), "--map", str(self.mapping)]
        self.assertEqual(adapter.main(["check", *args]), 0)
        self.assertEqual(adapter.main(["collect", *args, "--replies", str(path), "--out", str(self.out)]), 2)
        self.assertFalse((self.out / "drafts.jsonl").exists())
        with self.assertRaisesRegex(ValueError, "missing replies"):
            adapter.verified_texts(self.jobs, path)
        missed = self.out / "missing.jsonl"
        key = self.replies[0]["id"]
        self.assertEqual(adapter.table(missed, "prompt"), {key: self.prompts[key]})
        supplement = self.write("supplement.jsonl", self.replies[:1])
        dest = self.root / "recovered"
        self.assertEqual(adapter.main(["collect", *args, "--replies", str(path), str(supplement),
                                       "--out", str(dest)]), 0)
        self.assertTrue((dest / "drafts.jsonl").is_file())

    def test_duplicate_between_files(self):
        first = self.write("first.jsonl", self.replies)
        second = self.write("extra.jsonl", self.replies[:1])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.collect([first, second])
        self.assertFalse(self.out.exists())

    def test_malformed_json(self):
        path = self.root / "broken.jsonl"
        for raw in ('{"id":"a","id":"b","text":"x"}', '[]', '{"id":"a","text":NaN}', '{', ''):
            path.write_text(raw + "\n", encoding="utf-8")
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.collect(path)
            self.assertFalse(self.out.exists())

    def test_nontext_or_extra_fields(self):
        sample = self.replies[0]
        for i, record in enumerate((dict(sample, text=None), dict(sample, text=1),
                                    dict(sample, score=1), dict(sample, id=[]),
                                    dict(sample, id="unknown"), {"id": sample["id"]})):
            path = self.write(f"reply{i}.jsonl", [record])
            with self.subTest(i=i), self.assertRaises(ValueError):
                self.collect(path)
            self.assertFalse(self.out.exists())

    def test_no_overwrite(self):
        path = self.write("all.jsonl", self.replies)
        self.collect(path)
        with self.assertRaises(FileExistsError):
            self.collect(path)
        with self.assertRaises(FileExistsError):
            adapter.issue(self.source, self.batch)

    def test_issue_through_both_reviews(self):
        response = self.write("draft_replies.jsonl", self.replies)
        self.collect(response)
        final = self.root / "final"
        final_text.extract(self.out / "drafts.jsonl", final)
        drafts = final / "drafts.jsonl"
        batch = self.root / "reviews"
        grade.issue("smoke", drafts, batch)
        vote = json.dumps({"verdict": "P", "note": "模拟", "quote": ""})
        files = [self.write(f"{lane}.jsonl", adapter.respond(batch / lane / "jobs.jsonl", lambda _: vote))
                 for lane in grade.LANES]
        report = grade.score("smoke", drafts, batch, *files, self.root / "scores")
        self.assertEqual(report["overall"]["P"], 8)
        self.assertEqual(report["overall"]["four"], 2)
