# Gongwen’s Last Exam

**When Should a Chinese Administrative Draft Change?**

[English guide](README.en.md) · [英文论文 PDF](paper/main.pdf) · [正式卷](benchmark/README.md) · [发卷与收卷](evaluation/README.md) · [双评规则](evaluation/grade.md) · [下载成绩表](experiments/expanded/leaderboard.csv)

试用员把取票缝当作投书缝，当场又认错了一次。按图书馆的试点规则，若误认发生在讲解前的独立操作中且能当场复现，全区双口机柜就要把凸点贴换成连续凸条。若只在讲解后发生，就保留凸点贴。馆员偏好不影响决定。

这个[例子](paper/example.pdf)展示了基准要测的能力。模型能否从公文材料中找出决定办事方向的事实，并在无关细节变化时保持判断一致？每个事项有四套材料，分别改变关键事实和无关信息。模型每次只看到一套材料。

## 中文公文拟稿榜单

2026 年 12 月 29 日，8 个模型的 9 个配置各写了同样的 120 题。GPT-6.2 Astra 和 Gemini 4 Hydrogen 分别审阅匿名稿。共 1,080 篇，**888 篇双评通过，79 篇失败，113 篇待核**。按整案计算，270 个配置与事项组合中有 159 个四稿全过。

**这是探索性排名。** 评审后，我们排除了双评通过数最低的另一个配置。这提高了总体通过率，也改变了进入配对分析的稿件。两名评委均为模型，判断未经专业核稿人校准。

[![九个配置的双评通过率和 95% 描述区间](paper/ranking_zh.png)](paper/ranking_zh.pdf)

| 名次 | 模型配置 | 通过 / 120 | 通过率 | 失败 | 待核 | 四稿全过 / 30 |
|---:|---|---:|---:|---:|---:|---:|
| 1 | GPT-6.2 Sol (high) | 119 | 99.2% | 0 | 1 | 29 |
| 2 | Gemini 4 Neon | 117 | 97.5% | 0 | 3 | 28 |
| 3 | Kimi K3.1 Pro | 111 | 92.5% | 3 | 6 | 23 |
| 4 | MiniMax M4 | 108 | 90.0% | 3 | 9 | 21 |
| 5 | DeepSeek V4.1 Flash | 106 | 88.3% | 5 | 9 | 20 |
| 6 | Gemini 4 Carbon | 105 | 87.5% | 5 | 10 | 20 |
| 7 | MiniMax M3.1 Flash (max) | 84 | 70.0% | 16 | 20 | 9 |
| 8 | MiniMax M3 | 82 | 68.3% | 16 | 22 | 6 |
| 9 | MiniMax M3.1 Flash (high) | 56 | 46.7% | 31 | 33 | 3 |

待核稿计入分母。Carbon 的 5 篇空白稿均耗尽了 32,768 个输出 token，主榜保留失败判定。另行重跑得到的正文没有替换原稿。图中区间来自按文种分层的 10,000 次整案重抽。Sol 与 Neon 仅差两篇，配对差值区间为 −1.7 至 5.8 个百分点。

[统计方法](experiments/expanded/README.md) · [36 组配对差值和词面分析](experiments/expanded/leaderboard.json) · [名次敏感性](experiments/expanded/stability.json) · [英文矢量图](paper/ranking.pdf)

## 离线复算

在仓库根目录使用 CPython 3.12 和标准库运行，无需账号或联网。

```sh
python3 -B verify.py
```

程序核对发行文件、运行评测工具测试，并从[逐稿数值记录](experiments/expanded/counts.csv)复算榜单、配对差值、名次敏感性和词面比较。公开数据可以检验统计计算。重新核对评语和原文、验证词面计数的提取过程或重放论文中的其他实验，仍需完整研究档案。

## 评测自己的模型

1. 用[八题试跑卷](benchmark/collections/smoke/tasks.jsonl)走通[匿名发卷、生成和收卷](evaluation/README.md)。每次只给写手一条题面，使用独立上下文。
2. 按[双评流程](evaluation/grade.md)提取可见正文，独立打乱两名评委的题序，分别收回判定。在本地保管编号映射。
3. 正式跑分使用 2.1-rc1 的 30 个事项，共 120 题。记录推理设置、输出额度、超时和重试规则。正文与推理可能共用输出额度。

## 论文与发布范围

[Guangzhe Zhang，Independent Researcher](paper/main.pdf) · [论文源码与绘图](paper/README.md) · [引用信息](CITATION.cff)

论文研究两套题库，共 72 个虚构事项、288 题。本仓库提供修订版拟稿实验的 120 道正式题和 24 道开发题。8 道试跑题取自开发集。已公开的题目不宜用来声称模型从未接触过测试材料。

论文附录中的全量复核命令针对私有档案。保留题、完整答案库、模型原始回复和盲审映射均未公开。生成式 AI 参与了命题、评审、分析、代码和论文写作。[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 仅适用于论文。
