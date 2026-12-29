"""Lexical contrasts from public materials and integer bigram counts."""

from collections import Counter, defaultdict
import re
from statistics import mean
import unicodedata

import panel
from panel import check


def material_size(prompt):
    """Count adjacent alphanumeric character pairs, excluding instructions and record IDs."""
    chunks = prompt.split("\n【材料】\n")
    check(len(chunks) == 2, "missing or duplicated material block")
    records = chunks[1].splitlines()
    check(records and all(s.startswith(f"[{i}] ") for i, s in enumerate(records, 1)),
          "unexpected material numbering")
    material = "".join(re.sub(r"^\[\d+\] ", "", record) for record in records)
    size = sum(c.isalnum() for c in unicodedata.normalize("NFKC", material).lower())
    check(size > 1, "empty material")
    return size - 1


def sizes(labels):
    by_id = {}
    for row in panel.read_rows(panel.RELEASE / "tasks.jsonl", panel.TASKS_SHA):
        key = row["id"]
        check(key in labels and key not in by_id, "invalid prompt ID")
        by_id[key] = material_size(row["prompt"])
    check(by_id.keys() == labels.keys(), "missing prompt")
    lookup = {(r["family"], r["side"], r["noise"]): by_id[k] for k, r in labels.items()}
    return {k: (by_id[k], lookup[r["family"], 1 - r["side"], r["noise"]])
            for k, r in labels.items()}


def scores(row, lengths):
    n, same, opposite = row["counts"]
    check(not row["blank"] or n == 0, "nonempty lexical data for blank draft")
    for hits, size in zip((same, opposite), lengths):
        check(0 <= hits <= min(n, size), "impossible bigram overlap")
    return 2 * same / (n + lengths[0]), 2 * opposite / (n + lengths[1])


def compare(value):
    return 1 if value > 1e-10 else 0 if value < -1e-10 else 0.5


def select(labels, tables, pairs, lengths):
    for uid, label in labels.items():
        for pair in pairs:
            if {tables[w][uid]["verdict"] for w in pair} != {"P", "F"}:
                continue
            a, b = pair
            if tables[a][uid]["verdict"] == "F":
                a, b = b, a
            yes, no = tables[a][uid], tables[b][uid]
            y1, y2 = scores(yes, lengths[uid])
            n1, n2 = scores(no, lengths[uid])
            margin, reverse = y1 - n1, y2 - n2
            yield dict(id=uid, family=label["family"], pair=" vs ".join(pair), passed=a, failed=b,
                       blank=no["blank"], material=compare(margin), paired=compare(margin - reverse))


def summarize(rows, pairs):
    stats = {}
    for method in ("material", "paired"):
        scores = [r[method] for r in rows]
        cases = defaultdict(list)
        for r in rows:
            cases[r["family"]].append(r[method])
        stats[method] = dict(wins=scores.count(1), ties=scores.count(0.5), losses=scores.count(0),
                             Q=mean(scores) if scores else None,
                             case_Q=mean(map(mean, cases.values())) if cases else None)
    return dict(pairs=pairs, eligible=len(rows), prompts=len({r["id"] for r in rows}),
                cases=len({r["family"] for r in rows}), by_writer=Counter(r["passed"] for r in rows),
                stats=stats)


def analyze(labels, tables, pairs):
    chosen = list(select(labels, tables, pairs, sizes(labels)))
    result = {}
    for scope, keep_blank in (("all", True), ("nonblank", False)):
        rows = [r for r in chosen if keep_blank or not r["blank"]]
        possible = Counter(" vs ".join(pair) for pair in pairs for k in labels
                           if keep_blank or not any(tables[w][k]["blank"] for w in pair))
        result[scope] = summarize(rows, sum(possible.values()))
        result[scope]["by_pair"] = {
            name: summarize([r for r in rows if r["pair"] == name], possible[name])
            for name in map(" vs ".join, pairs)}
    result["failures_by_writer"] = dict(Counter(r["failed"] for r in chosen))
    result["leave_one_writer_out"] = {}
    for uid in tables:
        kept = [r for r in chosen if uid not in (r["passed"], r["failed"])]
        denominator = len(labels) * sum(uid not in pair for pair in pairs)
        result["leave_one_writer_out"][uid] = summarize(kept, denominator)
    return result
