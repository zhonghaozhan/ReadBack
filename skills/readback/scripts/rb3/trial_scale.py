"""Versioned display-only mapping. Never changes raw, judgments, bands or ranking."""
from copy import deepcopy
import math
from .trial_score import display_mark

SCALE = "stretch-1"
CURVE = [[0, 0], [5, 2.5], [10, 10]]


def up(raw):
    if type(raw) not in (int,float) or not math.isfinite(raw) or not 0 <= raw <= 10:
        raise ValueError("Raw score must be finite and within 0..10")
    return .5*raw if raw <= 5 else 1.5*raw-5


def project(score, scale=None):
    if score is None:
        return None
    out=deepcopy(score)
    if scale is None:
        return out
    if scale != SCALE or out.get("scale") not in (None,SCALE):
        raise ValueError("Unknown or incompatible display scale")
    shown=up(out["raw"])
    if out.get("scale")==SCALE:
        if out.get("shown")!=shown or out["mark"]!=display_mark(shown):
            raise ValueError("Scaled score does not match its raw value")
        return out
    out.update(shown=shown,mark=display_mark(shown),scale=SCALE)
    return out
