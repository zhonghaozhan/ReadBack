"""Project main-idea scores and retain coverage-only views of historical runs."""

import re

from .meaning import mark, scored

SCALES = (5, 10)


def coverage(audit, scale=10):
    """Count the same cells at three levels, without changing the sealed audit."""
    if type(scale) is not int or scale not in SCALES:
        raise ValueError("Choose a display scale of 5 or 10")
    units = audit["units"]
    included = scored(units)
    cells = [cell for unit in included for cell in unit["readings"]]
    scoped = "excluded" in audit
    if scoped != any("role" in u for u in units):
        raise ValueError("Missing contribution classification")
    if scoped and (
        "conveyed" not in audit
        or audit["excluded"] != len(units) - len(included)
        or audit["total"] != len(cells)
        or any(len(u["readings"]) != 3 for u in units)
    ):
        raise ValueError("Inconsistent contribution counts")
    covered = [c for c in cells if c["status"] in ("complete", "partial")]
    total = len(cells)
    unknown = sum(c["status"] == "unknown" for c in cells)
    main = "conveyed" in audit
    if main and (any(type(c.get("conveyed")) is not bool for u in units for c in u["readings"])
                 or sum(c["conveyed"] for c in cells) != audit["conveyed"]):
        raise ValueError("Missing or inconsistent main-idea decisions")
    numerator = audit["conveyed"] if main else len(covered)
    enabled = total and (main or not unknown) and audit["score"] is not None
    # Round each scale half up directly from the ratio, without double rounding.
    marks = {
        str(s): mark(numerator, total, s) if enabled else None
        for s in SCALES
    }
    # A report-only tie break among 0/3 units. Prefer an explicit rate or
    # comparison over a background sentence, then use abstract order.
    lead = next((
        u["id"] for u in included
        if main and not any(c["conveyed"] for c in u["readings"])
        and re.search(r"\d\s*%|\b(?:than|versus|compared with|compared to)\b",
                      u["text"], re.I)
    ), None)
    return {
        **({"lead": lead} if lead else {}),
        **({"excluded": audit["excluded"]} if scoped else {}),
        "total": total,
        **({"conveyed": numerator} if main else {}),
        "covered": len(covered),
        "core": sum(c["sufficient"][0] for c in covered),
        "strict": sum(c["status"] == "complete" for c in covered),
        "errors": sum(c["status"] == "error" for c in cells),
        "unknown": unknown,
        "scale": scale,
        "marks": marks,
    }


def headline(display):
    modern = "conveyed" in display
    name = "Main ideas" if modern else "Skim coverage"
    if "excluded" in display:
        name = "Contributions"
        if not display["total"]:
            return "Contributions N/A · no contributions identified"
    if not display["total"]:
        return f"{name} N/A · no abstract checks"
    scale = display["scale"]
    mark = display["marks"][str(scale)]
    grade = "N/A" if mark is None else f"{mark}/{scale}"
    keys = ("conveyed", "covered", "strict") if modern else ("covered", "core", "strict")
    counts = " · ".join(
        f"{key} {display[key]}/{display['total']}"
        for key in keys
    )
    return f"{name} {grade} · {counts}"
