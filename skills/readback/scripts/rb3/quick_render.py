"""Offline projection. Page previews are private, separate from feedback and scores."""

import base64
from collections import Counter
import math
from pathlib import Path
import re

from . import quick, render, locations, pipeline, skim, spine
from .display import coverage
from .engine import digest, encode, read


def project(record, scale=10, language="en"):
    if language not in ("en", "zh"):
        raise ValueError("Choose en or zh")
    current = record["skim"]
    before = record["replay"]
    previous = None
    if before:
        previous = dict(
            sameInput=bool(before.get("input")) and before["input"] == record["input"],
            readings=[unit["readings"] for unit in before["skim"]["units"]],
            summaries=before["summaries"]
            if "summaries" in before
            else before["story"]["quick"],
            display=coverage(before["skim"], scale),
        )
    return dict(
        version=record["version"],
        title=record["title"],
        abstract=current["abstract"],
        units=current["units"],
        summaries=record["summaries"]
        if "summaries" in record
        else record["story"]["quick"],
        display=coverage(current, scale),
        warnings=record["warnings"],
        language=language,
        previous=previous,
    )


# Keep report reconstruction independent of PyMuPDF.
_REFERENCE = "References without a matching crop"
_CAPTION = re.compile(
    r"^\s*(Figure|Fig\.?|Table)\s*([1-9]\d{0,2})\s*[:.–—](?!\d)", re.I | re.M
)
_MENTION = re.compile(
    r"\b(Figures?|Figs?\.?|Tables?)\s*([1-9]\d{0,2}(?:\s*(?:,|and|[-–])\s*\d{1,3})*)",
    re.I,
)
_EXTERNAL = re.compile(
    r"\s+(?:of|in|from)\s+[A-Z][\w’'-]+(?:\s+(?:et al\.|(?:and|&)\s+[A-Z][\w’'-]+))?"
    r"\s*\((?:19|20)\d{2}[a-z]?\)"
)


def reference_notice(doc, warnings):
    """Keep uncertain crop references visible. Never change the saved observations."""
    unresolved = set()
    for warning in warnings:
        if warning.startswith(_REFERENCE):
            keys = [k.strip() for k in warning.partition(":")[2].split(",")]
            if not all(re.fullmatch(r"[FT][1-9]\d{0,2}", k) for k in keys):
                return True
            unresolved.update(keys)
    if not unresolved:
        return False
    if not doc or any(
        w.startswith(("Main-text boundary undetected", "Only "))
        or w.endswith("needs a manual box")
        for w in warnings
    ):
        return True
    end, pages = doc.get("main_end"), doc.get("pages", [])
    if (
        not isinstance(pages, list)
        or type(end) is not int
        or not 1 <= end <= len(pages)
    ):
        return True
    if any(
        not isinstance(row, dict)
        or type(row.get("page")) is not int
        or row["page"] != n
        or not isinstance(row.get("text"), str)
        for n, row in enumerate(pages, 1)
    ):
        return True

    body = "\n".join(row["text"] for row in pages[:end])
    tail = "\n".join(row["text"] for row in pages[end:])
    if any(name[0].upper() + n in unresolved for name, n in _CAPTION.findall(body)):
        return True
    # Only a unique caption outside the main text settles an appendix reference.
    tail_counts = Counter(name[0].upper() + n for name, n in _CAPTION.findall(tail))
    if any(tail_counts[key] > 1 for key in unresolved):
        return True
    unresolved.difference_update(tail_counts)
    if not unresolved:
        return False

    # Require an explicit author and publication year for every remaining citation.
    external = set()
    for match in _MENTION.finditer(body):
        numbers = re.findall(r"\d+", match[2])
        if len(numbers) == 2 and re.search(r"[-–]", match[2]):
            first, last = map(int, numbers)
            if first < last < first + 20:
                numbers = [str(i) for i in range(first, last + 1)]
        for n in numbers:
            key = match[1][0].upper() + n
            if key in unresolved:
                if len(numbers) != 1 or not _EXTERNAL.match(body, match.end()):
                    return True
                external.add(key)
    return external != unresolved


def check_crops(doc):
    # Very shallow crops can contain only a caption. Estimate a conservative
    # caption height (4 pt per character, 10 pt leading) and allow two more lines.
    check = []
    earlier = []
    for item in doc.get("exhibits", []):
        box, text = item.get("box"), item.get("caption")
        if (
            not isinstance(box, list)
            or len(box) != 4
            or not text
            or not all(type(v) in (int, float) and math.isfinite(v) for v in box)
        ):
            continue
        width, height = box[2] - box[0], box[3] - box[1]
        if width >= 1 and 0 < height <= 24 + 10 * math.ceil(4 * len(text) / width):
            check.append(item["id"])
        # Two boxes covering most of the same area can contain the wrong
        # exhibit, even if both captions were detected.
        if width <= 0 or height <= 0 or not item.get("page"):
            continue
        for other, area in earlier:
            if item["page"] != other["page"]:
                continue
            prev = other["box"]
            overlap = math.prod(
                max(0, min(box[i + 2], prev[i + 2]) - max(box[i], prev[i]))
                for i in (0, 1)
            )
            if overlap > 0.65 * min(area, width * height):
                check.extend([other["id"], item["id"]])
        earlier.append((item, width * height))
    return list(dict.fromkeys(check))


def _overview(record, root, scale, language, source):
    data = locations.attach(project(record, scale, language), root, record)
    doc = read(Path(source) / "input.json") if source is not None else None
    if doc is not None and digest(encode(doc)) != record["input"]:
        raise ValueError("Overview source differs from the sealed input.")
    data["referenceNotice"] = reference_notice(doc, data["warnings"])
    data["checkCrops"] = check_crops(doc) if doc else []
    return data


def _crops(doc, images):
    return [
        dict(
            id=x["id"],
            page=x["page"],
            caption=x["caption"],
            refs=x.get("refs", []),
            image="data:image/png;base64," + base64.b64encode(b).decode("ascii"),
            extra="",
        )
        for x, b in zip(doc["exhibits"], images, strict=True)
    ]


def quick_assets(doc, images):
    """The overview may show the local citation inventory and actual reader crops."""
    return dict(spine=spine.build(doc), exhibits=_crops(doc, images))


def data_for(source, root, scale=10, language="en"):
    record = quick.load_run(root, source=source)
    if record["protocol"] == quick.PROTOCOL:
        view = _overview(record, root, scale, language, source)
        doc, images = pipeline.load_input(source)
        view.update(quick_assets(doc, images))
        return view
    return project(record, scale, language)


def full_overview(root, scale=10, language="en", source=None):
    record = pipeline.load_run(root)
    if record["protocol"] == skim.PROTOCOL:
        return _overview(record, root, scale, language, source)
    return None


def write_report(data, dest):
    name = "overview.html" if "excluded" in data.get("display", {}) else "quick.html"
    return render.write_report(
        data, dest, template_path=render.TEMPLATE.with_name(name)
    )
