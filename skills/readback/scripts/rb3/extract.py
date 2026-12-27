"""Local PDF inventory. Geometry only proposes crops. Inspect contact.png before reading."""

import collections
from dataclasses import dataclass
from itertools import pairwise
import math
from pathlib import Path
import re

import pymupdf as fitz


_CAP = re.compile(
    r"^(Figure|Fig\.?|Table)\s*(\d{1,3})(?:\s*\([a-z]\))?\s*[:.\u2014\u2013]\s*(?!\d)",
    re.I,
)
_REF = re.compile(
    r"\b(Figures?|Figs?\.?|Tables?)[\s-]*(\d{1,3}(?:\s*\([a-z]\))?(?:\s*(?:,\s*(?:and )?|and |or |[-–])\d{1,3})*)\b",
    re.I,
)
_END = re.compile(
    r"^(?:(?:[A-Z]|\d+)[.]?\s+)?(?:references|bibliography|appendices|appendix(?:\s+[A-Z])?|supplementary material)$",
    re.I,
)
_NAME = re.compile(r"^[FT][1-9]\d{0,2}$")
_NUMBER = re.compile(r"^(?:\d+(?:\.\d+)*[.]?|[IVX]+[.])\s+")
_SECTIONS = {
    "abstract": "Abstract",
    "introduction": "Introduction",
    "introduction and motivation": "Introduction",
    "conclusion and discussion": "Conclusion",
    "conclusions and discussion": "Conclusion",
    "conclusion": "Conclusion",
    "conclusions": "Conclusion",
    "conclusions and future work": "Conclusion",
    "conclusion and future work": "Conclusion",
    "conclusion and limitations": "Conclusion",
    "conclusions and limitations": "Conclusion",
    "discussion and conclusion": "Conclusion",
    "discussion and conclusions": "Conclusion",
    "concluding remarks": "Conclusion",
    "conclusion and outlook": "Conclusion",
    "conclusions and outlook": "Conclusion",
    "limitations, future work and conclusion": "Conclusion",
    "limitations, future work and conclusions": "Conclusion",
}


def _clean(s):
    return " ".join(s.replace("\u00ad", "").split())


def _join(lines):
    return _clean(
        re.sub(r"(?<=[a-z])-\n(?=[a-z])", "", "\n".join(l.text for l in lines))
    )


@dataclass
class Line:
    text: str
    box: fitz.Rect
    size: float
    block: int


def _read(page):
    result = []
    flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    for b in page.get_text("dict", flags=flags)["blocks"]:
        if b["type"] != 0:
            continue
        for line in b["lines"]:
            spans = line["spans"]
            box = fitz.Rect(line["bbox"]) * page.rotation_matrix
            txt = _clean("".join(s["text"] for s in spans))
            if not txt or box.y1 < 0 or box.y0 > page.rect.height:
                continue
            # The rotated arXiv stamp in the margin is neither title nor body text.
            if re.match(r"arXiv:\d{4}\.\d{4,5}", txt) and box.height > box.width:
                continue
            if txt.isdecimal() and (
                box.x1 < page.rect.width * 0.15
                or box.x0 > page.rect.width * 0.87
                or box.y0 > page.rect.height * 0.93
            ):
                continue
            result.append(Line(txt, box, max(s["size"] for s in spans), b["number"]))
    return result


def _groups(lines):
    grouped = {}
    for line in lines:
        grouped.setdefault(line.block, []).append(line)
    return list(grouped.values())


def _section_name(t):
    title = _NUMBER.sub("", t)
    normalized = re.sub(r"\s*&\s*", " and ", title.lower())
    normalized = re.sub(r"\b(future work|discussion)s\b", r"\1", normalized)
    if normalized == "discussion":
        return "Discussion"
    return _SECTIONS.get(normalized)


def _heading(group):
    t = _join(group).strip().rstrip(".:")
    if _END.fullmatch(t):
        return "End"
    if section := _section_name(t):
        return section
    title = _NUMBER.sub("", t)
    if re.match(r"^(?:Keywords|Index Terms)\b", t, re.I):
        return "Other"
    if len(t) <= 110 and (
        re.match(r"^(?:\d+[.]?|[IVX]+[.])\s+[A-Z]", t)
        or t.lower()
        in {
            "methods",
            "method",
            "related work",
            "experiments",
            "results",
            "future work",
            "limitations",
            "background",
            "acknowledgements",
            "acknowledgments",
        }
        or (title.isupper() and len(title) >= 6 and group[0].size >= 10.5)
    ):
        return "Other"
    return ""


