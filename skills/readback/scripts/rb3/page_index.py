"""Local PDF previews and exact quotation coordinates, separate from reading inputs."""

import base64
from collections import Counter
import hashlib
import math
import os
from pathlib import Path
import re
import tempfile
import unicodedata

from .engine import digest, encode


_VERSION = 1
_MAX_PAGES = 40
_MAX_EDGE = 1584
_MAX_BYTES = 24 * 1024 * 1024
_MAX_META = 12 * 1024 * 1024
_MAX_WORDS = 6000
_MAX_CHARS = 65536
_MARKER = re.compile(
    r"^\[p\. ([1-9]\d{0,4})(?: · (?:Abstract|Introduction|Conclusion))?\]", re.M
)
_LIGATURES = str.maketrans(
    {
        "ﬀ": "ff",
        "ﬁ": "fi",
        "ﬂ": "fl",
        "ﬃ": "ffi",
        "ﬄ": "ffl",
        "\u00ad": "",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "‐": "-",
    }
)


def _selected(doc):
    pages = {int(v) for v in _MARKER.findall(doc["quick"])}
    for item in doc["exhibits"]:
        n = item["page"]
        if type(n) is not int or n <= 0:
            raise ValueError("Invalid exhibit page")
        pages.add(n)
    if len(pages) > _MAX_PAGES:
        raise ValueError("Too many pages for local previews")
    return sorted(pages)


def _text(s):
    # Do not conflate superscripts, signs, decimal points, inequality operators or case.
    return "".join(unicodedata.normalize("NFC", s.translate(_LIGATURES)).split())


def _words(page):
    """Order as extracted. Store only visible, rotation-adjusted word boxes."""
    import pymupdf as fitz

    lines = {}
    rect = page.rect
    rotation = page.rotation_matrix
    words = page.get_text("words", sort=False)
    if len(words) > _MAX_WORDS or sum(len(w[4]) for w in words) > _MAX_CHARS:
        raise ValueError("Too much text on a single preview page")
    for x0, y0, x1, y1, token, block, line, _ in words:
        if not token.strip():
            continue
        box = (fitz.Rect(x0, y0, x1, y1) * rotation) & rect
        if box.is_empty:
            continue
        coords = [
            round(100 * v / scale, 4)
            for v, scale in zip(box, (rect.width, rect.height) * 2)
        ]
        if coords[0] < coords[2] and coords[1] < coords[3]:
            lines.setdefault((block, line), []).append([token, *coords])
    return list(lines.values())


def _pdf_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for buf in iter(lambda: f.read(1024 * 1024), b""):
            h.update(buf)
    return h.hexdigest()


def prepare(pdf, doc, folder):
    """Render exactly the selected pages. Publish the sidecar only after all checks."""
    import pymupdf as fitz

    pdf, folder = Path(pdf), Path(folder)
    destination = folder / "page-index"
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Page index already exists")
    if _pdf_hash(pdf) != doc["pdf_sha256"]:
        raise ValueError("Page index source differs from the original PDF")
    pages = []
    size = 0
    with tempfile.TemporaryDirectory(dir=folder, prefix=".previews-") as tmp:
        root = Path(tmp)
        with fitz.open(pdf) as source:
            for n in _selected(doc):
                if n > len(source):
                    raise ValueError("Selected page outside the original PDF")
                page = source[n - 1]
                w, h = page.rect.width, page.rect.height
                if not all(0 < v < 100000 for v in (w, h)):
                    raise ValueError("Unsupported PDF page size")
                zoom = min(_MAX_EDGE / max(w, h), 3.0)
                pix = page.get_pixmap(
                    matrix=fitz.Matrix(zoom, zoom),
                    alpha=False,
                    colorspace=fitz.csRGB,
                    annots=False,
                )
                jpeg = pix.tobytes("jpeg", jpg_quality=83)
                size += len(jpeg)
                if size > _MAX_BYTES:
                    raise ValueError("Page previews exceed the local size limit")
                (root / f"{n}.jpg").write_bytes(jpeg)
                pages.append(
                    dict(
                        page=n,
                        width=pix.width,
                        height=pix.height,
                        sha256=digest(jpeg),
                        lines=_words(page),
                    )
                )
        if _pdf_hash(pdf) != doc["pdf_sha256"]:
            raise ValueError("PDF changed during preview generation")
        payload = encode(
            dict(version=_VERSION, source=digest(encode(doc)), pages=pages)
        )
        if len(payload) > _MAX_META:
            raise ValueError("Page index exceeds the local size limit")
        (root / "index.json").write_bytes(payload)
        (root / "index.sha256").write_text(digest(payload), encoding="ascii")
        index = _load(root, doc)
        os.rename(root, destination)
        return index


def _bytes(path, limit):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Expected an ordinary file in the page index")
    if not 0 < path.stat().st_size <= limit:
        raise ValueError("Unexpected page index file size")
    return path.read_bytes()


