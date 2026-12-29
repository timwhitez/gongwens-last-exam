"""Reconcile numeric decisions and resample matched four-prompt cases."""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import random
import re

RELEASE = Path(__file__).resolve().parents[1] / "benchmark" / "collections" / "release"
GROUPS_SHA = "6ecf710f1e0bc484e9f3e911ff1da4a126e5929875e8da5c55e374e39d26f885"
TASKS_SHA = "12ce53540a5fd6d7d680fbc12b47feddd294a5e8d9cf8666cc5e2c003b220627"
META = ("id", "family", "genre", "side", "noise")
VERDICTS = ("P", "F", "U")
CELLS = tuple(a + b for a in VERDICTS for b in VERDICTS)
ERRORS = {"invalid_json", "invalid_schema", "invalid_unicode", "invalid_verdict",
          "empty_note", "missing_quote", "unmatched_quote"}
SYSTEM = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,31}")
DRAWS = 10000
SEED = 43817


def check(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def read_rows(path, digest):
    data = Path(path).read_bytes()
    check(sha256(data).hexdigest() == digest, "unexpected release file: " + path.name)
    for line in data.splitlines():
        yield json.loads(line.decode("utf-8"), object_pairs_hook=unique)


def release():
    labels, cases = {}, defaultdict(list)
    for row in read_rows(RELEASE / "groups.jsonl", GROUPS_SHA):
        key = row["id"]
        check(set(row) == set(META) and key not in labels, "invalid release group")
        labels[key] = row
        cases[row["family"]].append(row)
    strata = defaultdict(list)
    for family, group in sorted(cases.items()):
        check(len(group) == 4 and {(r["side"], r["noise"]) for r in group}
              == {(0, 0), (0, 1), (1, 0), (1, 1)}, "split quartet")
        check(len({r["genre"] for r in group}) == 1, "mixed genre")
        strata[group[0]["genre"]].append(tuple(sorted(r["id"] for r in group)))
    check(len(labels) == 120 and len(strata) == 6
          and all(len(g) == 5 for g in strata.values()), "incomplete release")
    return labels, dict(sorted(strata.items()))


def reconcile(row):
    a, b = row["a"], row["b"]
    check(type(row["blank"]) is bool and all(type(x) is str
          and (x in VERDICTS or x in ERRORS) for x in (a, b)), "invalid decision")
    if row["blank"]:
        check("F" not in (a, b), "valid F requires a nonblank draft quote")
        return "F", "blank"
    if a in ERRORS or b in ERRORS:
        return "U", "protocol"
    if "U" in (a, b):
        return "U", "uncertain"
    if a != b:
        return "U", "disagreement"
    return a, "agreement"


CODES = {"1": "P", "-1": "F", "0": "U", "-2": "unmatched_quote"}
COLUMNS = ("id", "system", "a", "b", "blank", "bigrams", "current", "opposite")


def read_counts(path, labels, profiles):
    """Decode the public numeric panel. Empty lexical fields indicate an ineligible draft."""
    tables = {w: {} for w in sorted(profiles)}
    with path.open(encoding="utf-8", newline="") as stream:
        data = csv.reader(stream, strict=True)
        check(tuple(next(data, ())) == COLUMNS, "unexpected columns")
        for line, fields in enumerate(data, 2):
            check(len(fields) == len(COLUMNS), f"wrong number of fields on line {line}")
            key, name, a, b, blank, *counts = fields
            check(name in tables and key in labels and key not in tables[name],
                  f"unknown or duplicate record on line {line}")
            check(a in CODES and b in CODES and blank in ("0", "1"),
                  f"invalid decision on line {line}")
            row = {"a": CODES[a], "b": CODES[b], "blank": blank == "1", "counts": None}
            row["verdict"], row["reason"] = reconcile(row)
            if any(counts):
                check(all(re.fullmatch(r"0|[1-9][0-9]*", x) for x in counts),
                      f"invalid lexical counts on line {line}")
                row["counts"] = tuple(map(int, counts))
            tables[name][key] = row
    check(all(t.keys() == labels.keys() for t in tables.values()), "incomplete panel")
    for key in labels:
        matched = {"P", "F"} <= {t[key]["verdict"] for t in tables.values()}
        for table in tables.values():
            row = table[key]
            check((row["counts"] is not None) == (matched and row["verdict"] != "U"),
                  "unexpected or missing lexical counts")
    return tables


def vector(group):
    """Sufficient counts per quartet. Invalid pairs never enter the vote matrix."""
    decisions = Counter(r["verdict"] for r in group)
    votes = Counter(r["a"] + r["b"] for r in group)
    return (decisions["P"], decisions["F"], int(decisions["P"] == 4),
            int(decisions["F"] == 0), *(votes[c] for c in CELLS))


def rates(totals, cases):
    p, f, passed, possible, pp, pf, pu, fp, ff, fu, up, uf, uu = totals
    n = cases * 4
    valid = sum(totals[4:])
    same = pp + ff + uu
    # Compute kappa using integer counts so a constant common label is undefined.
    expected = ((pp + pf + pu) * (pp + fp + up) + (fp + ff + fu) * (pf + ff + uf)
                + (up + uf + uu) * (pu + fu + uu))
    den = valid * valid - expected
    return {"lower": p / n, "upper": (n - f) / n, "f_rate": f / n,
            "u_rate": (n - p - f) / n, "four_lower": passed / cases,
            "four_upper": possible / cases, "rate": same / valid if valid else None,
            "kappa": (same * valid - expected) / den if den else None,
            "both_f_rate": ff / n, "both_f_valid_rate": ff / valid if valid else None}


def total(vectors):
    return tuple(map(sum, zip(*vectors)))


def summary(table, cases):
    records = [table[key] for group in cases for key in group]
    values = total(vector([table[k] for k in group]) for group in cases)
    p, f, passed, possible = values[:4]
    n, valid = len(records), sum(values[4:])
    metrics = rates(values, len(cases))
    cells = dict(zip(CELLS, values[4:]))
    reviewers = {}
    for lane in ("a", "b"):
        counter = Counter(r[lane] for r in records)
        errors = {k: counter[k] for k in sorted(ERRORS) if counter[k]}
        reviewers[lane] = {"valid": {k: counter[k] for k in VERDICTS},
                           "protocol_errors": sum(errors.values()), "errors": errors}
    reasons = Counter(r["reason"] for r in records)
    return {
        "overall": {"n": n, "P": p, "F": f, "U": n - p - f, "cases": len(cases),
                    "four": passed, "four_possible": possible,
                    **{k: metrics[k] for k in ("lower", "upper", "f_rate", "u_rate",
                                               "four_lower", "four_upper")}},
        "agreement": {"n": n, "valid_pairs": valid,
                      "same": sum(cells[v + v] for v in VERDICTS), "both_f": cells["FF"],
                      "valid_matrix_a_by_b": {a: {b: cells[a + b] for b in VERDICTS}
                                              for a in VERDICTS},
                      **{k: metrics[k] for k in ("rate", "kappa", "both_f_rate",
                                                 "both_f_valid_rate")}},
        "blank_drafts": reasons["blank"], "decision_reasons": dict(reasons),
        "protocol_errors": sum(v["protocol_errors"] for v in reviewers.values()),
        "reviewers": reviewers,
    }


def contrast(a, b):
    return {k: a[k] - b[k] if a[k] is not None and b[k] is not None else None for k in a}


def intervals(point, samples):
    result = {}
    for key, estimate in point.items():
        values = sorted(row[key] for row in samples if row[key] is not None)
        n = len(values)
        lo = hi = None
        if estimate is not None and n == len(samples):
            lo, hi = (values[(n - 1) * q // 1000] for q in (25, 975))
        result[key] = {"estimate": estimate, "lo": lo, "hi": hi, "defined": n}
    return result


def analyze(tables, strata, draws=DRAWS, seed=SEED):
    check(type(draws) is int and draws > 0 and type(seed) is int, "invalid resampling options")
    groups = [group for layer in strata.values() for group in layer]
    systems, vectors, point = {}, {}, {}
    for name, table in tables.items():
        systems[name] = summary(table, groups)
        systems[name]["by_genre"] = {g: summary(table, cases) for g, cases in strata.items()}
        vectors[name] = [vector([table[k] for k in group]) for group in groups]
        point[name] = rates(total(vectors[name]), len(groups))
    rng = random.Random(seed)
    samples = {name: [] for name in tables}
    layers = [range(i, i + 5) for i in range(0, len(groups), 5)]
    for _ in range(draws):
        # Reuse all 30 sampled indices across writers and every response variable.
        indices = [rng.choice(layer) for layer in layers for _ in layer]
        for name, data in vectors.items():
            samples[name].append(rates(total(data[i] for i in indices), len(groups)))
    for name in systems:
        systems[name]["intervals"] = intervals(point[name], samples[name])
    pairs = {}
    for a, b in combinations(tables, 2):
        diffs = [contrast(x, y) for x, y in zip(samples[a], samples[b])]
        pairs[f"{a} - {b}"] = {
            "intervals": intervals(contrast(point[a], point[b]), diffs),
            "bounds": {metric: [point[a][prefix + "lower"] - point[b][prefix + "upper"],
                                point[a][prefix + "upper"] - point[b][prefix + "lower"]]
                       for metric, prefix in (("draft", ""), ("four", "four_"))},
        }
    return {"bootstrap": {"draws": draws, "seed": seed, "confidence": 0.95,
                          "method": "paired release families within genre, floor(q*(B-1))"},
            "systems": systems, "pairs": pairs}
