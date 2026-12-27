"""Add the optional answers to a run that is already finished. No paper is reread."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import advice, extras, highlights, locations, page_index, pipeline, quick
from .engine import check_safety

NAMES = ("highlights", "suggestions")


def missing(root, source, record, names=NAMES, current=True):
    """Which of the optional answers this run does not yet have in a usable form.

    With current=False an answer to an earlier wording of the highlight request also counts.
    """
    doc, _ = pipeline.load_input(source)
    need = []
    if "highlights" in names:
        units, index = record["structure"]["units"], page_index.load(source, doc)
        if index and locations.claims(highlights._claims(units)) and not highlights.saved(root, record, doc, index, current):
            need.append("highlights")
    if "suggestions" in names:
        from . import trial

        text = advice.prompt(doc, record["paper"]["units"], record["full"], quick.preflight(doc)[2], record["abstract"],
                             trial.rule_of(record))
        if text and not extras.load(root, advice.NAME, record, text, advice.SCHEMA):
            need.append("suggestions")
    return need


def run(root, source, engine, names=NAMES):
    """At most two model calls, side by side. Returns the names that were added."""
    from . import trial

    root = Path(root)
    check_safety(root)
    record = trial.load(root, source)
    if record.get("previous"):
        raise ValueError("Add these to the first read, not to a reread.")
    doc, _ = pipeline.load_input(source)
    need = missing(root, source, record, names)
    makers = {
        "highlights": lambda: highlights.request(root, engine, source, doc, record["structure"]["units"], record["full"]),
        "suggestions": lambda: advice.request(root, engine, doc, record["paper"]["units"], record["full"],
                                              quick.preflight(doc)[2], record["abstract"], trial.rule_of(record)),
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {name: pool.submit(makers[name]) for name in need}
        done = []
        for name, job in jobs.items():
            if job.result():
                extras.bind(root, name)
                done.append(name)
    return done
