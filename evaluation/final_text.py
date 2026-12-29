"""Separate one explicit reasoning prefix before issuing anonymous reviews."""

import argparse
import json
from pathlib import Path
import re

from adapter import digest, require, rows, write_rows


BOUNDARY = re.compile(r"<\s*/?\s*(?:think(?:ing)?|reasoning|analysis)\b|<\|(?:analysis|end_of_thought)\|>",
                      re.IGNORECASE)


def body(text):
    """Preserve unmarked text and every character following a single closing tag."""
    require(isinstance(text, str), "expected a text delivery")
    if not BOUNDARY.search(text):
        return text
    require(text.lstrip().startswith("<think>") and text.count("<think>") == 1
            and text.count("</think>") == 1, "ambiguous reasoning boundary")
    before, suffix = text.split("</think>")
    require(not BOUNDARY.search(before.lstrip()[len("<think>"):]) and not BOUNDARY.search(suffix),
            "unexpected additional boundary")
    return suffix


def extract(path, out):
    clean, seen, separated = [], set(), 0
    for r in rows(path):
        require(set(r) == {"id", "text"} and isinstance(r["id"], str)
                and r["id"].strip() and r["id"] not in seen, "invalid or repeated draft ID")
        seen.add(r["id"])
        final = body(r["text"])
        separated += final != r["text"]
        clean.append({"id": r["id"], "text": final})
    require(clean, "missing drafts")
    out = Path(out)
    out.mkdir(parents=True, mode=0o700, exist_ok=False)
    dest = out / "drafts.jsonl"
    write_rows(dest, clean)
    receipt = dict(delivered=len(clean), separated=separated,
                   blank=sum(not r["text"].strip() for r in clean),
                   drafts_sha256=digest(dest.read_text(encoding="utf-8")))
    (out / "extraction.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drafts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(extract(args.drafts, args.out)))
