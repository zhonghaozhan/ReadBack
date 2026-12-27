"""Offline comparison payloads. Never rerun a reader or alter a score here."""

from pathlib import Path

from . import (
    locations,
    page_index,
    peers,
    pipeline,
    quick,
    quick_render,
    render,
    skim,
)
from .display import coverage
from .engine import digest, encode, read


def _archive(record, root, source, doc, language, scale):
    # v0.3.6 predates role selection. Preserve that protocol even in the new UI.
    summary = locations.attach(
        quick_render.project(record, scale, language), root, record
    )
    summary.update(archive=True, checkCrops=quick_render.check_crops(doc))
    idx = page_index.load(source, doc)
    if idx:
        pages = sorted(
            {
                n
                for block in locations.sources(doc).values()
                if block["section"] == "Abstract"
                for n in block["pages"]
            }
        )
        hits = {}
        for unit in summary["units"]:
            quote = unit["quote"]
            spans = idx.locate(quote, pages) if quote in summary["abstract"] else []
            hits[unit["id"]] = [
                dict(span, quote=quote, section="Abstract") for span in spans
            ]
        summary["map"] = {
            "pages": idx.pages,
            "hits": hits,
            "checked": False,
            "pending": {},
        }
    return summary


def _open(root, source=None):
    root = Path(root)
    if not source:
        source = root / "input"
        if not (source / "input.json").is_file():
            source = root.parent / "source"
    source = Path(source)
    if read(root / "run.json").get("protocol") in quick.PROTOCOLS:
        run = quick.load_run(root, source=source)
    else:
        run = pipeline.load_run(root)
    doc, images = pipeline.load_input(source)
    if run["input"] != digest(encode(doc)) or doc["pdf_sha256"] != run["pdf"]:
        raise ValueError("Report and source differ")
    if run["protocol"] not in (
        quick.PROTOCOL,
        skim.PROTOCOL,
        skim.ALL_IDEAS,
        skim.PRIOR,
    ):
        raise ValueError("Compare requires a current Quick or v0.3.6+ Full report")
    if run["skim"]["abstract"] != skim.abstract_text(doc):
        raise ValueError("Mismatched abstract")
    return run, doc, images, source


def _local(source):
    doc, images = pipeline.load_input(source)
    return doc, dict(
        title=doc["title"],
        abstract=skim.abstract_text(doc),
        pages=doc["pages"],
        mainEnd=doc.get("main_end"),
        checkCrops=quick_render.check_crops(doc),
        sourceOnly=True,
        warnings=doc.get("warnings", []),
        **quick_render.quick_assets(doc, images),
    )


def _paper(run, doc, images, scale):
    result = dict(
        title=run["title"],
        version=run["version"],
        abstract=run["skim"]["abstract"],
        units=run["skim"]["units"],
        display=coverage(run["skim"], scale),
        summaries=run.get("summaries") or run["story"]["quick"],
        checkCrops=quick_render.check_crops(doc),
        warnings=doc.get("warnings", []),
        pages=doc["pages"],
        mainEnd=doc.get("main_end"),
        **quick_render.quick_assets(doc, images),
    )
    if "story" in run:
        result["translations"] = run["skim"].get("translations")
        result.update(story=run["story"], modes=run["modes"], claims=run["claims"])
    return result


def _contexts(run):
    return set(
        run["contexts"]
        + run.get("repairs", {}).get("contexts", [])
        + (run.get("replay") or {}).get("contexts", [])
    )


