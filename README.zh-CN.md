<p align="center"><img src="docs/logo.svg" width="72" alt=""></p>
<h1 align="center">ReadBack</h1>
<p align="center"><sub><code>v0.4 Beta</code></sub></p>
<p align="center"><b>别人扫一遍你的论文，还能记住多少？</b></p>
<p align="center"><a href="README.md">English</a> · 简体中文</p>
<p align="center"><a href="examples/potemkin.html">看一份真实报告</a> · <a href="#快速上手">快速上手</a> · <a href="docs/ReadBack-TechReport.pdf">技术报告</a></p>

ReadBack 是一个开源的 Agent Skill。你的 agent 会安排三次独立速读，每次读完都要用自己的话复述论文。速读时看不到贡献清单，也看不到另外两遍的复述。最后，ReadBack 对照摘要逐条核对，看看哪些贡献讲清楚了，哪些只讲了一半，哪些甚至被说反了。

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/flow-zh-dark-mobile.svg">
  <source media="(max-width: 600px)" srcset="docs/flow-zh-light-mobile.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/flow-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/flow-zh-light.svg">
  <img src="docs/flow-zh-light.svg" alt="你的 agent 安排三次独立速读，各自复述，再核对贡献并定位漏项。" width="840">
</picture>

## 为什么做 ReadBack？

做这个工具的灵感来自于我自己的投稿经历。

