"""Compare fixed-denominator rankings and extreme resolutions of deferred drafts."""

from panel import ERRORS, VERDICTS, check

N, CASES = 120, 30


def count(x):
    check(type(x) is int and 0 <= x <= N, "invalid draft or ballot count")
    return x


def validate(data):
    overall, pair, reviewers = data["overall"], data["agreement"], data["reviewers"]
    check(count(overall["n"]) == count(pair["n"]) == N and count(overall["cases"]) == CASES,
          "expected 120 drafts in 30 cases")
    p, f, u = (count(overall[v]) for v in VERDICTS)
    four, possible = count(overall["four"]), count(overall["four_possible"])
    check(p + f + u == N and max(0, CASES - f - u) <= four <= p // 4
          and max(four, CASES - f) <= possible <= (p + u) // 4 and possible - four <= u,
          "inconsistent draft or quartet counts")

    check((overall["lower"], overall["upper"], overall["four_lower"], overall["four_upper"]) ==
          (p / N, (p + u) / N, four / CASES, possible / CASES), "inconsistent endpoint rates")
    check(set(reviewers) == {"a", "b"}, "expected two reviewers")
    invalid = []
    for r in reviewers.values():
        errors, valid = r["errors"], r["valid"]
        bad = count(r["protocol_errors"])
        check(set(errors) <= ERRORS and sum(map(count, errors.values())) == bad
              and set(valid) == set(VERDICTS) and sum(map(count, valid.values())) + bad == N,
              "inconsistent valid and invalid ballot counts")
        invalid.append(bad)

    # Both reviewers may return invalid ballots on the same draft.
    matrix = pair["valid_matrix_a_by_b"]
    check(set(matrix) == set(VERDICTS) and all(set(row) == set(VERDICTS) for row in matrix.values()),
          "invalid paired vote matrix")
    valid_pairs = sum(count(v) for row in matrix.values() for v in row.values())
    check(valid_pairs == count(pair["valid_pairs"])
          and sum(matrix[v][v] for v in VERDICTS) == count(pair["same"])
          and max(invalid) <= N - valid_pairs <= sum(invalid)
          and type(data["protocol_errors"]) is int and data["protocol_errors"] == sum(invalid),
          "invalid pair or protocol error total")
    check(pair["rate"] == (pair["same"] / valid_pairs if valid_pairs else None),
          "agreement rate has the wrong denominator")
    for v in VERDICTS:
        check(sum(matrix[v].values()) <= reviewers["a"]["valid"][v]
              and sum(row[v] for row in matrix.values()) <= reviewers["b"]["valid"][v],
              "paired votes exceed a reviewer's marginal counts")

    # Blanks always fail. A valid rejection requires a nonblank exact quotation.
    blank, reasons = count(data["blank_drafts"]), data["decision_reasons"]
    pp, ff = matrix["P"]["P"], matrix["F"]["F"]
    split = matrix["P"]["F"] + matrix["F"]["P"]
    check(set(reasons) <= {"blank", "agreement", "protocol", "disagreement", "uncertain"}
          and sum(map(count, reasons.values())) == N and blank == reasons.get("blank", 0)
          and ff == count(pair["both_f"]) and f == ff + blank and p <= pp
          and reasons.get("agreement", 0) == p + ff and reasons.get("disagreement", 0) == split
          and reasons.get("protocol", 0) <= N - valid_pairs
          and reasons.get("uncertain", 0) <= valid_pairs - pp - ff - split,
          "joint decisions do not match the paired votes")


def analyze(result):
    """Use rank 1 + number strictly ahead. Each writer's bounds are marginal."""
    data = result["systems"]
    check(data and type(data) is dict, "missing writer results")
    for item in data.values():
        validate(item)
    lower = {w: x["overall"]["P"] for w, x in data.items()}
    upper = {w: lower[w] + x["overall"]["U"] for w, x in data.items()}
    four = {w: x["overall"]["four"] for w, x in data.items()}
    votes = {k: {w: x["reviewers"][k]["valid"]["P"] for w, x in data.items()} for k in "ab"}

    def rank(writer, own, others):
        return 1 + sum(others[w] > own[writer] for w in data if w != writer)

    rows = {}
    for w, item in data.items():
        current = dict(rank=rank(w, lower, lower), best=rank(w, upper, lower),
                       worst=rank(w, lower, upper),
                       four=dict(count=four[w], rate=four[w] / CASES, rank=rank(w, four, four)))
        for k, scores in votes.items():
            current[k] = dict(P=scores[w], rate=scores[w] / N, rank=rank(w, scores, scores),
                              protocol_errors=item["reviewers"][k]["protocol_errors"])
        rows[w] = current
    check(len(result["ranking"]) == len(rows)
          and {r["id"] for r in result["ranking"]} == set(rows)
          and all(type(r["rank"]) is int and r["rank"] == rows[r["id"]]["rank"]
                  for r in result["ranking"]), "wrong primary ranks")
    return {"schema": "gle.rank-sensitivity.v1", "n": N, "cases": CASES, "systems": rows}
