# Gongwen’s Last Exam

[Read the English preprint](main.pdf) · [LaTeX source](main.tex) · [English chart](ranking.pdf) · [中文榜单](ranking_zh.pdf)

Guangzhe Zhang, Independent Researcher. *Gongwen’s Last Exam: When Should a Chinese Administrative Draft Change?*

The preprint is available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This license covers the paper only. It grants no rights to the private research archive or the separate software and data in this repository.

## Build the paper

Run these commands from the repository root. The output goes to a separate directory so the supplied PDF stays intact.

```sh
mkdir -p build
tectonic --keep-logs --outdir build paper/main.tex
```

The build uses the supplied five PDF figures and [embedded references](references.tex). Tectonic 0.17.0 may download TeX packages on the first run. With the packages cached, add `--only-cached` for an offline build. The replay instructions in the paper’s appendix refer to the full private archive. See the [public repository guide](../README.md) for the checks available here.

## Redraw the rankings

Both charts use the [same unrounded results](../experiments/expanded/ranking.json). They show nine configurations retained after one post-scoring exclusion. The reviewers were models. The intervals describe uncertainty across cases within genres.

Use Python 3.10 or later with ReportLab and Poppler’s `pdftoppm`. For the Chinese chart, the script uses STHeiti on macOS by default. On other systems, set `GLE_CJK_FONT` to the path of a Chinese TrueType font and `GLE_FONT_INDEX` to its zero-based face index. The default index for a custom font is 0.

```sh
mkdir -p build
python3 -B paper/ranking.py --pdf build/ranking.pdf --png build/ranking.png
python3 -B paper/ranking_zh.py --pdf build/ranking_zh.pdf --png build/ranking_zh.png
```

For PDF output alone, add `--no-png` to each command. This skips Poppler. Chart rendering was tested with ReportLab 4.4.10 and Poppler 26.11.0.
