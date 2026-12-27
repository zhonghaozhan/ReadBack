# ReadBack guide

`RB` is the absolute path of `scripts/present.py`. All commands run as `uv run --script "$RB" …`.

## What each command sends

| Command | Runs where | Sends |
| --- | --- | --- |
| `doctor`, `prepare`, `trial-report`, `trial-rescore`, `trial-submit` | Your computer | Nothing |
| `trial-read` | The reader's model service | Title, abstract, introduction, conclusion, main figures and tables |
| `trial-read --full` | The reader's model service | The above plus the text of every page |
| `trial-annotate`, `trial-try` | The reader's model service | The same parts as the read they belong to, nothing more |
| `trial-peers` | aclanthology.org, proceedings.mlr.press, raw.githubusercontent.com, ijcai.org, proceedings.iclr.cc | Only requests for public pages: a venue's list of papers, up to 120 abstract pages, up to three PDFs (a few more if one cannot be had). Your title, abstract and venue are matched on your computer and never sent. A site sees which public pages were asked for and can guess the rough topic from them |
| `trial-peers --read` | The reader's model service | The same parts of the public papers chosen, three at most. Your own paper is not sent again |

The reader is chosen by `--provider`, in the same way for every command that needs one. `auto`, the default, is Codex inside a Codex session and `host` everywhere else. `codex` starts `codex exec` readers on your Codex account. `host` hands each step to a fresh subagent of the agent you are using, so the text goes to that agent's model service.

## Reading with your agent's own subagents

A command that needs a reader writes the steps it cannot answer yet as tasks and stops with exit code 3. Each task is a folder in a private temp folder with `prompt.txt`, `schema.json` and the images of that step, and nothing else. `tasks.json` beside them lists the tasks, each with a `brief` to give to one fresh subagent. The subagent's answer goes into `answer.json` in the task folder.

`trial-submit RUN` checks every answer against its schema and the step's own rules, stores the good ones and names the others. `RUN` is always the folder of the first read, whichever command is waiting. It can also take `--answers FILE`, a JSON object keyed by task id. When the wave is complete it goes straight on: it writes the next wave and stops with exit code 3 again, or after the last wave finishes the command, writes the report and ends with exit code 0. The temp folder is removed at that point. Running the same command again also continues from what is stored, and writes the waiting tasks again if their folder is gone.

| Command | Tasks | Waves |
|---|---|---|
| `trial-read` | 13 | 5: 4, 1, 1, 5, 2 |
| `trial-read --previous` (reread) | 7 | 3: 3, 3, 1 |
| `trial-annotate` | up to 2 | 1 |
| `trial-try` | 7, or 8 | 3: 3, 3, 1, then 1 more task when readers still tell an edited contribution the same way |
| `trial-peers --read` | 34 for three papers, 23 for two, 12 for one | 6: 12, 3, 3, 12, 3, 1 for three papers; 8, 2, 2, 8, 2, 1 for two; 4, 1, 1, 4, 1, 1 for one |

The two steps that mark where each contribution is stated and suggest edits are listed as `optional`, and so is the last task of a trial. Beside a first read they join its fourth and fifth wave. When every other answer of a wave is stored and an optional one is missing or unusable, it is left out and the command goes on: the score and the report do not wait for it, and `trial-annotate` asks for it again later. The comparison papers put their tasks into the same waves. If one of them cannot be read, the others go on.

The run records the reader as `host`, the model name given with `--model` (`unknown` without it), and that the readers were isolated by instruction. ReadBack cannot see what a subagent did, so it never records this as checked. Trying the edits and reading comparison papers need the reader and model of the first read, so they are refused after a read recorded as `unknown` or made by the other reader.

The first `uv run` downloads PyMuPDF. After that, add `--offline` after `uv run` if you want to be sure nothing is fetched.

## Fixing the input

ReadBack works best on English papers with a text layer and numbered captions. It reads up to 60 pages by default (`--max-pages`). If it picks up appendix figures, pass `--main-end PAGE` with the last page of the main text.

If a figure shows only its caption in `contact.png`, copy `boxes.json` from the prepared folder and edit that entry:

```json
{"id": "F3", "page": 9, "box": [64, 50, 531, 250], "caption": "Figure 3: …"}
```