def _title(lines):
    if not lines:
        return ""
    first = [g for g in _groups(lines) if g[0].box.y0 < 310 and len(_join(g)) >= 6]
    if not first:
        return ""
    title = max(first, key=lambda g: max(l.size for l in g))
    return re.sub(
        r"(?<=[A-Z])-\n(?=[A-Z])", "", "\n".join(l.text for l in title)
    ).replace("\n", " ")[:320]


def _section_groups(lines):
    """MuPDF occasionally merges a heading and its opening paragraph."""
    for group in _groups(lines):
        first = group[0]
        # Section number and title may be separate text runs on one baseline.
        i = 1
        while i < len(group) and abs(group[i].box.y0 - first.box.y0) < 2:
            i += 1
        if i < len(group) and not _section_name(_join(group).rstrip(".:")):
            h = _heading(group[:i])
            # Some templates use bold headings the same size as the body.
            if h and (first.size > group[i].size + 0.7 or h != "Other"):
                yield group[:i]
                group = group[i:]
        yield group


def _quick(title, pages, stop, warnings, exhibits):
    snippets = ["[p. 1] " + title] if title else []
    passages = []
    has_conclusion = False
    section = None
    start = 0
    for p, lines in enumerate(pages[:stop], 1):
        boxes = [fitz.Rect(e["box"]) for e in exhibits if e["page"] == p]
        for g in _section_groups(lines):
            g = [
                l
                for l in g
                if not any((l.box.tl + l.box.br) * 0.5 in box for box in boxes)
            ]
            if not g:
                continue
            txt = _join(g)
            # Require a recognized heading before a delimiter or a sentence
            # opener. "Conclusion quality was evaluated..." is ordinary prose.
            inline = re.match(
                r"^(.{1,65}?)(?:\s*([:—–])\s*|\s+(?=(?:We|Our|This|In this|The)\b))(.+)",
                txt,
            )
            name = _section_name(inline[1].rstrip(".")) if inline else None
            h = _heading(g)
            if h == "End":
                break
            if name and (inline[2] or name in ("Conclusion", "Discussion")):
                section, txt, start = name, inline[3], p
                has_conclusion |= section == "Conclusion"
            elif h:
                section = h if h != "Other" else None
                has_conclusion |= section == "Conclusion"
                start = p
                continue
            if not section or p - start > (1 if section == "Abstract" else 2):
                continue
            if _CAP.match(txt) or re.search(
                r"under review as a conference paper", txt, re.I
            ):
                continue
            if len(txt) < 20 or not re.search("[a-zA-Z]{3}", txt):
                continue
            passages.append((p, section, txt))
        else:
            continue
        break  # References and appendices never supply a missing section.
    seen = set()
    fallback = False
    for p, section, txt in passages:
        if section == "Discussion":
            if has_conclusion:
                continue
            section, fallback = "Conclusion", True
        seen.add(section)
        snippets.append(f"[p. {p} · {section}] {txt}")
    if fallback:
        warnings.append(
            "Quick Read used Discussion because no Conclusion heading was found."
        )
    missing = sorted(set(_SECTIONS.values()) - seen)
    if missing:
        warnings.append("Quick Read missing sections: " + ", ".join(missing))
    return "\n\n".join(snippets)


