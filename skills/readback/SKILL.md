---
name: readback
description: Show authors which of their contributions survive a skim. A model skims the paper three separate times and retells it, then a local HTML report shows what got through, what got lost, and where it sits on the PDF pages. Use for ReadBack, a skim test, 速读测试, 摘要速读, 改后重读, or comparing a revised paper with its earlier version.
---

# ReadBack

Give the author a local report on what a reader keeps after skimming their paper. Follow the steps in order.

## 1. Set up

Needs [uv](https://docs.astral.sh/uv/) and a searchable PDF with an English abstract. Set `RB` to the absolute path of `scripts/present.py` in this skill and `PAPER` to the PDF. Work in a new private folder outside the skill.

```sh
uv run --script "$RB" doctor
```

Who reads the paper depends on where you run:

- **In Codex**, ReadBack starts its own `codex exec` readers (signed-in Codex CLI, checked with 0.180.0). Use `MODEL=gpt-6.3-astra` unless the author names another. If their account cannot use it, ask which vision model to use instead of guessing.
- **In any other agent**, your own subagents read. Set `MODEL` to the name of the model they run on. If you cannot tell, leave `--model` out: the read is recorded as `unknown` and cannot be used for a reread or a comparison.
- If the author asks for Codex, add `--provider codex` wherever you are. ReadBack picks between the two by itself (`--provider auto`). If it picks the wrong one, name it: `--provider codex` or `--provider host`.

Rereads and paper comparisons need the same reader model, so always pass `--model`.

## 2. Prepare the paper (local, no model call)

```sh
uv run --script "$RB" prepare "$PAPER" --out .readback/source
```

Look at `contact.png` and `quick.txt` in the output. Every figure and table must show its artwork, not only its caption, and the abstract, introduction and conclusion must be present. To fix a crop, copy `boxes.json`, edit the box (`[x0, y0, x1, y1]` in PDF points from the top left), and prepare again into a new folder with `--boxes fixed.json`. A bad crop costs calls and may leave the paper without a score.

## 3. Read

Before the first read, tell the author two things: the title, abstract, introduction, conclusion and main figures go to the model service of the reader above (their Codex service, or the agent they are talking to), and the whole thing takes a few minutes with updates along the way.

```sh
uv run --script "$RB" trial-read .readback/source --model "$MODEL" --out .readback/first --language en
```

Use `--language zh` when the author writes in Chinese. The report can switch language at any time without a new read.

Start the command so that you can read its output while it runs, and look every 10 to 15 seconds. It prints four numbered milestones, and between them a line whenever a step finishes or half a minute passes. Pass each milestone on as soon as it appears, in one short sentence in the author's language, and include the content it gives: what a reader came away with, how many contributions were found, which one was lost most often. Use the lines in between to say how far the read is. Do not show step names or file paths, and do not leave the author waiting for more than a minute without a word.

A first read normally takes 13 model calls: 11 for the read, and 2 that mark where each contribution is stated in the paper and suggest edits. Those 2 never change the score, and they see only what the read already sent. With Codex it takes about 2 minutes and starts its own `codex exec` sessions, so inside a sandboxed session ask the author to approve running it outside the sandbox. `--full` also sends the full text and adds five questions and figure checks for 30 calls in total, and takes several times longer. Use it only when the author asks.

### When your own subagents read

This holds for every command that needs a reader: `trial-read`, `trial-annotate`, `trial-try` and `trial-peers --read`. The command stops with exit code 3 and its last line names a `tasks.json` in a private temp folder. That is one wave of tasks. For each wave:

1. Never read or judge in the main chat. Start one fresh subagent per task, with no earlier conversation, and start all tasks of the wave together.
2. Give each subagent its task's `brief` word for word, and nothing else: no paper name or path, no run folder, no other task, no earlier answer. It may open only the prompt, schema and images in its own task folder. No web, no search, no memory, no other files.
3. The answer is JSON only. The subagent saves it as `answer.json` in its task folder, or returns it as its whole reply and you save that unchanged. Never write, fix or complete an answer yourself.
4. Hand the answers back with one command per wave, always with the folder of the first read:

```sh
uv run --script "$RB" trial-submit .readback/first
```

It stores the answers and goes straight on. Exit code 3 again means the next wave: its last line names the new `tasks.json`. Exit code 0 means the command is done and the report is written, with the closing lines the command always prints. If it names a task with a missing or unusable answer instead, run a fresh subagent on that task again and submit again. A task marked `optional` is one of the 2 extra steps: if its subagent fails, submit without it. The score and the report still appear, and `trial-annotate` can add it later.

A first read is 5 waves (4, 1, 1, 5 and 2 tasks) and a reread 3. Between waves, pass on the new milestone line as above.

If your agent cannot start subagents, say so to the author instead of reading yourself, and offer `--provider codex` if the Codex CLI is installed.

## 4. Open the report

The read ends by writing `readback.html` into its output folder. To rebuild it later without any model call:

```sh
uv run --script "$RB" trial-report .readback/first --source .readback/source --out .readback/report.html
```

A run made by an earlier version has no highlights beyond page 1 and no suggested edits. `trial-annotate .readback/first --source .readback/source` adds them with 2 calls and no new read.

## 5. Tell the author what you found

The command ends with the score, every contribution from most to least often lost, its sentence in the abstract, and the report path. That is all you need: answer from it right away instead of opening the run files. Start with one specific contribution that was lost in the skims and quote the sentence in the abstract that states it. If everything came through, say so. Then give the ReadBack Score with the line printed beside it, such as "Higher than 28% of reference papers" (超过 28% 的参考论文), and link the report. Keep it short.

- The score is the share of contributions a skim conveys. The higher it is, the clearer they are to a reader. In Chinese, call it ReadBack 评分. Do not add disclaimers on your own; if the author asks about acceptance, say that the score does not predict it.
- When the printed line says "lower range", tell the author 靠后 / "Lower range" in place of the number and give no percentage. Say first what readers did keep, then what to look at next. Give the number only if the author asks. A reread of the author's own revised paper always gets both numbers.
- A line marked "got it backwards" means a reader stated that contribution the wrong way round. Say 说反了 / "got it backwards", not that it was missing.
- If the report withholds the score, explain the reason it gives. Never estimate one, and never rerun just to get a higher score.
- A lost contribution does not show why the reader missed it. Point to where it sits in the paper and let the author decide what to change.
- If asked for edits, keep the findings, numbers and scope unchanged.
- A sentence that only says the code or data can be obtained is shown in the report as "Availability · not scored" (公开声明 · 不计分). It does not count for or against the paper.

## 6. Offer the comparison

Once the author has the report, ask one short question, and only once:

> Want to compare with accepted papers from your venue that are close to yours, up to three? Which venue is the paper for? That is at most three more papers, 34 more model calls and a few more minutes.

> 想和投稿会议里足够相近的录用论文比一比吗？最多三篇。这篇论文投哪个会议？最多再读三篇，多 34 次模型调用，再等几分钟。

If the author has already named the venue, leave that part of the question out. After a `--full` read say 85 calls and about ten minutes. These are the numbers for three papers. Only papers close to the author's are read, so there may be two, one or none; the command prints the number of calls for the papers it found. Never start this unasked, and never hold the report back for it. If the author says no or does not answer, stop there and do not ask again.

After a yes, pass the venue as the author said it:

```sh
uv run --script "$RB" trial-peers .readback/first --source .readback/source --work .readback/peers --venue "$VENUE"
```

- ACL, EMNLP, NAACL, EACL, AACL and ARR use the ACL 2026 list that comes with ReadBack. ICML, IJCAI and ICLR use their public 2026 proceedings.
- Any other venue is not covered yet and uses ICLR 2026. An author who does not know yet gets `--venue unsure`, which also uses ICLR 2026.
- Never guess the venue. Without `--venue` the command stops and asks. If the PDF itself names a target, the message says so: ask the author to confirm it first.
- Only papers close enough to the author's are ever chosen, at most three. If fewer than three papers of that venue are close enough, the open places go to ICLR 2026 papers that are close enough. With one or two close papers in all, the comparison uses those one or two.
- With none, the command prints, in English and Chinese, that no sufficiently similar paper was found, and ends normally. That is the result, not an error. Tell the author in their language and stop there: the first report stays as it is. Do not run the command again, do not try another venue unasked, do not use `--read`, and never pick comparison papers yourself.

The command prints one sentence, in English and Chinese, on where the papers came from, and each paper's own venue. Pass that sentence on, in the author's language, whenever it says more than the venue the author named.

The author's title, abstract and venue are matched on this computer and are never sent. ReadBack requests only public pages: the venue's list of papers, the abstract pages of up to 120 papers whose titles resemble the author's, and the PDFs of the chosen papers, from aclanthology.org, proceedings.mlr.press, raw.githubusercontent.com (where the ICML PDFs are kept), ijcai.org and proceedings.iclr.cc. A site can see which public pages were asked for, and from them guess the rough topic. No model is called yet. If the network or a site fails, or a download breaks off, the command says so and changes nothing: run the same command again, and it asks only for what is still missing. It never switches venue or paper because of a network error, and never reports a network error as "no similar paper". A paper whose PDF is gone for good, or cannot be opened even when fetched a second time, is replaced by the next close paper, from the author's venue or else from ICLR 2026; if no close paper is left in either, the comparison goes on without it. The command and the report say which paper that was.

Then stop and look. Open `contact.png` and `quick.txt` of every one of the chosen papers and check every crop, as in step 2. Fix each bad one with `prepare .readback/peers/<id>/paper.pdf --out .readback/peers/<id>/fixed --boxes fixed.json`. Automatic crops of published papers are often wrong, and a paper with a bad crop is read for nothing and gets no score. There is no way to skip this check. Only when every crop is right:

```sh
uv run --script "$RB" trial-peers .readback/first --source .readback/source --work .readback/peers --read --model "$MODEL"
```

The papers are read the same way as the author's and by the same reader, side by side. That is 11 calls per paper and 1 more for the paper compared in depth: 12, 23 or 34 calls for one, two or three papers (29, 57 or 85 after `--full`). With your own subagents their tasks share each wave: for three papers 5 waves of 12, 3, 3, 12 and 3 tasks, for two 8, 2, 2, 8 and 2, for one 4, 1, 1, 4 and 1, then 1 task for the paper compared in depth. An interrupted run continues with the same command. The result goes into the same report file. It opens on the paper with the highest score, lists the others with their venues, says where the papers came from, how many were close enough and how many could be scored. For an ACL venue, three similar Findings papers are also listed by title and never read. Tell the author which paper theirs was compared with and one thing that paper's readers kept that theirs lost. If the papers tie for the highest score, say so, and talk about what was kept and lost instead of the scores. If only one or two papers were close enough, say that too.

## Try the suggested wording

The report's 改后重读 page lists wording to try (可以试的写法): for up to three contributions, what readers left out, where it is, and one wording. The list starts with the contributions that hold the most of the score. It promises no score, and neither do you.

When you quote one of these wordings to the author, pass on the reminder that stands above them in the report: check each sentence against the paper before using it, because a condition may have been lost (用之前请对照原文，确认没有丢掉限定条件).

A trial reads that wording without touching the PDF. Run it only when the author asks. You may offer it once, saying that it takes a few more calls. Never start it on your own.

```sh
uv run --script "$RB" trial-try .readback/first --source .readback/source --model "$MODEL"
```

This puts the wording into a copy of the extracted text, skims it three times and checks the retellings against the same list of contributions, for 7 calls (3 waves with your own subagents). One more call, in a wave of its own, follows when readers still tell an edited contribution the same way: it finds what they say now, the passage of the paper this most resembles, and one next thing to try. Do not run the trial again for a better result.

The command prints what to say:

- If the score went up, give both numbers and say it is one measurement of the wording, not of a revised paper.
- If it did not, say in one honest sentence that these edits did not raise the total score yet. Then give the most useful next step from the printed lines and ask whether to look at that place. Give the numbers only when asked.
- Per edited contribution the page says one of three things: readers now tell more of it; they tell it the same, with what they say, the closest passage and a next step; or the original wording worked better and the suggestion is dropped. A cause is a guess: say "possibly because" (可能是因为).
- If a contribution that was not edited came through less clearly, the command says so. Mention it when the author asks about the result.
- Any next step keeps the findings, numbers and scope of the paper.

The author's own reread, below, is the real comparison and always shows both scores.

## After an edit

```sh
uv run --script "$RB" prepare "$REVISED" --out .readback/source-2
uv run --script "$RB" trial-read .readback/source-2 --model "$MODEL" --previous .readback/first --previous-source .readback/source --out .readback/second
uv run --script "$RB" trial-report .readback/second --source .readback/source-2 --previous-source .readback/source --out .readback/reread.html
```

A reread takes 7 calls and reuses the same list of contributions. If the abstract, the findings or the set of figures changed, start again with a first read instead.

## Compare with a paper the author names

See [the guide](references/guide.md#compare-with-another-paper). Run it only when the author asks, because each new paper needs its own read.

## Safety

- A Codex reader runs with web search, account apps, plugins, shell and memory switched off. Never remove these limits. If the Codex CLI cannot confirm them, stop.
- If ReadBack reports tool activity or an unverified response, stop. The paper may already have been passed to a tool. Do not resend, resume or start another run. Show the author the warning and keep the marker file.
- With your own subagents the limits are your instructions, and ReadBack cannot check them. If a subagent says it searched the web or opened anything outside its task folder, stop and tell the author.
- An ordinary interruption can continue with the identical command plus `--resume`. Work by your own subagents continues with `trial-submit`, or with the identical command if the task folder is gone.
- Reports contain full page images of the paper. Never upload or share them, or the `.readback` folder, for the author.
