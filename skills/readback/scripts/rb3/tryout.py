"""Try the suggested wording: skim an edited copy of the text, judge it on the locked list.

The PDF and the prepared source are not touched. Only the copy of the text that
goes to the three skim readers carries the new wording; a caption addition is
drawn under its figure. The contributions, their criteria and the judging
prompt are the ones sealed in the first run, so before and after are measured
on the same list even though the abstract now reads differently.
"""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import os
import re
import sys

from . import advice, extras, nextstep, pipeline, protocol as p, quick, skim, story, trial_scale
from .engine import check_safety, digest, encode, read, write
from .trial_score import layered

FOLDER = "try"
VERSION = 1


def revise(doc, images, items):
    """The text and figures a skim reader gets, with each suggestion in place."""
    new, text, additions, applied = deepcopy(doc), doc["quick"], {}, []
    for item in items:
        if re.fullmatch(r"[FT][1-9]\d{0,2}", item["section"]):
            if item["section"] in additions:
                continue
            additions[item["section"]] = item["text"]
        else:
            at = advice.position(text, item["original"], item["section"])
            if at is None:
                continue
            new_text = item["text"] if item["kind"] == "rewrite" else item["original"] + " " + item["text"]
            text = text[:at] + new_text + text[at + len(item["original"]):]
        applied.append(item["id"])
    new["quick"] = text
    if additions:
        from .captions import simulate

        images = simulate(doc, images, additions)
    return new, list(images), applied


def _collect(new, images, topics, step, suppressed, rule):
    """Seven steps: three skims, three checks on the locked list, one translation."""
    from . import trial

    with ThreadPoolExecutor(max_workers=3) as pool:
        summaries = list(pool.map(lambda i: step(f"story-quick-{i}", skim.SUMMARY, p.packet(new, "quick"),
                                                 story.READ_SCHEMA, skim.summary, images), (1, 2, 3)))
        packet = [{k: u[k] for k in ("id", "text", "required", "optional")} for u in topics]
        decisions = list(pool.map(lambda pair: step(f"e8-judge-{pair[0]}", trial.GRADE, dict(units=packet, summary=pair[1]),
                                                    trial.GRADE_SCHEMA, lambda raw: trial._grade(raw, topics, pair[1])),
                                  enumerate(summaries, 1)))
    units = [dict(u, src=u["quote"], reads=[r[j] for r in decisions], hits={}, loc="unconfirmed")
             for j, u in enumerate(topics)]
    texts, targets = list(summaries), []
    for u in units:
        for r in u["reads"]:
            if r.get("cond"):
                targets.append((r, len(texts)))
                texts.append(r["cond"])
    values = step("e8-language", trial.TRANSLATE, dict(items=[dict(id=str(i), text=t) for i, t in enumerate(texts)]),
                  trial.TRANSLATE_SCHEMA, lambda raw: trial._translations(raw, texts))
    for r, i in targets:
        r["condOriginal"] = r["cond"]
        r["cond"] = values[i]
    units, score, conflicts = layered(units, suppressed=suppressed, rule=rule)
    return dict(summaries=summaries, zh=[values[i]["zh"] for i in range(3)], units=units, score=score, conflicts=conflicts)


def _setup(root, source, record):
    from . import trial

    doc, images = pipeline.load_input(source)
    suppressed = quick.preflight(doc)[2]
    items = (advice.saved(root, doc, record, suppressed) or {}).get("items")
    if not items:
        raise ValueError("There are no checked suggestions for this run to try. Create them with trial-annotate first.")
    new, pictures, applied = revise(doc, images, items)
    if not applied:
        raise ValueError("None of the suggestions could be placed in the text.")
    basis = digest((Path(root) / extras.FOLDER / f"{advice.NAME}.observation.json").read_bytes())
    settings = dict(version=VERSION, trial=extras.trial_seal(root), suggestions=basis, applied=applied,
                    text=digest(encode(new)), images=[digest(x) for x in pictures])
    return new, pictures, [i for i in items if i["id"] in applied], suppressed, settings


