<p align="center"><img src="docs/logo.svg" width="72" alt=""></p>
<h1 align="center">ReadBack</h1>
<p align="center"><sub><code>v0.4 Beta</code></sub></p>
<p align="center"><b>How much of your paper survives a skim?</b></p>
<p align="center">English · <a href="README.zh-CN.md">简体中文</a></p>
<p align="center"><a href="examples/potemkin.html">See a real report</a> · <a href="#quick-start">Quick start</a> · <a href="docs/ReadBack-TechReport.pdf">Technical report</a></p>

ReadBack is an open-source agent skill. Your agent runs three independent skims of your paper. Each reader writes a short summary without seeing the contribution list or the other summaries. ReadBack then checks each summary against the claims in your abstract. What came through? What got lost? Did anything get turned around?

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/flow-en-dark-mobile.svg">
  <source media="(max-width: 600px)" srcset="docs/flow-en-light-mobile.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/flow-en-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/flow-en-light.svg">
  <img src="docs/flow-en-light.svg" alt="Your agent runs three independent skims, followed by retellings, a claim check and a report of what went missing." width="840">
</picture>

## Why I built ReadBack

I got the idea for ReadBack from my own experience submitting a paper.

Our ACL 2026 submission, [How Adversarial Environments Mislead Agentic AI?](https://aclanthology.org/2026.findings-acl.499/), studies how AI agents can be misled when the information returned by their tools is tampered with. We named our testing framework Potemkin, and I use that name below as shorthand for the paper too.

In one experiment, we wanted to see whether an AI agent following references to find papers could be led astray by fictitious papers mixed into the search results.

One reviewer described both of our main findings clearly in the Summary. The suggestions that followed surprised me. The reviewer had understood the entire citation network in the experiment to be fictitious and suggested that even a small experiment with real data would make the paper more convincing.

**We had already used 9,878 real papers.**

To run this experiment, we extracted 1,797 real citation chains from those papers, then inserted fictitious papers into that network.

We explained this in the rebuttal and pointed to Section 3.5 of the submitted paper, which described the data source. The final meta-review still described the experiments as relying mainly on a synthetic citation network.

The paper was later accepted to Findings of ACL 2026. I kept wondering: I had read the manuscript so many times before submitting it. How had I missed that ambiguity?

**As authors, we can’t forget what we already know.**

I built ReadBack because, before submitting, I wanted to hear someone else tell my paper back to me.

## Quick start

You need an English-language paper PDF, [uv](https://docs.astral.sh/uv/), and an AI assistant that can run commands and start subagents. We have tried it with Claude Code and Codex.

To install it, send your agent this prompt.

> Please install the ReadBack skill from https://github.com/zhonghaozhan/ReadBack. First check that Git and uv are available, then copy the entire skills/readback folder into the user-level skills directory you read. Run the self-check after installation and tell me whether it is ready to use.

<details>
<summary>Manual installation</summary>

First, clone the repository.

```bash
git clone https://github.com/zhonghaozhan/ReadBack.git
```

Copy the entire `ReadBack/skills/readback` folder into your agent’s skills directory. Choose the appropriate example below. See the official [Claude Code manual](https://code.claude.com/docs/en/skills) and [Codex manual](https://developers.openai.com/codex/skills/) for directory and configuration details.

```bash
# Claude Code
mkdir -p ~/.claude/skills && cp -R ReadBack/skills/readback ~/.claude/skills/

# Codex
mkdir -p ~/.codex/skills && cp -R ReadBack/skills/readback ~/.codex/skills/
```

</details>

After installation, start a new session in the folder containing your paper and try:

> Use ReadBack on paper.pdf. What did all three skims miss? Was anything read backwards?

It usually takes a few minutes. Your agent reports progress as it reads, then gives you a `readback.html` file to open in your browser. You can switch between English and Chinese at any time. It will also ask whether you want to compare your paper with a few similar accepted papers.

Want to look first? Download either example and open it in your browser.

- [Potemkin](examples/potemkin.html) · Findings of ACL 2026 · Score 3.5. The paper mentioned above, with a comparison to similar papers and a trial read of revised wording.
- [XYBench](examples/xybench.html) · EMNLP 2026 · Score 6.5.

## What you see

### Overview

[![Potemkin overview, including figure reading order and the complete structure maps of both papers](docs/report.png)](docs/report.png)

The **ReadBack Score** is out of 10. Higher scores mean that the three readers conveyed your contributions more fully. The distribution and percentile use the same reference group regardless of where you plan to submit. Of 200 submissions sampled at random from ICLR 2026, 174 could be scored. Those 174 make up the reference group.

**Figure reading order** shows whether readers have already seen each figure when it is first mentioned, or have to turn a few pages to find it.

The **structure map** connects the problem, approach and findings. Follow the main thread: where did readers start to lose it?

### Retellings

[![Choose a contribution on the left, inspect the highlighted PDF text in the middle, and check each retelling on the right](docs/retellings.png)](docs/retellings.png)

I later used ReadBack on Potemkin too. This time, something else made me pause.

In the abstract, we wrote that a model better at resisting one attack could be more vulnerable to the other. The first two retellings captured only part of that finding. ReadBack flagged the third as “reversed.”

Here’s what the third retelling actually said. Knowing how well a model resisted one attack barely helped predict how well it would resist the other. **What got lost was the trade-off.**

Open a contribution: your intended meaning is on the left, the highlighted source passage is in the PDF in the middle, and the three retellings are on the right. Did the model miss a word, or could the original sentence invite that reading? You can judge for yourself.

### Compare with similar papers

[![Potemkin and Evo-Attacker side by side](docs/comparison.png)](docs/comparison.png)

Curious how other authors in your field present their work? After reading the report, you can ask your agent for a comparison.

> I’m submitting to IJCAI. Can you compare my paper with a few similar ones?

ReadBack starts with papers accepted at IJCAI 2026. If you haven’t mentioned a target venue, your agent will ask.

ReadBack can search the 2026 proceedings of **ACL, IJCAI, ICML, and ICLR**. It looks first at your target conference, or at ACL for other conferences in the ACL family. For other venues, it starts with ICLR. If it finds fewer than three close matches elsewhere, it keeps those papers and looks for additional matches at ICLR. The report tells you where the comparison papers were published.

ReadBack selects up to three papers and skims each one using the same model and reading mode it used for yours. You can then see your paper alongside the one with the highest ReadBack Score.

If only one or two papers are a good match, ReadBack compares yours with those. If none are, it skips the comparison and leaves your report unchanged.

We plan to add **EMNLP, USENIX Security, and ICCV** in future releases.

Potemkin is shown beside Evo-Attacker. How did each paper introduce its problem? Which findings came through in full in all three readings? Where did readers begin to lose the thread?

The screenshots show [Potemkin](https://arxiv.org/abs/2604.18874v1) (Zhan et al.) and [Evo-Attacker](https://aclanthology.org/2026.acl-long.330/) (Yan et al.), both licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The other two comparison papers are [Lying with Truths](https://aclanthology.org/2026.acl-long.270/) (Hu et al.) and [MCP-Flow](https://aclanthology.org/2026.acl-long.231/) (Wang et al.), also ACL 2026 and CC BY 4.0. [See the example papers’ sources and credits](examples/README.md).

### Try another wording

When readers miss a key condition, ReadBack points to a sentence you could change and suggests an alternative. You can try a read on a copy first, leaving the original untouched. Before adopting a suggestion, check it against the source to make sure no qualifications have been lost.

I tried rewording that passage in Potemkin. This time, ReadBack didn’t flag any of the three retellings as “reversed.” They still left out part of the finding, and the score fell from 3.5 to 3.0. Now, when I open a report, I go straight to the contribution I most want to improve.

Once you have edited the paper, choose **After edits**. ReadBack keeps the same model and contribution list and compares the old and new retellings contribution by contribution.

## Does it match real reviewers?

We randomly sampled 200 ICLR 2026 submissions and included 199 in the analysis, with 759 reviewer-written Summary entries. We ran the same comparison on 347 Summary entries from 147 accepted ACL 2025 papers.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/evidence-en-dark-mobile.svg">
  <source media="(max-width: 600px)" srcset="docs/evidence-en-light-mobile.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/evidence-en-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/evidence-en-light.svg">
  <img src="docs/evidence-en-light.svg" alt="Full mentions in review summaries: ICLR 48% versus 12%, ACL 45% versus 13%. Discussion: 93% versus 48%." width="840">
</picture>

For ICLR, when all three ReadBack skims conveyed a contribution in full, an average of **48%** of reviewers also stated it in full in their Summary. When none of the three ReadBack skims conveyed it in full, that proportion was **12%**. For ACL, the figures were **45% and 13%**. Here, “not in full” includes partial retellings.

We also tried predicting which contributions an individual reviewer would state in full. On this ICLR sample, using one ReadBack skim performed about as well as using another reviewer’s Summary of the same paper (AUROC 0.70 and 0.71).

## Why does a missed contribution matter?

> **If a reviewer questions my main finding, I can still explain it in the rebuttal.**
>
> **But what if they never noticed it in the first place?**

A reviewer might praise a finding in Strengths and have no further questions about it. Before I submit, I’d also like to know what I might need to explain in my rebuttal.

We used a model to check 317 contributions across 74 papers in the ICLR sample. For each contribution, we asked whether at least one reviewer brought it up in Weaknesses or Questions.

- Among contributions that ReadBack conveyed **in full in all three skims**, **93%** were mentioned (135/145). Among those ReadBack missed or reversed in all three, only **48%** were mentioned (19/40).
- Grouping by reviewers’ own Summary entries, **90%** of contributions stated **in full in at least one Summary** were mentioned (163/181). For contributions scored zero in every assessable Summary, the figure was **52%** (16/31).

A missing or reversed claim scores zero. A partly correct retelling earns half credit. One reviewer can summarize a finding and another can ask about it. Why might the two go together? A finding central to the paper may be both easier to remember and more likely to prompt questions.

I’d like to spend more of my rebuttal explaining why we designed an experiment the way we did, and less of it pointing out that we already ran it.

I use ReadBack as a sanity check before submitting. It does not judge whether an idea is good or predict acceptance. I want to know whether someone reading the paper for the first time can retell the result I spent months working toward.

[Read the technical report for the validation methods, scoring rules and limitations](docs/ReadBack-TechReport.pdf)

## Where is the data stored?

The generated HTML report is saved on your computer. ReadBack has no server of its own. Paper extraction, matching to similar papers, and report generation run on your computer. Paper content is sent to the model service you choose.

- **Quick read** sends the title, abstract, introduction, conclusion and main figures.
- **Full read** also sends the remaining extracted text.
- **Paper comparisons** use your title and abstract to find matches locally. ReadBack does not send your title or abstract to the sites it searches. It uses the official proceedings of [ACL 2026 (ACL Anthology)](https://aclanthology.org/events/acl-2026/), [IJCAI 2026](https://ijcai.org/proceedings/2026/), [ICML 2026 (PMLR, Vol. 306)](https://proceedings.mlr.press/v306/), and [ICLR 2026](https://proceedings.iclr.cc/paper_files/paper/2026). ReadBack checks the relevant listings and paper pages as needed and downloads the selected PDFs. ReadBack downloads ICML PDFs from GitHub (raw.githubusercontent.com). The sites can see those requests.

For an unpublished manuscript, check your model provider’s data-use policy first. The HTML report also contains text and figures from your paper, so check it before sharing.

## A few things to know before reading

**Scores vary.** With a fixed contribution list, we read each of 5 papers 4 times. The median difference between two reads was 0.5 points. The largest was 1.5. Each fresh read starts with a new list of contributions. The three independent Quick runs on Potemkin in the technical report scored 3.0, 3.5 and 6.5. The 3.5 run used slightly different figure crops. A later run scored 7.5. All four used the same PDF.

**Changing models also changes scores.** We had 5 models each read the same paper twice. Scores ranged from 6.5 to 10. The ICLR reference distribution was generated with `gpt-6.3-astra`. To assess an edit, use the same model and choose **After edits**.

**The default skim usually takes 13 model calls.** Reading three new comparison papers usually adds 34. ReadBack can use your current assistant’s subagents or read through the Codex CLI.

**Check the figures before reading.** If one is cut off, ask your agent to fix it first. In the ICLR sample, 25 of the 199 papers had no total score. 22 of those had incomplete extraction. The other reading results remain available.

[Scoring, manual commands and paper comparison →](skills/readback/references/guide.md)

## A source of inspiration

The way ReadBack reads papers was inspired in part by Michael Levin’s [How I write papers](https://thoughtforms.life/how-i-write-papers/). He calls figure titles “the bones of the paper” and suggests asking, as you write each paragraph, **what does this paragraph do for the main thread?**

## Citation and license

If you use ReadBack in your research, please consider citing the [technical report](docs/ReadBack-TechReport.pdf).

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

[MIT License](LICENSE) · [Citation metadata](CITATION.cff)

If ReadBack helps you find a problem, a star is welcome. If it misreads something, please [open an issue](https://github.com/zhonghaozhan/ReadBack/issues) describing what you meant and how it read it. Contributions to the paper library and validation across more fields and conferences are welcome too.
