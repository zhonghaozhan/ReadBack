"""Offline assembly. No PDF, model CLI or web access needed to rebuild a report."""

import base64
import hashlib
import json
import re
from pathlib import Path

from . import peers, skim, spine, story
from .display import coverage
from .engine import digest, encode, read
from .pipeline import load_input, load_run, summary

TEMPLATE = Path(__file__).resolve().parents[2] / "assets" / "report.html"
MARKER = "__RB3_DATA__"


def _mode_summary(run):
    modes = []
    for mode in run["modes"]:
        values = [c["checks"][mode["id"]]["status"] for c in run["claims"]]
        modes.append(
            dict(
                mode,
                partial=values.count("partial"),
                omitted=values.count("omitted"),
                errors=values.count("error"),
            )
        )
    return modes


def _reference_spine(root, ref, explicit):
    folders = (
        (Path(explicit),) if explicit else (root / "input", root.parent / "source")
    )
    for folder in folders:
        if not explicit and not (folder / "input.json").is_file():
            continue
        doc, _ = load_input(folder)
        if ref["input"] != digest(encode(doc)):
            raise ValueError("Reference run and source assets differ")
        return spine.build(doc)
    return None


def _closest_accepted(candidates):
    """Lock the author-facing comparison before considering any scores."""
    eligible = (
        item
        for item in candidates
        if item.get("eligible") is True and item.get("similarity", 0) > 0
    )
    return min(
        eligible, key=lambda item: (-item["similarity"], item["id"]), default=None
    )


def catalog_abstract(doc):
    return " ".join(
        x.split("] ", 1)[1] for x in doc["quick"].split("\n\n") if " · Abstract] " in x
    )


def peer_list(
    doc,
    run,
    catalog,
    references,
    *,
    peer_sources=(),
    library=None,
    extra_contexts=(),
    scale=10,
):
    if not catalog:
        if references or library or peer_sources:
            raise ValueError("Supply a local catalog to verify the peer IDs")
        return []
    if peer_sources and len(peer_sources) != len(references):
        raise ValueError("Supply one --peer-source per --peer-run, in the same order")
    chosen = [
        (Path(path), load_run(path), peer_sources[i] if peer_sources else None)
        for i, path in enumerate(references)
    ]
    abstract = catalog_abstract(doc)
    pinned = {ref["forum"] for _, ref, _ in chosen}
    pool = peers.search(
        Path(catalog),
        abstract,
        title=doc["title"],
        exclude_id=run["forum"],
        pinned=pinned,
    )
    anchor = _closest_accepted(pool)
    if anchor is None:
        return []
    anchor.update(score=None, counts=None, modes=None, spine=None)
    if library and anchor["id"] not in pinned:
        base = Path(library) / anchor["id"]
        for folder in (base, base / "run"):
            if (folder / "run.json").is_file():
                ref = load_run(folder)
                if ref["forum"] != anchor["id"]:
                    raise ValueError("Peer library folder does not match its forum ID")
                chosen.append((folder, ref, None))
                break
    index = {x["id"]: x for x in pool}
    seen = set()
    pdfs = {run["pdf"]}
    contexts = set(run["contexts"]).union(extra_contexts)
    for folder, ref, explicit in chosen:
        fid = ref["forum"]
        if not fid or fid not in index or fid in seen:
            raise ValueError(
                "Use distinct reference runs with forum IDs in the local catalog."
            )
        entry = index[fid]
        if ref["pdf"] in pdfs:
            raise ValueError("Reference must be another paper.")
        if peers._title_key(ref["title"]) != peers._title_key(entry["title"]):
            raise ValueError(
                "Reference title does not match its catalog entry. Check title extraction."
            )
        if (
            not run["engine"].get("model")
            or ref["fingerprint"] != run["fingerprint"]
            or ref["replay"]
            or ref["additions"]
            or ref["score"] is None
            or set(ref["contexts"]) & contexts
        ):
            raise ValueError(
                "Incompatible reference run. Use an independent, scored baseline with the same pinned model."
            )
        seen.add(fid)
        pdfs.add(ref["pdf"])
        contexts.update(ref["contexts"])
        # Explicit inputs are validated even when they do not win the match.
        if fid != anchor["id"]:
            continue
        # Include per-mode counts but omit the peer manuscript and retelling.
        modes = [
            {k: v for k, v in m.items() if k != "reading"} for m in _mode_summary(ref)
        ]
        if "story" in ref:
            entry.update(
                story=story.peer(ref["story"]), evidence_score=ref["evidence_score"]
            )
        if "skim" in ref:
            if ref["protocol"] in (skim.PROTOCOL, skim.ALL_IDEAS, skim.PRIOR) and "story" in ref:
                entry["display"] = coverage(ref["skim"], scale)
            entry["skim"] = {
                k: ref["skim"][k] for k in ("total", "complete", "score", "errors")
            }
        entry.update(
            score=ref["score"],
            counts=summary(ref)["counts"],
            modes=modes,
            spine=_reference_spine(folder, ref, explicit),
            checklist=[
                dict(
                    id=c["id"],
                    label=c["label"],
                    page=c["page"],
                    exhibits=c["exhibits"],
                    status={k: x["status"] for k, x in c["checks"].items()},
                )
                for c in ref["claims"]
            ],
        )
    return [anchor]


