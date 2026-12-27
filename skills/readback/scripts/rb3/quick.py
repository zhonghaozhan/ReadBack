"""Three isolated English skims and one abstract audit. No full-paper calls."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import meaning, pipeline, skim, story
from . import protocol as p
from .engine import digest, encode, read, write

PROTOCOL = "skim-quick-3"
ALL_IDEAS = "skim-quick-2"
PRIOR = "skim-quick-1"
VERSION = skim.VERSION
READERS = range(1, story.N + 1)
PLANNERS = {"skim-plan", "skim-audit"}
SOURCE_FIELDS = ("title", "pdf", "input", "warnings", "reader_images")


PROTOCOLS = {PROTOCOL: skim.PROTOCOL, ALL_IDEAS: skim.ALL_IDEAS, PRIOR: skim.PRIOR}


def _fingerprint(spec, *, prior=False, protocol=PROTOCOL):
    if prior:
        protocol = PRIOR
    return digest(encode([protocol, skim.fingerprint(spec, protocol=PROTOCOLS[protocol])]))


def preflight(doc):
    abstract = skim.abstract_text(doc)
    if not abstract:
        raise ValueError("Quick Read needs a searchable abstract. Check input.json.")
    if len(doc["exhibits"]) > 24 or len(doc["quick"]) > 320000:
        raise ValueError(
            "Quick Read exceeds 24 exhibits or 320000 selected characters."
        )

    warnings = list(doc["warnings"])
    missing = [
        name
        for name in ("Introduction", "Conclusion")
        if f" · {name}]" not in doc["quick"]
    ]
    if missing and not any(
        w.startswith("Quick Read missing sections:") for w in warnings
    ):
        warnings.append("Quick Read missing sections: " + ", ".join(missing))
    if not doc["exhibits"] and not any(
        w.startswith("No usable exhibits") for w in warnings
    ):
        warnings.append("No usable exhibits. Check the extracted figure crops.")
    suppressed = any(
        w.startswith(
            ("Quick Read missing sections:", "Duplicate caption ", "No usable exhibits")
        )
        or w.endswith("needs a manual box")
        or (w.startswith("Only ") and "pages processed" in w)
        for w in warnings
    )
    if suppressed:
        warnings.append("Incomplete reading materials. Coverage score withheld.")
    return abstract, warnings, suppressed


def _source(doc, spec):
    abstract, warnings, suppressed = preflight(doc)
    # Match pipeline.step's signature without saving the reader packet or paths.
    packet = p.packet(doc, "quick")
    prompt = skim.BASE + skim.SUMMARY + "\nINPUT DATA\n" + encode(packet).decode()
    images = [x["sha256"] for x in doc["exhibits"]]
    return {
        "title": doc["title"],
        "input": digest(encode(doc)),
        "pdf": doc["pdf_sha256"],
        "abstract": abstract,
        "reader_images": images,
        "reader_input": digest(encode([spec, prompt, images, story.READ_SCHEMA])),
        "warnings": warnings,
        "suppressed": suppressed,
    }


def _collect(step, source, replay, workers, *, protocol=PROTOCOL):
    """Use exactly the same prompts and validators during execution and verification."""
    abstract = source["abstract"]
    scoped = protocol == PROTOCOL
    topics = skim.locked_topics(replay, abstract, scoped=scoped)

    def observe(i):
        # A None packet designates a Quick packet. Only this call gets exhibits.
        return step(
            f"story-quick-{i}", skim.SUMMARY, None, story.READ_SCHEMA, skim.summary
        )

    def judge(i):
        text = summaries[i - 1]
        return step(
            f"mention-{i}",
            skim.CHECK,
            skim._grade_packet(topics, text),
            skim.CHECK_SCHEMA,
            lambda answer: skim.checks(answer, topics, text),
        )

    if topics is None:
        topics = skim.checklist(abstract, step, scoped=scoped)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        summaries = list(pool.map(observe, READERS))
        if protocol != PRIOR:
            packet, validate = meaning.prepare(topics, summaries)
            main = step(meaning.STEP, meaning.JUDGEP, packet, meaning.SCHEMA, validate)
        decisions = list(pool.map(judge, READERS))
    audit = skim.aggregate(abstract, topics, decisions, {}, source["suppressed"])
    if protocol != PRIOR:
        meaning.attach(audit, main, source["suppressed"])
    return {"summaries": summaries, "skim": audit, "score": audit["score"]}


def _steps(root, replay, *, prior=False):
    expected = {f"{task}-{i}" for task in ("story-quick", "mention") for i in READERS}
    if not prior:
        expected.add(meaning.STEP)
    if replay is None:
        expected.update(PLANNERS)
    files = {f.parent.name: f for f in (root / "steps").glob("*/observation.json")}
    if set(files) != expected:
        raise ValueError("Missing or unexpected Quick Read observations")
    proof = {name: digest(f.read_bytes()) for name, f in files.items()}
    contexts = [read(files[k])["context"] for k in sorted(files)]
    inherited = replay["contexts"] if replay else []
    repairs = {f.parent.name: f for f in (root / "steps").glob("*/invalid.json")}
    if repairs.keys() - (PLANNERS & expected):
        raise ValueError("Only a baseline planner may request a repair.")
    discarded = [read(repairs[k])["context"] for k in sorted(repairs)]
    ids = contexts + discarded + inherited
    valid = all(isinstance(c, str) and c.strip() for c in ids)
    if not valid or len(set(ids)) != len(ids):
        raise ValueError("Fresh contexts not established. No score.")
    result = {"proof": proof, "contexts": contexts}
    if discarded:
        result["repairs"] = {
            "contexts": discarded,
            "proof": {k: digest(f.read_bytes()) for k, f in repairs.items()},
        }
    return result


def _snapshot(old):
    if not old:
        return None
    # Carry forward all used context IDs, but only the last reading and rubric.
    history = old["replay"]["contexts"] if old["replay"] else []
    return {
        "title": old["title"],
        "input": old["input"],
        "skim": old["skim"],
        "summaries": old["summaries"],
        "contexts": old["contexts"]
        + history
        + old.get("repairs", {}).get("contexts", []),
    }


def execute(
    folder, root, engine, *, workers=3, previous=None, resume=False, embedded=False
):
    """Run nine calls, or seven with a locked rubric. Each planner gets one repair."""
    folder, root = Path(folder), Path(root)
    pipeline.check_safety(root)
    doc, images = pipeline.load_input(folder)
    source = _source(doc, engine.spec)
    old = load_run(previous) if previous else None
    fingerprint = _fingerprint(engine.spec)
    if old and (old["fingerprint"] != fingerprint or not engine.spec.get("model")):
        raise ValueError("Replay requires the same pinned model, CLI and protocol.")
    replay = _snapshot(old)
    skim.locked_topics(replay, source["abstract"])
    settings = {
        "source": source,
        "fingerprint": fingerprint,
        "previous": digest(encode(replay)) if replay else None,
    }
    if resume:
        if (root / "run.json").exists() or read(root / "settings.json") != settings:
            raise ValueError(
                "Resume only an unfinished Quick run with identical inputs."
            )
        # A failed repair must not allow unlimited attempts via --resume.
        for name in PLANNERS:
            path = root / "steps" / name
            if (path / "invalid.json").exists() and not (
                path / "observation.json"
            ).exists():
                raise ValueError("Planner repair unfinished. Start a fresh Quick run.")
    else:
        if embedded:
            if (
                folder.resolve() != (root / "input").resolve()
                or (root / "steps").exists()
            ):
                raise ValueError("Expected new embedded input")
        else:
            root.mkdir(mode=0o700, parents=True, exist_ok=False)
        write(root / "settings.json", settings)

    def observe(name, instruction, payload, schema, validate):
        return pipeline.step(
            root,
            name,
            instruction,
            p.packet(doc, "quick") if payload is None else payload,
            images if payload is None else [],
            schema,
            engine,
            validate,
        )

    measurements = _collect(observe, source, replay, workers)
    record = dict(
        version=VERSION,
        protocol=PROTOCOL,
        fingerprint=fingerprint,
        model=engine.spec.get("model") or "Codex · default",
        engine=engine.spec,
        replay=replay,
        **{k: source[k] for k in SOURCE_FIELDS},
        **measurements,
        **_steps(root, replay),
    )
    write(root / "run.json", record)
    (root / "run.sha256").write_text(digest(encode(record)) + "\n")
    return record


def load_run(root, source=None):
    """Rebuild from sealed outputs without the provider, network or write access."""
    root = Path(root)
    record = read(root / "run.json")
    protocol = record.get("protocol")
    versions = ("0.3.7", VERSION) if protocol == PROTOCOL else ("0.3.6",)
    if protocol not in PROTOCOLS or record.get("version") not in versions:
        raise ValueError("Expected a Quick Read run of the same protocol.")
    if digest(encode(record)) != (root / "run.sha256").read_text().strip():
        raise ValueError("Saved Quick Read report changed.")
    settings = read(root / "settings.json")
    spec, replay = record["engine"], record["replay"]
    expected = settings["source"]
    if source is not None:
        doc, _ = pipeline.load_input(source)
        if _source(doc, spec) != expected:
            raise ValueError("Quick Read source differs from the sealed input.")
    if (
        settings["fingerprint"] != _fingerprint(spec, protocol=protocol)
        or record["fingerprint"] != settings["fingerprint"]
        or record["model"] != (spec.get("model") or "Codex · default")
        or settings["previous"] != (digest(encode(replay)) if replay else None)
        or any(record[k] != expected[k] for k in SOURCE_FIELDS)
    ):
        raise ValueError("Quick Read settings or replay changed.")
    steps = _steps(root, replay, prior=protocol == PRIOR)
    if any(record.get(k) != steps.get(k) for k in ("proof", "contexts", "repairs")):
        raise ValueError("Saved transcript or context changed.")

    def sealed(name, instruction, payload, schema, validate):
        row = read(root / "steps" / name / "observation.json")
        if payload is None:
            signature = expected["reader_input"]
        elif name == meaning.STEP:
            signature = meaning.signature(spec, skim.BASE, payload)
        else:
            signature = digest(
                encode([spec, p.prompt(instruction, payload), [], schema])
            )
        if row["input"] != signature or row["sha256"] != digest(encode(row["answer"])):
            raise ValueError("Sealed Quick Read inputs or answers changed.")
        return validate(row["answer"])

    rebuilt = _collect(sealed, expected, replay, 1, protocol=protocol)
    if any(record[k] != v for k, v in rebuilt.items()):
        raise ValueError("Quick Read results differ from sealed observations.")
    return record