def _captions(lines):
    for g in _groups(lines):
        for i, line in enumerate(g):
            m = _CAP.match(line.text)
            if not m or int(m[2]) == 0:
                continue
            name = m[1][0].upper() + str(int(m[2]))
            # "… as shown in\nFigure 3." is a reference inside a paragraph.
            # Require an unfinished previous sentence on the same text grid.
            if i and re.match(r"^(?:Fig(?:ure)?\.?|Table)\s*\d+\.", line.text, re.I):
                prev = g[i - 1]
                if (
                    len(prev.text) >= 24
                    and re.search(r"\b(?:in|see|from|of|to|appendix)$", prev.text, re.I)
                    and abs(prev.box.x0 - line.box.x0) <= 2
                    and abs(prev.size - line.size) < 0.5
                    and abs(prev.box.y1 - line.box.y0) < 2
                ):
                    continue
            box = fitz.Rect(line.box)
            caption = [line]
            for other in g[i + 1 :]:
                if (
                    _CAP.match(other.text)
                    or other.box.y0 > box.y1 + 4
                    or other.box.y0 < caption[-1].box.y0 - 2
                    or other.box.x0 < box.x0 - 20
                    or abs(line.size - other.size) > 2
                ):
                    break
                box.include_rect(other.box)
                caption.append(other)
            yield name, box, _join(caption), caption


def _drawings(page):
    boxes = []
    for r in [fitz.Rect(img["bbox"]) for img in page.get_image_info()] + [
        v["rect"] for v in page.get_cdrawings() if "rect" in v
    ]:
        r = fitz.Rect(r) * page.rotation_matrix
        if r.width < 2 and r.height < 2 or r.height > page.rect.height * 0.88:
            continue
        if r.y0 < page.rect.height * 0.055 or r.y1 > page.rect.height * 0.97:
            continue
        boxes.append(r + (-0.3, -0.3, 0.3, 0.3))
    return boxes


def _rule_table(cap, graphics, lines):
    """Match a table's repeated horizontal rules, even if cells look like prose."""
    rules = [r for r in graphics if r.height <= 2 and r.width >= 60]
    choices = []
    for sign in (-1, 1):
        # Work outward from a top or bottom caption in the same column.
        near = cap.y1 if sign == 1 else cap.y0
        for start in rules:
            if not (
                0 <= sign * (start.y0 - near) <= 16
                and abs(start.x0 + start.x1 - cap.x0 - cap.x1) <= 40
            ):
                continue
            aligned = [
                r
                for r in rules
                if abs(start.x0 - r.x0) < 3
                and abs(start.x1 - r.x1) < 3
                and sign * (r.y0 - start.y0) >= 0
            ]
            if len(aligned) < 3:
                continue
            end = max(aligned, key=lambda r: sign * r.y0)
            region = start | end
            if region.height < 18:
                continue
            cells = [
                line.box
                for line in lines
                if (line.box.tl + line.box.br) * 0.5 in region
            ]
            # Multiple columns on at least two rows. No body lines crossing
            # the border or large whitespace between disjoint displays.
            if any(r.x0 < region.x0 - 4 or r.x1 > region.x1 + 4 for r in cells):
                continue
            rows = collections.Counter(round(r.y0 / 2) for r in cells)
            edges = sorted([region.y0, region.y1] + [r.y0 for r in cells])
            if sum(n >= 2 for n in rows.values()) >= 2 and all(
                b - a <= 23 for a, b in pairwise(edges)
            ):
                choices.append(region | cap)
    if len(choices) == 1:
        return choices[0]


