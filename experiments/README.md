# Reproducing the drafting leaderboard

Run the following command at the repository root with CPython 3.12 and the standard library.

```sh
python3 -B experiments/verify.py
```

The check runs regression tests and recomputes four files from [numeric observations](expanded/counts.csv), [model labels](expanded/models.json), [release prompts](../benchmark/collections/release/tasks.jsonl) and [case groups](../benchmark/collections/release/groups.jsonl). It compares the files byte for byte. Use `python3 -B experiments/leaderboard.py --write` in a working copy to rebuild the tables.

| Output | Contents |
|---|---|
| [leaderboard.csv](expanded/leaderboard.csv) | Ranks, pass counts, interval endpoints, agreement and blank counts |
| [leaderboard.json](expanded/leaderboard.json) | Scores by genre, 36 matched contrasts and lexical analyses |
| [ranking.json](expanded/ranking.json) | Unrounded inputs for the [figures](../paper/README.md) |
| [stability.json](expanded/stability.json) | Ranks by reviewer, four-draft success and extreme resolutions of deferred decisions |

The [analysis notes in Chinese](expanded/README.md) document the sample, selection, coding and limitations. **One configuration was excluded after review because it had the lowest joint pass count.** The resulting 9 configurations cover 8 models. This selection raises the pooled pass rate and changes the lexical comparisons.

The public tables support a statistical replay of the selected panel. They contain derived decisions and bigram counts. They omit draft texts, reviewer responses and assignment records. A reader can recompute the estimates, but cannot independently regrade the original texts or check their extracted features. The [evaluation tools](../evaluation/README.md) support a new run.
