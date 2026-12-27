#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf==1.27.2.3"]
# ///
"""ReadBack presentation analysis for finished research PDFs."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from rb3 import locations, quick, quick_render
from rb3.display import SCALES, headline
from rb3.engine import Codex, check_safety, read
from rb3.pipeline import execute, load_input, prepare
from rb3.render import data_for, write_report


def positive(n):
    if not 1 <= int(n) <= 200:
        raise argparse.ArgumentTypeError("Choose 1 to 200")
    return int(n)


def parser():
    ap = argparse.ArgumentParser(description=__doc__)
    commands = ap.add_subparsers(required=True, dest="command")

    # Versioned trial commands leave historical report reconstruction untouched.
    a = commands.add_parser("trial-read", help="skim a paper, Quick by default or --full; sends selected text and crops to the reader")
    a.add_argument("source", type=Path)
    a.add_argument("--out", required=True, type=Path)
    a.add_argument("--provider", choices=["auto", "codex", "host"], default="auto",
                   help="auto: Codex inside a Codex session, otherwise subagents of the agent running this command (host)")
    a.add_argument("--model", help="the reader's model: a Codex model ID, or the name of the host agent's model. Rereads and comparisons need it")
    a.add_argument("--codex")
    a.add_argument("--full", action="store_true")
    a.add_argument("--resume", action="store_true")
    a.add_argument("--previous", type=Path)
    a.add_argument("--previous-source", type=Path)
    a.add_argument("--language", choices=["en", "zh"])
    a.add_argument("--conversation-language", choices=["en", "zh"])
    a = commands.add_parser("trial-submit", help="hand the answers of host subagents back and go on: next wave (exit 3) or report (exit 0); no model calls")
    a.add_argument("root", type=Path, help="the run folder: --out of trial-read")
    a.add_argument("--answers", type=Path, help="JSON keyed by task id; default is answer.json in each task folder")
    a = commands.add_parser("trial-report", help="rebuild a report offline, without any model calls")
    a.add_argument("root", type=Path)
    a.add_argument("--source", required=True, type=Path)
    a.add_argument("--out", required=True, type=Path)
    a.add_argument("--previous-source", type=Path)
    a.add_argument("--language", choices=["en", "zh"])
    a.add_argument("--conversation-language", choices=["en", "zh"])
    a.add_argument("--peer-run", action="append", default=[], type=Path)
    a.add_argument("--peer-source", action="append", default=[], type=Path)
    a.add_argument("--catalog", type=Path)
    a.add_argument("--focus-peer")
    a.add_argument("--replace", action="store_true", help="atomically replace an existing local HTML after validation")
    a.add_argument("--display-scale",choices=["preserve","stretch-1"],default="preserve",help="preserve historical display unless explicitly upgrading into a new report")
    def reader_of_run(a):
        a.add_argument("root", type=Path, help="folder of a finished first read")
        a.add_argument("--source", required=True, type=Path)
        a.add_argument("--provider", choices=["auto", "codex", "host"], default="auto", help="as for trial-read")
        a.add_argument("--model", help="defaults to the model of the first read")
        a.add_argument("--codex")
        a.add_argument("--out", type=Path, help="report to write; defaults to readback.html in the run folder")
        a.add_argument("--language", choices=["en", "zh"])
        a.add_argument("--conversation-language", choices=["en", "zh"])
    a = commands.add_parser("trial-annotate", help="add page highlights and suggested edits to a finished read; at most 2 model calls, no reread")
    reader_of_run(a)
    a.add_argument("--only", choices=["highlights", "suggestions"])
    a = commands.add_parser("trial-try", help="skim the text with the suggested edits in place and compare; 7 model calls, PDF untouched")
    reader_of_run(a)
    a.add_argument("--resume", action="store_true")
    a = commands.add_parser("trial-rescore", help="count a finished read again under the current score rule, into a new folder; no model calls")
    a.add_argument("root", type=Path, help="folder of a finished first read")
    a.add_argument("--source", required=True, type=Path)
    a.add_argument("--out", required=True, type=Path, help="new run folder")
    a = commands.add_parser("trial-peers", help="find the 3 most similar accepted papers from the author's venue, prepare them, then with --read read and compare")
    reader_of_run(a)
    a.add_argument("--work", required=True, type=Path, help="folder for the comparison papers")
    a.add_argument("--venue", help="the venue the paper is for, such as ICML, IJCAI, ICLR or ACL, with or without a year. "
                   "Another venue, or 'unsure', uses ICLR 2026 and says so")
    a.add_argument("--catalog", type=Path, help="your own list of papers, in place of a venue")
    a.add_argument("--read", action="store_true", help="second stage, after you have looked at every crop")
    a.add_argument("--jobs", type=int, choices=range(1, 13), default=8, help="model calls at the same time")
    a = commands.add_parser("doctor", help="offline dependency and writable-output check; no provider calls")
    a.add_argument("--out", type=Path)

    def extract_args(a):
        a.add_argument("pdf", type=Path)
        a.add_argument(
            "--main-end", type=positive, help="last page containing main figures"
        )
        a.add_argument("--max-pages", type=positive, default=60)
        a.add_argument("--boxes", type=Path, help="full manual crop list, PDF points")

    def dest(a):
        a.add_argument("--out", required=True, type=Path, help="new directory")

    def report_args(a):
        a.add_argument(
            "--language",
            choices=("en", "zh"),
            help="opening language for Quick and Full overviews (default en)",
        )
        a.add_argument(
            "--scale",
            type=int,
            choices=SCALES,
            default=10,
            help="display the skim score out of 5 or 10 (default 10 for v0.3.6+)",
        )
        a.add_argument(
            "--catalog", type=Path, help="optional local JSON list of reference papers"
        )
        a.add_argument(
            "--peer-run",
            action="append",
            default=[],
            type=Path,
            help="saved baseline (repeatable with --compare, otherwise closest accepted only)",
        )

        a.add_argument(
            "--peer-source",
            type=Path,
            action="append",
            default=[],
            help="prepared source per explicit reference, if stored separately",
        )
        a.add_argument(
            "--peer-library",
            type=Path,
            help="local reference runs stored in DIR/FORUM_ID or DIR/FORUM_ID/run",
        )

    def reader_args(a):
        dest(a)
        report_args(a)
        a.add_argument(
            "--provider",
            required=True,
            choices=["codex"],
            help="Quick sends the title, abstract, introduction, conclusion and main exhibit crops to your Codex service. Location checking uses the selected text and captions. Sharing HTML also shares full page previews. Full and evidence-only also send all extracted pages.",
        )
        a.add_argument(
            "--model", help="pin a Codex model ID to enable replay and comparisons"
        )
        a.add_argument("--codex", help="path to a compatible executable")
        a.add_argument("--forum", default="", help="known public OpenReview forum ID")
        a.add_argument(
            "--previous", type=Path, help="use previous run's checklist and compare"
        )
        a.add_argument(
            "--add-caption",
            nargs=2,
            action="append",
            metavar=("EXHIBIT", "SENTENCE"),
            default=[],
        )
        modes = a.add_mutually_exclusive_group()
        modes.add_argument(
            "--full",
            action="store_true",
            help="also send extracted full text for five questions, figure and peer diagnostics (32 calls). Default Quick uses 9 calls.",
        )
        modes.add_argument(
            "--evidence-only",
            action="store_true",
            help="run the v0.3.1 figure checks alone (legacy protocol)",
        )
        a.add_argument("--jobs", type=int, choices=range(1, 5), default=3)
        a.add_argument(
            "--resume",
            action="store_true",
            help="recover an interrupted run using sealed answers",
        )

    a = commands.add_parser("prepare", help="offline PDF extraction and contact sheet")
    extract_args(a)
    a.set_defaults(peer_library=None, peer_run=(), peer_source=(), catalog=None)
    dest(a)
    a = commands.add_parser(
        "read", help="read inspected input from prepare in independent sessions"
    )
    a.add_argument("source", type=Path)
    reader_args(a)
    a = commands.add_parser(
        "run", help="one command from PDF to report using automatic or supplied crops"
    )
    extract_args(a)
    reader_args(a)
    a = commands.add_parser(
        "report", help="offline re-render with one closest accepted match"
    )
    a.add_argument("root", type=Path)
    a.add_argument("--source", type=Path)
    a.add_argument(
        "--compare", action="store_true",
        help="private local comparison with extracted pages and verified peer crops, text and retellings",
    )
    a.add_argument("--out", required=True, type=Path, help="new .html file")
    a.add_argument(
        "--compare-source", action="append", default=[], type=Path,
        help="repeatable prepared paper to compare locally without model readings",
    )
    a.add_argument("--focus-peer", help="initial comparison ID; does not affect matching")
    report_args(a)
    a.add_argument(
        "--repeat-run",
        type=Path,
        action="append",
        default=[],
        help="unchanged independent reread locked to this baseline, repeatable",
    )
    return ap


def quick_options(a):
    if (
        a.catalog
        or a.peer_library
        or a.peer_run
        or a.peer_source
        or getattr(a, "repeat_run", ())
        or getattr(a, "forum", "")
        or getattr(a, "add_caption", ())
    ):
        raise ValueError(
            "For a local Quick catalog, use report --compare after reading. Quick excludes repeat series, forum and simulation. "
            "Use --full on a new baseline only if you intend to send full text."
        )


def main(argv=None):
    a = parser().parse_args(argv)
    os.umask(0o077)
    if a.command in ("trial-read", "read", "run"):
        check_safety(a.out)
    if a.command == "trial-submit":
        from rb3 import host
        check_safety(a.root)
        a = host.trial_submit(a, more)  # the waiting command's own options once the wave is complete
        if a is None:
            return
    if a.command == "trial-rescore":
        from rb3 import standing, trial, trial_scale
        old, new = trial.rescore(a.root, a.source, a.out)
        def line(r):
            z = trial_scale.project(r["paper"]["score"], r.get("displayScale"))
            return "withheld" if not z else f'{z["mark"]:.1f} / 10 (unrounded {z["raw"]:.4f}, {standing.line(standing.beats(z), "en")})'
        marked = [u for u in new["paper"]["units"] if u["role"] == "access"]
        print(f'Rule {trial.rule_of(old)} -> {trial.rule_of(new)}. ReadBack Score: {line(old)} -> {line(new)}')
        for u in marked:
            print(f'  shown, not scored: {u["id"]} "{u["text"]}"')
        print(f"New run folder: {a.out.resolve()}")
        return
    if a.command in ("trial-annotate", "trial-try", "trial-peers"):
        return more(a)
    if a.command == "doctor":
        import importlib.util
        import json
        result = {"python": list(sys.version_info[:3]), "pythonOK": sys.version_info >= (3, 10),
                  "pymupdf": importlib.util.find_spec("pymupdf") is not None,
                  "providerProbed": False, "networkUsed": False}
        if a.out:
            import tempfile
            a.out.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=a.out):
                result["outputWritable"] = True
        print(json.dumps(result))
        return
    if a.command in ("trial-read", "trial-report"):
        from rb3 import trial
        host = None
        if a.command == "trial-read" and a.provider != "codex":
            from rb3 import host
            host = host if host.choose(a.provider) == "host" else None
        if host:
            host.trial_read(a)  # exits with code 3 while tasks wait for the agent's subagents
            root, dest = a.out, a.out / "readback.html"
        elif a.command == "trial-read":
            model = Codex(a.model, a.codex)
            print("ReadBack sends the title, abstract, introduction, conclusion and main figures to your Codex service" + (", plus the full text" if a.full else "") + ".", file=sys.stderr)
            trial.execute(a.source, a.out, model, full=a.full, previous=a.previous,
                          previous_source=a.previous_source, resume=a.resume,
                          language=a.language or a.conversation_language)
            root, dest = a.out, a.out / "readback.html"
        else:
            root, dest = a.root, a.out
        attach = dict(references=getattr(a, "peer_run", ()), peer_sources=getattr(a, "peer_source", ()),
                      catalog=getattr(a, "catalog", None))
        if a.command == "trial-report" and not any(attach.values()):
            # Comparison papers read earlier for this run stay in its report.
            from rb3 import peerset
            attach = peerset.recall(root) or attach
        data = trial.assemble(root, a.source, language=a.language,
                              conversation_language=a.conversation_language, **attach,
                              focus=getattr(a, "focus_peer", None),
                              previous_source=a.previous_source,display_scale=getattr(a,"display_scale","preserve"))
        report = trial.write_report(data, dest, replace=getattr(a, "replace", False)).resolve()
        print("\n".join(trial.digest_lines(data) + [f"Report: {report}"]))
        return
    fast = a.command in ("read", "run") and not a.full and not a.evidence_only
    if fast:
        quick_options(a)
    elif a.command in ("read", "run") and a.language and a.evidence_only:
        raise ValueError("--language requires a Quick or Full overview")
    if a.peer_library and not a.peer_library.is_dir():
        raise ValueError("Missing local peer library")
    if (a.peer_run or a.peer_library or a.peer_source) and not a.catalog:
        raise ValueError("No catalog for the selected peer runs")
    if a.peer_source and len(a.peer_source) != len(a.peer_run):
        raise ValueError("Supply one --peer-source per --peer-run")
    options = {
        "catalog": a.catalog,
        "references": a.peer_run,
        "repeats": getattr(a, "repeat_run", ()),
        "peer_sources": a.peer_source,
        "library": a.peer_library,
        "scale": getattr(a, "scale", 10),
    }
    if a.command in ("run", "read", "report"):
        print("Private report · sharing HTML can disclose full manuscript pages, including earlier drafts.", file=sys.stderr)
    if a.command == "report":
        src = a.source or a.root / "input"
        if (a.compare_source or a.focus_peer) and not a.compare:
            raise ValueError("Use --compare to include the other manuscript")
        if a.compare:
            from rb3 import workspace
            print("Comparison includes extracted texts and reference material. Keep the HTML private.", file=sys.stderr)
            data = workspace.assemble(
                src, a.root, language=a.language or "en", sources=a.compare_source,
                focus=a.focus_peer, **options,
            )
            writer = write_report if "overview" in data else quick_render.write_report
            path = writer(data, a.out)
        elif read(a.root / "run.json").get("protocol") in quick.PROTOCOLS:
            quick_options(a)
            data = quick_render.data_for(
                src, a.root, scale=a.scale, language=a.language or "en"
            )
            path = quick_render.write_report(data, a.out)
        else:
            overview = quick_render.full_overview(a.root, a.scale, a.language or "en", src)
            if a.language and overview is None:
                raise ValueError("--language requires a Quick or Full overview")
            data = data_for(src, a.root, overview=overview, **options)
            path = write_report(data, a.out)
        if "display" in data:
            print(headline(data["display"]), file=sys.stderr)
        print(path.resolve())
        return
    if a.command in ("prepare", "run"):
        folder = a.out if a.command == "prepare" else a.out / "input"
        if a.command == "run" and a.resume:
            from rb3.engine import digest

            doc, _ = load_input(folder)
            if digest(a.pdf.read_bytes()) != doc["pdf_sha256"]:
                raise ValueError("Cannot resume with a different PDF")
        else:
            if a.out.exists():
                raise FileExistsError(
                    "Use a new output directory. Existing work will not be overwritten."
                )
            doc = prepare(
                a.pdf,
                folder,
                main_end=a.main_end,
                crops=read(a.boxes) if a.boxes else None,
                max_pages=a.max_pages,
            )
        print(
            f"{len(doc['pages'])} pages · {len(doc['exhibits'])} exhibits · {folder.resolve()}",
            flush=True,
        )
        if a.command == "prepare":
            try:
                _, warnings, _ = quick.preflight(doc)
            except ValueError as exc:
                warnings = [*doc["warnings"], str(exc)]
            for warning in warnings:
                print(warning, file=sys.stderr)
            crops = quick_render.check_crops(doc)
            if crops:
                print("Check for shallow or overlapping crops: " + ", ".join(crops), file=sys.stderr)
            print(
                "Local preview only · inspect quick.txt and available crops in images/. No model calls. Reports embed full selected pages. Keep private."
            )
            return
        if not fast:
            for warning in doc["warnings"]:
                print(warning, file=sys.stderr)
    else:
        folder = a.source
    if len(dict(a.add_caption)) != len(a.add_caption):
        raise ValueError("Supply one complete caption addition per exhibit")
    if a.add_caption and not a.previous:
        raise ValueError("Add --previous to compare a simulated caption addition")
    if fast:
        if a.command == "read":
            doc, _ = load_input(folder)
        for warning in quick.preflight(doc)[1]:
            print(warning, file=sys.stderr)
    engine = Codex(a.model, a.codex)
    print(
        "Reader service ·", engine.version, engine.model or "default model", flush=True
    )
    if fast:
        print("Quick · selected sections and exhibit crops · no Full Read", flush=True)
        record = quick.execute(
            folder,
            a.out,
            engine,
            workers=a.jobs,
            previous=a.previous,
            resume=a.resume,
            embedded=a.command == "run",
        )
        locations.capture(folder, a.out, record, engine, a.previous)
        data = quick_render.data_for(
            folder, a.out, scale=a.scale, language=a.language or "en"
        )
        path = quick_render.write_report(data, a.out / "report.html")
        print(headline(data["display"]))
        print(path.resolve())
        return
    record = execute(
        folder,
        a.out,
        engine,
        previous=a.previous,
        forum=a.forum,
        workers=a.jobs,
        additions=dict(a.add_caption),
        resume=a.resume,
        embedded=a.command == "run",
        story=False if a.evidence_only else "skim",
    )
    locations.capture(folder, a.out, record, engine, a.previous)
    overview = quick_render.full_overview(a.out, a.scale, a.language or "en", folder)
    data = data_for(folder, a.out, overview=overview, **options)
    path = write_report(data, a.out / "report.html")
    if "display" in data:
        print(headline(data["display"]))
    else:
        print(
            "Figure-backed claim recall" if a.evidence_only else "Skim retention",
            data["score"] if data["score"] is not None else "N/A",
        )
    print(path.resolve())


def more(a, checker=None):
    """Commands that add to a finished first read. Each ends by writing the one report again.

    With subagents of the author's agent as readers, a command stops with exit
    code 3 while tasks wait, exactly as `trial-read` does. `checker` is the reader
    `trial-submit` uses to look at a wave's answers before anything is stored for good.
    """
    reader = checker
    if not reader and a.provider != "codex":
        from rb3 import host
        if host.choose(a.provider) == "host":
            reader = host.Reader(a.model, a.root, stage=a.command[6:], steps=a.root / "try" if a.command == "trial-try" else None)
            if a.command == "trial-try" and not reader.fresh:
                a.resume = True  # tasks of this try were handed out already
    if not reader or (a.command == "trial-peers" and not a.read):
        # Preparing the comparison papers asks no reader; it only words its last line for the one in use.
        return _more(a, reader)
    from rb3 import host
    try:
        if checker:
            return _more(a, reader)
        with reader.progress():
            _more(a, reader)
    except host.Pending:
        if checker:
            raise
        host.wait(reader, dict(command=a.command, source=str(a.source.resolve()), model=reader.model,
                               out=str(a.out.resolve()) if a.out else None, language=a.language,
                               conversation_language=a.conversation_language, only=getattr(a, "only", None),
                               resume=a.command == "trial-try", work=str(a.work.resolve()) if getattr(a, "work", None) else None,
                               catalog=str(a.catalog.resolve()) if getattr(a, "catalog", None) else None,
                               read=getattr(a, "read", False), jobs=getattr(a, "jobs", 8)))
    host.done(reader)


def _more(a, reader):
    from rb3 import annotate, peerset, standing, trial, trial_scale, tryout, venues

    root = a.root
    check_safety(root)
    record = trial.load(root, a.source)
    lang = a.language or a.conversation_language
    zh = lang == "zh"
    where = "subagents of the agent you are using" if reader else "your Codex service"
    first = not reader or reader.once("sent")  # a later pass of the same command says nothing twice

    def engine():
        if reader:
            if a.command != "trial-annotate" and reader.model != record["engine"].get("model"):
                raise ValueError("Use the reader of the first read: " + str(record["engine"].get("model"))
                                 + (" through Codex (--provider codex)" if record["engine"].get("provider") != "host" else ""))
            if a.command != "trial-annotate" and reader.model == "unknown":
                raise ValueError("The first read did not record its reader's model, so nothing can be shown to share it. "
                                 "Start a new first read with --model.")
            return reader
        model = a.model or record["engine"].get("model")
        if a.model and a.model != record["engine"].get("model") and a.command != "trial-annotate":
            raise ValueError("Use the model of the first read: " + str(record["engine"].get("model")))
        return Codex(model, a.codex)

    def report():
        data = trial.assemble(root, a.source, language=a.language, conversation_language=a.conversation_language,
                              **peerset.recall(root))
        dest = trial.write_report(data, a.out or root / "readback.html", replace=True).resolve()
        return data, dest

    if a.command == "trial-annotate":
        names = (a.only,) if a.only else annotate.NAMES
        need = annotate.missing(root, a.source, record, names)
        if need:
            if first:
                print("ReadBack sends the " + ("full text" if record["full"] else "title, abstract, introduction, conclusion and captions")
                      + f" to {where} once more, to mark where each contribution is stated and to suggest edits. Nothing is reread.",
                      file=sys.stderr)
            done = annotate.run(root, a.source, engine(), names)
            print("Added: " + (", ".join(done) or "nothing"))
        else:
            print("Nothing to add: this run already has them.")
        data, dest = report()
        print("\n".join(trial.digest_lines(data) + [f"Report: {dest}"]))
        return
    if a.command == "trial-try":
        from rb3 import nextstep, pipeline

        stored = tryout.load(root, a.source, record) if (Path(root) / tryout.FOLDER / "tryout.json").exists() else None
        if stored and nextstep.have(root, pipeline.load_input(a.source)[0], record, stored):
            raise ValueError("The suggestions were already tried for this run. Rebuild the report to see the result.")
        if not stored:
            if first:
                print(f"ReadBack sends the title, abstract, introduction, conclusion and main figures to {where}, with the suggested edits in place.", file=sys.stderr)
            tryout.execute(root, a.source, engine(), resume=a.resume, language=lang)
        # One more call, only for the edited contributions readers still tell the same way.
        doc = pipeline.load_input(a.source)[0]
        fresh = tryout.load(root, a.source, record)
        if fresh and not nextstep.have(root, doc, record, fresh):
            if not reader or reader.once("next step"):
                print(f"ReadBack sends the text of the paper and the three new retellings to {where} once more, "
                      "to find where to look next. Nothing is reread.", file=sys.stderr)
            tryout.follow(root, a.source, engine(), record)
        data, dest = report()
        before, after = data["own"], data["tryout"]
        full = tryout.load(root, a.source, record)
        if not after or not full:
            raise ValueError("The try finished but could not be verified. Nothing was added to the report.")
        names = {u["id"]: u["name"]["zh" if zh else "en"] for u in before["units"]}
        up = after.get("gain") is not False
        out = trial_scale.project(full["score"], record.get("displayScale")) if record.get("displayScale") else full["score"]
        if up:
            was = "lower range" if before["score"]["mark"] < trial.LOW else f'{before["score"]["mark"]:.1f}'
            lines = [f'ReadBack Score with the suggested edits: {was} -> {after["score"]["mark"]:.1f} / 10',
                     (f'{standing.line(before["beats"], lang or "en")} -> ' if before["score"]["mark"] >= trial.LOW else "")
                     + standing.line(after["beats"], lang or "en"),
                     "This is one measurement of the suggested wording, not of a revised paper. Do not promise the author a higher score."]
        else:
            lines = ["These edits did not raise the total score yet. Tell the author so in one honest sentence, without numbers. "
                     "Then give the most useful next step below and ask whether to look at that place.",
                     "Only if the author asks for the numbers: "
                     + (f'{before["score"]["mark"]:.1f} -> {out["mark"]:.1f} / 10, points {before["score"]["got"]:g} -> {out["got"]:g} of {out["of"]}.'
                        if before["score"] and out else "no total score.")]
        edits = {x["id"]: x for x in after["applied"]}
        for row in after["outcome"]:
            item, head = edits[row["id"]], f'  {row["id"]} {names.get(row["id"], "")}: '
            if row["state"] == "clearer":
                lines.append(head + "readers now tell more of this.")
            elif row["state"] == "less":
                lines.append(head + "came through less clearly. The original wording worked better here. Drop this suggestion.")
            else:
                lines.append(head + ("no reading gets it backwards now, but it is not told in full yet."
                                     if row.get("righted") else "readers tell this the same as before."))
                if row.get("said"):
                    lines.append(f'    Readers now say: "{row["said"]["quote"]}"')
                if row.get("passage"):
                    lines.append(f'    Closest passage in the paper ({row["passage"]["section"]}, page {row["passage"]["page"]}): "{row["passage"]["quote"]}"')
                if row.get("cause"):
                    lines.append("    " + row["cause"]["zh" if zh else "en"] + " This is a guess. Say it as one.")
                if row.get("next"):
                    lines.append("    Next thing to try: " + row["next"]["zh" if zh else "en"])
            lines.append(f'    tried ({item["kind"]}, {item["section"]}): "{item["text"]}"')
        worse = nextstep.others(record["paper"]["units"], full["units"], full["items"])
        if worse:
            lines.append("Only if the author asks about the result: not edited, but came through less clearly in this try: "
                         + ", ".join(f'{k} {names.get(k, "")}'.strip() for k in worse) + ".")
        print("\n".join(lines + [f"Report: {dest}"]))
        return
    if a.catalog and getattr(a, "venue", None):
        raise ValueError("Give a venue or your own list, not both")

    def nothing(plan):
        # A normal result, not an error: the command ends well, and whoever runs it is told to stop here.
        said = peerset.nothing(plan)
        return (f'{said["en"]}\n{said["zh"]}\n'
                "This is the result, not an error. Tell the author and stop here: do not run the command again, "
                "do not use --read, and do not pick comparison papers by hand.")
    if not a.read:
        plan, notes = peerset.prepare(root, a.source, a.work, a.catalog, venue=getattr(a, "venue", None))
        if not notes:
            print(nothing(plan))
            return
        came = peerset.origin(plan)
        head = "The comparison paper" if len(notes) == 1 else f"The {len(notes)} comparison papers"
        if came:
            print(f"{head}, matched on this computer. Only public list pages, abstract pages and PDFs were requested.\n"
                  f'{came["en"]}\n{came["zh"]}')
        else:
            print(f"{head}, the most similar in your list, matched on this computer. Only public PDFs were requested.")
        for n in notes:
            print(f'\n{n["id"]} · {n["title"]}\n  ' + (n["venue"] + " · " if n.get("venue") else "")
                  + f'{n["url"]} · similarity {n["similarity"]:.2f}'
                  + f'\n  {n["pages"]} pages · {n["exhibits"]} figures and tables · {n["folder"]}')
            for w in n["warnings"]:
                print("  " + w)
            if n["crops"]:
                print("  Check for shallow or overlapping crops: " + ", ".join(n["crops"]))
        calls = len(notes) * peerset.CALLS[record["full"]] + 1
        print(f"\nNo paper has been read yet. Before reading: open contact.png and quick.txt in each folder above and look at EVERY crop. "
              "A figure or table must show all of its artwork and nothing of its neighbours. To fix one, copy boxes.json, edit the box, and run\n"
              f'  prepare {a.work}/<id>/paper.pdf --out {a.work}/<id>/fixed --boxes <your boxes.json>\n'
              "The folder named fixed is then read instead of source. Never change a crop after a paper has been read.\n"
              f"When every crop is right, run this command again with --read. That is {calls} model calls"
              + (f". The {['two', 'three'][len(notes) - 2]} papers share each wave of tasks." if reader and len(notes) > 1 else "."))
        return
    if not (a.work / "plan.json").exists():
        raise ValueError("Prepare the comparison papers first: run this command without --read, then look at every crop.")
    plan = peerset.saved(a.work)
    if getattr(a, "venue", None) and not venues.same(plan.get("venue"), venues.resolve(a.venue)):
        raise ValueError("The prepared papers were chosen for another venue. Use a new --work folder for this one.")
    if not plan["papers"]:
        print(nothing(plan))  # before any reader is started: there is nothing to read
        return
    catalog = peerset.catalog_of(a.work, a.catalog)
    model = engine()
    if reader:
        reader.labels = [trial.short_name(p["title"]) for p in plan["papers"]]
    if first:
        print(f"ReadBack sends the title, abstract, introduction, conclusion and main figures of each comparison paper to {where}"
              + (", plus the full text" if record["full"] else "") + ". Your own paper is not sent again.", file=sys.stderr)
    pairs = peerset.read_all(root, a.source, a.work, model, jobs=a.jobs, language=lang)
    if not pairs:
        raise ValueError("None of the comparison papers could be read. Your report is unchanged.")
    peerset.remember(root, a.work, catalog)
    data, dest = report()
    winner = next((run for run, src in pairs if trial.read(run / "trial.json")["paper"]["title"] ==
                   next((p["paper"]["title"] for p in data["peers"] if p["id"] == data["focus"] and p.get("paper")), None)), None)
    if winner:
        # One more call so the paper compared in depth gets its branches and observations too.
        src = next(s for r, s in pairs if r == winner)
        if annotate.missing(winner, src, trial.load(winner, src), ("suggestions",)):
            annotate.run(winner, src, model.view(winner.parent.name, winner) if reader else model, ("suggestions",))
            data, dest = report()
    chosen = next((p for p in data["peers"] if p["id"] == data["focus"]), None)
    lines = trial.digest_lines(data)
    if chosen and chosen.get("paper") and chosen["paper"]["score"]:
        lines.append(f'Comparison paper: {chosen["title"]}, ReadBack Score '
                     + trial.spoken(chosen["paper"]["score"], chosen["paper"]["beats"], lang or "en").replace(" · ", ", ")
                     + (". It is the only comparison paper." if data["choice"]["near"] == 1 else
                        f'. {data["choice"]["ok"]} of the {data["choice"]["near"]} most similar accepted papers could be scored.'))
    else:
        lines.append("No comparison paper could be scored.")
    came = (data["choice"].get("origin") or {}).get(lang or "en")
    if came:
        lines.append("Where the comparison papers came from: " + came)
    print("\n".join(lines + [f"Report: {dest}"]))


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        TypeError,
        LookupError,
        OSError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exc:
        print("ReadBack:", exc, file=sys.stderr)
        raise SystemExit(2)
