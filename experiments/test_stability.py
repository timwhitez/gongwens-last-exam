"""Rank sensitivity tests use invented decisions, without resampling."""

from copy import deepcopy
from itertools import product
import json
import unittest

import panel
import stability


def system(overrides, blanks=()):
    cases = [list(range(i, i + 4)) for i in range(0, 120, 4)]
    table = {}
    for i in range(120):
        a, b = overrides.get(i, ("P", "P"))
        row = {"a": a, "b": b, "blank": i in blanks}
        row["verdict"], row["reason"] = panel.reconcile(row)
        table[i] = row
    return panel.summary(table, cases)


class Sensitivity(unittest.TestCase):
    def setUp(self):
        # A and B each pass 118, but only B's two failures are in one case.
        a = system({0: ("F", "P"), 4: ("U", "P")})
        b = system({0: ("F", "F"), 1: ("F", "F")})
        c = system({0: ("P", "invalid_json"), 1: ("invalid_json", "unmatched_quote"),
                    2: ("P", "F")})
        self.result = {"systems": {"A": a, "B": b, "C": c},
                       "ranking": [{"id": w, "rank": n} for w, n in zip("ABC", [1, 1, 3])]}

    def test_fixed_denominators_and_ties(self):
        result = stability.analyze(self.result)
        json.dumps(result, allow_nan=False)
        a, b, c = (result["systems"][w] for w in "ABC")
        self.assertEqual([x["a"]["rank"] for x in (a, b, c)], [2, 2, 1])
        self.assertEqual([x["b"]["rank"] for x in (a, b, c)], [1, 2, 3])
        self.assertEqual(c["b"]["protocol_errors"], 2)
        self.assertEqual(c["b"]["rate"], 117 / 120)
        self.assertEqual(a["four"], {"count": 28, "rate": 28 / 30, "rank": 3})
        self.assertEqual([x["four"]["rank"] for x in (b, c)], [1, 1])

    def test_bounds_against_exhaustive_resolutions(self):
        result = stability.analyze(self.result)["systems"]
        counts = [s["overall"] for s in self.result["systems"].values()]
        ranks = {w: [] for w in "ABC"}
        for winners in product(*(range(s["P"], s["P"] + s["U"] + 1) for s in counts)):
            for w, value in zip("ABC", winners):
                ranks[w].append(1 + sum(k > value for k in winners))
        for w, values in ranks.items():
            self.assertEqual((result[w]["best"], result[w]["worst"]), (min(values), max(values)))

    def test_all_invalid_and_blank(self):
        data = system(dict.fromkeys(range(120), ("invalid_json", "invalid_json")), range(120))
        result = stability.analyze({"systems": {"A": data}, "ranking": [{"id": "A", "rank": 1}]})
        row = result["systems"]["A"]
        self.assertEqual((row["best"], row["worst"], row["a"]["rate"]), (1, 1, 0.0))

    def test_reject_corrupt_counts(self):
        for keys, value in [
            (["agreement", "valid_pairs"], 119),
            (["agreement", "same"], 0),
            (["agreement", "rate"], 117 / 120),
            (["overall", "lower"], 117 / 118),
            (["agreement", "valid_matrix_a_by_b", "P", "P"], 118),
            (["reviewers", "a", "valid", "F"], True),
            (["reviewers", "b", "protocol_errors"], 1),
            (["reviewers", "a", "errors"], {"bogus": 1}),
            (["protocol_errors"], 4),
            (["overall", "four_possible"], 20),
            (["decision_reasons", "protocol"], 3),
        ]:
            obj = deepcopy(self.result)
            parent = obj["systems"]["C"]
            for key in keys[:-1]:
                parent = parent[key]
            parent[keys[-1]] = value
            with self.subTest(path=keys), self.assertRaises(ValueError):
                stability.analyze(obj)
        self.result["ranking"][2]["rank"] = 2
        with self.assertRaises(ValueError):
            stability.analyze(self.result)