我们投给 ACL 2026 的论文 [How Adversarial Environments Mislead Agentic AI?](https://aclanthology.org/2026.findings-acl.499/) 研究的是，工具返回的信息一旦被篡改，AI 智能体会怎样被误导。我们给测试框架取名叫 Potemkin，下文也用这个名字简称这篇论文。

其中一个实验里，我们想看看，AI 顺着参考文献查找论文时，会不会被检索结果里混入的虚构论文带偏。

有一位审稿人在 Summary 里把我们的两项主要发现都讲得很清楚。读到后面的建议，我却有点意外。对方以为实验里的整个引用网络都是虚构的，建议我们哪怕用真实数据补个小实验，也会更有说服力。

**我们其实已经用了 9,878 篇真实论文。**

为了做这个实验，我们从这些论文中提取了 1,797 条真实引用链，再往这个网络里插入一些虚构的论文。

我们在 rebuttal 里解释了这件事，还特意标出了原稿中介绍数据来源的第 3.5 节。可最后的 meta-review 里，仍然写着实验主要用的是合成的引用网络。

论文后来被 ACL 2026 Findings 录用了。我却一直在想，投稿前我自己把稿子读了那么多遍，怎么就没想到这里会有歧义？

**作者无法忘掉自己已经知道的一切。**

我做 ReadBack，就是想在投稿前，先听别人把我的论文讲给我听。

## 快速上手

准备一份英文论文 PDF、[uv](https://docs.astral.sh/uv/) 和一个能运行命令、启动子 agent 的 AI 助手。我们在 Claude Code 和 Codex 上都试过。

安装时，把这段话发给你的 agent 就行。

> 请帮我安装 https://github.com/zhonghaozhan/ReadBack 里的 ReadBack Skill。先检查 Git 和 uv 是否可用，再把仓库里的 skills/readback 整个文件夹复制到你读取用户级 Skill 的目录。安装后运行自检，告诉我能否开始使用。

<details>
<summary>手动安装</summary>

先下载仓库。

```bash
git clone https://github.com/zhonghaozhan/ReadBack.git
```

把 `ReadBack/skills/readback` 整个文件夹复制到你的 agent 使用的 Skills 目录。下面两个例子选适合你的一行即可。目录与配置说明见 [Claude Code 官方手册](https://code.claude.com/docs/en/skills) 和 [Codex 官方手册](https://developers.openai.com/codex/skills/)。

```bash
# Claude Code
mkdir -p ~/.claude/skills && cp -R ReadBack/skills/readback ~/.claude/skills/

# Codex
mkdir -p ~/.codex/skills && cp -R ReadBack/skills/readback ~/.codex/skills/
```

</details>

装好后，在论文所在的文件夹里新开一个会话，试试这句。

> 用 ReadBack 读一下 paper.pdf。三遍速读都漏掉了什么？有没有哪句话被读反了？

全程通常需要几分钟。agent 会边读边告诉你进展，读完后给你一份 `readback.html`，用浏览器打开就能看，随时可以切换中英文。它还会问你要不要找几篇相近的录用论文比一比。

想先看看效果？下载任一示例，用浏览器打开。

- [Potemkin](examples/potemkin.html) · ACL 2026 Findings · 3.5 分。上面提到的那篇论文，附同类论文对比和一次改写试读。
- [XYBench](examples/xybench.html) · EMNLP 2026 · 6.5 分。

## 你会看到什么

### 总览

[![Potemkin 总览，含图表阅读顺序和两篇论文的完整脉络图](docs/report-zh.png)](docs/report-zh.png)

**ReadBack 评分**满分 10 分。分数越高，三份复述把你的贡献讲得越完整。无论你投哪个会议，分数旁的分布和百分位都用同一批论文作参考。我们随机抽取了 200 篇 ICLR 2026 投稿，其中 174 篇能算出总分，图里展示的就是这 174 篇。

**图表阅读顺序**告诉你每张图第一次被提到时，读者已经见过它了，还是得往后翻几页才能找到。

**文章脉络图**把问题、方法和发现连起来。沿着主线看下去，读者从哪一步开始跟丢了？

### 读者复述

[![左边选一条贡献，中间看 PDF 高亮原句，右边逐遍核对复述](docs/retellings-zh.png)](docs/retellings-zh.png)

后来，我也用 ReadBack 读了 Potemkin。这次让我停下来的是另一处。

我们在摘要里写，模型越能抵御一种攻击，面对另一种攻击时，反而可能越脆弱。前两遍只讲了一部分。第三遍，ReadBack 标了个“说反了”。

点开第三遍的复述，读到的却是另一层意思。知道模型能不能挡住一种攻击，几乎猜不出它能不能挡住另一种。**摘要里那个“反而”，到这里就丢了。**

点开一条贡献，左边是你想表达的意思，中间是 PDF 上的高亮原句，右边是三遍复述。是模型漏看了一个词，还是原句确实容易引起误解？你可以自己判断。

### 和同类论文比一比

[![Potemkin 和 Evo-Attacker 的并排对比](docs/comparison-zh.png)](docs/comparison-zh.png)

想看看同领域的论文是怎么写的？读完报告，你可以直接问 agent。

> 我准备投 IJCAI，帮我找几篇相近的论文比一比。

ReadBack 会先从 IJCAI 2026 的录用论文里找。你没说准备投哪里的话，agent 会先问你。

目前支持 **ACL、IJCAI、ICML 和 ICLR**，优先从目标会议 2026 年的论文集里选。投 ACL 系的其他会议，先查 ACL。其他暂未覆盖的会议先查 ICLR。如果在 ACL、IJCAI 或 ICML 找到的相近论文不足三篇，ReadBack 会保留已经选中的论文，再从 ICLR 补充。报告会注明每篇论文的来源。

ReadBack 最多挑出三篇，沿用同一个模型和阅读模式，逐篇速读。你可以把自己的论文和其中 ReadBack 评分最高的一篇并排看。

只找到一两篇合适的，就只比这一两篇。一篇也没找到，就保留原报告，跳过对比。

我们计划在后续版本中陆续支持 **EMNLP、USENIX Security 和 ICCV**。

和 Potemkin 并排的是 Evo-Attacker。两篇论文用了什么办法引出问题？哪条发现三遍都讲清楚了？读者又是从哪里开始跟丢的？

截图中的 [Potemkin](https://arxiv.org/abs/2604.18874v1)（Zhan et al.）和 [Evo-Attacker](https://aclanthology.org/2026.acl-long.330/)（Yan et al.）均采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 许可。另两篇对照论文是 [Lying with Truths](https://aclanthology.org/2026.acl-long.270/)（Hu et al.）和 [MCP-Flow](https://aclanthology.org/2026.acl-long.231/)（Wang et al.），同为 ACL 2026、CC BY 4.0。[查看示例论文来源和署名](examples/README.md)

### 换个写法，再读一次

读者漏掉了关键条件，ReadBack 会指出可以改哪一句，给出一种新写法。你可以先在副本上试读，原稿不动。采纳前，记得对照原文检查限定条件有没有丢。

我拿 Potemkin 试着换了个写法。这次，ReadBack 没再标“说反了”，可那条发现还是没讲全，总分也从 3.5 降到了 3.0。现在我看报告，会先点开自己最想改的那一条。

等你改完论文，选「改后重读」。ReadBack 会沿用同一个模型和同一份贡献清单，逐条对照新旧两版的复述。

## 和真实审稿人像吗？

我们随机抽取了 200 篇 ICLR 2026 投稿，其中 199 篇纳入分析，共有 759 份审稿人写的 Summary。我们也在 147 篇 ACL 2025 录用论文的 347 份 Summary 上做了同样的比较。

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/evidence-zh-dark-mobile.svg">
  <source media="(max-width: 600px)" srcset="docs/evidence-zh-light-mobile.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/evidence-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/evidence-zh-light.svg">
  <img src="docs/evidence-zh-light.svg" alt="概述完整复述比例：ICLR 48% 对12%、ACL 45% 对13%。ICLR子集讨论比例93% 对48%。" width="840">
</picture>

在 ICLR 上，ReadBack 三遍速读都讲全的贡献，平均有 **48%** 的审稿人也会在 Summary 里写全。ReadBack 三遍都没讲全的，这个比例只有 **12%**。在 ACL 上，这两个数字是 **45% 和 13%**。这里的“没讲全”包括只提到一部分。

我们还试着预测一位审稿人会写全哪些贡献。在这批 ICLR 论文上，参考 ReadBack 的一次速读，和参考另一位审稿人对同一篇论文的概述，效果相近（AUROC 0.70 和 0.71）。

## 贡献被漏掉，为什么要紧？

> **如果审稿人质疑我的核心发现，我还有机会在 rebuttal 里解释。**
>
> **可如果他根本没注意到这项发现呢？**

有的贡献，审稿人在 Strengths 里夸过就不再追问了。投稿前，我还想知道，哪些地方可能需要我在 rebuttal 里多解释几句？

我们用模型逐条核对了这批 ICLR 论文中 74 篇的 317 条贡献，看看每条贡献有没有被至少一位审稿人在 Weaknesses 或 Questions 里提到。

- ReadBack **三遍都讲全**的贡献，有 **93%** 被谈到过（135/145）。ReadBack 三遍都漏掉或说反的，只有 **48%** 被谈到过（19/40）。
- 看审稿人自己的 Summary，**至少有一份写全**的贡献，有 **90%** 被谈到过（163/181）。在所有可判定的概述里都得零分的，这个比例是 **52%**（16/31）。

漏掉或说反记零分，讲对一部分也有分。写概述和提问题的可以是不同的审稿人。两者为什么有关？一种可能是，越核心的发现，越容易被记住，也越容易引来追问。

我希望把 rebuttal 的篇幅留给“为什么这样做实验”，少花一点在“这个实验我们其实做过了”上。

我把 ReadBack 当作投稿前的一次 sanity check。它不评价想法好不好，也不预测论文能不能中。我想知道，自己花了几个月才得到的那个结果，第一次读论文的人能不能讲出来。

[阅读技术报告，查看验证方法、评分规则和局限](docs/ReadBack-TechReport.pdf)

## 数据存在哪里？

生成的 HTML 报告保存在你的电脑上。ReadBack 没有自己的服务器。论文提取、同类论文匹配和报告生成都在你的电脑上完成。论文内容会发给你选用的模型服务。

- **快速阅读**会发送标题、摘要、引言、结论和主要图表。
- **完整阅读**还会发送提取出的其余正文。
- **同类论文对比**时，ReadBack 用你的标题和摘要在本地匹配论文，不会把它们发给论文网站。对照论文来自 [ACL 2026（ACL Anthology）](https://aclanthology.org/events/acl-2026/)、[IJCAI 2026](https://ijcai.org/proceedings/2026/)、[ICML 2026（PMLR 第 306 卷）](https://proceedings.mlr.press/v306/) 和 [ICLR 2026](https://proceedings.iclr.cc/paper_files/paper/2026) 的官方论文集。ReadBack 会按需查看目录和候选论文页面，下载选中的 PDF。ICML 的 PDF 从 GitHub（raw.githubusercontent.com）下载。相关网站能看到这些访问和下载请求。

如果是未发表的稿件，请先确认模型服务的数据使用政策。HTML 报告里也有论文原文和图表，分享前记得检查。

## 使用前值得知道的几件事

**分数会波动。** 我们用固定的贡献清单，把 5 篇论文各读了 4 次。两次分差的中位数是 0.5 分，最大是 1.5 分。从头读，每次都会重新列一份贡献清单。技术报告里，Potemkin 三次独立速读分别得了 3.0、3.5 和 6.5 分，其中 3.5 分那次的裁图略有不同。后来我们又从头读了一次，得了 7.5 分。四次用的都是同一份 PDF。

**换模型也会改变分数。** 我们让 5 个模型分别把同一篇论文读了两次，分数从 6.5 到 10 分都有。ICLR 参考分布由 `gpt-6.3-astra` 生成。想看修改有没有用，请用同一个模型，选「改后重读」。

**默认速读通常需要 13 次模型调用。** 如果再读三篇新的同类论文做对比，通常另加 34 次。ReadBack 可以使用你当前助手的子 agent，也可以通过 Codex CLI 阅读。

**读之前，先看一眼图表。** 如果有图被裁掉了一块，让 agent 修好再读。在 ICLR 样本中，199 篇里有 25 篇没有总分，其中 22 篇是因为材料提取不完整。其他阅读结果仍然可以查看。

[计分方法、手动命令和论文对比 →](skills/readback/references/guide.md)

## 一点灵感

ReadBack 看论文的方式，部分灵感来自 Michael Levin 的 [How I write papers](https://thoughtforms.life/how-i-write-papers/)。他把图的标题称为“论文的骨架”，也建议作者每写一段都问问自己，**这一段为主线做了什么？**

## 引用与许可

如果你在研究中使用了 ReadBack，欢迎引用[技术报告](docs/ReadBack-TechReport.pdf)。

```bibtex
@misc{zhan2026readback,
  author      = {Zhan, Zhonghao},
  title       = {{ReadBack}: How Much of Your Paper Survives a Skim?
                 Measuring Contribution Attrition in Scientific Writing via Blind Skim Summaries},
  year        = {2026},
  note        = {Technical Report, ReadBack v0.4},
  url         = {https://github.com/zhonghaozhan/ReadBack}
}
```

[MIT 许可](LICENSE) · [引用信息](CITATION.cff)

如果 ReadBack 帮你发现了问题，欢迎点个 Star。要是它读错了什么，欢迎[提个 Issue](https://github.com/zhonghaozhan/ReadBack/issues)，说说你想表达什么、它又读成了什么。也欢迎一起扩展论文库，在更多领域和会议上验证 ReadBack。
