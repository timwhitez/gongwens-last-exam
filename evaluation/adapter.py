"""Issue anonymous writing prompts and restore complete batches of text replies."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from random import SystemRandom
import re
import sys
from uuid import uuid4

# Versioned allowlist of *public task files*. No answers or private test data.
TASKS = {
    "smoke": (8, "f7072300807e4f8e99ee06d86822ede2dc926f20b6ca9f3dcd6a44f1151f9043"),
    "release": (120, "12ce53540a5fd6d7d680fbc12b47feddd294a5e8d9cf8666cc5e2c003b220627"),
    "dev": (24, "d43c4cb30ec0bfd7a84ed19584c290256dee91ba141d8f1d251f924ba3da2b51"),
}
COLLECTIONS = Path(__file__).resolve().parents[1] / "benchmark" / "collections"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def finite(s):
    value = float(s)
    require(math.isfinite(value), "non-finite number")
    return value


def rows(path):
    with Path(path).open(encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            try:
                row = json.loads(line, object_pairs_hook=unique_object,
                                 parse_float=finite, parse_constant=finite)
            except ValueError:
                raise ValueError(f"invalid JSONL at line {i}") from None
            require(isinstance(row, dict), f"object required at line {i}")
            yield row


def table(path, field, *, anonymous=True):
    result = {}
    for row in rows(path):
        key = row.get("id")
        require(set(row) == {"id", field} and isinstance(key, str)
                and isinstance(row[field], str) and row[field].strip(), "invalid row")
        if anonymous:
            require(re.fullmatch("[a-f0-9]{32}", key), "expected anonymous job ID")
        require(key not in result, "duplicate ID")
        result[key] = row[field]
    require(result, "empty table")
    return result


def prompts(collection):
    folder = Path(collection)
    require(folder.name in TASKS, "expected a pinned public split")
    count, expected = TASKS[folder.name]
    path = folder / "tasks.jsonl"
    require(sha256(path.read_bytes()).hexdigest() == expected, "unknown task revision")
    tasks = table(path, "prompt", anonymous=False)
    require(len(tasks) == count, "incomplete split")
    return tasks


def check_batch(collection, jobs, mapping):
    """Check each anonymous prompt and its source against a frozen split."""
    tasks = prompts(collection)
    assigned = table(jobs, "prompt")
    sources = table(mapping, "source")
    require(len(tasks) == len(sources) and set(sources.values()) == set(tasks),
            "missing or duplicated source")
    require(sources.keys() == assigned.keys(), "job/map mismatch")
    require(all(tasks[src] == assigned[job] for job, src in sources.items()),
            "prompt changed or remapped")
    return assigned, sources


def write_rows(path, data):
    with path.open("x", encoding="utf-8") as stream:
        for row in data:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def issue(collection, out):
    tasks = prompts(collection)
    pairs = [(uuid4().hex, key) for key in tasks]
    SystemRandom().shuffle(pairs)
    out = Path(out)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    jobs, mapping = out / "jobs.jsonl", out / "map.jsonl"
    write_rows(jobs, ({"id": job, "prompt": tasks[src]} for job, src in pairs))
    write_rows(mapping, ({"id": job, "source": src} for job, src in pairs))
    check_batch(collection, jobs, mapping)
    return len(tasks)


def respond(jobs, generate):
    """Call a fresh-context generator once per prompt. Keep IDs outside its input."""
    for job, prompt in table(jobs, "prompt").items():
        text = generate(prompt)
        require(type(text) is str, "a missing reply cannot be treated as blank")
        text.encode("utf-8")
        yield {"id": job, "text": text}


def inspect_batch(assigned, replies):
    """Read one or more reply files. Preserve whitespace-only deliveries."""
    paths = [replies] if isinstance(replies, (Path, str)) else list(replies)
    require(paths, "no reply files")
    answers = {}
    for path in paths:
        for row in rows(path):
            job = row.get("id")
            require(set(row) == {"id", "text"} and type(job) is str and job in assigned,
                    "unexpected reply ID or fields")
            require(job not in answers, "duplicate reply")
            require(type(row["text"]) is str, "non-text reply")
            row["text"].encode("utf-8")
            answers[job] = row["text"]
    missing = {job: prompt for job, prompt in assigned.items() if job not in answers}
    return answers, missing


def verified_texts(jobs, replies):
    """Return text by anonymous ID only when all IDs have exactly one response."""
    assigned = table(jobs, "prompt")
    answers, missing = inspect_batch(assigned, replies)
    require(not missing, f"{len(missing)}/{len(assigned)} missing replies")
    return answers


def collect(collection, jobs, mapping, replies, out):
    assigned, sources = check_batch(collection, jobs, mapping)
    answers, missing = inspect_batch(assigned, replies)
    folder = Path(out)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    receipt = {
        "split": Path(collection).name,
        "expected": len(assigned),
        "delivered": len(answers),
        "blank_deliveries": sum(not text.strip() for text in answers.values()),
        "missing": len(missing),
        "complete": not missing,
        "jobs_sha256": sha256(Path(jobs).read_bytes()).hexdigest(),
        "map_sha256": sha256(Path(mapping).read_bytes()).hexdigest(),
    }
    if missing:
        write_rows(folder / "missing.jsonl", ({"id": k, "prompt": v} for k, v in missing.items()))
    else:
        path = folder / "drafts.jsonl"
        write_rows(path, ({"id": src, "text": answers[job]} for job, src in sources.items()))
        receipt["drafts_sha256"] = sha256(path.read_bytes()).hexdigest()
    (folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in ("issue", "check", "collect"):
        sub = modes.add_parser(mode)
        sub.add_argument("--collection", type=Path, required=True)
        if mode != "issue":
            sub.add_argument("--jobs", type=Path, required=True)
            sub.add_argument("--map", type=Path, required=True)
        if mode == "collect":
            sub.add_argument("--replies", type=Path, nargs="+", required=True)
        if mode != "check":
            sub.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.mode == "issue":
        print(f"Issued {issue(args.collection, args.out)} anonymous prompts.")
    elif args.mode == "check":
        jobs, _ = check_batch(args.collection, args.jobs, args.map)
        print(f"Verified {len(jobs)} jobs on {args.collection.name}.")
    else:
        report = collect(args.collection, args.jobs, args.map, args.replies, args.out)
        print(f"Delivered {report['delivered']}/{report['expected']}. See receipt.json.")
        if not report["complete"]:
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