Coordinates are PDF points from the top left of the page. Include the caption, keep every other entry, and run `prepare` again into a new folder with `--boxes fixed.json`.

## Compare with similar accepted papers

`trial-peers RUN --source SOURCE --work FOLDER --venue NAME` picks the papers close to your title and abstract from the venue you are submitting to, three at most, prepares them and stops. Check every crop and fix the bad ones into `FOLDER/<id>/fixed`, then run the same command with `--read --model MODEL`.

| `--venue` | Papers come from | Requested from |
| --- | --- | --- |
| ACL, EMNLP, NAACL, EACL, AACL, ARR | ACL 2026 main conference, the list in `assets/catalog` | aclanthology.org (PDFs) |
| ICML | ICML 2026, PMLR volume 306, without position papers | proceedings.mlr.press (list), raw.githubusercontent.com (PDFs) |
| IJCAI | IJCAI 2026 main track: the page's sections Main Track, Search and Uncertainty in AI, 694 titles when this was written. The special tracks are left out, and each paper's own page must say Main Track | ijcai.org |
| ICLR | ICLR 2026 conference papers | proceedings.iclr.cc |
| any other name, or `unsure` | ICLR 2026, and the output and the report say that the venue is not covered yet | proceedings.iclr.cc |

A year in the name is accepted and ignored. Without `--venue` the command stops and asks for it. If the PDF names a target, such as "Submitted to ICML 2027", the message suggests it for you to confirm.

Matching happens on your computer, with one table of word weights for every venue (`assets/catalog/words.json.gz`), so a similarity means the same whichever list a paper came from. A paper is close enough at a similarity of 0.13 or more, and only such papers are ever chosen, downloaded or read: up to three from your venue, and for the places still open, ICLR 2026 papers that are themselves close enough. If that gives one or two papers, you are compared with one or two. If it gives none, the command says in English and Chinese that no sufficiently similar paper was found and ends there: no PDF is downloaded, no model is called, your report stays as it is, and running the command again with the same `FOLDER` gives the same answer without a new request. The same holds for ICLR itself, for a venue that is not covered, for `unsure`, and for your own list (`--catalog`). Every paper is shown with its own venue, and one sentence in the output and the report says where the papers came from and how many were close enough.

ICML comes with abstracts for the whole volume. The IJCAI and ICLR pages list titles only, so ReadBack takes the 120 titles closest to your paper, requests those abstract pages, and ranks them. The sites can therefore see which public pages were requested, and nothing else: no title, abstract, venue or file of yours is sent. Those pages were picked because their titles resemble yours, so a site could guess the rough topic of your paper from them. The ICML PDFs are not on the PMLR site: they are kept on GitHub (raw.githubusercontent.com, in the `mlresearch/v306` repository that PMLR links to), so GitHub sees the request for each chosen ICML PDF. Requests use https, the user agent `ReadBack`, at most four connections, a fixed list of addresses, and size limits. A redirect off that list is refused. What comes back is parsed as data and shown as plain text.

If the network or a site fails, a transfer breaks off, or a page no longer looks as expected, the command explains it, keeps what it already has in `FOLDER`, and never switches to another venue or paper: run the same command again, and it asks only for what is still missing. This also holds after Ctrl-C: the abstract pages already fetched are kept. A download that arrives shorter than the site announced is tried once more and never kept. An abstract page that answers "not found" (404), or names another track, is remembered as such; one that fails or comes back unreadable is asked for again next time. A network failure is never reported as "no similar paper".

A paper whose PDF is not there (404 or 410), is not a PDF, is too large, or cannot be opened even when fetched a second time, counts as unavailable. This is ReadBack's rule, not proof that the file is gone for ever. Such a paper is replaced by the next close paper, with a note in the output and the report. If your venue had three close papers and none of its other close papers is left, ICLR 2026 is searched at that moment, with the same threshold, and a close ICLR paper takes the place; the sentence on where the papers came from then says that it stands in for a paper that could not be downloaded or opened. Only if ICLR has no close paper either (or the papers came from ICLR in the first place) does the comparison go on with the others, and the note says which paper could not be had. A PDF that cannot be opened is moved aside as `unusable-1.pdf` in the paper's folder, never deleted or overwritten. Running the command again with the same `FOLDER` reuses the saved choice without a new search. A folder prepared for one venue is refused for another, and so is a folder prepared by an earlier version, which chose papers by another rule: use a new folder.

