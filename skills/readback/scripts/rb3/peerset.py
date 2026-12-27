"""Find, fetch, prepare and read the accepted papers close to the author's: up to three, sometimes fewer or none.

Two stages on purpose. `prepare` works on this computer and ends by listing the
crops to look at. `read` starts only afterwards, so a wrong crop is fixed before
any paper is read. Both stages can be repeated and pick up where they stopped.

The author's title, abstract and venue are matched on this computer. Only public
list pages, abstract pages and PDFs are requested, from the addresses in `venues.ROUTES`.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import re
import shutil
import sys
import tempfile
import threading

from . import peers, pipeline, quick, quick_render, venues
from .engine import ReaderError, check_safety, digest, encode, read, write

MAX_PDF = venues.LIMITS["pdf"]
CALLS = {False: 11, True: 28}
PAGES = 150
REFETCH = 1  # times a downloaded PDF that cannot be opened is set aside and fetched again
OLD = ("This folder was prepared by an earlier version, which chose papers by another rule. Use a new --work folder. "
       "这个文件夹是旧版本准备的，选论文的规则已经改了，请换一个 --work 文件夹。")


def shipped_catalog():
    return peers.shipped()


def pdf_url(identifier):
    return venues.pdf_url(identifier)


def fetch(url, destination):
    """One public PDF from the fixed list of addresses over https. Nothing about the author's paper is sent."""
    if venues.kind_of(url) != "pdf":
        raise ValueError("Not the address of a paper's PDF")
    data = venues.get(url)  # complete, within the size limit and a PDF, or an error
    destination = Path(destination)
    if destination.exists():
        raise ValueError(f"{destination} is already there and is not overwritten")
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(data)
        os.replace(tmp, destination)
    finally:
        tmp.unlink(missing_ok=True)
    return destination


def choose(record, catalog):
    """Up to three accepted papers of the author's own list: the most similar ones, and only those close enough.

    The order is that of the list's own search. The gate is the one used for venues, on the same scale,
    so a paper that merely shares a word with the author's is not read. Listed-only papers are never candidates.
    """
    found = peers.search(Path(catalog), record["abstract"], title=record["paper"]["title"], limit=3)
    top = [m for m in found if m["eligible"]][:3]
    texts = {r.get("id") or r.get("openreview_forum"): r.get("abstract") or "" for r in peers._open(catalog) if isinstance(r, dict)}
    near = {r["id"] for r in venues.rank([dict(id=m["id"], title=m["title"], abstract=texts.get(m["id"], "")) for m in top],
                                         record["paper"]["title"], record["abstract"]) if r["similarity"] >= venues.CLOSE}
    return [m for m in top if m["id"] in near]


def _save(work, plan):
    """The plan, and for a venue the small list the report is built from: the chosen papers and those listed by title."""
    for name in ("plan.json", "catalog.json"):
        (Path(work) / name).unlink(missing_ok=True)
    write(Path(work) / "plan.json", plan)
    if plan.get("venue"):
        write(Path(work) / "catalog.json",
              [dict(id=p["id"], title=p["title"], abstract=p["abstract"], status="Main", venue=p["venue"]) for p in plan["papers"]]
              + [dict(id=p["id"], title=p["title"], abstract=p["abstract"], status="Findings", venue=p["venue"]) for p in plan["listed"]])


def catalog_of(work, given=None):
    """The list a plan's papers are looked up in when the report is built."""
    if given:
        return Path(given)
    try:
        own = read(Path(work) / "plan.json").get("venue")
    except (OSError, ValueError):
        own = None
    return Path(work) / "catalog.json" if own else peers.shipped()


def saved(work):
    """The plan in a work folder. One made by an earlier version is refused: it was chosen by another rule
    (papers that are not close, a shorter IJCAI list), and using it would repeat that choice without saying so."""
    plan = read(Path(work) / "plan.json")
    if plan.get("rule") != venues.RULE or not all(p.get("close", True) for p in plan["papers"]):
        raise ValueError(OLD)
    return plan


