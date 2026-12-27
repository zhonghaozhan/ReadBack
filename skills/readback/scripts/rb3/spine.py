"""Page-by-page figure and table references from a prepared PDF inventory."""

import re
from collections import defaultdict

# Extraction stores each PDF text block on a line. Panel letters and labels
# split between blocks can be missed by the older per-exhibit reference index.
_LABEL = r"(?:Figures?|Figs?\.?|Tables?)"
_NUMBER = r"\d{1,3}(?:\s*\([a-z]\)|[a-z])?(?!\w|\.\d)"
_MENTION = re.compile(
    rf"\b({_LABEL})[\s-]*({_NUMBER}(?:\s*(?:,\s*(?:and\s+)?|and\s+|or\s+|[–-])\s*{_NUMBER})*)",
    re.IGNORECASE,
)
_CAPTION = re.compile(rf"^{_LABEL}\s*{_NUMBER}\s*[:.–—]\s*\S", re.IGNORECASE)
_END = re.compile(
    r"^(?:(?:[A-Z]|\d+)\.?\s+)?(?:references|bibliography|appendices|"
    r"appendix(?:\s+[A-Z](?:[.:]?\s+(?-i:[A-Z]).*)?)?|supplementary material)[.:]?$",
    re.IGNORECASE,
)
_NUMBERED = re.compile(r"^(\d{1,2}(?:\.\d+)*|[IVX]+)\.?\s+([A-Z].{0,105})$")
_INLINE = re.compile(
    r"^(abstract|introduction|conclusions?)\s*[:—–]\s*(.*)", re.IGNORECASE
)
_QUICK = re.compile(
    r"^\[(?:p\.\s*)?(\d+) · Introduction\] (.+)$", re.MULTILINE | re.IGNORECASE
)
_HEADINGS = {
    "abstract": "摘要",
    "introduction": "引言",
    "introduction and motivation": "引言",
    "background": "背景",
    "related work": "相关工作",
    "method": "方法",
    "methods": "方法",
    "experiments": "实验",
    "results": "结果",
    "discussion": "讨论",
    "conclusion": "结论",
    "conclusions": "结论",
    "limitations": "局限",
    "acknowledgments": "致谢",
    "acknowledgements": "致谢",
}


def _mentions(text):
    for match in _MENTION.finditer(text):
        prefix = match[1][0].upper()
        last, end = None, 0
        for number in re.finditer(r"\d+", match[2]):
            value = int(number[0])
            if (
                last
                and 0 < value - last < 20
                and re.search("[–-]", match[2][end : number.start()])
            ):
                for n in range(last + 1, value):
                    yield prefix + str(n)
            yield prefix + str(value)
            last, end = value, number.end()


def _heading(line):
    """Return a short section label, introduction status and inline text."""
    numbered = _NUMBERED.fullmatch(line)
    title = numbered[2] if numbered else line
    inline = _INLINE.match(title)
    key = (inline[1] if inline else title).lower().rstrip(".:")
    if (
        numbered
        and (key in _HEADINGS or not title.endswith("."))
        and not _MENTION.search(inline[1] if inline else title)
    ):
        label = "§" + numbered[1]
    elif key in _HEADINGS:
        label = _HEADINGS[key]
    else:
        return None
    return label, key.startswith("introduction"), inline[2] if inline else ""


def _main_text(text):
    """The final main page may also contain an appendix or bibliography."""
    lines = []
    for line in text.splitlines():
        if _END.fullmatch(line.strip()):
            break
        lines.append(line)
    return "\n".join(lines)


def build(doc, *, verified_body=False):
    """Return ordered main-text rows without retaining manuscript passages."""
    pages = sorted(doc["pages"], key=lambda p: p["page"])
    end = doc.get("main_end", pages[-1]["page"] if pages else 0)
    pages = [p for p in pages if p["page"] <= end]
    raw_text = {page["page"]: page["text"] for page in pages}
    main_text = {p: _main_text(text) for p, text in raw_text.items()}
    exhibits, indexed = defaultdict(list), defaultdict(list)
    known = set()
    for item in doc["exhibits"]:
        p, caption = item["page"], item.get("caption")
        if p not in main_text:
            continue
        if caption and caption in raw_text[p] and caption not in main_text[p]:
            continue
        exhibits[p].append(item)
        known.add(item["id"])
        for mention_page in item.get("refs", []):
            indexed[mention_page].append(item["id"])

    quick = defaultdict(set)
    for p, snippet in _QUICK.findall(doc.get("quick", "")):
        quick[int(p)].add(snippet.strip())

    rows = []
    label, intro = "", False
    for p, text in main_text.items():
        show = [item["id"] for item in exhibits[p]]
        # Remove whole known captions, including references to other exhibits.
        for item in exhibits[p]:
            if caption := item.get("caption"):
                text = text.replace(caption, "\n", 1)
        text = re.sub(
            r"(?<=[a-z])-[ \t]*\n\s*(?=[a-z])", "", text.replace("\u00ad", "")
        )
        sections, chunks = [], []
        for line in text.splitlines():
            line = line.strip()
            if not line or _CAPTION.match(line):
                continue
            if heading := _heading(line):
                new_label, is_intro, line = heading
                intro = is_intro or (
                    intro and new_label.startswith(label.split(".")[0] + ".")
                )
                label = new_label
            in_intro = intro or line in quick[p]
            section = "引言" if in_intro and not intro else label
            if section and section not in sections:
                sections.append(section)
            if line:
                if not chunks or chunks[-1][0] != in_intro:
                    chunks.append((in_intro, []))
                chunks[-1][1].append(line)

        refs, previews, body = {}, {}, {}
        for in_intro, lines in chunks:
            target = previews if in_intro else body
            for key in _mentions(" ".join(lines)):
                if key in known:
                    refs[key] = target[key] = None
        # Keep an extractor-only record when its text cannot be located. Do
        # not reinsert citations found only in captions or after the boundary.
        body_complete = True
        if indexed[p]:
            raw = set(_mentions(raw_text[p]))
            for key in indexed[p]:
                if key not in raw and key not in refs:
                    refs[key] = None
                    body_complete = False
                    if not verified_body:
                        body[key] = None
        rows.append(
            {
                "page": p,
                "section": " · ".join(sections) or "正文",
                "show": show,
                "refs": list(refs),
                "introRefs": list(previews),
                "bodyRefs": list(body),
                **({"bodyRefsComplete": body_complete} if verified_body else {}),
            }
        )
    return {"pages": rows}


def measure(spine, metric="ahead", skip_intro=False):
    """Count pending exhibits or measure the farthest explicit look back."""
    if metric not in ("ahead", "back"):
        raise ValueError("Expected ahead or back")
    positions = {k: row["page"] for row in spine["pages"] for k in row["show"]}
    waiting, rows = {}, []
    for row in spine["pages"]:
        p = row["page"]
        if metric == "ahead":
            for key in row["show"]:
                waiting.pop(key, None)
            for key in row["bodyRefs" if skip_intro else "refs"]:
                if positions.get(key, p) > p:
                    waiting[key] = None
            items = list(waiting)
            value = len(items)
        else:
            items = [key for key in row["refs"] if positions.get(key, p) < p]
            value = max((p - positions[key] for key in items), default=0)
        rows.append(dict(row, val=value, list=items))
    return {"rows": rows, "peak": max((r["val"] for r in rows), default=0)}
