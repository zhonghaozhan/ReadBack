"""One independent main-idea decision per unit × skim. No diagnostic input."""

import re

from . import protocol as p
from .engine import digest, encode

STEP = "main-ideas"
ORDER = "sha256-normalized-text-ascending-v1"
# This block is byte-identical to the ICLR study's JUDGEP, including the final LF.
JUDGEP = """Below are content UNITS of one paper and several SUMMARIES of it by different writers, in random order.
For each summary, list the ids of all units whose main idea the summary conveys, in any wording and at any level of detail.
A unit counts if a person who read only that summary would know its central idea. Missing numbers or names do not matter.
A mere shared topic word does not count. Do not use one summary to interpret another. Judge every summary the same way.
Return one row per summary, in the given order.
"""
DIRECTION = "A statement that reverses a unit's direction does not convey its main idea.\n"
SCHEMA = p.obj(rows=p.arr(p.obj(summary=p.S, units=p.arr(p.S))))
FORMULA_V36 = "主旨传达分 = 传达主要意思的格数 ÷（摘要要点数 × 3）× 10，四舍五入。仅话题相关或方向相反不计。数字、名称或细节缺失本身不扣分。"


FORMULA = "贡献传达分 = 传达贡献主要意思的格数 ÷（本文贡献数 × 3）× 10，四舍五入。纯背景和展望不计。仅话题相关或方向相反不计。数字、名称或细节缺失本身不扣分。"
ROLES = ("contribution", "background", "outlook")


def scored(units):
    """Retain historical all-unit denominators only on unclassified checklists."""
    if not any("role" in unit for unit in units):
        return units
    if any(unit.get("role") not in ROLES for unit in units):
        raise ValueError("Invalid or missing contribution role")
    return [unit for unit in units if unit["role"] == "contribution"]


def prepare(topics, summaries):
    """Pseudorandom, deterministic order. No filenames, variants or criterion cues."""
    ids = [u["id"] for u in topics]
    if not ids or len(set(ids)) != len(ids) or any(
        not re.fullmatch(r"A[1-9]\d*", a) for a in ids
    ):
        raise ValueError("Invalid main-idea checklist")
    if len(summaries) != 3:
        raise ValueError("A main-idea batch needs three summaries")
    texts = [p.norm(s) for s in summaries]
    if not all(texts) or not all(p.norm(t["text"]) for t in topics):
        raise ValueError("Empty summary or idea")
    order = sorted(range(3), key=lambda i: digest(texts[i].encode()))
    packet = {
        "units": [(t["id"], p.norm(t["text"])) for t in topics],
        "summaries": [(f"S{i}", texts[j]) for i, j in enumerate(order, 1)],
    }

    def validate(raw):
        rows = raw.get("rows") if isinstance(raw, dict) else None
        if not isinstance(rows, list) or len(rows) != len(order):
            raise ValueError("Expected one decision per summary")
        answers = [None] * len(order)
        for i, (j, row) in enumerate(zip(order, rows, strict=True), 1):
            if not isinstance(row, dict) or row.get("summary") != f"S{i}":
                raise ValueError("Wrong summary ID or order")
            names = row.get("units")
            if (not isinstance(names, list) or any(a not in ids for a in names)
                    or len(set(names)) != len(names)):
                raise ValueError("Unknown or duplicate main-idea ID")
            answers[j] = frozenset(names)
        return answers

    return packet, validate


def prompt(base, packet):
    return (
        base + DIRECTION + JUDGEP
        + "\nUNITS\n" + "\n".join(f"{a}: {s}" for a, s in packet["units"])
        + "\n\nSUMMARIES\n" + "\n\n".join(f"{a}: {s}" for a, s in packet["summaries"])
    )


def signature(spec, base, packet):
    return digest(encode([spec, prompt(base, packet), [], SCHEMA]))


def mark(n, total, scale=10):
    return (2 * scale * n + total) // (2 * total) if total else None


def attach(audit, decisions, suppressed):
    """Counts and flags are a projection of the batch alone, never a second vote."""
    units = audit["units"]
    for u in units:
        for cell, ids in zip(u["readings"], decisions, strict=True):
            cell["conveyed"] = u["id"] in ids
    rows = scored(units)
    cells = [cell for unit in rows for cell in unit["readings"]]
    if len(cells) != audit["total"]:
        raise ValueError("Score denominator disagrees with the contribution list")
    n = sum(cell["conveyed"] for cell in cells)
    audit.update(
        conveyed=n,
        formula=FORMULA if "excluded" in audit else FORMULA_V36,
        score=None if suppressed else mark(n, audit["total"]),
    )
    return audit