def _framed_figure(page, cap, graphics, lines):
    """Find bounded artwork when a label or side caption defeats vertical bands."""
    frames = [r for r in graphics if r.width >= 65 and r.height >= 24]
    # Large raster images can extend well outside their PDF clipping path.
    images = [
        fitz.Rect(im["bbox"]) * page.rotation_matrix for im in page.get_image_info()
    ]
    if len(images) == 1 and images[0].intersects(cap):
        clips = {
            tuple(v["scissor"])
            for v in page.get_cdrawings(extended=True)
            if v["type"] == "clip" and "scissor" in v
        }
        if len(clips) == 1:
            frames.append(images[0] & (fitz.Rect(clips.pop()) * page.rotation_matrix))
    side = [
        r
        for r in frames
        if 0 < cap.x0 - r.x1 < 18
        and abs(r.y0 - cap.y0) < 10
        and abs(r.y1 - cap.y1) < 18
        and cap.height >= 48
    ]
    if side:
        return cap | max(side, key=lambda r: r.get_area())

    aligned = [
        r
        for r in frames
        if -3 <= cap.y0 - r.y1 < 34
        and r.x1 > cap.x0
        and r.x0 < cap.x1
        and r.width > cap.width * 0.25
    ]
    if not aligned:
        return None
    frame = max(aligned, key=lambda r: r.get_area())
    art = fitz.Rect(frame)
    for r in aligned:
        if abs(r.y1 - frame.y1) < 7 and abs(r.y0 - frame.y0) < 15:
            art.include_rect(r)
    # Vector plots often split axes, bars, hatching and legends into paths.
    # Grow from the artwork, not the caption or every short line in a column.
    # This also keeps disconnected title/author furniture out of the crop.
    changed = True
    while changed:
        changed = False
        for r in graphics:
            if r.y1 <= cap.y0 + 1 and r.intersects(art + (-2, -2, 2, 2)) and r not in art:
                previous = tuple(art)
                art.include_rect(r)
                changed |= tuple(art) != previous
    # Axis labels and small legends can sit just outside a graphic frame.
    # Do not walk text-to-text: that would pull in neighboring paragraphs.
    labels = [l.box for l in lines if l.box.intersects(art + (-8, -8, 8, 8))
              and (l.size <= 10.5 or l.box.height > 2 * l.box.width)
              and not (l.size >= 8.7 and len(re.findall(r"[a-zA-Z]{2,}", l.text)) >= 6)]
    box = art | cap
    for label in labels:
        box.include_rect(label)
    # Only panel labels can occupy the space between artwork and caption.
    between = [
        l
        for l in lines
        if l.box.y0 >= art.y1 - 2
        and l.box.y1 <= cap.y0 + 2
        and l.box.x0 < box.x1
        and l.box.x1 > box.x0
    ]
    if between:
        if not any(re.match(r"^\([a-z]\)", l.text) for l in between):
            return None
        if any(l.size > 10.5 or l.box.width > 0.85 * box.width for l in between):
            return None
        for l in between:
            box.include_rect(l.box)
        # A neighboring panel may consist of code or a ruled table.
        for r in graphics:
            if (
                r.width > 60
                and r.height < 2
                and box.x0 < (r.x0 + r.x1) / 2 < box.x1
                and frame.y0 - 10 < r.y0 < frame.y1
            ):
                box.include_rect(r)
    if (abs(box.x0 + box.x1 - cap.x0 - cap.x1) <= 50
            or abs(art.x0 - cap.x0) <= 18
            or abs(art.x1 - cap.x1) <= 18):
        return box


def _outer_captions(page, captions, graphics, warnings):
    # Example screenshots may themselves label figures. A tiny label is
    # internal only if enclosed in artwork with its own larger caption.
    nested = set()
    for key, rect, _, parts in captions:
        if parts[0].size >= 7:
            continue
        for name, cap, _, group in captions:
            if name == key or group[0].size < parts[0].size * 1.6:
                continue
            if any(
                rect in frame
                and 0 < cap.y0 - frame.y1 <= 18
                and frame.width >= cap.width * 0.8
                and frame.height > rect.height * 6
                and abs(frame.x0 - cap.x0) < 15
                for frame in graphics
            ):
                nested.add(id(rect))
                warnings.append(
                    f"Check {key} p.{page.number + 1}: label inside {name}."
                )
                break
    return [c for c in captions if id(c[1]) not in nested]