def _plan(record, work, catalog, venue, get, asked):
    path = Path(work) / "plan.json"
    if catalog:
        plan = dict(run=record["input"], rule=venues.RULE, catalog=digest(Path(catalog).read_bytes()),
                    papers=[dict(id=m["id"], title=m["title"], url=m["url"], pdf=pdf_url(m["id"]),
                                 similarity=m["similarity"]) for m in choose(record, catalog)])
        if not plan["papers"]:
            return plan  # nothing close in the author's list: nothing is written, downloaded or read
        Path(work).mkdir(mode=0o700, parents=True, exist_ok=True)
        if path.exists():
            saved(work)
            if read(path) != plan:
                raise ValueError("This folder holds the papers chosen for another run, venue or catalogue. Use a new --work folder.")
        else:
            write(path, plan)
        return plan
    target = venues.resolve(venue) if venue else None
    if path.exists():
        # A saved plan is used as it is: no new search, and nothing is requested but a PDF still missing.
        plan = read(path)
        if plan.get("run") != record["input"] or not plan.get("venue") or (target and not venues.same(plan["venue"], target)):
            if plan.get("run") == record["input"] and plan.get("rule") != venues.RULE:
                raise ValueError(OLD)
            raise ValueError("This folder holds the papers chosen for another run, venue or catalogue. Use a new --work folder. "
                             "这个文件夹里是为另一次阅读、另一个会议或另一份列表选的论文，请换一个 --work 文件夹。")
        return saved(work)
    if not target:
        raise ValueError(venues.ask(record.get("pageTexts") or ()))  # before anything is created or requested
    Path(work).mkdir(mode=0o700, parents=True, exist_ok=True)
    picked, spare, listed, state = venues.choose(target, record["paper"]["title"], record["abstract"], work, fetch=get, log=asked)
    plan = dict(run=record["input"], rule=venues.RULE, venue=dict(state, swapped=[], dropped=[]), papers=picked, spares=spare, listed=listed)
    _save(work, plan)
    return plan