def _repeats(run, repeats):
    results, contexts = [], set(run["contexts"])
    for path in repeats:
        ref = load_run(path)
        if (
            not run["engine"].get("model")
            or not ref["replay"]
            or ref["replay"] != summary(run, True)
            or read(Path(path) / "settings.json").get("previous") != digest(encode(run))
            or any(
                ref[k] != run[k]
                for k in ("input", "pdf", "forum", "fingerprint", "additions")
            )
            or ref.get("reader_images") != run.get("reader_images")
            or set(ref["contexts"]) & contexts
        ):
            raise ValueError(
                "Repeat runs require the identical material, pinned model, independent contexts and original locked checklist"
            )
        contexts.update(ref["contexts"])
        results.append(summary(ref, True))
    return results, contexts


def data_for(
    source,
    root,
    catalog=None,
    references=(),
    *,
    repeats=(),
    peer_sources=(),
    library=None,
    scale=10,
    overview=None,
):
    run = load_run(root)
    doc, images = load_input(source)
    if run["input"] != digest(encode(doc)):
        raise ValueError("The report and source assets differ")
    result = {
        k: run[k]
        for k in (
            "title",
            "version",
            "protocol",
            "model",
            "score",
            "formula",
            "warnings",
            "claims",
            "replay",
        )
    }
    if "skim" in run:
        if run["skim"]["abstract"] != skim.abstract_text(doc):
            raise ValueError("Abstract does not match the input")
        result["skim"] = run["skim"]
        if run["protocol"] in (skim.PROTOCOL, skim.ALL_IDEAS, skim.PRIOR) and "story" in run:
            result["display"] = coverage(run["skim"], scale)
            before = run["replay"]
            if before is not None:
                result["replay"] = dict(before, display=coverage(before["skim"], scale))
    if "story" in run:
        result.update(story=run["story"], evidence_score=run["evidence_score"])
        if (Path(root) / "reassessment.json").is_file():
            result["warnings"] = [
                *result["warnings"],
                "本次按修订判据重评同一批封存摘要。两次打分的差异不代表改稿效果。",
            ]
    result["modes"] = _mode_summary(run)
    result["spine"] = spine.build(doc)
    result["repeats"], contexts = _repeats(run, repeats)
    if "display" in result:
        for repeat in result["repeats"]:
            repeat["display"] = coverage(repeat["skim"], scale)
    result["captionBaked"] = bool(run.get("reader_images") and run["additions"])
    result["exhibits"] = []
    hashes = []
    for x, b in zip(doc["exhibits"], images):
        item = {k: x[k] for k in ("id", "caption", "page", "refs")}
        if result["captionBaked"] and x["id"] in run["additions"]:
            if not re.fullmatch(r"[FT][1-9][0-9]{0,2}", x["id"]):
                raise ValueError("Invalid exhibit ID")
            b = (Path(root) / (x["id"] + ".png")).read_bytes()
        hashes.append(digest(b))
        item.update(
            image="data:image/png;base64," + base64.b64encode(b).decode("ascii"),
            extra=run["additions"].get(x["id"], ""),
        )
        result["exhibits"].append(item)
    if "reader_images" in run and run["reader_images"] != hashes:
        raise ValueError("Rendered images differ from what the readers saw")
    result["peers"] = peer_list(
        doc,
        run,
        catalog,
        references,
        peer_sources=peer_sources,
        library=library,
        extra_contexts=contexts,
        scale=scale,
    )
    if overview is not None:
        result["overview"] = overview
    return result


def _block(template, tag):
    blocks = re.findall(r"<" + tag + r">([\s\S]*?)</" + tag + r">", template)
    if len(blocks) != 1:
        raise ValueError("Expected a single static " + tag)
    return blocks[0]


def _allow(block):
    sha = hashlib.sha256(block.encode()).digest()
    return "'sha256-" + base64.b64encode(sha).decode() + "'"


