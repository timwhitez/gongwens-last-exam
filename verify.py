"""Check the public release and recompute the writing results without network access."""

import csv
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def verify_files():
    names = set()
    for line in (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        path = ROOT / name
        if (not re.fullmatch(r"[a-f0-9]{64}", digest) or name in names
                or not path.resolve().is_relative_to(ROOT) or path.is_symlink()
                or not path.is_file() or sha256(path.read_bytes()).hexdigest() != digest):
            raise SystemExit(f"Invalid or modified release file: {name}")
        names.add(name)
    required = {"README.md", "paper/main.pdf", "experiments/verify.py", "evaluation/grade.py",
                "benchmark/collections/release/tasks.jsonl", "experiments/expanded/counts.csv"}
    if not required.issubset(names):
        raise SystemExit("The release manifest is incomplete.")
    for name in names:
        if name.endswith(".md"):
            doc = ROOT / name
            for href in re.findall(r"\]\(([^\s)]+)\)", doc.read_text(encoding="utf-8")):
                if href.startswith(("https://", "http://", "#")):
                    continue
                target = (doc.parent / href.split("#")[0]).resolve()
                if not target.is_relative_to(ROOT) or target.relative_to(ROOT).as_posix() not in names:
                    raise SystemExit(f"Broken local link in {name}: {href}")
    print(f"Verified {len(names)} release files and local documentation links.", flush=True)


def verify_table():
    table = (ROOT / "README.md").read_text(encoding="utf-8")
    with (ROOT / "experiments/expanded/leaderboard.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    expected = []
    for row in rows:
        rate = format(int(row["P"]) / int(row["n"]), ".1%")
        fields = [row["rank"], row["name"], row["P"], rate, row["F"], row["U"], row["four"]]
        expected.append("| " + " | ".join(fields) + " |")
    if len(rows) != 9 or expected != re.findall(r"^\| \d+ \| .+$", table, re.MULTILINE):
        raise SystemExit("The README ranking differs from the CSV.")
    print("Verified all nine leaderboard entries.", flush=True)


if __name__ == "__main__":
    verify_files()
    for args in (["-m", "unittest", "discover", "-b", "-s", "evaluation"], ["experiments/verify.py"]):
        subprocess.run([sys.executable, "-B", *args], cwd=ROOT, check=True)
    verify_table()