def prepare(root, source, work, catalog=None, venue=None, get=None, asked=None, *, download=fetch):
    """Stage one: pick, download, prepare, and say which crops to look at. No model call.

    `catalog` is the author's own list (`--catalog`). Without it the papers come from the venue the
    author names. A network failure stops here and changes nothing: the same command can be run again.
    """
    from . import trial

    record = trial.load(root, source)
    if record.get("previous"):
        raise ValueError("Compare from the first read, not from a reread")
    work = Path(work)
    asked = asked if asked is not None else []
    plan = _plan(record, work, catalog, venue, get or venues.get, asked)
    notes, at = [], 0

    def without(paper, exc):
        """This one paper cannot be had. Only another close paper may take its place, and the report says so.
        With none left the comparison goes on with fewer papers, or with none."""
        nonlocal plan
        if not plan.get("venue"):
            raise exc
        state, ids = plan["venue"], {p["id"] for p in plan["papers"]}
        spares = [p for p in plan.get("spares") or [] if p.get("close") and p["id"] not in ids]
        if not spares and not state.get("iclr", state["key"] == venues.FALLBACK):
            # The venue had three close papers, so ICLR 2026 was never searched. It is searched now, once, with the
            # same gate. A network failure stops here with the plan as it was; the rerun comes back to this point.
            taken = ids | set(state.get("gone") or []) | {paper["id"]}
            taken |= {peers._title_key(t) for t in [p["title"] for p in plan["papers"]] + state["swapped"] + (state.get("dropped") or [])}
            spares = venues.replacements(state, taken, record["paper"]["title"], record["abstract"], work,
                                         fetch=get or venues.get, log=asked)
            state = dict(state, iclr=True, late=True)
            plan = dict(plan, spares=spares, venue=state)
            _save(work, plan)
        state = dict(state, gone=(state.get("gone") or []) + [paper["id"]])
        if spares:
            plan = dict(plan, papers=plan["papers"][:at] + [spares[0]] + plan["papers"][at + 1:], spares=spares[1:],
                        venue=dict(state, swapped=state["swapped"] + [paper["title"]]))
        else:
            plan = dict(plan, papers=plan["papers"][:at] + plan["papers"][at + 1:], spares=[],
                        venue=dict(state, dropped=(state.get("dropped") or []) + [paper["title"]]))
        _save(work, plan)

    while at < len(plan["papers"]):
        paper = plan["papers"][at]
        folder = _folder(work, paper["id"])
        folder.mkdir(mode=0o700, exist_ok=True)
        pdf = folder / "paper.pdf"
        ready = (folder / "source" / "input.sha256").exists()
        if not ready and (folder / "source").exists():
            raise ValueError(f"{folder / 'source'} is incomplete. Remove that folder and run the command again.")
        if not ready and (folder / "unusable").exists():
            without(paper, None)  # an earlier run found that no copy of this PDF can be opened
            continue
        try:
            if not pdf.exists():
                asked.append(paper["pdf"])
                download(paper["pdf"], pdf)
        except venues.Gone as exc:
            try:
                folder.rmdir()
            except OSError:
                pass
            without(paper, exc)
            continue
        if not ready:
            try:
                # Proceedings PDFs often carry long appendices. Past the usual 60 pages a paper could not be scored.
                pipeline.prepare(pdf, folder / "source", max_pages=PAGES)
            except (ValueError, RuntimeError) as exc:
                # The PDF on disk cannot be opened or used: perhaps a download cut short by an earlier version.
                # It is moved aside, never deleted or overwritten, and fetched again, REFETCH times at most.
                # A copy that arrived complete and still fails is final for this paper: no further request.
                shutil.rmtree(folder / "source", ignore_errors=True)  # made by the call above, a moment ago
                aside = [folder / f"unusable-{n}.pdf" for n in range(1, REFETCH + 1)]
                free = next((path for path in aside if not path.exists()), None)
                if free:
                    os.replace(pdf, free)
                    continue
                if not plan.get("venue"):
                    raise
                (folder / "unusable").write_text(type(exc).__name__ + "\n")
                continue
        doc, _ = pipeline.load_input(source_of(work, paper["id"]))
        try:
            warnings = quick.preflight(doc)[1]
        except ValueError as exc:
            warnings = [*doc["warnings"], str(exc)]
        notes.append(dict({k: v for k, v in paper.items() if k != "abstract"}, folder=str(source_of(work, paper["id"])),
                          pages=len(doc["pages"]), exhibits=len(doc["exhibits"]), warnings=warnings,
                          crops=quick_render.check_crops(doc)))
        at += 1
    return plan, notes


def origin(plan):
    """Where the comparison papers came from, in English and Chinese. Nothing for the author's own list."""
    return venues.origin(plan["venue"], plan["papers"]) if plan.get("venue") and plan["papers"] else None


def nothing(plan):
    """What to say when a plan holds no paper to compare with, in English and Chinese."""
    if plan.get("venue"):
        return venues.nothing(plan["venue"])
    return dict(en="No sufficiently similar paper was found in your list, so there is no comparison. "
                   "Nothing was downloaded, no model was called, and your report is unchanged.",
                zh="你的列表里没有找到足够相近的论文，所以没有做对照。没有下载论文，没有调用模型，你的报告没有变化。")


def _folder(work, identifier):
    return Path(work) / identifier


def source_of(work, identifier):
    """The prepared folder to read: a corrected one named `fixed` wins over the automatic one."""
    folder = _folder(work, identifier)
    return folder / "fixed" if (folder / "fixed").is_dir() else folder / "source"


class Limited:
    """The same engine, with a cap on how many answers are awaited at once."""

    def __init__(self, engine, jobs):
        self.engine, self.spec, self._slots = engine, engine.spec, threading.Semaphore(jobs)

    def call(self, prompt, images, schema):
        with self._slots:
            return self.engine.call(prompt, images, schema)


