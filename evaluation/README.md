# 匿名发题和收卷

[发卷程序](adapter.py)把一套固定题目转为乱序、匿名的 JSONL。将每条题面交给任意写手模型，收齐回复后，程序用本地映射恢复原题号，再由[两名评委逐稿独立核对](grade.md)。发卷、收卷和评分只依赖 Python 3.10 及以上版本的标准库。程序不代选模型或发出网络请求。

## 发题

在仓库根目录执行。每轮、每个写手都建一个新目录。先用 `smoke` 验证流程，再将 `SPLIT` 改为 `release` 运行正式卷。

```sh
umask 077
WORK=$(mktemp -d)
SPLIT=smoke
SOURCE="benchmark/collections/$SPLIT"
python3 evaluation/adapter.py issue --collection "$SOURCE" --out "$WORK/writing"
JOBS="$WORK/writing/jobs.jsonl"
MAP="$WORK/writing/map.jsonl"
python3 evaluation/adapter.py check --collection "$SOURCE" --jobs "$JOBS" --map "$MAP"
```

[三份试卷](../benchmark/README.md)均支持发卷、收卷和双评。`smoke` 有 8 题，取自 24 题的开发卷 `dev`。正式卷 `release` 有 120 题。程序核对固定题面文件的 SHA-256、题数、匿名编号、原题号和逐字题面。

- `jobs.jsonl` 每行只有 `id` 和 `prompt`。用随机编号关联回复，只把 `prompt` 交给模型。每个请求使用独立上下文，禁用工具和历史记忆。
- `map.jsonl` 保存匿名编号到原题号的对应关系。只留在本地，不能把分组、映射、整卷或仓库交给模型。
- 另行记录模型名称、版本、采样参数、推理设置、日期和调用限制。论文榜单中每个配置每题计入一次作答，请求输出上限为 32,768 token，超时为 1,500 秒。推理和正文可能共享额度。若服务支持分别设置，请记录正文限制和实际生效的总上限。提前用开发卷检查正文是否为空，并在正式运行前确定重试规则。

## 保存回复

将回复写到 `$WORK/replies.jsonl`，UTF-8 编码，每行是一个只含 `id` 和 `text` 的 JSON 对象。保留可见回复的原始空白、换行和引号。下面是一个格式示例，实际写入时必须使用发题文件中的编号。

```json
{"id":"1ac941aba13b42b3bca04313f3b334ad","text":"标题\n正文。"}
```

已有模型调用函数时，可从仓库根目录在 Python 里使用下列写法。把上面的 `WORK` 实际路径作为 `work` 传入。`generate(prompt)` 负责独立调用模型，成功时返回字符串，失败时抛出异常。评委的匿名题面也能使用同一个接口。

```python
from pathlib import Path
from evaluation import adapter

def run_writer(work, generate):
    folder = Path(work)
    replies = adapter.respond(folder / "writing/jobs.jsonl", generate)
    adapter.write_rows(folder / "replies.jsonl", replies)
```

模型确实返回空字符串时，按原样保留。调用失败时不要补空行或伪造回复。文件只核对题面、映射和编号，不能证明实际使用了哪个模型，也无法发现保留编号却私下互换回复正文的情况。

## 收卷

```sh
python3 evaluation/adapter.py collect --collection "$SOURCE" --jobs "$JOBS" \
  --map "$MAP" --replies "$WORK/replies.jsonl" --out "$WORK/received"
```

回复顺序不限。缺题时命令返回状态码 2，写出 `receipt.json` 和仅含缺题的 `missing.jsonl`，不会生成稿件文件。把缺题交给同一配置补齐，使用新输出目录，并在 `--replies` 后依次列出原文件和补交文件。重复编号、未知编号、额外字段、非文本回复、改动的题面或映射都会使验证失败。

全部收齐后，`received/drafts.jsonl` 每行包含原题号和回复文本，`receipt.json` 列出题数、交付数、空白数和文件摘要。下一步先分离明确标记的推理前缀，再对正文做[双评](grade.md)。试卷版本须始终一致。首次验证用的 `smoke` 卷只作流程检查，不计入正式结果。

```sh
RAW_DRAFTS="$WORK/received/drafts.jsonl"
FINAL_DIR="$WORK/final"
BATCH="$WORK/review"
SCORES="$WORK/scores"
python3 evaluation/final_text.py --drafts "$RAW_DRAFTS" --out "$FINAL_DIR"
DRAFTS="$FINAL_DIR/drafts.jsonl"
python3 evaluation/grade.py issue --split "$SPLIT" --drafts "$DRAFTS" --out "$BATCH"
```

分别对 `$BATCH/a/jobs.jsonl` 和 `$BATCH/b/jobs.jsonl` 运行两名独立评委。按上面的回复格式保存到 `$WORK/a.jsonl` 和 `$WORK/b.jsonl`，详见[判定规则和指标](grade.md)。随后执行

```sh
python3 evaluation/grade.py score --split "$SPLIT" --drafts "$DRAFTS" \
  --batch "$BATCH" --a "$WORK/a.jsonl" --b "$WORK/b.jsonl" --out "$SCORES"
```

在 `$SCORES/summary.json` 中查看总体和分文种得分。发卷、收卷和核稿产生的文件均保存在 `$WORK` 中，请妥善保管。

在仓库根目录运行 `python3 -B -m unittest discover -s evaluation` 可检查整条流程。测试包含模拟稿件、模拟双票、损坏的题面副本、错配映射、漏交、重复编号、空白稿和混排卷。
