"""Run offline regression tests and compare every released statistical table."""

from pathlib import Path
import unittest

import leaderboard
from panel import check

HERE = Path(__file__).resolve().parent


def main():
    suite = unittest.defaultTestLoader.discover(str(HERE), pattern="test_*.py")
    if not unittest.TextTestRunner().run(suite).wasSuccessful():
        raise SystemExit(1)
    result = leaderboard.analyze()
    for name, payload in leaderboard.artifacts(result).items():
        saved = (HERE / "expanded" / name).read_bytes()
        check(saved == payload.encode("utf-8"), f"recomputed file differs from {name}")
    counts = [sum(row["overall"][v] for row in result["systems"].values()) for v in "PFU"]
    check(counts == [888, 79, 113], "inconsistent headline totals")
    check(len(result["pairs"]) == 36, "unexpected matched contrast count")
    lexical = result["lexical"]
    for field, expected in (("all", (4320, 503)), ("nonblank", (4280, 474))):
        data = lexical[field]
        check((data["pairs"], data["eligible"]) == expected, "unexpected lexical pair counts")
    print("Verified 1,080 drafts, 36 paired contrasts and 503 eligible lexical pairs.")


if __name__ == "__main__":
    main()