def assemble(
    source,
    root,
    *,
    catalog=None,
    references=(),
    peer_sources=(),
    library=None,
    repeats=(),
    scale=10,
    language="en",
    sources=(),
    focus=None,
):
    """Explicit offline export of manuscript text and verified comparison papers.

    Keep the original single-anchor diagnostics. Other papers live only in the
    opt-in workspace. Never search for or load an arbitrary peer's PDF.
    """
    run, doc, _, source = _open(root, source)
    if len(references) + len(sources) > 12 or (
        peer_sources and len(peer_sources) != len(references)
    ):
        raise ValueError(
            "Use up to 12 references with one matching source per reference"
        )
    if (library or references) and not catalog:
        raise ValueError("A local catalog is required for matching")
    options = {
        "catalog": catalog,
        "references": references,
        "peer_sources": peer_sources,
        "library": library,
        "scale": scale,
        "repeats": repeats,
    }
    own = run.get("forum", "")
    is_quick = run["protocol"] == quick.PROTOCOL
    if is_quick:
        if repeats:
            raise ValueError("Repeat series require Full")
        data = quick_render.data_for(source, root, scale, language)
    else:
        if run["protocol"] == skim.PROTOCOL:
            overview = quick_render.full_overview(root, scale, language, source)
        else:
            overview = _archive(run, root, source, doc, language, scale)
        data = render.data_for(source, root, overview=overview, **options)
    # Users provide the same ordered reference/source pairs as for Full. Quick
    # has no forum field, so resolve only an unambiguous exact catalog title.
    pairs = [
        (Path(folder), _open(folder, peer_sources[i] if peer_sources else None))
        for i, folder in enumerate(references)
    ]
    pinned = {rec.get("forum") for _, (rec, *_) in pairs} - {None, ""}
    unscored = [_local(s) for s in sources]
    if catalog and (unscored or (is_quick and pairs)):
        keys = {peers._title_key(r["title"]) for _, (r, *_) in pairs}
        keys.update(peers._title_key(src["title"]) for src, _ in unscored)
        pinned.update(
            meta["id"]
            for meta, _ in peers._records(
                Path(catalog), run["skim"]["abstract"], doc["title"], own
            )
            if peers._title_key(meta["title"]) in keys
        )
    # Keep the lexical ordering independent of whether a judge ran.
    query = run["skim"]["abstract"]
    if not is_quick:
        query = render.catalog_abstract(doc)
    pool = (
        peers.search(
            Path(catalog), query, title=doc["title"], exclude_id=own, pinned=pinned
        )
        if catalog
        else []
    )
    anchor = render._closest_accepted(pool)
    if library and anchor and anchor["id"] not in pinned:
        base = Path(library) / anchor["id"]
        for folder in (base, base / "run"):
            if (folder / "run.json").is_file():
                item = _open(folder)
                if item[0].get("forum", anchor["id"]) != anchor["id"] or (
                    peers._title_key(item[0]["title"])
                    != peers._title_key(anchor["title"])
                ):
                    raise ValueError("Peer library entry does not match catalog")
                pairs.append((folder, item))
                break
    loaded = {}
    contexts, pdfs = _contexts(run), {run["pdf"]}
    for repeat in repeats:
        contexts.update(_contexts(pipeline.load_run(repeat)))
    for _, (ref, src, crops, _) in pairs:
        matches = [
            m
            for m in pool
            if peers._title_key(m["title"]) == peers._title_key(ref["title"])
            and (not ref.get("forum") or ref["forum"] == m["id"])
        ]
        if len(matches) != 1 or matches[0]["id"] in loaded:
            raise ValueError("Reference identity is missing, ambiguous or repeated")
        if (
            not run["engine"].get("model")
            or run["engine"] != ref["engine"]
            or ref["fingerprint"] != run["fingerprint"]
            or ref["protocol"] != run["protocol"]
            or ref["replay"]
            or ref.get("additions")
            or ref["pdf"] in pdfs
            or ref["score"] is None
            or _contexts(ref) & contexts
        ):
            raise ValueError(
                "Use an independent, scored baseline with the same protocol and model"
            )
        contexts.update(_contexts(ref))
        pdfs.add(ref["pdf"])
        loaded[matches[0]["id"]] = _paper(ref, src, crops, scale)
    manual = []
    own_key = peers._title_key(run["title"])
    for i, (src, paper) in enumerate(unscored, 1):
        key = peers._title_key(src["title"])
        if not key or own_key == key or src["pdf_sha256"] in pdfs:
            raise ValueError("Use a different paper for comparison")
        if catalog:
            found = [m for m in pool if peers._title_key(m["title"]) == key]
            if len(found) != 1 or found[0]["id"] in loaded:
                raise ValueError(
                    "Prepared paper needs a distinct, matching catalog title"
                )
            fid = found[0]["id"]
        else:
            if any(peers._title_key(x["title"]) == key for x in manual):
                raise ValueError("Repeated manual comparison")
            fid = f"local-{i}"
            manual.append(
                {
                    "id": fid,
                    "title": src["title"],
                    "manual": True,
                    "similarity": None,
                    "terms": [],
                    "decision": "",
                    "venue": "",
                }
            )
        pdfs.add(src["pdf_sha256"])
        loaded[fid] = paper
    if focus and focus not in loaded:
        raise ValueError("Choose an attached paper with --focus-peer")
    # Whitelist only the display data; no raw run directories, settings or contexts.
    data["workspace"] = {
        "query": query,
        "catalog": bool(catalog),
        "candidates": pool or manual,
        "papers": loaded,
        "own": own,
        "focus": focus or (manual[0]["id"] if manual else None),
        "pages": doc["pages"],
        "mainEnd": doc.get("main_end"),
    }
    return data
