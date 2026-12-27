"""Offline, reproducible lexical search over local OpenReview metadata.

Input is a UTF-8 JSON list, optionally gzip-compressed, with id, title, abstract,
venue, status (or decision) and rating (or ratings). A Paper Copilot main-track list also works. Ratings
are displayed as metadata and never influence lexical similarity or selection.
"""

import argparse
import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path

_ID = re.compile(r"[a-zA-Z0-9_-]{1,64}")
_ACCEPT = {
    "accept",
    "accepted",
    "poster",
    "oral",
    "spotlight",
    "main",
    "acl main",
    "main conference",
    "accept poster",
    "accept oral",
    "accept spotlight",
    "accepted poster",
    "accepted oral",
    "accepted spotlight",
}
_REJECT = {"reject", "rejected"}
# Shown as a list of links only. Never read, never chosen as the comparison paper.
_LISTED = {"findings"}
_STOP = set(
    """
a an and are as at be been being but by can could did do does during each for
from has have had how if in into is it its more most no not of on or our other
out over than that the their these this those through to under using use used
was we were which while will with within without you your also across all
abstract approach approaches based conference demonstrate paper
papers propose proposed problem present results show shows study work method
methods experiments evaluation performance new existing significant state art
""".split()
)


def _paper_url(identifier, venue):
    # Only construct links from verified local ID formats. Never insert catalog URLs.
    match = re.fullmatch(r"acl([0-9]{2})-(long|short)-([1-9][0-9]*)", identifier)
    if match and venue.casefold() == f"acl 20{match[1]}":
        return f"https://aclanthology.org/20{match[1]}.acl-{match[2]}.{match[3]}/"
    match = re.fullmatch(r"acl([0-9]{2})-findings-([1-9][0-9]*)", identifier)
    if match and venue.casefold() == f"acl 20{match[1]} findings":
        return f"https://aclanthology.org/20{match[1]}.findings-acl.{match[2]}/"
    if re.fullmatch(r"(icml|ijcai|iclr)26-[a-z0-9-]+", identifier) and venue.casefold() == identifier.split("26-")[0] + " 2026":
        from . import venues

        try:
            return venues.page_url(identifier)
        except ValueError:
            pass
    return "https://openreview.net/forum?id=" + identifier


def _clean(s):
    return " ".join(s.split()) if isinstance(s, str) else ""


def _norm(s):
    return unicodedata.normalize("NFKC", s).casefold()


def _title_key(s):
    return "".join(c for c in _norm(s) if c.isalnum())


def _terms(s):
    # Keep terms such as 3d, ppo and F1. Use bigrams for continuous Han spans.
    for token in re.findall(r"[\u3400-\u9fff]+|[^\W_\u3400-\u9fff]+", _norm(s)):
        if token in _STOP or len(token) < 2 or token.isnumeric():
            continue
        if "\u3400" <= token[0] <= "\u9fff":
            yield from (token[i : i + 2] for i in range(len(token) - 1))
        else:
            yield token


def _counts(title, abstract):
    terms = Counter(_terms(abstract))
    for word in _terms(title):
        terms[word] += 2
    return terms


def _scores(value):
    if isinstance(value, str):
        value = re.split(r"[;,\s]+", value.strip()) if value.strip() else []
    elif not isinstance(value, list):
        value = [] if value is None else [value]
    raw, notes = [], []
    for score in value:
        try:
            if isinstance(score, bool):
                raise ValueError()
            n = float(score)
            if not math.isfinite(n):
                raise ValueError()
        except (TypeError, ValueError, OverflowError):
            if not notes:
                notes.append("Ignored invalid rating entries.")
            continue
        raw.append(int(n) if n.is_integer() else n)
    valid = [x for x in raw if x > 0]
    if len(valid) < len(raw):
        notes.append("Zero and negative ratings are excluded from valid scores.")
    return valid, raw, " ".join(notes)


def _source(path):
    # Standard catalog filenames such as iclr2026.json carry the venue.
    m = re.fullmatch(
        r"(iclr|neurips|icml|acl|emnlp|naacl)[_-]?(20[0-9]{2})",
        path.name.split(".")[0],
        re.I,
    )
    return m[1].upper() + " " + m[2] if m else ""


def shipped():
    """The list that comes with the skill: ACL 2026. The other venues are read from their public proceedings."""
    return Path(__file__).resolve().parents[2] / "assets/catalog/acl2026.json.gz"


def _open(path):
    """A JSON list, plain or gzip-compressed."""
    payload = Path(path).read_bytes()
    if payload[:2] == b"\x1f\x8b":
        import gzip

        payload = gzip.decompress(payload)
        if len(payload) > 64 * 1024 * 1024:
            raise ValueError("Catalog too large")
    return json.loads(payload.decode("utf-8-sig"))