def _validate_lines(lines):
    if not isinstance(lines, list) or len(lines) > _MAX_WORDS:
        raise ValueError("Invalid preview text")
    count = chars = 0
    for line in lines:
        if not isinstance(line, list) or not line:
            raise ValueError("Invalid preview line")
        count += len(line)
        if count > _MAX_WORDS:
            raise ValueError("Too many words in preview")
        for word in line:
            if (
                not isinstance(word, list)
                or len(word) != 5
                or not isinstance(word[0], str)
                or not 0 < len(word[0]) <= 4096
                or not all(
                    type(v) in (int, float) and 0 <= v <= 100 and math.isfinite(v)
                    for v in word[1:]
                )
                or word[1] >= word[3]
                or word[2] >= word[4]
            ):
                raise ValueError("Invalid preview word or rectangle")
            chars += len(word[0])
            if chars > _MAX_CHARS:
                raise ValueError("Too much text on a single preview page")


def _jpeg_size(data):
    # Inspect MuPDF's baseline / progressive JPEG without importing an image decoder.
    pos = 2
    while pos + 10 <= len(data) and data[pos] == 255:
        marker = data[pos + 1]
        length = int.from_bytes(data[pos + 2 : pos + 4], "big")
        if length < 2 or pos + 2 + length > len(data):
            break
        if marker in (192, 194) and length >= 11:
            return (
                int.from_bytes(data[pos + 7 : pos + 9], "big"),
                int.from_bytes(data[pos + 5 : pos + 7], "big"),
            )
        pos += length + 2
    raise ValueError("Invalid JPEG header")


def _load(root, doc):
    import json

    raw = _bytes(root / "index.json", _MAX_META)
    if digest(raw).encode("ascii") != _bytes(root / "index.sha256", 64):
        raise ValueError("Changed page index")
    manifest = json.loads(raw)
    selected = _selected(doc)
    if (
        not isinstance(manifest, dict)
        or type(manifest.get("version")) is not int
        or manifest["version"] != _VERSION
        or manifest.get("source") != digest(encode(doc))
        or not isinstance(manifest.get("pages"), list)
        or len(manifest["pages"]) != len(selected)
    ):
        raise ValueError("Page index does not match the prepared source")
    pages, lines = [], {}
    remaining = _MAX_BYTES
    for n, entry in zip(selected, manifest["pages"], strict=True):
        if (
            not isinstance(entry, dict)
            or type(entry.get("page")) is not int
            or entry["page"] != n
            or any(
                type(entry.get(k)) is not int or not 1 <= entry[k] <= _MAX_EDGE + 1
                for k in ("width", "height")
            )
        ):
            raise ValueError("Invalid preview page or size")
        _validate_lines(entry.get("lines"))
        jpeg = _bytes(root / f"{n}.jpg", remaining)
        remaining -= len(jpeg)
        if (
            digest(jpeg) != entry.get("sha256")
            or not jpeg.startswith(b"\xff\xd8\xff")
            or not jpeg.endswith(b"\xff\xd9")
            or _jpeg_size(jpeg) != (entry["width"], entry["height"])
        ):
            raise ValueError("Changed page preview")
        pages.append(
            dict(
                page=n,
                width=entry["width"],
                height=entry["height"],
                src="data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii"),
            )
        )
        lines[n] = entry["lines"]
    return Index(pages, lines)


def load(folder, doc):
    """Report rebuilding needs only the standard library. Older sources have no index."""
    root = Path(folder) / "page-index"
    if root.is_symlink():
        raise ValueError("Page index cannot be a symbolic link")
    return _load(root, doc) if root.exists() else None


def _edge_line(line):
    return max(w[4] for w in line) < 10 or min(w[2] for w in line) > 90


def _margin_number(line):
    if len(line) != 1 or not line[0][0].isdecimal():
        return False
    return line[0][3] < 15 or line[0][1] > 87 or _edge_line(line)


def _columns(lines):
    """Offer column order when the PDF content stream interleaves left and right."""
    left, right, middle = [], [], []
    for i, line in enumerate(lines):
        if max(w[3] for w in line) < 50:
            left.append(i)
        elif min(w[1] for w in line) > 50:
            right.append(i)
        else:
            middle.append(i)
    if min(len(left), len(right)) < 2:
        return None

    def top(i):
        return lines[i][0][2]

    if max(map(top, left)) < min(map(top, right)) or max(map(top, right)) < min(
        map(top, left)
    ):
        return None
    # Avoid a speculative order across a full-width figure or section break.
    low, high = min(map(top, left + right)), max(map(top, left + right))
    if any(low < top(i) < high for i in middle):
        return None
    return sorted(left, key=top) + sorted(right, key=top)


def _stream(tokens):
    """Keep word boundaries ("now here" differs from "nowhere") but allow x<3 and x < 3."""
    parts, positions = [], []
    previous = ""
    for i, (token, unwrap) in enumerate(tokens):
        word = _text(token)
        if not word:
            continue
        if previous[-1:].isalnum() and word[0].isalnum():
            parts.append(" ")
            positions.append(i)
        if unwrap:
            # Reserve soft hyphens for PDF line endings only. _text strips
            # this code point from literal input, including the search query.
            word = word[:-1] + "\u00ad"
        parts.append(word)
        positions.extend([i] * len(word))
        previous = word
    return "".join(parts), positions


def _tokens(words):
    for i, (n, line, word) in enumerate(words):
        part = word[0]
        unwrap = (
            part.endswith(("-", "‐"))
            and len(part) > 1
            and part[-2].islower()
            and i + 1 < len(words)
            and words[i + 1][:2] != (n, line)
            and words[i + 1][2][0][:1].islower()
        )
        yield part, unwrap


def _pattern(needle):
    # A sentence can contain both a word split by layout and a real hyphen
    # at the end of another line. Treat each break independently.
    parts = []
    for i, ch in enumerate(needle):
        if i and ch.islower() and needle[i - 1].islower():
            parts.append("\u00ad?")
        parts.append("[-\u00ad]" if ch == "-" else re.escape(ch))
    return re.compile("".join(parts))


def _partial(text, positions, start, stop):
    # Reject subwords, sliced signs and decimal fragments.
    if start and text[start].isalnum():
        if text[start - 1] == "\u00ad":
            return True
        if text[start - 1].isalnum() and positions[start - 1] == positions[start]:
            return True
        if text[start].isdigit() and text[start - 1] in "+-−.":
            return True
    if stop < len(text) and text[stop - 1].isalnum():
        if text[stop] == "\u00ad":
            return True
        if text[stop].isalnum() and positions[stop] == positions[stop - 1]:
            return True
        if (
            text[stop - 1].isdigit()
            and stop + 1 < len(text)
            and text[stop] == "."
            and text[stop + 1].isdigit()
            and positions[stop + 1] == positions[stop - 1]
        ):
            return True
    return False


class Index:
    """Only pages are intended for HTML. Word coordinates remain local."""

    def __init__(self, pages, lines):
        self.pages = pages
        self._lines = lines
        self._headers = Counter(
            header
            for page in lines.values()
            for header in {
                _text(" ".join(w[0] for w in line)) for line in page if _edge_line(line)
            }
        )

    def _sequence(self, page, columns):
        lines = self._lines[page]
        order = _columns(lines) if columns else None
        if order is None:
            order = range(len(lines))
        for i in order:
            line = lines[i]
            if _margin_number(line) or (
                _edge_line(line)
                and self._headers[_text(" ".join(w[0] for w in line))] > 1
            ):
                continue
            for word in line:
                yield page, i, word

    def locate(self, quote, allowed_pages):
        """Require one complete match. A partial prefix never counts."""
        if not isinstance(quote, str) or not 1 <= len(quote) <= 4096:
            return []
        if (
            not isinstance(allowed_pages, (list, tuple, set, frozenset))
            or not allowed_pages
            or any(type(n) is not int or n not in self._lines for n in allowed_pages)
        ):
            return []
        needle, _ = _stream((part, False) for part in quote.split())
        if len(needle.replace(" ", "")) < 6 or not any(ch.isalnum() for ch in needle):
            return []
        pattern = _pattern(needle)
        matches = {}
        for columns in (False, True):
            words = []
            for n in sorted(set(allowed_pages)):
                if words and words[-1][0] + 1 != n:
                    words.append((n, -1, ["\x00"]))
                words.extend(self._sequence(n, columns))
            text, positions = _stream(_tokens(words))
            match = pattern.search(text)
            while match:
                start, stop = match.span()
                lo, hi = positions[start], positions[stop - 1]
                if not _partial(text, positions, start, stop) and not any(
                    line < 0 for _, line, _ in words[lo : hi + 1]
                ):
                    hit = self._boxes(words[lo : hi + 1])
                    if hit:
                        matches[encode(hit)] = hit
                        if len(matches) > 1:
                            return []
                match = pattern.search(text, start + 1)
        return next(iter(matches.values()), [])

    @staticmethod
    def _boxes(words):
        pages = {}
        last = None
        for n, line, (_, x0, y0, x1, y1) in words:
            boxes = pages.setdefault(n, [])
            if last == (n, line):
                box = boxes[-1]
                if x0 > box[2] + 8 or x1 < box[0] - 8:  # wide gutter
                    return []
                box[:] = (
                    min(box[0], x0),
                    min(box[1], y0),
                    max(box[2], x1),
                    max(box[3], y1),
                )
            else:
                if boxes:
                    prev = boxes[-1]
                    # Interleaved parallel columns must not fabricate a sentence.
                    if abs(prev[1] - y0) < 0.5 and (
                        x0 > prev[2] + 8 or x1 < prev[0] - 8
                    ):
                        return []
                boxes.append([x0, y0, x1, y1])
                last = (n, line)
        return [dict(page=n, boxes=boxes) for n, boxes in pages.items()]
