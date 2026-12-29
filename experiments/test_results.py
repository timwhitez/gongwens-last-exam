"""Regression tests for pairing, input validation and numerical edge cases."""

import csv
from itertools import combinations
from pathlib import Path
import random
import tempfile
import unittest

import leaderboard
import natural
import panel


class NumericPanel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "counts.csv"
        self.labels = {"task1": {"family": "x"}}
        self.rows = [
            ["task1", "A", 1, 1, 0, 4, 2, 1],
            ["task1", "B", -1, -1, 0, 4, 2, 2],
            ["task1", "C", 1, -2, 0, "", "", ""],
        ]

    def read(self, records):
        with self.path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(panel.COLUMNS)
            writer.writerows(records)
        return panel.read_counts(self.path, self.labels, "ABC")

    def test_missing_duplicate_or_misaligned_counts(self):
        for rows in (self.rows[:-1], self.rows + self.rows[:1]):
            with self.assertRaises(ValueError):
                self.read(rows)
        for index, value in enumerate(["unknown", "X", 2, "P", "True", -1, 1.5, ""]):
            bad = self.rows[0].copy()
            bad[index] = value
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.read([bad, *self.rows[1:]])
        with self.assertRaises(ValueError):
            self.read([*self.rows[:2], [*self.rows[2][:5], 1, 2, 3]])

    def test_pairing_ties_and_uncertainty(self):
        tables = self.read(reversed(self.rows))
        self.assertEqual(tables["C"]["task1"]["reason"], "protocol")
        pairs = tuple(combinations(tables, 2))
        rows = list(natural.select(self.labels, tables, pairs, {"task1": (4, 4)}))
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["material"], rows[0]["paired"]), (0.5, 1))
        self.assertEqual(natural.compare(-1e-11), 0.5)
        self.assertEqual(natural.compare(-1e-9), 0)
        self.assertIsNone(natural.summarize([], 1)["stats"]["material"]["Q"])

    def test_blank_overrides_and_impossible_overlap(self):
        blank = ["task1", "B", 0, 0, 1, 0, 0, 0]
        tables = self.read([self.rows[0], blank, self.rows[2]])
        b = tables["B"]["task1"]
        self.assertEqual((b["reason"], b["verdict"]), ("blank", "F"))
        self.assertEqual(natural.scores(b, (10, 10)), (0, 0))
        for bad in [dict(blank=True, counts=(1, 0, 0)), dict(blank=False, counts=(2, 3, 0)),
                    dict(blank=False, counts=(20, 0, 11))]:
            with self.assertRaises(ValueError):
                natural.scores(bad, (10, 10))

    def test_material_strips_labels_and_counts_across_records(self):
        text = "Intro\n【材料】\n[1] 甲乙！\n[2] Ａ⒉"
        self.assertEqual(natural.material_size(text), 3)
        for bad in (text.replace("[1]", "[3]"), text + text, "missing"):
            with self.assertRaises(ValueError):
                natural.material_size(bad)

    def test_competition_ranks(self):
        profiles = {k: dict(id=k, name=name) for k, name in zip("ABC", ("Z", "A", "B"))}
        systems = {k: {"overall": {"P": n}} for k, n in zip("ABC", (117, 117, 113))}
        ranks = leaderboard.ranking(profiles, systems)
        self.assertEqual([(r["id"], r["rank"]) for r in ranks], [("B", 1), ("A", 1), ("C", 3)])

    def test_paired_whole_case_resampling(self):
        _, strata = panel.release()
        groups = [g for layer in strata.values() for g in layer]
        tables = {"A": {}, "B": {}}
        for w, table in tables.items():
            for i, group in enumerate(groups):
                verdict = "P" if i < 2 or (5 <= i < 10 and w == "A") else "F"
                for key in group:
                    table[key] = dict(a=verdict, b=verdict, verdict=verdict, reason="agreement")
        result = panel.analyze(tables, strata, draws=201, seed=17)
        rng = random.Random(17)
        reference = []
        for _ in range(201):
            sample = [rng.randrange(5) for _ in range(30)]
            reference.append((5 + sum(i < 2 for i in sample[:5])) / 30)
        reference.sort()
        for key in ("lower", "four_lower"):
            interval = result["systems"]["A"]["intervals"][key]
            self.assertEqual((interval["lo"], interval["hi"]), (reference[5], reference[195]))
            diff = result["pairs"]["A - B"]["intervals"][key]
            for field in ("estimate", "lo", "hi"):
                self.assertAlmostEqual(diff[field], 5 / 30)


if __name__ == "__main__":
    unittest.main()