def execute(root, source, engine, *, resume=False, language=None):
    """Seven model calls, like a reread. Writes RUN/try and returns the measured result."""
    from . import trial

    root = Path(root)
    check_safety(root)
    record = trial.load(root, source)
    if record.get("previous"):
        raise ValueError("Try suggestions on a first read, not on a reread.")
    if trial._fingerprint(engine.spec, record["full"], trial.rule_of(record)) != record["fingerprint"] or not engine.spec.get("model"):
        raise ValueError("Trying the suggestions needs the same reader, pinned model and version as the first read.")
    new, pictures, items, suppressed, settings = _setup(root, source, record)
    folder = root / FOLDER
    if (folder / "tryout.json").exists():
        raise ValueError("The suggestions were already tried for this run. Rebuild the report to see the result.")
    if folder.exists():
        if not resume or read(folder / "settings.json") != settings:
            raise ValueError("An unfinished try with other settings is in the way. Move the try folder aside, or use --resume.")
    else:
        folder.mkdir(mode=0o700)
        write(folder / "settings.json", settings)
    zh = language == "zh"
    print(("ReadBack 把 %d 条建议放进送去阅读的文字，重新速读三遍。PDF 不动。" if zh else
           "ReadBack puts %d suggested edits into the text sent for reading and skims it three more times. The PDF is not touched.")
          % len(items), flush=True)

    def step(name, instruction, packet, schema, validate, crops=()):
        return pipeline.step(folder, name, instruction, packet, list(crops), schema, engine, validate, quiet=True)
    topics = deepcopy(record["structure"]["units"])
    result = _collect(new, pictures, topics, step, suppressed, trial.rule_of(record))
    observations = {f.parent.name: digest(f.read_bytes()) for f in (folder / "steps").glob("*/observation.json")}
    contexts = [read(folder / "steps" / key / "observation.json")["context"] for key in observations]
    if (len(observations) != 7 or not all(contexts) or len(set(contexts)) != 7
            or set(contexts) & set(record["contexts"])):
        raise ValueError("Fresh independent readings were not established for the try")
    out = dict(settings, engine=engine.spec, observations=observations, contexts=contexts, result=result)
    write(folder / "tryout.json", out)
    write(folder / "tryout.seal.json", dict(sha256=digest(encode(out))))
    return out


def load(root, source, record):
    """Rebuild the try from its sealed answers, offline. None when absent or not this run's."""
    from . import trial

    folder = Path(root) / FOLDER
    try:
        if not os.path.lexists(folder / "tryout.json"):
            return None
        if folder.is_symlink() or (folder / "tryout.json").is_symlink():
            raise ValueError("Unusable file")
        out = read(folder / "tryout.json")
        if read(folder / "tryout.seal.json")["sha256"] != digest(encode(out)) or record.get("previous"):
            raise ValueError("Changed")
        new, pictures, items, suppressed, settings = _setup(root, source, record)
        spec = out["engine"]
        if (any(out[k] != v for k, v in settings.items()) or read(folder / "settings.json") != settings
                or trial._fingerprint(spec, record["full"], trial.rule_of(record)) != record["fingerprint"]):
            raise ValueError("Not this run's try")
        seen, contexts = {}, []

        def sealed(name, instruction, packet, schema, validate, crops=()):
            path = folder / "steps" / name / "observation.json"
            raw = read(path)
            text = (skim.BASE + instruction + "\nINPUT DATA\n" + encode(packet).decode()
                    if instruction == skim.SUMMARY else p.prompt(instruction, packet))
            if (raw["input"] != digest(encode([spec, text, [digest(x) for x in crops], schema]))
                    or raw["sha256"] != digest(encode(raw["answer"]))):
                raise ValueError("Changed answer")
            seen[name] = digest(path.read_bytes())
            contexts.append(raw["context"])
            return validate(raw["answer"])
        result = _collect(new, pictures, deepcopy(record["structure"]["units"]), sealed, suppressed, trial.rule_of(record))
        if (result != out["result"] or seen != out["observations"] or set(contexts) != set(out["contexts"])
                or len(set(contexts)) != 7 or not all(contexts) or set(contexts) & set(record["contexts"])):
            raise ValueError("Rebuilt try differs")
        return dict(result, items=items)
    except (OSError, ValueError, LookupError, TypeError, AttributeError):
        print("ReadBack: the saved try does not match this run and was left out.", file=sys.stderr)
        return None


def follow(root, source, engine, record=None):
    """One more call after a finished try, for the edited contributions readers tell the same way.

    Returns True when an answer was added. A failed call leaves the try as it is.
    """
    from . import trial
    from .engine import ReaderError

    root = Path(root)
    check_safety(root)
    record = record or trial.load(root, source)
    after = load(root, source, record)
    doc = pipeline.load_input(source)[0]
    if not after or nextstep.have(root, doc, record, after):
        return False
    try:
        if not nextstep.request(root, engine, doc, record, after):
            return False
        extras.bind(root, nextstep.NAME)
    except ReaderError as exc:
        if exc.classification != "provider-error":
            raise
        print("ReadBack: the next step was not fetched because the Codex service failed. The result is complete without it.",
              file=sys.stderr)
        return False
    except (OSError, ValueError, LookupError, TypeError) as exc:
        print(f"ReadBack: the next step was left out ({type(exc).__name__}).", file=sys.stderr)
        return False
    return True
