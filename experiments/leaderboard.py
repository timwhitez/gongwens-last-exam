"""Recompute the published subset from public numeric observations."""

import argparse
import csv
import io
from itertools import combinations
import json
from pathlib import Path
import sys

import natural
import panel
from panel import check

BASE = Path(__file__).resolve().parent
ORIGINAL = frozenset(("GPT", "Kimi", "MiniMax"))


def model_list(path):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=panel.unique)
    check(type(data) is list, "expected an array of model profiles")
    ids, names, profiles = set(), set(), {}
    for m in data:
        check(type(m) is dict and set(m) == {"id", "name", "access", "source", "domestic"},
              "wrong profile fields")
        uid, name = m["id"], m["name"]
        check(type(uid) is str and panel.SYSTEM.fullmatch(uid) and uid.casefold() not in ids,
              "invalid or repeated writer ID")
        check(type(name) is str and name.isprintable() and name == name.strip() and name
              and name[0] not in "=+-@" and name.casefold() not in names,
              "invalid or repeated display name")
        check(m["access"] in ("open", "closed", "unknown") and type(m["domestic"]) is bool,
              "invalid access or origin")
        check(m["source"] == ("original" if uid in ORIGINAL else "extension"),
              "writer assigned to wrong set")
        ids.add(uid.casefold())
        names.add(name.casefold())
        profiles[uid] = m
    check(ORIGINAL.issubset(profiles), "missing original writer")
    return dict(sorted(profiles.items()))


def ranking(profiles, systems):
    """Standard competition ranks. Alphabetical display order does not break ties."""
    check(profiles.keys() == systems.keys(), "profile and result inventories differ")
    passes = {uid: data["overall"]["P"] for uid, data in systems.items()}
    ordered = sorted(systems, key=lambda uid: (-passes[uid], profiles[uid]["name"].casefold()))
    result, last, rank = [], None, 0
    for pos, uid in enumerate(ordered, 1):
        if passes[uid] != last:
            last, rank = passes[uid], pos
        result.append({"rank": rank, **profiles[uid]})
    return result


def analyze(base=BASE):
    folder = base / "expanded"
    profiles = model_list(folder / "models.json")
    check(len(profiles) == 9, "expected nine configurations")
    labels, strata = panel.release()
    tables = panel.read_counts(folder / "counts.csv", labels, profiles)
    result = panel.analyze(tables, strata)
    pairs = tuple(combinations(tables, 2))
    result.update(schema="gle.public-leaderboard.v1",
                  ranking=ranking(profiles, result["systems"]),
                  lexical=natural.analyze(labels, tables, pairs))
    return result


def csv_text(result):
    """Rates and confidence endpoints are fractions in [0, 1], as in the JSON."""
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(("rank", "id", "name", "access", "source", "domestic",
                     "n", "P", "F", "U", "pass_rate", "ci_low", "ci_high", "possible_rate",
                     "cases", "four", "four_possible", "same", "valid_pairs",
                     "a_pass", "a_errors", "b_pass", "b_errors", "blank_drafts"))
    for profile in result["ranking"]:
        data = result["systems"][profile["id"]]
        overall, agree = data["overall"], data["agreement"]
        ci = data["intervals"]["lower"]
        a, b = (data["reviewers"][lane] for lane in ("a", "b"))
        writer.writerow([profile[k] for k in ("rank", "id", "name", "access", "source", "domestic")]
                        + [overall[k] for k in ("n", "P", "F", "U", "lower")]
                        + [ci["lo"], ci["hi"], overall["upper"], overall["cases"],
                           overall["four"], overall["four_possible"], agree["same"],
                           agree["valid_pairs"], a["valid"]["P"], a["protocol_errors"],
                           b["valid"]["P"], b["protocol_errors"], data["blank_drafts"]])
    return stream.getvalue()


def chart_rows(result):
    """The figure uses unrounded fractions and the same order as the CSV."""
    rows = []
    for profile in result["ranking"]:
        data = result["systems"][profile["id"]]
        rows.append({**{k: profile[k] for k in ("rank", "name", "access", "domestic")},
                     **{k: data["overall"][k] for k in ("P", "F", "U", "four")},
                     **{k: data["intervals"]["lower"][k] for k in ("lo", "hi")}})
    return rows


def json_text(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2) + "\n"


def artifacts(result):
    import stability
    return {"leaderboard.json": json_text(result), "leaderboard.csv": csv_text(result),
            "ranking.json": json_text(chart_rows(result)),
            "stability.json": json_text(stability.analyze(result))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--csv", action="store_true", help="output ranked CSV instead of JSON")
    group.add_argument("--write", action="store_true", help="rebuild derived tables")
    group.add_argument("--verify", action="store_true", help="check all derived tables")
    args = parser.parse_args()
    result = analyze()
    if args.write or args.verify:
        for name, payload in artifacts(result).items():
            path = BASE / "expanded" / name
            if args.write:
                path.write_bytes(payload.encode("utf-8"))
            else:
                check(path.read_bytes() == payload.encode("utf-8"), "output differs from " + name)
        print("Checked", len(result["ranking"]), "writers and", len(result["pairs"]), "paired contrasts.")
    else:
        sys.stdout.buffer.write((csv_text(result) if args.csv else json_text(result)).encode("utf-8"))
