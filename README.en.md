# Gongwen’s Last Exam

**When Should a Chinese Administrative Draft Change?**

[Paper](paper/main.pdf) · [中文说明](README.md) · [Prompts](benchmark/collections/release/tasks.jsonl) · [Results](experiments/expanded/leaderboard.csv) · [Build the paper and charts](paper/README.md)

A tester mistakes the ticket slot for the book return slot and immediately repeats the mistake. Under the library’s rule, the timing of the mistake determines whether staff should change the tactile labels. Staff preference alone should never change the decision. The [worked example](paper/example.pdf) shows how we turn these two facts into four drafting tasks.

Each writer receives just one file at a time. Across six Chinese administrative genres, the 30 test cases yield 120 prompts. The development set has 24 more, including the eight used for a smoke test.

## Writing results

[![Joint acceptance and case-level intervals for nine configurations](paper/ranking.png)](paper/ranking.pdf)

Two model reviewers, GPT-6.2 Astra and Gemini 4 Hydrogen, independently evaluated anonymous drafts. Both accepted 888 of 1,080 submissions. Another 79 failed, including five blank drafts, and 113 were deferred. In 159 of 270 configuration–case combinations, all four drafts passed.

These exploratory results cover nine configurations of eight models. After scoring, we excluded one further configuration with the fewest joint passes. This increased the pooled acceptance rate and changed which pairs entered the lexical comparison. The intervals reflect resampling of cases within genre. They omit variation from new generations or new reviewers. No professional editor validated the judgments.

## Reproduce the statistics

Run from the repository root with CPython 3.12. No network access or third-party packages are needed.

```sh
python3 -B verify.py
```

This checks file integrity, tests the evaluation tools and recomputes the [rankings and paired contrasts](experiments/expanded/leaderboard.json), [rank sensitivity](experiments/expanded/stability.json) and lexical comparisons from [derived counts](experiments/expanded/counts.csv). It cannot validate how reviewers interpreted the drafts or reconstruct the counts from the original texts.

## Evaluate another writer

Follow the [Chinese instructions](evaluation/README.md) to issue randomized requests and collect one reply per prompt, then [prepare separate review packets](evaluation/grade.md). The tools handle local files. Supply your own model calls. For a trial run, start with the following commands.

```sh
umask 077
WORK=$(mktemp -d)
SOURCE=benchmark/collections/smoke
python3 -B evaluation/adapter.py issue --collection "$SOURCE" --out "$WORK/writing"
python3 -B evaluation/adapter.py check --collection "$SOURCE" \
  --jobs "$WORK/writing/jobs.jsonl" --map "$WORK/writing/map.jsonl"
```

Send only the individual `prompt` field to a fresh context. Keep the mapping and grouping files local. For a full run use `benchmark/collections/release`. Report model settings, total output limits, timeouts and retries. Reasoning can consume the output budget.

## Scope and attribution

Guangzhe Zhang, Independent Researcher. [Citation](CITATION.cff).

The paper describes 288 prompts across two collections. This separate release covers the revised writing trial and its development set. Treat all released prompts as exposed. The full replay instructions in the appendix apply to the private archive. Held-out cases, answer keys, original model responses and blind assignment maps remain private.

All cases are fictional. Generative AI contributed to task design, review, analysis, code and writing. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) applies only to the paper.