def read_all(root, source, work, engine, *, jobs=8, language=None):
    """Stage two: read each prepared paper in the mode of the author's run. Returns (run, source) pairs."""
    from . import trial

    record = trial.load(root, source)
    work = Path(work)
    plan = read(work / "plan.json")
    if plan["run"] != record["input"]:
        raise ValueError("The prepared papers belong to another run")
    rule = trial.rule_of(record)
    if trial._fingerprint(engine.spec, record["full"], rule) != record["fingerprint"] or not engine.spec.get("model"):
        raise ValueError("The comparison papers must be read with the same reader, model and version as your paper")
    for paper in plan["papers"]:
        check_safety(_folder(work, paper["id"]) / "run")
    shared = Limited(engine, jobs)
    lock = threading.Lock()

    def one(paper):
        src, out = source_of(work, paper["id"]), _folder(work, paper["id"]) / "run"
        if not (out / "trial.json").exists():
            if (out / "source.txt").exists() and (out / "source.txt").read_text() != src.name:
                raise ValueError(f"{paper['id']} was started with other crops. Remove its run folder to read it again.")
            if not out.exists() and quick.preflight(pipeline.load_input(src)[0])[2]:
                # Reading it would cost every call and still give no score.
                raise ValueError("a figure or table still has no usable crop. Fix it in a folder named fixed, then run --read again")
            # A reader that hands tasks to the author's agent files them under this paper, in the shared wave.
            reader = engine.view(paper["id"], out) if hasattr(engine, "view") else shared
            trial.execute(src, out, reader, full=record["full"], resume=out.exists(), language=language,
                          extras=(), label=trial.short_name(paper["title"]), rule=rule)
            (out / "source.txt").write_text(src.name)
        return out, src

    def guarded(paper):
        try:
            pair = one(paper)
            score = read(pair[0] / "trial.json")["paper"]["score"]
            with lock:
                print(f"ReadBack · {paper['title'][:60]}: " + ("read" if score else "read, no total score"), flush=True)
            return pair
        except ReaderError:
            raise
        except (ValueError, LookupError, OSError, TypeError) as exc:
            with lock:
                print(f"ReadBack · {paper['title'][:60]}: left out ({exc})", file=sys.stderr, flush=True)
            return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs_ = [pool.submit(guarded, paper) for paper in plan["papers"]]
        done, stop = [], None
        for job in jobs_:
            try:
                done.append(job.result())
            except ReaderError as exc:
                stop = stop or exc
        if stop:
            raise stop
    return [pair for pair in done if pair]


def remember(root, work, catalog):
    """Note beside the run where its comparison papers are, so later rebuilds keep them."""
    path = Path(root) / "compare.json"
    note = dict(work=str(Path(work).resolve()), catalog=None if Path(catalog).resolve() == peers.shipped() else str(Path(catalog).resolve()))
    if path.exists():
        if read(path) == note:
            return
        path.unlink()
    write(path, note)


def recall(root):
    """Runs and sources of the comparison papers read for this run, or nothing."""
    try:
        note = read(Path(root) / "compare.json")
        work, catalog = Path(note["work"]), Path(note["catalog"]) if note["catalog"] else peers.shipped()
        plan = read(work / "plan.json")
        if not all(p.get("close", True) for p in plan["papers"]):
            return {}  # chosen by an earlier version from papers that are not close: not shown as a comparison
        papers = [p for p in plan["papers"] if (_folder(work, p["id"]) / "run" / "trial-seal.json").exists()]
        if not papers:
            return {}
        out = dict(references=[_folder(work, p["id"]) / "run" for p in papers], peer_sources=[source_of(work, p["id"]) for p in papers],
                   catalog=catalog, near=len(plan["papers"]))
        if plan.get("venue"):
            # Papers from a venue's public list are known by their ID, with the similarity found when they were chosen.
            out["chosen"] = dict(ids=[p["id"] for p in papers], origin=origin(plan),
                                 papers={p["id"]: dict(similarity=p["similarity"], terms=p["terms"], url=p["url"], close=p["close"])
                                         for p in plan["papers"]})
        return out
    except (OSError, ValueError, LookupError, TypeError):
        return {}
