"""Share of the reference papers that a raw score is higher than. Display only.

The sorted raw scores live in data files of their own, one per score rule. They
are not part of the reference constants and never enter a fingerprint, so every
older run still loads. A score is compared with the list counted under its own rule.
"""

from functools import lru_cache
import json
from pathlib import Path

TOLERANCE = 1e-5  # the shipped values are rounded to six decimals


FILES = {"score-v3": "reference_raw.json", "score-v4": "reference_raw_v4.json"}


@lru_cache(maxsize=None)
def _values(rule):
    values = json.loads((Path(__file__).with_name(FILES[rule])).read_text())
    if not values or values != sorted(values) or not all(type(v) in (int, float) and 0 <= v <= 10 for v in values):
        raise ValueError("Unusable reference scores")
    return tuple(values)


def beats(score):
    """Whole percent of reference papers strictly below this unrounded score, or None."""
    if not score:
        return None
    values = _values(score.get("rule", "score-v3"))
    return int(100 * sum(v < score["raw"] - TOLERANCE for v in values) / len(values) + .5)


def line(percent, language="en"):
    if percent is None:
        return ""
    if percent < 1:
        return "处在参考论文的最低一档" if language == "zh" else "Among the lowest of the reference papers"
    return f"超过 {percent}% 的参考论文" if language == "zh" else f"Higher than {percent}% of reference papers"