def _locate(page, lines, captions, warnings=None, graphics=None):
    """Separate graphic bands from neighboring prose and other floats."""
    if graphics is None:
        graphics = _drawings(page)
    w, h = page.rect.width, page.rect.height
    caption_ids = {id(l) for _, _, _, group in captions for l in group}
    other = [l for l in lines if id(l) not in caption_ids]
    blockers = [
        l
        for l in other
        if (l.size >= 8.7 and len(re.findall("[a-zA-Z]{2,}", l.text)) >= 6)
        or (
            l.size > 10.5
            and len(l.text) > 3
            and (l.text.isupper() or l.size >= 12 or re.match(r"^\d+\s+[A-Z]", l.text))
        )
    ]
    body = {id(l) for l in blockers}
    ink = graphics + [l.box for l in other if id(l) not in body]
    pad = 4
    for name, cap, txt, _ in captions:
        left, right = 0, w
        if cap.x0 > w * 0.49:
            left = cap.x0 - pad
        elif cap.x1 < w * 0.51:
            right = w * 0.5

        # Paired captions can be narrower than their plots. Use the
        # gutter between the two graphic frames instead of the page center.
        if name.startswith("F") and any(
            c is not cap and abs(c.y0 - cap.y0) < 10 and not c.intersects(cap)
            for _, c, _, _ in captions
        ):
            for _, sibling, _, _ in captions:
                if abs(sibling.y0 - cap.y0) < 10:
                    if cap.x1 < sibling.x0:
                        right = min(right, (cap.x1 + sibling.x0) / 2)
                    elif sibling.x1 < cap.x0:
                        left = max(left, (cap.x0 + sibling.x1) / 2)
            frames = [
                r
                for r in graphics
                if r.height > 35 and r.width > 75 and 0 < cap.y0 - r.y1 < 24
            ]
            end = max([0] + [r.x1 for r in frames if r.x1 < w * 0.5])
            start = min([w] + [r.x0 for r in frames if r.x0 >= end])
            if end and 1 < start - end < 32:
                if cap.x0 >= start:
                    left = (end + start) / 2
                elif cap.x1 <= end:
                    right = (end + start) / 2
        elif name.startswith("F") and right < w:
            # A short left-aligned caption can sit under a wide plot. Follow
            # only a frame directly above it that crosses the page midpoint.
            for frame in graphics:
                if (
                    frame.width >= 65
                    and frame.height >= 24
                    and frame.x0 < w * 0.5 < frame.x1
                    and -3 <= cap.y0 - frame.y1 < 24
                    and cap.x1 - max(cap.x0, frame.x0) >= 0.4 * cap.width
                ):
                    right = max(right, min(w, frame.x1 + pad))

        def same_col(r):
            return left < (r.x0 + r.x1) / 2 < right

        bars = [
            l.box
            for l in blockers
            if same_col(l.box)
            or (
                l.box.width > 0.5 * w
                and min(l.box.x1, right) - max(l.box.x0, left) > cap.width * 0.4
            )
        ]
        bars.extend(
            c
            for _, c, _, _ in captions
            if c is not cap
            and min(c.x1, right) - max(c.x0, left) > 0.4 * min(cap.width, c.width)
        )
        above = max([0] + [r.y1 for r in bars if r.y1 <= cap.y0 + 1])
        below = min([h] + [r.y0 for r in bars if r.y0 >= cap.y1 - 1])
        up = [
            r for r in ink if same_col(r) and r.y0 >= above - 1 and r.y1 <= cap.y0 + 1
        ]
        down = [
            r for r in ink if same_col(r) and r.y0 >= cap.y1 - 1 and r.y1 <= below + 1
        ]
        gap1 = cap.y0 - max([0] + [r.y1 for r in up])
        gap2 = min([h] + [r.y0 for r in down]) - cap.y1
        use_up = bool(up) and (name[0] == "F" or not down or gap1 < gap2)
        candidates = up if use_up else down
        # Two facing captions can share a vertical ink band. A gap inside
        # such a band splits neighboring floats. Preserve spaced legends
        # when consecutive figures each have a bottom caption.
        facing = any(
            same_col(r)
            and (
                (use_up and key.startswith("T") and abs(r.y1 - above) < 1)
                or (not use_up and key.startswith("F") and abs(r.y0 - below) < 1)
            )
            for key, r, _, _ in captions
            if r is not cap
        )
        box = fitz.Rect(cap)
        for r in sorted(
            candidates, key=(lambda b: -b.y1) if use_up else (lambda b: b.y0)
        ):
            gap = box.y0 - r.y1 if use_up else r.y0 - box.y1
            # Separate an adjacent table and graphic even with no prose between.
            if (
                (facing or name.startswith("T"))
                and box.height > cap.height + 15
                and gap > 10.5
            ):
                break
            box.include_rect(r)
        # A single short text line closer than a ruled table may be the
        # last line of the preceding paragraph.
        missing = not candidates or min(gap1, gap2) > 45 or box.height < cap.height + 12
        ruled = None
        if name.startswith("T") and (missing or (len(candidates) == 1 and up and down)):
            ruled = _rule_table(cap, graphics, other)
            if ruled and any(
                ruled.intersects(c) for _, c, _, _ in captions if c is not cap
            ):
                ruled = None
        # A plausible text band may still contain only the last panel-label
        # line, or extend all the way back into the author list. Prefer bounded
        # artwork even in that case; captions/nearby prose remain boundaries.
        framed = _framed_figure(page, cap, graphics, other) if name.startswith("F") else None
        if missing or ruled or framed is not None:
            if name.startswith("T"):
                box = ruled
                method = "table rules"
            else:
                box = framed
                method = "graphic bounds"
            if not box or any(
                box.intersects(c) for _, c, _, _ in captions if c is not cap
            ):
                continue
            left, right, below = 0, w, h
            # The last short line of prose may touch an image's white margin.
            above = max(
                [0]
                + [
                    l.box.y1
                    for l in other
                    if l.size >= 8.7
                    and box.x0 < l.box.x1
                    and box.x1 > l.box.x0
                    and l.box.y0 < box.y0 - 4
                    and l.box.y1 <= box.y0 + 5
                ]
            )
            if warnings is not None:
                warnings.append(
                    f"Check {name} p.{page.number + 1}: crop inferred from {method}."
                )
        if box.width * box.height > 0.74 * w * h:
            continue
        box = (
            fitz.Rect(
                max(left, box.x0 - pad),
                max(box.y0 - pad, above + 0.25),
                min(right, box.x1 + pad),
                min(box.y1 + pad, below - 0.25),
            )
            & page.rect
        )
        yield dict(id=name, page=page.number + 1, caption=txt, box=list(box))