def _sections(template):
    """Inline local, reviewed assets before computing CSP hashes."""
    for marker, names in (
        ("/* RB_SECTIONS */", ("route.css", "figures.css", "claims.css", "sections.css")),
        ("// RB_SECTIONS", ("match.js", "route.js", "figures.js", "claims.js", "sections.js")),
    ):
        if template.count(marker) != 1:
            raise ValueError("Malformed overview assets")
        template = template.replace(marker, "\n".join(
            TEMPLATE.with_name(name).read_text(encoding="utf-8") for name in names
        ))
    return template


def _with_overview(template, data):
    """Compose trusted static templates before hashing or serializing user data."""
    overview = data["overview"]
    if (
        not isinstance(overview, dict)
        or not {"display", "story", "skim", "title"} <= data.keys()
        or overview.get("title") != data["title"]
        or overview.get("abstract") != data["skim"]["abstract"]
        or overview.get("units") != data["skim"]["units"]
        or overview.get("display") != data["display"]
        or overview.get("summaries") != data["story"]["quick"]
    ):
        raise ValueError("The overview and Full report differ")
    previous, replay = overview.get("previous"), data.get("replay")
    if previous is not None or replay is not None:
        if (
            not isinstance(previous, dict)
            or not isinstance(replay, dict)
            or previous.get("display") != replay["display"]
            or previous.get("summaries") != replay["story"]["quick"]
            or previous.get("readings") != [u["readings"] for u in replay["skim"]["units"]]
        ):
            raise ValueError("The overview and Full reread differ")
    quick = _sections(TEMPLATE.with_name("overview.html").read_text(encoding="utf-8"))
    markup = re.search(r'<body>(.*?)<script\b[^>]*\bid="data"[^>]*>', quick, re.S)
    body, payload, script = "<body>", '<script type="application/json"', "// INSERT_OVERVIEW"
    if (
        not markup
        or 'id="overview"' not in markup[1]
        or any(template.count(token) != 1 for token in (body, payload, script))
    ):
        raise ValueError("Invalid overview template")
    # Only the active view's stylesheet participates, including its @page rules.
    # Share the same escaped data element, script and policy across both views.
    css = _block(quick, "style")
    styles = (
        '<style id="rbCoverStyle">' + css + '</style>\n'
        '<style id="rbFullStyle" media="not all">'
    )
    assembled = (
        template.replace("<style>", styles, 1)
        .replace(body, body + markup[1] + '<div id="rbFullDiagnostics" hidden>', 1)
        .replace(payload, "</div>\n" + payload, 1)
        .replace(script, _block(quick, "script"), 1)
    )
    return assembled, _allow(css)


def document(data, *, template_path=TEMPLATE):
    # Keep unselected comparisons out of the HTML even for legacy inputs.
    if "peers" in data:
        anchor = _closest_accepted(data["peers"])
        data = dict(data, peers=[anchor] if anchor else [])
    template = template_path.read_text(encoding="utf-8")
    if template_path == TEMPLATE.with_name("overview.html"):
        template = _sections(template)
    if template.count(MARKER) != 1:
        raise ValueError("Invalid report template")

    styles = _allow(_block(template, "style"))
    if template_path == TEMPLATE and "overview" in data:
        template, style = _with_overview(template, data)
        styles += " " + style

    csp = (
        "default-src 'none'; img-src data:; script-src "
        + _allow(_block(template, "script"))
        + "; style-src "
        + styles
        + "; base-uri 'none'; form-action 'none'; connect-src 'none'; object-src 'none'"
    )
    template = template.replace(
        '<meta charset="utf-8">',
        '<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="'
        + csp
        + '">',
        1,
    )
    if "Content-Security-Policy" not in template:
        raise ValueError("Missing report security policy")
    # These Unicode escapes prevent even adversarial closing tags from entering markup.
    safe = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    for character in "<>&":
        safe = safe.replace(character, "\\u%04x" % ord(character))
    return template.replace(MARKER, safe)


def render(
    source,
    root,
    dest,
    *,
    catalog=None,
    references=(),
    repeats=(),
    peer_sources=(),
    library=None,
    scale=10,
    overview=None,
):
    data = data_for(
        source,
        root,
        catalog,
        references,
        repeats=repeats,
        peer_sources=peer_sources,
        library=library,
        scale=scale,
        overview=overview,
    )
    return write_report(data, dest)


def write_report(data, dest, *, template_path=TEMPLATE):
    content = document(data, template_path=template_path)
    dest = Path(dest)
    if dest.suffix.lower() != ".html":
        raise ValueError("Supply an .html output path")
    with dest.open("x", encoding="utf-8") as f:
        f.write(content)
    return dest
