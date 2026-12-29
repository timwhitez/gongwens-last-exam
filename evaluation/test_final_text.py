from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from adapter import write_rows, rows
from final_text import body, extract
import grade


class FinalOnly(unittest.TestCase):
    def test_identical_suffix_and_unmarked_text(self):
        for s in ("", "  ", "\r\n 标题。\t", "<br>正文\n"):
            self.assertEqual(body(s), s)
            self.assertEqual(body(" \n<think>example\n</think>" + s), s)

    def test_ambiguous_and_partial_boundaries(self):
        for s in ("<think>", "</think>y", "x<think></think>y", "<think><think></think>",
                  "<think></think></think>", "<thinking>test</thinking>", "<THINK/>",
                  "<think>x</think>y<analysis>", "<|analysis|>"):
            with self.assertRaises(ValueError):
                body(s)

    def test_preserve_blank_and_id(self):
        with TemporaryDirectory() as td:
            src, dest = Path(td) / "source", Path(td) / "clean"
            write_rows(src, [dict(id="a", text="<think>example</think>"), dict(id="b", text="b")])
            report = extract(src, dest)
            self.assertEqual(report["separated"], 1)
            self.assertEqual(report["blank"], 1)
            self.assertEqual(list(rows(dest / "drafts.jsonl")), [dict(id="a", text=""), dict(id="b", text="b")])
            self.assertNotIn("example", (dest / "drafts.jsonl").read_text())
            with self.assertRaises(FileExistsError):
                extract(src, dest)

    def test_unprocessed_text_never_issued(self):
        with TemporaryDirectory() as td:
            src, dest = Path(td) / "input", Path(td) / "batch"
            tasks = list(rows(grade.COLLECTIONS / "smoke" / "tasks.jsonl"))
            write_rows(src, [dict(id=r["id"], text="<think>x</think>稿") for r in tasks])
            with self.assertRaisesRegex(ValueError, "final text"):
                grade.issue("smoke", src, dest)
            self.assertFalse(dest.exists())