def _references(text):
    for m in _REF.finditer(text):
        nums = list(map(int, re.findall(r"\d+", m[2])))
        if len(nums) == 2 and re.search(r"[–-]", m[2]) and 0 < nums[1] - nums[0] < 20:
            nums = range(nums[0], nums[1] + 1)
        for n in nums:
            yield m[1][0].upper() + str(n)


def _contact(output, exhibits):
    """Draw a compact review sheet without requiring another image library."""
    with fitz.open() as book:
        rows = (len(exhibits) + 1) // 2
        sheet = book.new_page(width=960, height=310 * rows)
        for i, item in enumerate(exhibits):
            x, y = (i % 2) * 480, (i // 2) * 310
            sheet.insert_text(
                (x + 10, y + 18), f"{item['id']}    p. {item['page']}", fontsize=12
            )
            sheet.insert_image(
                fitz.Rect(x + 8, y + 23, x + 472, y + 305),
                filename=str(output / item["image"]),
            )
        sheet.get_pixmap().save(str(output / "contact.png"))


def extract(pdf, output, *, max_pages=60, main_end=None, crops=None):
    """Return plain data. crops replaces the complete float list, never edits the input."""
    pdf, output = Path(pdf), Path(output)
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("Choose an empty output directory")
    if type(max_pages) is not int or not 1 <= max_pages <= 500:
        raise ValueError("max_pages must be 1..500")
    warnings = []
    with fitz.open(str(pdf), filetype="pdf") as doc:
        if not doc.is_pdf or doc.needs_pass or not len(doc):
            raise ValueError("An unlocked, nonempty PDF is required")
        limit = min(max_pages, len(doc))
        if limit < len(doc):
            warnings.append(f"Only {limit} of {len(doc)} pages processed")
        if main_end is not None and (
            type(main_end) is not int or not 1 <= main_end <= limit
        ):
            raise ValueError("main_end outside processed page range")
        blocks = [_read(doc[n]) for n in range(limit)]
        pages = [
            dict(page=i, text="\n".join(_join(g) for g in _groups(ll)))
            for i, ll in enumerate(blocks, 1)
        ]
        title = _title(blocks[0]) or _clean(doc.metadata.get("title", "") or "")
        if not any(p["text"] for p in pages):
            warnings.append(
                "No embedded text found. Scanned PDFs require OCR for textual modes."
            )
        if main_end is None:
            for n, lines in enumerate(blocks, 1):
                for group in _section_groups(lines):
                    if _heading(group) == "End":
                        main_end = max(
                            1, n - int(group[0].box.y0 < doc[n - 1].rect.height * 0.16)
                        )
                        break
                if main_end:
                    break
            if not main_end:
                main_end = limit
                warnings.append("Main-text boundary undetected. Check main_end.")
        refs = collections.defaultdict(set)
        automatic = []
        for i, lines in enumerate(blocks[:main_end], 1):
            caps = []
            for candidate in _captions(lines):
                key, rect, caption, parts = candidate
                if (
                    caps
                    and key == caps[-1][0]
                    and rect.y0 - caps[-1][1].y1 < 15
                    and (
                        re.search(r"\(a\)\s*:", caps[-1][2], re.I)
                        and re.search(r"\([b-z]\)\s*:", caption, re.I)
                    )
                ):
                    _, prev, text, other = caps.pop()
                    candidate = (key, prev | rect, text + " " + caption, other + parts)
                caps.append(candidate)
            ignore = {id(l) for *_, g in caps for l in g}
            for group in _groups(lines):
                for key in _references(_join(l for l in group if id(l) not in ignore)):
                    refs[key].add(i)
            if caps and crops is None:
                page = doc[i - 1]
                graphics = _drawings(page)
                caps = _outer_captions(page, caps, graphics, warnings)
                found = list(_locate(page, lines, caps, warnings, graphics))
                automatic.extend(found)
                for name in sorted({c[0] for c in caps} - {x["id"] for x in found}):
                    warnings.append(f"{name} p.{i} needs a manual box")
        data = automatic if crops is None else crops
        if not isinstance(data, list) or len(data) > 64:
            raise ValueError("Expected a list of up to 64 crops")
        if crops is None and data:
            warnings.append(
                "Inspect contact.png for missing labels, cropped data or adjacent prose before blind reading."
            )
        exhibits = []
        names = set()
        for entry in data:
            if (
                not isinstance(entry, dict)
                or not isinstance(entry.get("id"), str)
                or not _NAME.fullmatch(entry["id"])
            ):
                raise ValueError("Use numeric exhibit identifiers such as F1 or T2")
            key = entry["id"]
            if key in names:
                if crops is not None:
                    raise ValueError("Duplicate exhibit " + key)
                warnings.append(
                    "Duplicate caption " + key + " skipped. Check for split displays."
                )
                continue
            names.add(key)
            n, box = entry.get("page"), entry.get("box")
            if type(n) is not int or not 1 <= n <= main_end:
                raise ValueError("Crop page outside main text")
            if (
                not isinstance(box, (list, tuple))
                or len(box) != 4
                or not all(type(x) in (int, float) and math.isfinite(x) for x in box)
            ):
                raise ValueError("Use [x0,y0,x1,y1] in PDF points")
            rect = fitz.Rect(box)
            pg = doc[n - 1]
            if rect not in pg.rect or min(rect.width, rect.height) < 5:
                raise ValueError("Empty or out-of-page crop")
            if rect.get_area() > 0.74 * pg.rect.get_area():
                warnings.append(
                    f"{key} covers most of p.{n}. Inspect for unrelated prose."
                )
            caption = entry.get("caption", "")
            if not isinstance(caption, str):
                raise ValueError("Caption must be text")
            exhibits.append(
                dict(
                    id=key,
                    page=n,
                    caption=caption,
                    image=f"images/{key}.png",
                    refs=sorted(refs[key]),
                    box=list(rect),
                    manual=crops is not None,
                )
            )
        if crops is None:
            missing = sorted(set(refs) - names)
            if missing:
                warnings.append(
                    "References without a matching crop (check appendix or supply boxes): "
                    + ", ".join(missing)
                )
        exhibits.sort(key=lambda e: (e["page"], e["box"][1], e["box"][0]))
        (output / "images").mkdir(parents=True, mode=0o700)
        if not exhibits:
            warnings.append(
                "No usable exhibits. Supply manual crops to enable visual reading."
            )
        for item in exhibits:
            rect = fitz.Rect(item["box"])
            scale = min(3, 2000 / max(rect.width, rect.height))
            pg = doc[item["page"] - 1]
            pg.get_pixmap(
                matrix=fitz.Matrix(scale, scale), clip=rect, annots=False
            ).save(str(output / item["image"]))
        if exhibits:
            _contact(output, exhibits)
        quick = _quick(title, blocks, main_end, warnings, exhibits)
        return dict(
            title=title,
            pages=pages,
            quick=quick,
            exhibits=exhibits,
            main_end=main_end,
            warnings=warnings,
            contact="contact.png" if exhibits else None,
        )
