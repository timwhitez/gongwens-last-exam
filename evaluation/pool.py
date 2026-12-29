"""Pool independently issued writer batches by reviewer."""

from argparse import ArgumentParser
from pathlib import Path
from random import SystemRandom
import re

import adapter
import grade


def collect(split, writers):
    pools = {lane: {} for lane in grade.LANES}
    known = set()
    names = {}
    for name, drafts, batch in writers:
        adapter.require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,31}", name)
                        and name not in names, "invalid or duplicate writer label")
        folder = Path(batch)
        grade.verify_batch(split, drafts, folder)
        names[name] = (drafts, folder)
        for lane in pools:
            items = adapter.table(folder / lane / "jobs.jsonl", "prompt")
            adapter.require(known.isdisjoint(items), "repeated job ID across batches")
            known.update(items)
            pools[lane].update(items)
    adapter.require(len(names) >= 2, "use grade.py for a single writer")
    return names, pools


def mix(split, writers, out):
    _, pools = collect(split, writers)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    for lane, jobs in pools.items():
        data = [{"id": k, "prompt": v} for k, v in jobs.items()]
        SystemRandom().shuffle(data)
        adapter.write_rows(out / (lane + ".jsonl"), data)


def audit(split, writers, issued, replies, out):
    names, pools = collect(split, writers)
    answers = {}
    for lane, jobs in pools.items():
        adapter.require(adapter.table(issued[lane], "prompt") == jobs, "wrong pooled requests")
        answers[lane] = grade.texts(replies[lane], jobs)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name, (drafts, batch) in names.items():
        votes = [{k: answers[lane][k]
                  for k in adapter.table(batch / lane / "jobs.jsonl", "prompt")}
                 for lane in grade.LANES]
        grade.score(split, drafts, batch, *votes, out / name)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("mix", "audit"))
    parser.add_argument("--split", required=True, choices=grade.SPLITS)
    parser.add_argument("--writer", action="append", nargs=3, required=True,
                        metavar=("NAME", "DRAFTS", "BATCH"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--issued", type=Path, help="the directory created by mix")
    for key in grade.LANES:
        parser.add_argument("--" + key, type=Path, help="verified replies for this lane")
    args = parser.parse_args()
    if args.action == "mix":
        mix(args.split, args.writer, args.out)
    else:
        if not (args.issued and args.a and args.b):
            parser.error("audit requires --issued, --a and --b")
        audit(args.split, args.writer,
              {lane: args.issued / (lane + ".jsonl") for lane in grade.LANES},
              {"a": args.a, "b": args.b}, args.out)