The papers are read in the same mode as your paper and by the same reader and model. Codex makes several calls at a time (`--jobs`, 8 by default); your agent's subagents take the tasks of all of them in shared waves. That is 11 calls per paper after a normal read, or 28 after `--full`, plus one for the paper your report opens on: 12, 23 or 34 calls for one, two or three papers, and 29, 57 or 85 after `--full`. A paper that cannot be scored is left out, and the report says how many were scored. Your paper is compared with the highest unrounded score; if two are equal, with the more similar one. For an ACL venue, similar Findings papers are listed by title only.

Pass `--catalog papers.json` in place of `--venue` to use your own list. The same threshold applies: of the three most similar accepted papers in the list, only those at 0.13 or more are read.

## Compare with another paper

Read the other paper the same way, with the same model, then attach it:

```sh
uv run --script "$RB" trial-report .readback/first --source .readback/source \
  --peer-run .readback/peer --peer-source .readback/peer-source --out .readback/compare.html
```

Repeat the two `--peer` options to attach more papers, and use `--focus-peer ID` to choose which one opens first. The IDs come from an optional `--catalog papers.json`, a list of objects with `id`, `title`, `abstract`, `status` and `venue`.

## How the score works

1. The contributions are listed from the abstract. Each independent one has equal weight.
2. Three separate sessions skim the paper and retell it. They never see the list.
3. Each retelling is checked against each contribution: main idea 1, part of it 0.5, missing or reversed 0.
4. The share of points earned gives a raw score out of 10. To make differences easier to see, raw scores up to 5 are halved and higher ones become 1.5 × raw − 5. The result is shown to the nearest half.

A sentence that only says something can be obtained, such as "The code is publicly available", is not a contribution a reader could keep or lose. It is shown in the report and left out of the score. A sentence that says what was built or what it is for is scored as before. When in doubt it is scored.

The gauge compares the paper with 174 randomly drawn ICLR 2026 submissions, which were read with gpt-6.3-astra. Their middle half runs from 5.6 to 8.3 raw (3.4 to 7.5 as shown), with a median of 7.1 raw (5.6 as shown). "Higher than X% of reference papers" is the share of those 174 with a lower raw score. Another reader model may score higher or lower than that one, so with a different model the percentage is a rough guide.

Runs made before availability sentences were left out keep their old rule and their old reference (middle half 5.6 to 8.3 raw, median 7.0), and still open with the same score. Two papers are compared only under the same rule. `trial-rescore RUN --source SOURCE --out NEW` counts an old first read again under the current rule from its saved answers, into a new folder, without any model call.

The five questions and the figure check in a `--full` read never change the score. The five questions are checked against the same three retellings.

If one sentence of a retelling supports two points, both count and the report marks them to check. There is no score when a section or figure is missing or a judgment conflicts. The report still shows the retellings.

## Suggested edits and the trial

The Reread page lists wording to try for up to three contributions: what readers left out, where it is, and one wording. The list starts with the contributions that hold the most of the score and promises no score. `trial-try` reads the wording, only when the author asks: it goes into a copy of the extracted text, the PDF is not touched, three new sessions skim it, and the retellings are checked against the same list. One more call may follow for the contributions readers still tell the same way, to find the passage of the paper their telling resembles and one next thing to try. Its two quotes are checked word for word and a cause is given as a guess. The page then says, per edited contribution, whether readers tell more of it, the same, or less. Scores and the before and after chart appear only when the shown score went up. The run folder keeps the full result either way.

## Warnings

`tool-activity.json` or `reader-stop.json` in a run folder means ReadBack rejected a response because it saw, or could not rule out, tool use. The paper may already have been passed to that tool. Keep the file, stop, and do not rerun automatically.

Errors about the model, login, quota or connection are ordinary service failures. Fix the cause and repeat the same command with `--resume`.

A subagent's answer that fails its check three times ends that read without a score. Start a new read in a new folder. A comparison paper this happens to is left out.
