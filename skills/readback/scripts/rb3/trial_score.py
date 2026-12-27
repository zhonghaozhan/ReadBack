"""Score arithmetic; independent of models, UI and diagnostics.

score-v3 is frozen. score-v4 is the same arithmetic, except that a unit which only
says something can be obtained is shown and not scored (see `access`). A saved run
keeps the rule it was read under."""

from copy import deepcopy
from difflib import SequenceMatcher
import math
import re

from .access import mark as _access

MERGE = "relation-1"
# One reference per rule, each counted from the same stored readings of the same papers.
REFERENCES = {
    "score-v3": {"version": "score-v3-iclr200-r2", "n": 174, "source": "ICLR 2026",
                 "quart": [50 / 9, 25 / 3], "median": 7.0},
    "score-v4": {"version": "score-v4-iclr200-r1", "n": 174, "source": "ICLR 2026",
                 "quart": [235 / 42, 25 / 3], "median": 85 / 12},
}
RULE = "score-v4"            # new reads
REFERENCE = REFERENCES[RULE]
VALUES = {"full": 1, "part": .5, "none": 0, "reversed": 0, "unknown": None}
STATES = {"full": "clear", "part": "near", "none": "none", "reversed": "error", "unknown": "unknown"}


def bilingual(value, *, empty=False):
    if not isinstance(value, dict) or set(value) != {"zh", "en"}:
        raise ValueError("Expected both language fields")
    if any(not isinstance(v, str) or (not empty and not v.strip()) for v in value.values()):
        raise ValueError("Missing bilingual text")
    return value


def dependencies(units):
    ids = {u["id"] for u in units}
    if len(ids) != len(units) or any(not re.fullmatch(r"[AC][1-9]\d*(?:\.\d+)?", i) for i in ids):
        raise ValueError("Invalid or duplicate contribution ID")
    parents = {}
    for u in units:
        if u.get("up") and u.get("base"):
            raise ValueError("Use only one dependency per node")
        parent = u.get("up") or u.get("base")
        if parent and (parent not in ids or parent == u["id"]):
            raise ValueError("Invalid dependency target")
        if parent:
            parents[u["id"]] = parent
    for key in ids:
        seen = set()
        while key in parents:
            if key in seen:
                raise ValueError("Cyclic contribution dependency")
            seen.add(key)
            key = parents[key]
    return parents


def layered(units, *, suppressed=False, rule=RULE):
    """Bottom-up child backfill, then dependent contributions, no double weight.

    Keep the original label and quote. A reversal conflicting with positive child
    evidence is withheld for review; it is never silently promoted to full credit.
    """
    if rule not in REFERENCES:
        raise ValueError("Unknown score rule")
    rows = deepcopy(units)
    parents = dependencies(rows)
    ix = {u["id"]: u for u in rows}
    conflicts = []
    if rule != "score-v3":
        # Shown, not scored, and no credit passed up to a parent.
        for key in _access(rows):
            ix[key]["role"] = "access"
    for u in rows:
        if len(u["reads"]) != 3:
            raise ValueError("Three complete judgments required per contribution")
        for i, r in enumerate(u["reads"]):
            level = r.get("sealed", r["level"])
            if level not in VALUES:
                raise ValueError("Invalid judgment level")
            r.update(sealed=level, level=level, v=VALUES[level], s=STATES[level],
                     evidence=r.get("evidence", f'{u["id"]}:R{i+1}'), via=[])
            r.update(effectiveQ=r.get("q", ""), effectiveEvidence=r["evidence"])
    def depth(key):
        return 0 if key not in parents else 1 + depth(parents[key])
    # All descendants are settled before their parent propagates further.
    for u in sorted(rows, key=lambda u: depth(u["id"]), reverse=True):
        target = parents.get(u["id"])
        if not target or u.get("role") == "access":
            continue
        for i, (child, parent) in enumerate(zip(u["reads"], ix[target]["reads"])):
            if child["v"] is not None and child["v"] > 0:
                if parent["level"] == "reversed":
                    conflicts.append({"parent": target, "child": u["id"], "reading": i + 1})
                elif parent["v"] == 0:
                    parent.update(level="part", s="near", v=.5)
                    parent["via"] = [u["id"]]
                    parent.update(effectiveQ=child["effectiveQ"], effectiveEvidence=child["effectiveEvidence"])
    top = [u for u in rows if u["id"] not in parents and u.get("role", "contribution") == "contribution"]
    cells = [r for u in top for r in u["reads"]]
    unresolved = any(r["v"] is None for u in rows if u.get("role", "contribution") == "contribution" for r in u["reads"])
    if suppressed or not cells or conflicts or unresolved:
        return rows, None, conflicts
    counts = {k: sum(r["level"] == k for r in cells) for k in ("full", "part", "none", "reversed")}
    got = sum(r["v"] for r in cells)
    raw = 10 * got / len(cells)
    low, high = REFERENCES[rule]["quart"]
    return rows, dict(raw=raw, mark=display_mark(raw), band=0 if raw < low else 2 if raw > high else 1,
                      got=got, of=len(cells), points=len(top), n=counts, rule=rule, merge=MERGE), conflicts


def display_mark(raw):
    return math.floor(raw * 2 + .5) / 2


def page_match(before, after):
    """One-to-one content matching across page shifts, with explicit uncertainty.

    Unique exact content wins globally, including reordered pages. Only mutual,
    distinctive best fuzzy matches are confirmed. Page number alone is no evidence.
    """
    norm = lambda s: " ".join(s.split())
    a = {p["page"]: norm(p["text"]) for p in before}
    z = {p["page"]: norm(p["text"]) for p in after}
    used_a, used_z, pairs = set(), set(), []
    for p, text in a.items():
        hits = [q for q, other in z.items() if text and text == other]
        if len(hits) == 1 and list(a.values()).count(text) == 1:
            q = hits[0]
            pairs.append(dict(before=p, after=q, status="unchanged", confidence=1.0, shifted=p != q))
            used_a.add(p)
            used_z.add(q)
    scores = {(p, q): SequenceMatcher(None, text, other, autojunk=False).ratio()
              for p, text in a.items() for q, other in z.items() if p not in used_a and q not in used_z}
    for p in a.keys() - used_a:
        ranks = sorted(((v, q) for (i, q), v in scores.items() if i == p), reverse=True)
        if not ranks:
            continue
        value, q = ranks[0]
        back = sorted((v, i) for (i, j), v in scores.items() if j == q)
        margin = value - (ranks[1][0] if len(ranks) > 1 else 0)
        other_margin = value - (back[-2][0] if len(back) > 1 else 0)
        if value >= .72 and back[-1][1] == p and margin >= .08 and other_margin >= .08:
            pairs.append(dict(before=p, after=q, status="changed", confidence=round(value, 4), shifted=p != q))
            used_a.add(p)
            used_z.add(q)
    pairs.extend(dict(before=p, after=None, status="unconfirmed", confidence=None, shifted=None) for p in a.keys() - used_a)
    pairs.extend(dict(before=None, after=q, status="unconfirmed", confidence=None, shifted=None) for q in z.keys() - used_z)
    return sorted(pairs, key=lambda r: (r["before"] or 100000, r["after"] or 100000))