def _records(path, query, title, exclude_id):
    data = _open(path)
    if not isinstance(data, list):
        raise ValueError("Expected a local catalog containing a JSON list")
    own, qkey = _title_key(title), _title_key(query)
    own_keys = {own} if own else set()
    for r in data:
        if (
            isinstance(r, dict)
            and exclude_id
            and (r.get("id") or r.get("openreview_forum")) == exclude_id
        ):
            own_keys.add(_title_key(_clean(r.get("title"))))
    accepted, rejected = [], []
    default_venue = _source(path)
    for r in data:
        if not isinstance(r, dict) or _clean(r.get("track")).casefold() not in (
            "",
            "main",
        ):
            continue
        identifier = r.get("id") or r.get("openreview_forum")
        if (
            not isinstance(identifier, str)
            or not _ID.fullmatch(identifier)
            or identifier == exclude_id
        ):
            continue
        heading = _clean(r.get("title"))
        key = _title_key(heading)
        if (
            not key
            or key in own_keys
            or key == qkey
            or (not own and len(key) >= 24 and qkey.startswith(key))
        ):
            continue
        decision = _clean(r.get("status")) or _clean(r.get("decision"))
        status = " ".join(re.findall(r"[a-z0-9]+", _norm(decision)))
        if status not in _ACCEPT and status not in _REJECT and status not in _LISTED:
            continue
        eligible = status in _ACCEPT
        initial, first_raw, first_note = _scores(
            r.get("initial_ratings", r.get("initial_rating"))
        )
        ratings, raw, note = _scores(r.get("rating", r.get("ratings")))
        stage = "initial" if r.get("rating_stage") == "initial" else "unspecified"
        if initial:
            ratings, raw, note, stage = initial, first_raw, first_note, "initial"
        venue = _clean(r.get("venue")) or default_venue
        entry = dict(
            id=identifier,
            title=heading,
            venue=venue,
            decision=decision,
            ratings=ratings,
            ratings_raw=raw,
            rating_note=note,
            rating_stage=stage,
            mean=math.fsum(x / len(ratings) for x in ratings) if ratings else None,
            eligible=eligible,
            url=_paper_url(identifier, venue),
        )
        if status in _LISTED:
            entry["listed"] = status
        (accepted if eligible else rejected).append(
            (key, entry, _clean(r.get("abstract")))
        )
    # Consolidate duplicate titles and IDs before computing corpus frequencies.
    seen_ids, seen_titles = set(), set()
    for group in (accepted, rejected):
        for key, entry, abstract in sorted(group, key=lambda v: (v[1]["id"], v[0])):
            if key in seen_titles or entry["id"] in seen_ids:
                continue
            seen_ids.add(entry["id"])
            seen_titles.add(key)
            yield entry, abstract


def search(
    catalog: Path,
    query: str,
    *,
    title: str = "",
    exclude_id: str = "",
    limit: int = 10,
    pinned=(),
) -> list[dict]:
    """Return up to limit accepted papers, then up to 3 rejected comparators,
    then up to 3 papers that are only listed (such as Findings).

    Supply the manuscript title and forum ID when known for self exclusion.
    Each corpus uses its own IDF. Similarity is cosine, never a percentage or
    paper score. Empty queries and absent overlap produce no results.
    """
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise ValueError("limit must be a nonnegative integer")
    words = _counts(title, query)
    pinned = set(pinned)
    if (not words and not pinned) or not limit:
        return []
    everything = list(_records(Path(catalog), query, title, exclude_id))

    def rank(docs):
        df = Counter()
        rows = []
        for metadata, abstract in docs:
            counts = _counts(metadata["title"], abstract)
            df.update(counts.keys())
            if metadata["id"] in pinned or words.keys() & counts.keys():
                rows.append((metadata, counts))
        if not rows:
            return []
        idf = {w: 1 + math.log((len(docs) + 1) / (count + 1)) for w, count in df.items()}

        def vector(counts):
            v = {w: (1 + math.log(c)) * idf[w] for w, c in counts.items() if w in idf}
            scale = math.sqrt(math.fsum(x * x for x in v.values()))
            return {w: x / scale for w, x in v.items()}

        q = vector(words)
        ranked = []
        for entry, counts in rows:
            v = vector(counts)
            overlap = [(w, v[w] * q[w]) for w in v if w in q]
            overlap.sort(key=lambda x: (-x[1], x[0]))
            score = min(1.0, math.fsum(x[1] for x in overlap))
            ranked.append(
                dict(entry, similarity=round(score, 8), terms=[w for w, _ in overlap[:5]])
            )
        ranked.sort(key=lambda e: (-e["similarity"], e["id"]))
        return ranked

    # Papers that are only listed form a corpus of their own, so adding them
    # never changes which papers are candidates or how those are ranked.
    ranked = rank([d for d in everything if not d[0].get("listed")])
    listed = rank([d for d in everything if d[0].get("listed")])
    # A user-selected comparison may fall outside the lexical shortlist. It
    # cannot displace a search result or bypass the catalog and identity checks.
    shortlist = []
    for accepted, cap in ((True, limit), (False, 3)):
        group = [e for e in ranked if e["eligible"] == accepted]
        top = [e for e in group if e["terms"]][:cap]
        shortlist.extend(top)
        shortlist.extend(
            dict(e, pinned=True) for e in group if e["id"] in pinned and e not in top
        )
    shortlist.extend([e for e in listed if e["terms"]][:3])
    return shortlist


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("query_file", type=Path, help="local UTF-8 query or abstract")
    parser.add_argument("--title", default="")
    parser.add_argument("--exclude-id", default="")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    print(
        json.dumps(
            search(
                args.catalog,
                args.query_file.read_text(encoding="utf-8"),
                title=args.title,
                exclude_id=args.exclude_id,
                limit=args.limit,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )
